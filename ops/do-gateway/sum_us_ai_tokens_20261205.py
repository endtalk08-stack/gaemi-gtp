#!/usr/bin/env python3
"""Read-only: tokens used by the stored stock AI results (reads r2.env without printing it)."""
import os, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_news_ai_daily as job
data = job.read_r2_json("news/ai/us/TOP20.json")
items = data.get("items") or []
print("ITEMS=%d KEYS=%s" % (len(items), ",".join(sorted(items[0].keys())) if items else "-"))
rows = []
for i in items:
    rows.append((str(i.get("generated_at")), i.get("symbol"), i.get("status"), i.get("tokens"), i.get("model")))
rows.sort()
total, count = 0, 0
for g, sym, st, tok, model in rows:
    print("ROW %s %s %s tokens=%s %s" % (g[:19], sym, st, tok, model))
    if g >= "2026-12-05T03:00" and isinstance(tok, int):
        total += tok; count += 1
print("RUN_0312_ITEMS_WITH_TOKENS=%d TOTAL_TOKENS=%d" % (count, total))
