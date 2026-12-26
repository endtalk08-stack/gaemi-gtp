"""One Korean after-close article covering KOSPI and KOSDAQ."""
from __future__ import annotations

import datetime as dt
import math
import time

from backend import us_market_ai as market
from backend.us_news_shared import published_at, upload_json

ASSETS = ("kospi", "kosdaq")
# The existing writer accepts the news/ai/us/<UPPERCASE>.json family.
# Only the Korean job touches this key; it never writes the US MARKET.json.
MARKET_KEY = "news/ai/us/KRMARKET.json"
CLOSE = dt.time(15, 30)
ANALYZE_FROM = dt.time(16, 10)
ANALYZE_UNTIL = dt.time(18, 0)


def current_close(row, now):
    if not isinstance(row, dict):
        return False
    prices = [row.get(key) for key in ("price", "change", "change_pct")]
    if any(type(v) not in (float, int) or not math.isfinite(v) for v in prices) or prices[0] <= 0:
        return False
    try:
        raw = float(row["at"])
        if raw > 10_000_000_000:
            raw /= 1000
        stamp = dt.datetime.fromtimestamp(raw, tz=market.KST)
    except (KeyError, ValueError, TypeError, OverflowError, OSError):
        return False
    local = now.astimezone(market.KST)
    return stamp.date() == local.date() and stamp.time() >= CLOSE and stamp <= local


def same_day_news(asset, now, read=market.read_stored_market_news):
    day = now.astimezone(market.KST).date()
    return [row for row in read(asset) if isinstance(row, dict)
            and (stamp := published_at(row)) is not None
            and stamp <= now and stamp.astimezone(market.KST).date() == day]


def analyze_close(*, now, quotes, fetch, reader=None, groq=None):
    out = {"asset": "krclose", "name": "국내증시", "quote": {}}
    groups = [market.select_naver(a, fetch(a), now, limit=3)[0] for a in ASSETS]
    # Pick up to three unique sources across both indexes, retaining existing article ranking.
    rows, seen = [], set()
    for i in range(3):
        for group in groups:
            if i >= len(group):
                continue
            row = group[i]
            if row["url"] not in seen and len(rows) < 3:
                rows.append(row)
                seen.add(row["url"])
    if not rows:
        return {**out, "status": "no_news"}
    if reader is None:
        from backend.services.news_detail import read_selected_article_details as reader
    try:
        details = reader([{"title": r["title"], "url": r["url"]} for r in rows],
                         limit=len(rows), with_sources=True, skip_links=True)
        for row, detail in zip(rows, details or []):
            body = str((detail or {}).get("text") or "").strip() if isinstance(detail, dict) else ""
            if len(body) >= 300:
                row["body"] = body[:market.BODY_CHARS]
    except Exception as exc:
        print("[kr-market-close] body_error=" + type(exc).__name__, flush=True)
    out["headlines"] = [{"title": r["title"], "url": r["url"], "source": r["source"],
                         "published_at": r["_published"].isoformat()} for r in rows]
    if not any(len(r.get("body") or r.get("description") or "") >= 80 for r in rows):
        return {**out, "status": "no_body"}
    day = now.astimezone(market.KST).date().isoformat()
    dirs = [market.direction(a, quotes[a]) for a in ASSETS]
    movement = dirs[0] if dirs[0] == dirs[1] else "혼조"
    msg = (f"대상: 국내증시 마감 (코스피, 코스닥)\n실제 거래일: {day}\n"
           f"오늘 움직임: {movement} (코스피 {dirs[0]}, 코스닥 {dirs[1]})\n\n기사:\n")
    msg += "\n".join(f"[{i}] ({r['_published'].isoformat()}) {r['title']} / {(r.get('body') or r.get('description') or '')[:market.BODY_CHARS]}"
                    for i, r in enumerate(rows, 1))
    call = groq or (lambda message: market.call_groq(message, system_prompt=market.US_FREE_PROMPT))
    result, tokens = call(msg)
    if not market.polite(result):
        result, more = call(msg)
        tokens = (tokens or 0) + (more or 0)
        if not market.polite(result):
            return {**out, "status": "bad_tone", "tokens": tokens}
    if isinstance(result, dict) and result.get("keywords") == []:
        return {**out, "status": "no_reason", "tokens": tokens}
    problems = market.validate(result, len(rows), free_lines=True)
    if problems:
        return {**out, "status": "invalid", "tokens": tokens, "problems": problems}
    ref = max(ASSETS, key=lambda a: abs(quotes[a]["change_pct"]))
    if market.percent_off(ref, quotes[ref], result):
        return {**out, "status": "wrong_number", "tokens": tokens}
    return {**out, "status": "ok", "tokens": tokens,
            "keywords": [result["keywords"][0].strip()],
            "lines": [l.strip() for l in result["lines"]], "source_ids": result["source_ids"],
            "session_date": day, "related_assets": list(ASSETS)}


def run(*, now=None, quotes=market.fetch_quotes, collect=market.collect_asset,
        analyze=analyze_close, upload=upload_json, read=market.read_stored_market_news,
        clock=lambda: dt.datetime.now(dt.timezone.utc), sleeper=time.sleep, publish=True):
    now = now or clock()
    local = now.astimezone(market.KST)
    if local.weekday() >= 5 or not ANALYZE_FROM <= local.time() < ANALYZE_UNTIL:
        print("[kr-market-close] skipped=outside_close_window", flush=True)
        return {}
    data = quotes(ASSETS)
    statuses = {asset: ("ready" if current_close(data.get(asset), now) else "no_current_close")
                for asset in ASSETS}
    if not all(status == "ready" for status in statuses.values()):
        return statuses
    items = []
    if all(data[asset]["change_pct"] == 0 for asset in ASSETS):
        status = "flat"
    else:
        for asset in ASSETS:
            try:
                collect(asset, now=now)
            except Exception as exc:
                print(f"[kr-market-close] {asset} collect_error={type(exc).__name__}", flush=True)
        try:
            result = analyze(now=now, quotes=data, fetch=lambda asset: same_day_news(asset, now, read=read))
            status = result.get("status", "invalid")
            if status == "ok" and not result.get("source_ids"):
                status = "no_source"
            if status == "ok":
                item = market.site_item(result, clock().isoformat())
                item.update(related_assets=list(ASSETS), session_date=result["session_date"])
                items.append(item)
        except Exception as exc:
            status = "error"
            print(f"[kr-market-close] analysis_error={type(exc).__name__}", flush=True)
    print(f"[kr-market-close] krclose status={status}", flush=True)
    if publish and (items or status != "error"):
        upload({"ok": True, "generated_at": clock().isoformat(), "items": items}, MARKET_KEY)
        print(f"[kr-market-close] published items={len(items)}", flush=True)
    return {"krclose": status}


if __name__ == "__main__":
    run()
