#!/usr/bin/env python3
"""Read-only: for each market asset print the 5 articles the AI got before (no title check) and the
5 it gets now (title must name the asset), straight from the stored R2 files. Nothing is written."""
import datetime as dt, os, sys
from pathlib import Path
from urllib.parse import urlparse
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_market_ai as m
from backend.us_news_ai_daily import published_at
now = dt.datetime.now(dt.timezone.utc)
for a in m.DEFAULT_ASSETS:
    raw = m.read_stored_market_news(a) or []
    rows = []
    for x in raw:
        t = published_at(x)
        if t is not None and x.get("title") and x.get("url"):
            rows.append((t, x))
    rows.sort(key=lambda r: r[0], reverse=True)
    print("######## %s stored=%d passing_title=%d" % (a, len(rows), sum(1 for _, x in rows if m.title_ok(a, x["title"]))))
    print("  -- BEFORE (newest 5, no title check)")
    for t, x in rows[:5]:
        print("   %s %s | %s | %s" % ("OK " if m.title_ok(a, x["title"]) else "BAD", t.astimezone(m.KST).strftime("%m-%d %H:%M"), urlparse(x["url"]).netloc, x["title"]))
    print("  -- NOW (newest 5 whose title names the asset)")
    now5 = [(t, x) for t, x in rows if m.title_ok(a, x["title"])][:5]
    for t, x in now5:
        print("   %s | %s | %s" % (t.astimezone(m.KST).strftime("%m-%d %H:%M"), urlparse(x["url"]).netloc, x["title"]))
    if not now5:
        print("   (none)")
