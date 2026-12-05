#!/usr/bin/env python3
"""Owner 2026-12-05: delete the news of the non-index market assets (btc us10y dxy gold wti usdkrw).
1. stored Naver articles news/stocks/us/MKT-<ASSET>.json  -> overwritten with an empty list
2. published news/ai/us/MARKET.json -> keeps only nasdaq/sp500/dow/sox items
The four stock indexes are left as they are."""
import datetime as dt, os, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_news_ai_daily as job
KEEP = {"nasdaq", "sp500", "dow", "sox"}
DROP = ["btc", "us10y", "dxy", "gold", "wti", "usdkrw"]
now = dt.datetime.now(dt.timezone.utc).isoformat()
for a in DROP:
    key = "news/stocks/us/MKT-%s.json" % a.upper()
    job.upload_json({"ok": True, "source": "naver", "market": "US", "asset": a, "generated_at": now, "count": 0, "items": []}, key)
    print("CLEARED_ARTICLES", key)
data = job.read_r2_json("news/ai/us/MARKET.json") or {}
items = [i for i in (data.get("items") or []) if i.get("asset") in KEEP]
job.upload_json({"ok": True, "generated_at": data.get("generated_at") or now, "items": items}, "news/ai/us/MARKET.json")
print("MARKET_JSON_ITEMS_KEPT", [i.get("asset") for i in items])
back = job.read_r2_json("news/ai/us/MARKET.json") or {}
print("MARKET_JSON_NOW", [i.get("asset") for i in back.get("items") or []])
for a in DROP:
    d = job.read_r2_json("news/stocks/us/MKT-%s.json" % a.upper()) or {}
    print("CHECK", a, "stored_items=", len(d.get("items") or []))
