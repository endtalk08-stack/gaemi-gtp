"""Read-only: print the deployed TradingView news provider (gzip+base64) and its cache stats."""
import base64, gzip, json, os
src = open("/opt/gaemigtp-news/app/backend/providers/tradingview_news.py", "rb").read()
print("B64START"); print(base64.b64encode(gzip.compress(src)).decode()); print("B64END")
p = "/var/lib/gaemigtp-news/tradingview-us-stock-news.json"
try:
    d = json.load(open(p, encoding="utf-8"))
    print("CACHE keys", [k for k in d if k != "items"], {k: d[k] for k in d if k != "items" and not isinstance(d[k], (list, dict))})
    print("CACHE requests", json.dumps({k: d[k] for k in d if "request" in k.lower() or "month" in k.lower()}, ensure_ascii=False)[:1500])
    print("CACHE items", len(d.get("items") or []))
except Exception as e:
    print("CACHE err", type(e).__name__)
