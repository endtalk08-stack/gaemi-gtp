#!/usr/bin/env python3
"""Read-only: tail of the AI run log, running processes, and what the market AI published."""
import os, subprocess, sys, datetime as dt, json
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
print("NOW=" + dt.datetime.now(dt.timezone.utc).isoformat())
log = Path("/var/lib/gaemigtp-news/ai-runs-20261206.log")
print("LOG_EXISTS=%s" % log.exists())
if log.exists():
    for l in log.read_text(encoding="utf-8", errors="replace").splitlines()[-40:]:
        print("LOG| " + l[:200])
ps = subprocess.run(["bash", "-c", "ps -eo pid,etime,cmd | grep -E 'us_market_ai|us_news_ai_daily' | grep -v grep"], capture_output=True, text=True)
print("PS| " + (ps.stdout.strip() or "none").replace("\n", "\nPS| "))
from backend import us_news_ai_daily as job
d = job.read_r2_json("news/ai/us/MARKET.json") or {}
print("MARKET_GENERATED_AT=%s ITEMS=%d" % (d.get("generated_at"), len(d.get("items") or [])))
for i in (d.get("items") or []):
    print("  %s %s %s" % (i.get("asset") or i.get("symbol"), i.get("status"), i.get("generated_at")))
