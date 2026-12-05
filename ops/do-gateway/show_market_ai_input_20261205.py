#!/usr/bin/env python3
"""Read-only: print exactly what the market AI is given for usdkrw / us10y / dxy (no Groq call)."""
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
ids = ["usdkrw", "us10y", "dxy"]
quotes = m.fetch_quotes(ids)
for a in ids:
    print("########", a, "quote=", quotes.get(a))
    rows, stats = m.collect_naver(a, now)
    print("STATS", stats)
    for i, r in enumerate(rows, 1):
        print("[%d] body=%s len=%d | %s | %s" % (i, bool(r.get("body")), len(r.get("body") or ""), r["_published"].isoformat(), r["title"]))
        print("    URL", r["url"])
        print("    DESC", (r.get("description") or "")[:200])
        print("    BODY", (r.get("body") or "")[:500].replace("\n", " "))
    if quotes.get(a):
        print("DIRECTION", m.direction(a, quotes[a]))
