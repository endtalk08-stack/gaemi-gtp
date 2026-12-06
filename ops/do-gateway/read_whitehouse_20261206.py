#!/usr/bin/env python3
"""Read-only: print a few stored White House items of the macro feed."""
import datetime as dt, json, os, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
import json
from backend import us_news_ai_daily as job
data = job.read_r2_json("news/stocks/us/MACROFEED.json")
items = data.get("items") or []
print("TOTAL=%d" % len(items))
import collections
print("BY_SOURCE=" + json.dumps(collections.Counter(i.get("source") for i in items), ensure_ascii=False))
n = 0
for i in items:
    if i.get("source") == "백악관":
        n += 1
        if n > 3:
            break
        print("#### " + json.dumps({k: i.get(k) for k in ("source", "category", "title", "title_en", "issues", "tickers", "markets", "keyword", "published_at")}, ensure_ascii=False))
        print("SUMMARY=" + str(i.get("summary"))[:700].replace("\n", " | "))
