"""Read-only: last-24h rows in the site's US news objects whose broadcast caption fields are empty. R2 GET only."""
import datetime as dt
import os
import sys
sys.path.insert(0, "/opt/gaemigtp-news/app")
for line in open("/var/lib/gaemigtp-news/r2.env", encoding="utf-8"):
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip().removeprefix("export "), v.strip().strip('"').strip("'"))
from backend.us_news_shared import read_r2_json

now = dt.datetime.now(dt.timezone.utc)
def clean(v):
    return v.lstrip("#").strip() if isinstance(v, str) else ""
for key in ("news/stocks/us/MACROFEED.json", "news/stocks/us/OWNNEWS.json", "news/stocks/us/ALPACAOWN.json"):
    try:
        items = read_r2_json(key).get("items") or []
    except Exception as exc:
        print("KEY", key, "error", type(exc).__name__)
        continue
    recent, empty = 0, []
    for r in items:
        if not isinstance(r, dict):
            continue
        try:
            age = (now - dt.datetime.fromisoformat(str(r.get("published_at")).replace("Z", "+00:00"))).total_seconds() / 3600
        except ValueError:
            age = None
        if age is None or age > 24:
            continue
        recent += 1
        issues = r.get("issues") if isinstance(r.get("issues"), list) else []
        ai = r.get("ai") if isinstance(r.get("ai"), dict) else {}
        cands = [clean(r.get("keyword")), clean(r.get("headline_keyword")), clean(ai.get("headline_keyword"))] + [clean(i) for i in issues]
        if not any(cands):
            empty.append(r)
    print("KEY", key, "items", len(items), "last24h", recent, "no_caption", len(empty))
    for r in empty[:15]:
        print("ROW", r.get("published_at"), "|", r.get("category"), "|", r.get("source"), "|",
              r.get("article_format"), "|", r.get("title_en") and str(r.get("title_en"))[:70].replace("\n", " "))
