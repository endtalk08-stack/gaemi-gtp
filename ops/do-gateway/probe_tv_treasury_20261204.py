"""Read-only: TradingView Data API quote for US 2Y / 10Y yields (2 requests) + rate-limit headers."""
import json, urllib.request
key = ""
try:
    for line in open("/var/lib/gaemigtp-news/tradingview.env", encoding="utf-8"):
        if line.startswith("TRADINGVIEW_API_KEY="):
            key = line.split("=", 1)[1].strip().strip('"')
except OSError as exc:
    print("ENV_UNREADABLE", type(exc).__name__)
print("KEY", bool(key))
for sym in ("TVC:US10Y", "TVC:US02Y"):
    req = urllib.request.Request("https://api.tradingviewapi.com/api/quote/" + sym,
                                 headers={"Authorization": "Bearer " + key, "User-Agent": "gaemiGTP-news/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            hdr = {k: v for k, v in r.headers.items() if "limit" in k.lower() or "quota" in k.lower() or "remaining" in k.lower()}
            d = json.load(r)
        print("QUOTE", sym, json.dumps(d, ensure_ascii=False)[:900])
        print("HEADERS", hdr)
    except urllib.error.HTTPError as exc:
        print("QUOTE", sym, "http", exc.code, exc.read()[:300])
    except Exception as exc:
        print("QUOTE", sym, "error", type(exc).__name__)
