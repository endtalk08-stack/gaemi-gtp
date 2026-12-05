#!/usr/bin/env python3
"""One-off: collect Naver news for bitcoin only (stores to R2 like the timer)."""
import datetime as dt, json, os, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_market_ai as m
m.collect(["btc"])
print("COLLECT_BTC_DONE")
