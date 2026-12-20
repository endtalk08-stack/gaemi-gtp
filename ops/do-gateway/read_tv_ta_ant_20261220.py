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


code, data = get("search/market/" + urllib.parse.quote("Anthropic") + "?filter=stock")
rows = data.get("data")
rows = rows if isinstance(rows, list) else (rows or {}).get("symbols") or (rows or {}).get("items") or []
print("SEARCH", code, len(rows))
for r in rows[:8]:
    if isinstance(r, dict):
        print("S", {k: r.get(k) for k in ("symbol", "exchange", "prefix", "description", "type", "country", "id")})
sym = None
for r in rows:
    if isinstance(r, dict) and "anthropic" in str(r.get("description", "")).lower():
        ex = r.get("prefix") or r.get("exchange")
        s = str(r.get("symbol", "")).replace("<em>", "").replace("</em>", "")
        sym = s if ":" in s else "%s:%s" % (ex, s)
        break
print("PICK", sym)
if sym:
    code, d = get("ta/" + urllib.parse.quote(sym, safe=":") + "/indicators?interval=1d")
    print("IND", code, json.dumps(d.get("data"), ensure_ascii=False))
    code, d = get("ta/" + urllib.parse.quote(sym, safe=":"))
    print("TA", code, json.dumps(d.get("data"), ensure_ascii=False))
