"""KOSPI/KOSDAQ after-close news using the existing market analysis unchanged."""
from __future__ import annotations

import datetime as dt
import math
import time

from backend import us_market_ai as market
from backend.broadcast_kr_popular import trading_day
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
    return trading_day(local) and stamp.date() == local.date() and stamp.time() >= CLOSE and stamp <= local


def same_day_news(asset, now, read=market.read_stored_market_news):
    day = now.astimezone(market.KST).date()
    return [row for row in read(asset) if isinstance(row, dict)
            and (stamp := published_at(row)) is not None
            and stamp <= now and stamp.astimezone(market.KST).date() == day]


def run(*, now=None, quotes=market.fetch_quotes, collect=market.collect_asset,
        analyze=market.analyze, upload=upload_json, read=market.read_stored_market_news,
        clock=lambda: dt.datetime.now(dt.timezone.utc), sleeper=time.sleep, publish=True):
    now = now or clock()
    local = now.astimezone(market.KST)
    if not trading_day(local) or not ANALYZE_FROM <= local.time() < ANALYZE_UNTIL:
        print("[kr-market-close] skipped=outside_close_window", flush=True)
        return {}
    data = quotes(ASSETS)
    statuses, items = {}, []
    called = False
    for asset in ASSETS:
        if not current_close(data.get(asset), now):
            statuses[asset] = "no_current_close"
            continue
        if data[asset]["change_pct"] == 0:
            statuses[asset] = "flat"
            continue
        try:
            collect(asset, now=now)
        except Exception as exc:
            print(f"[kr-market-close] {asset} collect_error={type(exc).__name__}", flush=True)
        try:
            eligible = same_day_news(asset, now, read=read)
            if not eligible:
                statuses[asset] = "no_news"
                continue
            if called:
                sleeper(market.PACE_SECONDS)
            called = True
            result = analyze(asset, now=now, quotes=data, fetch=lambda _asset: eligible)
            status = result.get("status", "invalid")
            if status == "ok" and not result.get("source_ids"):
                status = "no_source"
            statuses[asset] = status
            if status == "ok":
                items.append(market.site_item(result, clock().isoformat()))
        except Exception as exc:
            statuses[asset] = "error"
            print(f"[kr-market-close] {asset} analysis_error={type(exc).__name__}", flush=True)
    for asset, status in statuses.items():
        print(f"[kr-market-close] {asset} status={status}", flush=True)
    # Only positively verified sessions replace the Korean snapshot. Clear a prior
    # snapshot when today's valid session produced no publishable articles.
    valid_session = any(current_close(data.get(asset), now) for asset in ASSETS)
    if publish and valid_session and (items or "error" not in statuses.values()):
        upload({"ok": True, "generated_at": clock().isoformat(), "items": items}, MARKET_KEY)
        print(f"[kr-market-close] published items={len(items)}", flush=True)
    return statuses


if __name__ == "__main__":
    run()
