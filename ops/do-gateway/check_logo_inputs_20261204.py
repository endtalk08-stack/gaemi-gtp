"""Read-only: industry map stock fields + TradingView quote by bare ticker (logo lookup design)."""
import subprocess
CODE = r'''
import json, ssl, urllib.request
from backend.us_market_ai import tv_get, INDUSTRY_URL
ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
try:
    req = urllib.request.Request(INDUSTRY_URL, headers={"Host": "quotes.gaemigtp.com", "User-Agent": "gaemiGTP-logo-check/1.0"})
    d = json.load(urllib.request.urlopen(req, timeout=20, context=ctx))
    items = d.get("items") or []
    stocks = [s for it in items for s in (it.get("stocks") or [])]
    print("SECTORS", len(items), "STOCKS", len(stocks), "UNIQUE", len({s.get("symbol") for s in stocks}))
    print("STOCK_KEYS", sorted(stocks[0].keys()) if stocks else None)
    print("SAMPLE", json.dumps(stocks[:2], ensure_ascii=False)[:600])
except Exception as e:
    print("INDUSTRY_ERR", type(e).__name__, str(e)[:200])
for s in ("NVDA", "MU", "BRK.B", "NASDAQ:NVDA"):
    try:
        q = ((tv_get("quote/" + s) or {}).get("data") or {}).get("data") or {}
        print("TV", s, q.get("pro_name"), q.get("logoid"))
    except Exception as e:
        print("TV", s, "ERR", type(e).__name__, str(e)[:100])
'''
r = subprocess.run(["/opt/gaemigtp-news/venv/bin/python", "-c", CODE], cwd="/opt/gaemigtp-news/app", capture_output=True, text=True, timeout=120)
print(r.stdout[-5000:]); print(r.stderr[-1500:])
