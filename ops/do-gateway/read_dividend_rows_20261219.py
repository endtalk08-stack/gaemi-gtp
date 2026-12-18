"""Read-only: 배당 rows in the site's US news objects and in the schedule object. R2 GET only."""
import os
import sys
sys.path.insert(0, "/opt/gaemigtp-news/app")

for line in open("/var/lib/gaemigtp-news/r2.env", encoding="utf-8"):
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip().removeprefix("export "), v.strip().strip('"').strip("'"))

from backend.us_news_shared import read_r2_json

for key in ("news/stocks/us/OWNNEWS.json", "news/stocks/us/ALPACAOWN.json", "news/stocks/us/MACROFEED.json"):
    try:
        items = read_r2_json(key).get("items") or []
    except Exception as exc:
        print("KEY", key, "error", type(exc).__name__)
        continue
    own = [r for r in items if isinstance(r, dict) and str(r.get("keyword") or "").startswith("배당금 ")]
    other = [r for r in items if isinstance(r, dict) and r not in own
             and ("배당" in str(r.get("title")) or "배당" in str(r.get("keyword")) or "배당" in str(r.get("issues")))]
    print("KEY", key, "items", len(items), "own_dividend", len(own), "other_mentioning_배당", len(other))
    for r in own + other:
        print("ROW", "own" if r in own else "other", "|", r.get("published_at"), "|", r.get("category"), "|",
              r.get("source"), "|", r.get("provider"), "|", r.get("keyword"), "|", r.get("issues"), "|",
              str(r.get("title"))[:90].replace("\n", " "))

try:
    cal = read_r2_json("news/stocks/us/ECONCAL.json")
except Exception as exc:
    print("ECONCAL error", type(exc).__name__)
    cal = {}
for name, value in (cal.items() if isinstance(cal, dict) else []):
    if isinstance(value, list):
        divs = [r for r in value if isinstance(r, dict) and r.get("kind") == "dividend"]
        print("ECONCAL", name, "rows", len(value), "dividend", len(divs))
        for r in divs[:5]:
            print("  DIV", r.get("time"), r.get("title"))
