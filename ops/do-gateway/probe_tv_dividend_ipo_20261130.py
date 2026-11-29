"""Read-only (2 requests): TradingView dividend and IPO calendars (US, next 14 days) - fields and samples."""
import datetime as dt, json, re, time, urllib.parse, urllib.request
key = ""
for line in open("/var/lib/gaemigtp-news/tradingview.env"):
    m = re.match(r"^TRADINGVIEW_API_KEY=(.*)$", line.strip())
    if m: key = m.group(1).strip()
def get(path, **params):
    url = "https://api.tradingviewapi.com" + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + key, "User-Agent": "gaemiGTP-news/1.0"})
    return json.load(urllib.request.urlopen(req, timeout=40))
now = int(time.time())
for path in ("/api/calendar/revenue", "/api/calendar/ipo"):
    d = get(path, **{"from": now - 3 * 86400, "to": now + 14 * 86400, "market": "america"})
    data = d.get("data") if isinstance(d, dict) else d
    rows = data.get("data") if isinstance(data, dict) else data
    print("==", path, "top_keys=", list(d)[:6], "data_keys=", list(data)[:8] if isinstance(data, dict) else type(data).__name__,
          "rows=", len(rows) if isinstance(rows, list) else rows)
    if isinstance(rows, list) and rows:
        print("ROW_KEYS", sorted(rows[0].keys()))
        rows = sorted(rows, key=lambda r: -(r.get("market_cap_basic") or 0))
        for r in rows[:8]:
            print("ROW", json.dumps({k: v for k, v in r.items() if v not in (None, "", [])}, ensure_ascii=False)[:600])
