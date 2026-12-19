"""Read-only: for the option news sample, the most traded contract of 2026-12-18 when only
expiries within 30 days count (deep, long-dated hedges excluded), plus the top 3 overall.
Alpaca GET only, no state writes."""
import sys
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.us_option_flow_news import Alpaca, parse_contract, DATA

DAY, NEAR = "2026-12-18", "2027-01-17"
client = Alpaca()
for sym in ["NVDA", "TSLA", "AAPL", "MSFT"]:
    vol = {}
    for page in client.pages(DATA + "/v1beta1/options/snapshots/" + sym,
                             {"feed": "indicative", "limit": 1000, "expiration_date_gte": DAY}, "snapshots"):
        for o, s in page.items():
            b = (s or {}).get("dailyBar") or {}
            if str(b.get("t", "")).startswith(DAY) and int(b.get("v") or 0) > 0:
                vol[o] = int(b["v"])
    stock = client.get(DATA + "/v2/stocks/" + sym + "/snapshot?feed=iex")
    price = (stock.get("dailyBar") or {}).get("c")
    prev = (stock.get("prevDailyBar") or {}).get("c")
    top3 = sorted(vol, key=vol.get, reverse=True)[:3]
    near = [o for o in vol if parse_contract(o)[1] <= NEAR]
    tn = max(near, key=vol.get)
    print("SYM", sym, "price", price, "prev", prev, "daybar_t", (stock.get("dailyBar") or {}).get("t"))
    print("TOP3", [(o, vol[o]) for o in top3])
    print("NEAR_TOP", tn, vol[tn], "gap%%=%.1f" % ((parse_contract(tn)[3] - price) / price * 100))
print("API_CALLS", client.calls)
