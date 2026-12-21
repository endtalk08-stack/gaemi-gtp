"""Read-only provider check. No AI, posting, or credential output."""
import datetime as dt
from email.utils import parsedate_to_datetime
import sys

sys.path.insert(0, '/opt/gaemigtp-news/app')

from backend import us_market_ai as market
from backend.providers.naver_news import search_news

now = dt.datetime.now(tz=market.KST)
for asset, sym, name in (("kospi", "KRX:KOSPI", "코스피"), ("kosdaq", "KRX:KOSDAQ", "코스닥")):
    try:
        row = market.tv_quote(sym)
        at = float(row["at"])
        if at > 10_000_000_000:
            at /= 1000
        at = dt.datetime.fromtimestamp(at, tz=market.KST)
        print(f"KR_CLOSE_QUOTE asset={asset} same_day={at.date() == now.date()} at={at.isoformat()} session={row.get('session')!r}", flush=True)
    except Exception as exc:
        print(f"KR_CLOSE_QUOTE asset={asset} error={type(exc).__name__}", flush=True)
    try:
        rows = search_news(name, display=25, raise_on_error=True)
        matches = 0
        for row in rows:
            try:
                stamp = parsedate_to_datetime(row.get("pubDate")).astimezone(market.KST)
            except (TypeError, ValueError):
                continue
            title = market._clean(row.get("title"))
            if stamp.date() == now.date() and name in title and market.MOVE_WORDS.search(title):
                matches += 1
        print(f"KR_CLOSE_NEWS asset={asset} today_matching={matches}", flush=True)
    except Exception as exc:
        print(f"KR_CLOSE_NEWS asset={asset} error={type(exc).__name__}", flush=True)
