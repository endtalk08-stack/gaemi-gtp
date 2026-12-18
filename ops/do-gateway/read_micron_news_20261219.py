"""Read-only: rows in the site's US news objects that mention Micron (last 24 hours). R2 GET only."""
import datetime as dt
import sys
sys.path.insert(0, "/opt/gaemigtp-news/app")

from backend.us_news_shared import read_r2_json

now = dt.datetime.now(dt.timezone.utc)
for key in ("news/stocks/us/MACROFEED.json", "news/stocks/us/OWNNEWS.json", "news/stocks/us/ALPACAOWN.json"):
    try:
        items = read_r2_json(key).get("items") or []
    except Exception as exc:
        print("KEY", key, "error", type(exc).__name__)
        continue
    hits = []
    for r in items:
        if not isinstance(r, dict):
            continue
        tick = [str(t).upper() for t in (r.get("tickers") or [])]
        if "MU" in tick or "마이크론" in str(r.get("title")) or "Micron" in str(r.get("title")):
            try:
                age = (now - dt.datetime.fromisoformat(str(r.get("published_at")).replace("Z", "+00:00"))).total_seconds() / 3600
            except ValueError:
                age = None
            if age is None or age <= 24:
                hits.append((r.get("published_at"), r))
    print("KEY", key, "items", len(items), "micron_24h", len(hits))
    for _, r in sorted(hits, key=lambda h: str(h[0]), reverse=True):
        print("ROW", r.get("published_at"), "|", r.get("category"), "|", r.get("source"), "|", r.get("provider"),
              "|", r.get("article_format"), "|", r.get("keyword"), "|", r.get("tickers"), "|",
              str(r.get("title"))[:110].replace("\n", " "))
