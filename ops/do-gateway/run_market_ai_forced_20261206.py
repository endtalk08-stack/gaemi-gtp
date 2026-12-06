#!/usr/bin/env python3
"""One-off (owner 2026-12-06): run the market AI once in the foreground on a closed day and publish."""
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
code = m.main()
print("MARKET_EXIT=%s" % code, flush=True)
