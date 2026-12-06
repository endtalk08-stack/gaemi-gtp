#!/usr/bin/env python3
"""One-off (owner 2026-12-06): start, detached, the market AI (forced, weekend) and then the stock AI
(forced) one after the other, so Groq's per-minute limit is not shared. Prints and returns at once."""
import os, subprocess, datetime as dt
from pathlib import Path

env = dict(os.environ)
for name in ("/etc/gaemigtp/news-worker.env", "/var/lib/gaemigtp-news/r2.env"):
    try:
        text = Path(name).read_text(encoding="utf-8")
    except OSError:
        continue                    # not readable here; the other env file / this process env is used
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.removeprefix("export ").split("=", 1)
            env[k.strip()] = v.strip().strip("'\"")
env["PYTHONUNBUFFERED"] = "1"
py = "/opt/gaemigtp-news/venv/bin/python"
chain = ("%s -m backend.us_market_ai --publish --force; echo MARKET_EXIT=$?; "
         "%s -m backend.us_news_ai_daily --force; echo STOCK_EXIT=$?") % (py, py)
cmd = ["bash", "-c", chain]
if os.geteuid() == 0:
    cmd = ["runuser", "-u", "gaemigtp-news", "--", "bash", "-c", chain]
log = open("/var/lib/gaemigtp-news/ai-runs-20261206.log", "ab")
log.write(("\n=== start %s ===\n" % dt.datetime.now(dt.timezone.utc).isoformat()).encode())
log.flush()
p = subprocess.Popen(cmd, cwd="/opt/gaemigtp-news/app", env=env, stdout=log, stderr=subprocess.STDOUT,
                     start_new_session=True)
print("AI_RUNS_STARTED pid=%d uid=%d" % (p.pid, os.geteuid()))
