"""Korean KRX and Seoul 15:30 USD/KRW close news; no later FX tick substitutes for a close."""
from __future__ import annotations

import datetime as dt
import math
import re
import time
from decimal import Decimal
from urllib.parse import urlsplit

from backend import us_market_ai as market
from backend.broadcast_kr_popular import trading_day
from backend.us_news_shared import published_at, upload_json

ASSETS = ("kospi", "kosdaq")
FX_ASSET = "usdkrw"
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



# Existing market-news collection at 16:00 stores today's Korean closing
# reports in R2. The FX quote endpoint is a GLOBAL live price, not the
# official 15:30 Seoul close. Extract only explicit closing comparisons, not
# intraday, 06:00, or later quotes. Two independent publisher domains must
# agree on both the close and the point move against the prior daytime close.
_FX_SUBJECT = r"(?:원\s*[·ㆍ/\-]?\s*달러|달러\s*[·ㆍ/\-]?\s*원|미국\s*달러화?\s*대비\s*원화)\s*환율(?:의)?"
_FX_TIME = r"(?:오후\s*3\s*시\s*30\s*분|15\s*시\s*30\s*분|15\s*:\s*30)"
_FX_CLOSE = r"(?:\s*(?:은|는|이|가))?\s*(?:주간\s*(?:거래\s*)?(?:종가|마감가)(?:\s*\(\s*" + _FX_TIME + r"(?:\s*기준)?\s*\))?|" + _FX_TIME + r"\s*(?:기준|현재|종가)?)\s*(?:은|는|이|가|,|，)?\s*"
_FX_PREV = r"(?:전\s*거래일|전날|전일|전장)(?:\s*(?:주간\s*(?:거래\s*)?)?(?:종가|마감가))?\s*(?:보다|대비|에\s*비해)\s*"
_FX_NUM = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_FX_MOVE = r"(?P<delta>" + _FX_NUM + r")\s*원\s*(?P<direction>오른|내린|상승한|하락한|올랐|내렸|상승|하락)"
_FX_PRICE = r"(?P<price>" + _FX_NUM + r")\s*원(?!\s*대)"
_FX_FORWARD = re.compile(_FX_SUBJECT + _FX_CLOSE + _FX_PREV + _FX_MOVE + r"\s*" + _FX_PRICE)
_FX_REVERSE = re.compile(_FX_SUBJECT + _FX_CLOSE + _FX_PRICE
    + r"(?:을|를|으로|로|에)?\s*(?:기록했다|집계됐다|마감했다|거래를\s*마쳤다|이다|이었다)[.。]?\s*"
    + _FX_PREV + _FX_MOVE)
_FX_NIGHT = re.compile(r"(?:새벽|오전\s*6\s*시|06\s*:\s*00|야간\s*(?:거래\s*)?(?:종가|마감)|뉴욕\s*마감)")
_FX_CLOSE_TITLE = re.compile(r"마감|종가|주간\s*거래")
_FX_PAST_PREFIX = re.compile(r"(?:어제|전날|지난\s*(?:주|달|해|[0-9]+일))[^.。!?]{0,45}$")


def fx_same_day_news(now, read):
    """Only saved closing-session reports available by this run's start."""
    local = now.astimezone(market.KST)
    close_at = local.replace(hour=15, minute=30, second=0, microsecond=0)
    return [row for row in same_day_news(FX_ASSET, now, read=read)
            if published_at(row) >= close_at]


def fx_publisher(url):
    try:
        parsed = urlsplit(url)
        host = (parsed.hostname or "").lower()
    except (TypeError, ValueError):
        return ""
    if parsed.scheme not in ("http", "https") or not host or "." not in host:
        return ""
    parts = host.split(".")
    # Ignore www/mobile variants of the same Korean publisher.
    return ".".join(parts[-3:] if len(parts) >= 3 and parts[-2:] == ["co", "kr"] else parts[-2:])


def fx_report_pair(row):
    title = str(row.get("title") or "")
    if not _FX_CLOSE_TITLE.search(title) or _FX_NIGHT.search(title):
        return None
    # Do not combine a quote in the title with a different quote in the
    # snippet. Match a complete price/delta relationship in one source field.
    for field in ("description", "title"):
        report = str(row.get(field) or "")
        for pattern in (_FX_FORWARD, _FX_REVERSE):
            for match in pattern.finditer(report):
                if _FX_PAST_PREFIX.search(report[max(0, match.start() - 50):match.start()]):
                    continue
                price = Decimal(match["price"].replace(",", ""))
                delta = Decimal(match["delta"].replace(",", ""))
                if match["direction"] in ("내린", "하락한", "내렸", "하락"):
                    delta = -delta
                prior = price - delta
                # Require valid plausible exchange-rate units, not a percent,
                # range, point count, or incorrectly interpreted amount.
                if Decimal("100") <= price <= Decimal("10000") and Decimal("100") <= prior <= Decimal("10000") and abs(delta) < prior / 5:
                    return price, delta
    return None


def fx_close_quote(rows, now):
    reports = {}
    for row in rows:
        publisher = fx_publisher(row.get("url"))
        pair = fx_report_pair(row)
        if publisher and pair:
            reports.setdefault(pair, set()).add(publisher)
    # Contradictory explicit closing prices are never resolved heuristically.
    if len(reports) != 1:
        return None
    (price, change), publishers = next(iter(reports.items()))
    if len(publishers) < 2:
        return None
    prior = price - change
    close_at = now.astimezone(market.KST).replace(hour=15, minute=30, second=0, microsecond=0)
    return {"price": float(price), "change": float(change),
            "change_pct": round(float(change / prior * 100), 4),
            "at": close_at.timestamp(), "session": "seoul_1530_close"}


def run(*, now=None, quotes=market.fetch_quotes, collect=market.collect_asset,
        analyze=market.analyze, upload=upload_json, read=market.read_stored_market_news,
        clock=lambda: dt.datetime.now(dt.timezone.utc), sleeper=time.sleep, publish=True, include_fx=True):
    now = now or clock()
    local = now.astimezone(market.KST)
    if not trading_day(local) or not ANALYZE_FROM <= local.time() < ANALYZE_UNTIL:
        print("[kr-market-close] skipped=outside_close_window", flush=True)
        return {}
    data = quotes(ASSETS)
    statuses, items = {}, []
    called = False
    index_published = False

    def publish_snapshot():
        upload({"ok": True, "generated_at": clock().isoformat(), "items": list(items)}, MARKET_KEY)
        print(f"[kr-market-close] published items={len(items)}", flush=True)

    assets = (*ASSETS, FX_ASSET) if include_fx else ASSETS
    for asset in assets:
        if asset == FX_ASSET and publish:
            # Preserve the old index publication point. The extra FX analysis
            # may hit the service timeout or a model error; neither should
            # delay/discard the already completed index articles.
            valid_indexes = any(current_close(data.get(index), now) for index in ASSETS)
            if valid_indexes and (items or "error" not in statuses.values()):
                publish_snapshot()
                index_published = True
        # The USD/KRW collector already ran at 16:00; no extra paid quote or
        # news query. Never borrow the US-close price or live 16:10 quote.
        eligible = None
        if asset == FX_ASSET:
            data.pop(asset, None)
            try:
                eligible = fx_same_day_news(now, read)
                close_quote = fx_close_quote(eligible, now)
                if close_quote:
                    data[asset] = close_quote
            except Exception as exc:
                statuses[asset] = "error"
                print(f"[kr-market-close] {asset} close_error={type(exc).__name__}", flush=True)
                continue
        if not current_close(data.get(asset), now):
            statuses[asset] = "no_current_close"
            continue
        if data[asset]["change_pct"] == 0:
            statuses[asset] = "flat"
            continue
        if asset != FX_ASSET:
            try:
                collect(asset, now=now)
            except Exception as exc:
                print(f"[kr-market-close] {asset} collect_error={type(exc).__name__}", flush=True)
        try:
            if eligible is None:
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
                item = market.site_item(result, clock().isoformat())
                if asset == FX_ASSET:
                    item.update(session_date=local.date().isoformat(), quote_session="seoul_1530_close")
                items.append(item)
        except Exception as exc:
            statuses[asset] = "error"
            print(f"[kr-market-close] {asset} analysis_error={type(exc).__name__}", flush=True)
    for asset, status in statuses.items():
        print(f"[kr-market-close] {asset} status={status}", flush=True)
    # Only positively verified sessions replace the Korean snapshot. Clear a prior
    # snapshot when today's valid session produced no publishable articles.
    valid_session = any(current_close(data.get(asset), now) for asset in assets)
    if publish and valid_session and (items or "error" not in statuses.values()):
        if not index_published or any(item.get("asset") == FX_ASSET for item in items):
            publish_snapshot()
    return statuses


if __name__ == "__main__":
    run()
