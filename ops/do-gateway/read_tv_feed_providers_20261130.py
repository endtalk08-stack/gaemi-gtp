"""Read-only: providers in the published TradingView feed and in the last 24h of collected rows."""
import collections, datetime as dt, json, sys
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import tv_news_collect, tv_news_feed
st = tv_news_collect.read_state()
rows = st["items"]
now = dt.datetime.now(dt.timezone.utc)
items = [i for i in (tv_news_feed.item_of(r) for r in rows) if i]
items.sort(key=lambda i: i["published_at"], reverse=True)
top = items[:300]
print("PUBLISHED300", dict(collections.Counter(i["source"] for i in top).most_common(20)))
day = [i for i in items if now - dt.datetime.fromisoformat(i["published_at"]) <= dt.timedelta(hours=24)]
print("SHOWABLE_24H", len(day), dict(collections.Counter(i["source"] for i in day).most_common(20)))
print("SHOWABLE_24H_by_category", dict(collections.Counter(i["category"] for i in day)))
nohk = [i for i in day if i["source"] != "Hankyung"]
print("WITHOUT_HANKYUNG_24H", len(nohk), dict(collections.Counter(i["category"] for i in nohk)))
