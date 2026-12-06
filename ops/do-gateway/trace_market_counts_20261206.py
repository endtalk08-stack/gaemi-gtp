#!/usr/bin/env python3
"""Read-only: for each market asset, how many articles are stored, pass the title filter, are selected
for the AI, and how many bodies were read. Nothing is written."""
import datetime as dt, os, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_market_ai as m
now = dt.datetime.now(dt.timezone.utc)
print("NOW=" + now.isoformat() + " NAVER_MAX=%d" % m.NAVER_MAX)
for a in m.DEFAULT_ASSETS:
    raw = m.read_stored_market_news(a)
    passing = [r for r in raw if m.title_ok(a, r.get("title"))]
    rows, stats = m.collect_naver(a, now)
    print("#### %s stored=%d title_ok=%d selected=%d bodies=%d" % (a, len(raw), len(passing), len(rows), stats["bodies"]))
    for r in rows:
        print("  %s body=%s | %s" % (r["_published"].isoformat()[:16], "Y" if r.get("body") else "n", r["title"][:60]))
