"""Read-only: shape of one /api/quote/batch answer for two symbols (one POST read). No writes."""
import json, sys, urllib.request, urllib.error
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key

req = urllib.request.Request("https://api.tradingviewapi.com/api/quote/batch",
                             data=json.dumps({"symbols": ["NASDAQ:ANT", "AMEX:SPY"], "fields": "lp,chp,regular_close,rtc,rchp,pro_name"}).encode(),
                             headers={"Authorization": "Bearer " + api_key(), "User-Agent": "gaemiGTP-news/1.0",
                                      "Content-Type": "application/json"})
try:
    with urllib.request.urlopen(req, timeout=30) as r:
        print("BATCH", r.status, json.dumps(json.load(r), ensure_ascii=False)[:2500])
except urllib.error.HTTPError as e:
    print("BATCH", e.code, e.read(500).decode("utf-8", "replace"))
