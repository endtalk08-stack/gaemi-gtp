"""Read-only: can TradingView give KOSPI 200 continuous futures, and does it move now?"""
import subprocess
CODE = r'''
import json, time, urllib.parse
from backend.us_market_ai import tv_get
for sym in ("KRX:K2001!", "KRX:K2002!", "KRX:KS2001!", "KRX:KOSPI2001!", "KRX:K200", "KRX:KOSPI200"):
    try:
        d = tv_get("quote/" + urllib.parse.quote(sym, safe=":!"))
        q = ((d or {}).get("data") or {}).get("data") or {}
        print(sym, {k: q.get(k) for k in ("description", "lp", "chp", "prev_close_price", "current_session", "lp_time", "update_mode")})
    except Exception as e:
        print(sym, "ERR", type(e).__name__, str(e)[:80])
time.sleep(30)
for sym in ("KRX:K2001!",):
    try:
        q = ((tv_get("quote/" + urllib.parse.quote(sym, safe=":!")) or {}).get("data") or {}).get("data") or {}
        print("AGAIN", sym, q.get("lp"), q.get("lp_time"))
    except Exception as e:
        print("AGAIN", sym, "ERR", type(e).__name__)
print("now", int(time.time()))
'''
r = subprocess.run(["/opt/gaemigtp-news/venv/bin/python", "-c", CODE], cwd="/opt/gaemigtp-news/app", capture_output=True, text=True, timeout=120)
print(r.stdout[-5000:]); print(r.stderr[-1500:])
