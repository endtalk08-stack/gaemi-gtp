#!/usr/bin/env python3
"""Read-only: the deployed market AI and sector news load the shared helpers from us_news_shared."""
import os, sys, subprocess
from pathlib import Path
APP = Path("/opt/gaemigtp-news/app")
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, str(APP))
for f in ["backend/us_news_shared.py", "backend/us_market_ai.py", "backend/us_sector_news.py"]:
    print("S| HASH %s %s" % (f, subprocess.check_output(["git", "hash-object", str(APP / f)], text=True).strip()))
print("S| OLD_IMPORTS=" + subprocess.run(["bash","-c",f"grep -c 'us_news_ai_daily import' {APP}/backend/us_market_ai.py {APP}/backend/us_sector_news.py"],capture_output=True,text=True).stdout.replace("\n"," "))
from backend import us_market_ai as m, us_sector_news as s, us_news_shared as sh
print("S| TRADING_DAY=%s sector=%s" % (sh.us_trading_day(), s._trading_day(__import__("datetime").datetime.now(__import__("datetime").timezone.utc))))
rows = m.read_stored_market_news("nasdaq")
print("S| STORED_NASDAQ=%s" % (len(rows) if isinstance(rows, list) else type(rows).__name__))
