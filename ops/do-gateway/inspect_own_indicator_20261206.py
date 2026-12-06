#!/usr/bin/env python3
"""Read-only: stored own indicator (지표) news and their issues."""
import datetime as dt, json, os, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
import json, collections, datetime as dt
from backend import us_news_ai_daily as job
now = dt.datetime.now(dt.timezone.utc)
data = job.read_r2_json("news/stocks/us/OWNNEWS.json")
items = data.get("items") or []
print("NOW=%s OWN_GENERATED_AT=%s TOTAL=%d" % (now.isoformat(), data.get("generated_at"), len(items)))
print("BY_CATEGORY=" + json.dumps(collections.Counter(i.get("category") for i in items), ensure_ascii=False))
rows = sorted([i for i in items if i.get("category") == "지표"], key=lambda r: r.get("published_at") or "", reverse=True)
print("INDICATOR_ROWS=%d" % len(rows))
for r in rows[:14]:
    age = (now - dt.datetime.fromisoformat(r["published_at"])).total_seconds() / 3600
    print("  age_h=%.1f tickers=%s issues=%s keyword=%s | %s" % (age, r.get("tickers"), r.get("issues"), r.get("keyword"), str(r.get("title"))[:60]))
