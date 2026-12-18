"""Read-only: today's NVDA option volume, calls vs puts, from Alpaca snapshots (indicative feed).
GET only; a few Alpaca requests. No key values printed."""
import datetime as dt
import sys
sys.path.insert(0, "/opt/gaemigtp-news/app")

from backend import us_option_flow_news as job

now = dt.datetime.now(dt.timezone.utc)
day = now.astimezone(job.NEW_YORK).date()
client = job.Alpaca()
snaps = client.snapshots("NVDA", day)
nxt = job.next_trading_day(day).isoformat()
tot = {"all": {"C": [0, 0.0], "P": [0, 0.0]}, "later": {"C": [0, 0.0], "P": [0, 0.0]}}
n = 0
for osym, s in snaps.items():
    b = s.get("dailyBar") or {}
    if not str(b.get("t", "")).startswith(day.isoformat()):
        continue
    _r, expiry, right, _k = job.parse_contract(osym)
    v = int(b.get("v") or 0)
    amt = v * float(b.get("vw") or 0) * 100
    n += 1
    for key in ("all",) + (("later",) if expiry > nxt else ()):
        tot[key][right][0] += v
        tot[key][right][1] += amt
print("now", now.isoformat(), "ny_day", day, "next", nxt, "contracts_traded", n, "of", len(snaps), "calls", client.calls)
for key, t in tot.items():
    c, p = t["C"], t["P"]
    print("PC", key, "call_vol", c[0], "put_vol", p[0], "put/call", round(p[0] / c[0], 2) if c[0] else None,
          "call_usd", round(c[1]), "put_usd", round(p[1]))
