"""Read-only: MACROFEED wire rows (last 24h) with no headline_keyword. R2 GET only."""
import datetime as dt, json, os, sys
sys.path.insert(0, "/opt/gaemigtp-news/app")
for line in open("/var/lib/gaemigtp-news/r2.env", encoding="utf-8"):
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip().removeprefix("export "), v.strip().strip('"').strip("'"))
from backend.us_news_shared import read_r2_json
now = dt.datetime.now(dt.timezone.utc)
items = read_r2_json("news/stocks/us/MACROFEED.json").get("items") or []
wire, empty = 0, []
for r in items:
    if not isinstance(r, dict) or not r.get("title_en"):
        continue
    try:
        age = (now - dt.datetime.fromisoformat(str(r.get("published_at")).replace("Z", "+00:00"))).total_seconds() / 3600
    except ValueError:
        continue
    if age > 24:
        continue
    wire += 1
    if not str(r.get("headline_keyword") or "").lstrip("#").strip():
        empty.append(r)
print("WIRE_24H", wire, "NO_KEYWORD", len(empty))
for r in empty:
    print("ROW", json.dumps({k: r.get(k) for k in ("published_at", "source", "rule_category", "translation_provider", "translated_at", "headline_keyword_generated_at", "related_sectors", "title_en", "title")}, ensure_ascii=False))
