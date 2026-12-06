#!/usr/bin/env python3
"""One-off (owner 2026-12-06): test-analyse market assets (dry: nothing is published) and print the result."""
import json, os, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
sys.argv = ["us_market_ai", "us10y", "dxy", "gold", "usdkrw", "wti", "--dry"]
from backend import us_market_ai as m
m.main()
data = json.loads(m.DRY_OUTPUT.read_text(encoding="utf-8"))
for r in data.get("results") or []:
    print("RES ---- %s %s status=%s change_pct=%s" % (r.get("asset"), r.get("name"), r.get("status"), (r.get("quote") or {}).get("change_pct")), flush=True)
    print("RES KEYWORDS=" + json.dumps(r.get("keywords"), ensure_ascii=False))
    for l in r.get("lines") or []:
        print("RES   LINE=" + l)
