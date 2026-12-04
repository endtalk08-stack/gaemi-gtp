"""Read-only probe (3 TradingView API calls): batch quote for market assets, and current news titles."""
import json, urllib.request
key = ""
for line in open("/var/lib/gaemigtp-news/tradingview.env", encoding="utf-8"):
    if line.startswith("TRADINGVIEW_API_KEY="):
        key = line.split("=", 1)[1].strip().strip('"')
H = {"Authorization": "Bearer " + key, "User-Agent": "gaemiGTP-news/1.0", "Content-Type": "application/json"}
syms = ["NASDAQ:IXIC", "SP:SPX", "DJ:DJI", "NASDAQ:SOX", "TVC:US10Y", "TVC:DXY", "FX_IDC:USDKRW", "TVC:GOLD", "TVC:USOIL", "BITSTAMP:BTCUSD"]
req = urllib.request.Request("https://api.tradingviewapi.com/api/quote/batch", data=json.dumps({"symbols": syms}).encode(), headers=H, method="POST")
try:
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.load(r)
    print("BATCH", json.dumps(d, ensure_ascii=False)[:6000])
except urllib.error.HTTPError as e:
    print("BATCH_HTTP", e.code, e.read()[:500])
for cat, lang in (("stock", "en"), ("index", "ko")):
    url = "https://api.tradingviewapi.com/api/news/%s?lang=%s%s" % (cat, lang, "&market_country=US" if cat == "stock" else "")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=30) as r:
            d = json.load(r)
        items = (d.get("data") or {}).get("items") or []
        print("NEWS", cat, lang, len(items), "KEYS", sorted(items[0].keys()) if items else None)
        for it in items[:60]:
            print(" ", it.get("published"), "|", (it.get("provider") or {}).get("name"), "|", str(it.get("title"))[:120])
    except urllib.error.HTTPError as e:
        print("NEWS_HTTP", cat, e.code, e.read()[:300])
