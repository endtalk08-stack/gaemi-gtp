#!/usr/bin/env python3
"""One-off (owner 2026-12-06): collect the market news of the assets not yet collected (oil, gold, FX, dollar index, 10-year) with the current filter; no analysis."""
import os, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_market_ai as m
print("COLLECT_COUNTS=%s" % m.collect([a for a in m.ASSETS if a not in m.DEFAULT_ASSETS]), flush=True)
