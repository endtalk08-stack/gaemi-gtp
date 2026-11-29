"""Read-only (1 request): US earnings calendar sample for this month window."""
import collections, datetime as dt, json, pathlib, re, time, urllib.parse, urllib.request
key = next(m.group(1).strip() for m in (re.match(r"^TRADINGVIEW_API_KEY=(.*)$", l.strip())
           for l in pathlib.Path("/var/lib/gaemigtp-news/tradingview.env").read_text().splitlines()) if m)
KST = dt.timezone(dt.timedelta(hours=9))
now = dt.datetime.now(KST)
start = dt.datetime(now.year, now.month, 1, tzinfo=KST)
q = {"from": int(start.timestamp()), "to": int((start + dt.timedelta(days=40)).timestamp()) - 1, "market": "america"}
req = urllib.request.Request("https://api.tradingviewapi.com/api/calendar/earnings?" + urllib.parse.urlencode(q),
                             headers={"Authorization": "Bearer " + key, "User-Agent": "gaemiGTP-news/1.0"})
with urllib.request.urlopen(req, timeout=30) as r:
    data = json.load(r)
d = data.get("data") or {}
rows = d.get("data") or []
print("TOTAL %s ROWS %d" % (d.get("totalCount"), len(rows)), flush=True)
print("FIELDS " + ",".join(sorted(rows[0].keys())) if rows else "-", flush=True)
caps = [r.get("market_cap_basic") or 0 for r in rows]
for t in (1e9, 1e10, 5e10, 1e11, 5e11):
    print("CAP>=%.0e %d" % (t, sum(1 for c in caps if c >= t)), flush=True)
print("NEXT_TIME values " + str(collections.Counter(r.get("earnings_release_next_time") for r in rows)), flush=True)
print("TIME values " + str(collections.Counter(r.get("earnings_release_time") for r in rows)), flush=True)
big = sorted(rows, key=lambda r: -(r.get("market_cap_basic") or 0))[:25]
for r in big:
    f = lambda ts: dt.datetime.fromtimestamp(ts, KST).strftime("%m-%d %H:%M") if ts else "-"
    print("ER %s %s cap=%.0fB | last=%s time=%s eps=%s/%s rev=%s/%s | next=%s nexttime=%s eps_fc=%s rev_fc=%s" % (
        r.get("symbol"), (r.get("description") or "")[:24], (r.get("market_cap_basic") or 0) / 1e9,
        f(r.get("earnings_release_date")), r.get("earnings_release_time"), r.get("earnings_per_share_fq"),
        r.get("earnings_per_share_forecast_fq"), r.get("revenue_fq"), r.get("revenue_forecast_fq"),
        f(r.get("earnings_release_next_date")), r.get("earnings_release_next_time"),
        r.get("earnings_per_share_forecast_next_fq"), r.get("revenue_forecast_next_fq")), flush=True)
