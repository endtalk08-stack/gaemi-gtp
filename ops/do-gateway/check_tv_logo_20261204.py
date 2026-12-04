"""Read-only: does the TradingView API quote response carry a logo id? (no key printed)"""
import json, subprocess
CODE = r'''
import json
from backend.us_market_ai import tv_get
for s in ("NASDAQ:NVDA", "NASDAQ:MU", "AMEX:XLK", "NASDAQ:SOXX", "NASDAQ:IBIT"):
    try:
        d = ((tv_get("quote/" + s) or {}).get("data") or {}).get("data") or {}
        print(s, "keys=", sorted(d.keys())[:80])
        print("  logo:", {k: v for k, v in d.items() if "logo" in k.lower() or "currency_logo" in k.lower()})
    except Exception as e:
        print(s, "ERR", type(e).__name__, str(e)[:120])
'''
r = subprocess.run(["/opt/gaemigtp-news/venv/bin/python", "-c", CODE], cwd="/opt/gaemigtp-news/app", capture_output=True, text=True, timeout=120)
print(r.stdout[-6000:]); print(r.stderr[-1500:])
