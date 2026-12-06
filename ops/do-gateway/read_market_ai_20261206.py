#!/usr/bin/env python3
"""Read-only: print the published market AI results and the stored market articles they used."""
import json, os, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_news_ai_daily as job
data = job.read_r2_json("news/ai/us/MARKET.json")
print("GENERATED_AT=%s ITEMS=%d" % (data.get("generated_at"), len(data.get("items") or [])))
for i in data.get("items") or []:
    print("---- %s %s change_pct=%s" % (i.get("asset"), i.get("name"), i.get("change_pct")))
    print("KEYWORDS=" + json.dumps(i.get("keywords"), ensure_ascii=False))
    for l in i.get("lines") or []:
        print("  LINE=" + l)
    for s in i.get("sources") or []:
        print("  SRC=%s | %s" % (s.get("published_at"), s.get("title")))
print("==== stored articles (newest 8 each)")
for a in ["nasdaq", "sp500", "dow", "sox", "btc"]:
    d = job.read_r2_json("news/stocks/us/MKT-%s.json" % a.upper())
    rows = d.get("items") or []
    rows = sorted(rows, key=lambda r: str(r.get("published_at")), reverse=True)
    print("#### %s stored=%d" % (a, len(rows)))
    for r in rows[:10]:
        print("  %s | %s" % (r.get("published_at"), r.get("title")))
