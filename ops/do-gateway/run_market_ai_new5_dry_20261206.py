#!/usr/bin/env python3
"""One-off (owner 2026-12-06): test-analyse the 5 new market assets (dry: nothing is published) and print the result."""
import json, os, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
sys.argv = ["us_market_ai", "us10y", "dxy", "gold", "wti", "usdkrw", "--dry"]
from backend import us_market_ai as m
m.main()
data = json.loads(m.DRY_OUTPUT.read_text(encoding="utf-8"))
for r in data.get("results") or []:
    print("---- %s status=%s" % (r.get("asset"), r.get("status")))
    print(json.dumps({k: v for k, v in r.items() if k not in ("asset", "status")}, ensure_ascii=False)[:1500])
