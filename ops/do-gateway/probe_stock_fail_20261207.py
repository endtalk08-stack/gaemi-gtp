#!/usr/bin/env python3
"""Read-only probe (owner 2026-12-07): why do NVDA/TSLA/KO fail? Calls the AI once each, prints the error. Nothing is published."""
import os, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
for line in Path("/etc/gaemigtp/news-worker.env").read_text(encoding="utf-8").splitlines() if os.access("/etc/gaemigtp/news-worker.env", os.R_OK) else []:
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_news_ai_daily as job
print("P| GROQ_KEY_PRESENT=%s" % bool(os.environ.get("GROQ_API_KEY")))
for sym in ("NVDA", "KO", "AAPL"):
    stock = {"symbol": sym, "name": sym}
    raw = job.read_stored_news(sym) or []
    arts = job.attach_bodies(job.select_articles(stock, raw), reader=None)
    msg = job.build_user_message(stock, arts)
    print("P| %s stored=%d picked=%d message_chars=%d" % (sym, len(raw), len(arts), len(msg)), flush=True)
