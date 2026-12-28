"""Read-only preview of a single leading sector's regular-close article.

Uses the existing broadcast ETF snapshot and retained source records. No model,
API, R2 writes, scheduler or new collection. Input sources use the established
{id,title,url,at,related_ticker} shape: the ticker association must be established
by the existing evidence collector, not inferred from article frequency.
"""
from __future__ import annotations
import argparse
import datetime as dt
import json
import math
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit

from backend.providers.broadcast_etf_ranks import KR_ETFS, KR_SOURCE, valid_snapshot
from backend.providers.broadcast_us_etf_ranks import US_ETFS, US_SOURCE

CONFIG = {
    "kr": (KR_ETFS, KR_SOURCE, ZoneInfo("Asia/Seoul"), "국내"),
    "us": (US_ETFS, US_SOURCE, ZoneInfo("America/New_York"), "미국"),
}


def _stamp(value):
    try:
        t = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return t if t.tzinfo is not None else None
    except (ValueError, TypeError):
        return None


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _pct(value):
    return f"{value:+.2f}%"


def preview(snapshot, sources, market, now=None):
    """Return an article projection or a reason to skip; never publish."""
    now = now or dt.datetime.now(dt.timezone.utc)
    universe, provider, zone, label = CONFIG[market]
    if not isinstance(snapshot, dict) or not valid_snapshot(snapshot, market, provider, len(universe), now):
        return {"status": "skip", "reason": "incomplete_snapshot"}
    at = _stamp(snapshot.get("as_of"))
    fetched = _stamp(snapshot.get("fetched_at"))
    day = now.astimezone(zone).date()
    if (snapshot.get("mode") != "close" or snapshot.get("stale") is not False
        or snapshot.get("partial") is True or snapshot.get("session_date") != day.isoformat()
        or not at or not fetched or at.astimezone(zone).date() != day
        or fetched.astimezone(zone).date() != day or not 0 <= (now-at).total_seconds() <= 7200):
        return {"status": "skip", "reason": "stale_or_not_current_regular_close"}
    leaders = snapshot["items"][:3]
    if any(r["code"] not in universe or r["name"] != universe[r["code"]] or not _number(r["change_pct"]) for r in leaders):
        return {"status": "skip", "reason": "invalid_leaders"}
    if [r["change_pct"] for r in leaders] != sorted((r["change_pct"] for r in leaders), reverse=True):
        return {"status": "skip", "reason": "unordered_rank"}
    leader = leaders[0]
    if leader["change_pct"] <= 0 or leader["change_pct"] == leaders[1]["change_pct"]:
        return {"status": "skip", "reason": "no_unique_positive_leader"}
    if any(not _number(r["change_pct"]) for r in leader["stocks"]):
        return {"status": "skip", "reason": "invalid_stock_quotes"}
    # No causal claim from the count of mentions. Use registered ETF or named
    # constituent news captured before the quote observation within this session.
    allowed = {leader["code"], *(r["symbol"] for r in leader["stocks"])}
    chosen = []
    ids, urls = set(), set()
    for row in sources if isinstance(sources, list) else []:
        if not isinstance(row, dict):
            continue
        ident, symbol = row.get("id"), row.get("related_ticker")
        url, title = row.get("url"), row.get("title")
        seen_at = _stamp(row.get("at"))
        if (type(ident) not in (str, int) or not str(ident).strip() or ident in ids
            or symbol not in allowed or not isinstance(url, str) or url in urls
            or not isinstance(title, str) or not title.strip() or len(title) > 220
            or not seen_at or seen_at > at or seen_at.astimezone(zone).date() != day):
            continue
        parsed = urlsplit(url)
        if parsed.scheme not in ("https", "http") or not parsed.hostname or parsed.username or parsed.password:
            continue
        # The collector's verified association is necessary. A specifically
        # labeled market-wide headline with no ETF/member ticker isn't evidence.
        chosen.append({"id": ident, "related_ticker": symbol, "url": url,
                       "title": title.strip(), "at": seen_at.isoformat()})
        ids.add(ident); urls.add(url)
        if len(chosen) == 3:
            break
    if not chosen:
        return {"status": "skip", "reason": "no_same_session_direct_evidence"}
    sector = leader["name"]
    member_label = "등록 편입종목" if market == "us" else "조회 편입종목"
    ranked = ", ".join(f'{r["name"]}({_pct(r["change_pct"])})' for r in leaders[1:])
    stocks = ", ".join(f'{r["name"]}({_pct(r["change_pct"])})' for r in leader["stocks"])
    title = f'{label} {sector} ETF, 정규장 {_pct(leader["change_pct"])}로 업종 상승률 1위'
    lines = [
        f'{day.month}월 {day.day}일 {label} 정규장에서 {sector} ETF({leader["code"]})가 {_pct(leader["change_pct"])}를 기록해 비교 대상 {len(universe)}개 업종 ETF 가운데 상승률 1위에 올랐다.',
        f'이어 {ranked} 순이었다. {sector} ETF의 {member_label} 중 상승률 상위 세 종목은 {stocks}였다.',
    ]
    for row in chosen:
        # Attribute the retained title, rather than guessing an unconfirmed cause.
        lines.append(f'같은 거래일 관련 보도에서는 {row["title"].rstrip(".")}라는 내용을 전했다.')
    lines.append("이들 보도는 같은 거래일의 관련 이슈로, 개별 이슈의 ETF 상승 기여도를 확인한 것은 아니다.")
    return {"status": "preview", "market": market, "session_date": day.isoformat(),
            "id": f"sector-leader-{market}-{day}", "title": title,
            "headline_keyword": f"{sector} 업종 주도", "lines": lines,
            "source_ids": [r["id"] for r in chosen], "sources": chosen,
            "observed_at": at.isoformat(), "rank_source": provider,
            "sector": sector, "etf": leader["code"], "change_pct": leader["change_pct"],
            "related_tickers": [r["symbol"] for r in leader["stocks"]]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--market", required=True, choices=CONFIG)
    parser.add_argument("--snapshot", type=Path, help="Existing cached broadcast rank JSON")
    parser.add_argument("--sources", type=Path, required=True, help="Retained direct evidence records (JSON list)")
    args = parser.parse_args(argv)
    path = args.snapshot or Path(f"/var/lib/gaemigtp-news/broadcast-etf-ranks-{args.market}.json")
    result = preview(json.loads(path.read_text(encoding="utf-8")),
                     json.loads(args.sources.read_text(encoding="utf-8")), args.market)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "preview" else 1


if __name__ == "__main__":
    raise SystemExit(main())
