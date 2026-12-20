"""Read-only: find Anthropic's TradingView symbol (search) and read its daily technical analysis.
A few GET requests, no state writes, never prints the key."""
import json, sys, urllib.parse, urllib.request, urllib.error
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key

KEY = api_key()


def get(path):
    req = urllib.request.Request("https://api.tradingviewapi.com/api/" + path,
                                 headers={"Authorization": "Bearer " + KEY, "User-Agent": "gaemiGTP-news/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, {}


code, data = get("symbols?" + urllib.parse.urlencode({"q": "Anthropic", "limit": 10}))
rows = data.get("data")
rows = rows if isinstance(rows, list) else (rows or {}).get("items") or (rows or {}).get("symbols") or []
print("SYMBOLS", code, len(rows))
sym = None
for r in rows[:10]:
    if isinstance(r, dict):
        print("S", json.dumps(r, ensure_ascii=False)[:300])
        if sym is None and "anthropic" in json.dumps(r).lower():
            sym = r.get("id") or r.get("symbol")
if sym is None:
    for cand in ("NASDAQ:ANT", "NYSE:ANT"):
        c, q = get("quote/" + cand)
        dd = ((q.get("data") or {}).get("data") or {}) if isinstance(q, dict) else {}
        print("Q", cand, c, dd.get("description"), dd.get("lp"))
        if c == 200 and "anthropic" in str(dd.get("description", "")).lower():
            sym = cand
            break
print("PICK", sym)
if sym:
    code, d = get("ta/" + urllib.parse.quote(sym, safe=":") + "/indicators?interval=1d")
    print("IND", code, json.dumps(d.get("data"), ensure_ascii=False))
    code, d = get("ta/" + urllib.parse.quote(sym, safe=":"))
    print("TA", code, json.dumps(d.get("data"), ensure_ascii=False))
