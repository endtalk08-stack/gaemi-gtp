#!/usr/bin/env python3
"""One-off (owner 2026-12-06): market AI on the 9 default assets, published one by one as each finishes.
Pace shortened to 75 s only for this foreground run (the gateway job ends after 900 s)."""
import os, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
sys.argv = ["us_market_ai", "--publish", "--force"]
from backend import us_market_ai as m
m.PACE_SECONDS = 75
code = m.main()
print("MARKET_EXIT=%s" % code, flush=True)
