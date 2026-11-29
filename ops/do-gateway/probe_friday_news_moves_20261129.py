"""Read-only example (1 TradingView request + free Yahoo 5-minute bars): Friday 11/27 US stock news and
how each related stock moved after the news time (regular session)."""
import datetime as dt, json, pathlib, re, urllib.parse, urllib.request
from zoneinfo import ZoneInfo
NY, KST = ZoneInfo("America/New_York"), dt.timezone(dt.timedelta(hours=9))
key = next(m.group(1).strip() for m in (re.match(r"^TRADINGVIEW_API_KEY=(.*)$", l.strip())
           for l in pathlib.Path("/var/lib/gaemigtp-news/tradingview.env").read_text().splitlines()) if m)
req = urllib.request.Request("https://api.tradingviewapi.com/api/news/stock?" + urllib.parse.urlencode({"lang": "ko", "market_country": "US"}),
                             headers={"Authorization": "Bearer " + key, "User-Agent": "gaemiGTP-news/1.0"})
items = (json.load(urllib.request.urlopen(req, timeout=30)).get("data") or {}).get("items") or []
def bars(sym):
    url = "https://query1.finance.yahoo.com/v8/finance/chart/%s?interval=5m&range=5d&includePrePost=false" % sym
    d = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20))["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    return [(dt.datetime.fromtimestamp(t, dt.timezone.utc), q["open"][i], q["high"][i], q["low"][i], q["close"][i])
            for i, t in enumerate(d.get("timestamp") or []) if None not in (q["open"][i], q["close"][i])]
cache = {}
rows = []
for it in items:
    when = dt.datetime.fromtimestamp(it["published"], dt.timezone.utc)
    if when.astimezone(NY).date() not in (dt.date(2026, 11, 26), dt.date(2026, 11, 27)):
        continue
    syms = [s["symbol"].split(":")[1] for s in it.get("relatedSymbols") or [] if s["symbol"].split(":")[0] in ("NYSE", "NASDAQ")]
    if not syms or (it.get("provider") or {}).get("id") == "hankyung":
        continue
    sym = syms[0]
    try:
        b = cache.get(sym) or cache.setdefault(sym, bars(sym))
    except Exception as exc:
        continue
    day = [x for x in b if x[0].astimezone(NY).date() == dt.date(2026, 11, 27)]
    prev = [x for x in b if x[0].astimezone(NY).date() < dt.date(2026, 11, 27)]
    if not day or not prev:
        continue
    before = [x for x in day if x[0] <= when]
    base = before[-1][4] if before else prev[-1][4]          # price at news time, or the last close if pre-market
    after = [x for x in day if x[0] > when] or day
    hi, lo, close = max(x[2] for x in after), min(x[3] for x in after), day[-1][4]
    rows.append((abs(close / base - 1), when, sym, it["title"], (it.get("provider") or {}).get("name"), base, hi / base - 1, lo / base - 1, close / base - 1,
                 after[0][0], [(x[0], x[4]) for x in after]))
rows.sort(reverse=True)
for r in rows[:6]:
    _, when, sym, title, prov, base, hi, lo, cl, start, path = r
    print("EX %s KST | %s | %s | %s | base %.2f | high %+.2f%% low %+.2f%% close %+.2f%%" % (
        when.astimezone(KST).strftime("%m-%d %H:%M"), sym, prov, title[:70], base, hi * 100, lo * 100, cl * 100), flush=True)
    marks = [path[i] for i in range(0, len(path), max(1, len(path) // 6))] + [path[-1]]
    print("   PATH " + "  ".join("%s %.2f" % (t.astimezone(KST).strftime("%H:%M"), p) for t, p in marks), flush=True)
