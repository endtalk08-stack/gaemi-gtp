"""Read-only: TradingView API docs for session options on quote and technical indicators, and
the keys of one ANT quote answer (regular and extended). GET only, no writes, key never printed."""
import json, sys, urllib.request, urllib.error
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key

KEY = api_key()


def get(url, auth=True):
    h = {"User-Agent": "gaemiGTP-news/1.0"}
    if auth:
        h["Authorization"] = "Bearer " + KEY
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, {}


_, spec = get("https://api.tradingviewapi.com/openapi.json", auth=False)
for path in ("/api/quote/{symbol}", "/api/ta/{symbol}/indicators", "/api/ta/{symbol}"):
    op = (spec.get("paths") or {}).get(path, {}).get("get") or {}
    print("DOC", path, "|", (op.get("description") or "").replace("\n", " ")[:600])
    for p in op.get("parameters") or []:
        if isinstance(p, dict):
            sch = p.get("schema") or {}
            print("  PARAM", p.get("name"), "|", (p.get("description") or "").replace("\n", " ")[:300], "| enum", sch.get("enum"), "| default", sch.get("default"))
for q in ("quote/NASDAQ:ANT", "quote/NASDAQ:ANT?session=extended", "quote/NASDAQ:ANT?fields=enhanced"):
    code, d = get("https://api.tradingviewapi.com/api/" + q)
    inner = ((d.get("data") or {}).get("data") or (d.get("data") or {})) if isinstance(d, dict) else {}
    print("Q", q, code)
    if isinstance(inner, dict):
        for k in sorted(inner):
            v = inner[k]
            if isinstance(v, (int, float, str, bool)) or v is None:
                print("  K", k, "=", str(v)[:60])
