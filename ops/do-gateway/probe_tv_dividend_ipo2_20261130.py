"""Read-only (2 requests): IPO calendar over the past 35 days; dividend calendar rows for our 130 US companies."""
import datetime as dt, json, re, sys, time, urllib.parse, urllib.request
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.us_earnings_names import KO
key = ""
for line in open("/var/lib/gaemigtp-news/tradingview.env"):
    m = re.match(r"^TRADINGVIEW_API_KEY=(.*)$", line.strip())
    if m: key = m.group(1).strip()
def get(path, **params):
    url = "https://api.tradingviewapi.com" + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + key, "User-Agent": "gaemiGTP-news/1.0"})
    return json.load(urllib.request.urlopen(req, timeout=40))
now = int(time.time()); KST = dt.timezone(dt.timedelta(hours=9))
day = lambda t: dt.datetime.fromtimestamp(t, KST).strftime("%m-%d") if isinstance(t, (int, float)) else "-"
ipo = get("/api/calendar/ipo", **{"from": now - 35 * 86400, "to": now + 5 * 86400, "market": "america"})
rows = (ipo.get("data") or {}).get("data") or []
print("IPO rows", len(rows), "msg", ipo.get("msg"))
if rows:
    print("IPO_KEYS", sorted(rows[0].keys()))
    for r in rows[:6]:
        print("IPO", json.dumps({k: v for k, v in r.items() if v not in (None, "", [])}, ensure_ascii=False)[:500])
div = get("/api/calendar/revenue", **{"from": now - 3 * 86400, "to": now + 30 * 86400, "market": "america"})
rows = (div.get("data") or {}).get("data") or []
ours = [r for r in rows if str(r.get("symbol", "")).partition(":")[2] in KO and r.get("type") == "stock"]
print("DIV rows", len(rows), "ours", len(ours))
for r in sorted(ours, key=lambda r: r.get("dividend_ex_date_upcoming") or r.get("dividend_ex_date_recent") or 0):
    t = r["symbol"].partition(":")[2]
    print("DIV %s %s | ex_recent %s %.4f | ex_upcoming %s %s | pay %s | yield %.2f" % (
        t, KO[t], day(r.get("dividend_ex_date_recent")), r.get("dividend_amount_recent") or 0,
        day(r.get("dividend_ex_date_upcoming")), ("%.4f" % r["dividend_amount_upcoming"]) if r.get("dividend_amount_upcoming") else "-",
        day(r.get("dividend_payment_date_upcoming") or r.get("dividend_payment_date_recent")), r.get("dividends_yield") or 0))
