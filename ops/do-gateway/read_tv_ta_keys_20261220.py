"""Read-only: every key TradingView's technical analysis returns for AAPL (daily), plus the
default /ta answer's keys. Two GET requests, no state writes, never prints the key."""
import json, sys, urllib.request, urllib.error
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


code, data = get("ta/NASDAQ:AAPL/indicators?interval=1d")
d = data.get("data") or {}
print("INDICATORS", code, "count", len(d))
for k in sorted(d):
    print("K", k, "=", d[k])
code, data = get("ta/NASDAQ:AAPL")
print("TA", code, "top", sorted(data), "data_keys", sorted((data.get("data") or {}).keys()))
for tf, v in (data.get("data") or {}).items():
    print("TF", tf, sorted(v) if isinstance(v, dict) else v)
