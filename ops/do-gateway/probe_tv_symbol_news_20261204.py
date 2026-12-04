"""Read-only probe (2 TradingView calls): news filtered by symbol."""
import json, urllib.request, urllib.parse, datetime as dt
key = ""
for line in open("/var/lib/gaemigtp-news/tradingview.env", encoding="utf-8"):
    if line.startswith("TRADINGVIEW_API_KEY="):
        key = line.split("=", 1)[1].strip().strip('"')
H = {"Authorization": "Bearer " + key, "User-Agent": "gaemiGTP-news/1.0"}
for sym in ("SP:SPX",):
    url = "https://api.tradingviewapi.com/api/news?" + urllib.parse.urlencode({"symbol": sym, "lang": "en"})
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=30) as r:
            d = json.load(r)
        items = (d.get("data") or {}).get("items") if isinstance(d.get("data"), dict) else d.get("items")
        print("SYM", sym, "RAW", json.dumps(d, ensure_ascii=False)[:1500])
        if isinstance(d.get("data"), list): items = d["data"]
        print("N", len(items or []))
        for it in (items or [])[:70]:
            t = dt.datetime.fromtimestamp(it.get("published", 0), dt.timezone.utc).strftime("%m-%d %H:%M")
            print(" ", t, "|", (it.get("provider") or {}).get("name"), "|", str(it.get("title"))[:110])
    except urllib.error.HTTPError as e:
        print("HTTP", sym, e.code, e.read()[:300])
