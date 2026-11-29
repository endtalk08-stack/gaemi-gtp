"""Read-only (1 request): US economic calendar sample, plus which R2 object keys the deployed uploader accepts."""
import collections, datetime as dt, json, pathlib, re, time, urllib.parse, urllib.request
key = next(m.group(1).strip() for m in (re.match(r"^TRADINGVIEW_API_KEY=(.*)$", l.strip())
           for l in pathlib.Path("/var/lib/gaemigtp-news/tradingview.env").read_text().splitlines()) if m)
now = int(time.time())
q = {"from": now - 3 * 86400, "to": now + 10 * 86400, "countries": "US", "min_importance": 0}
req = urllib.request.Request("https://api.tradingviewapi.com/api/calendar/economic?" + urllib.parse.urlencode(q),
                             headers={"Authorization": "Bearer " + key, "User-Agent": "gaemiGTP-news/1.0"})
with urllib.request.urlopen(req, timeout=25) as r:
    data = json.load(r)
rows = (data.get("data") or {}).get("result") or []
KST = dt.timezone(dt.timedelta(hours=9))
print("ROWS %d importance=%s categories=%s" % (len(rows), dict(collections.Counter(r.get("importance") for r in rows)),
      dict(collections.Counter(r.get("category") for r in rows))), flush=True)
for r in rows[:45]:
    t = dt.datetime.fromisoformat(r["date"].replace("Z", "+00:00")).astimezone(KST).strftime("%m-%d %H:%M")
    print("EV %s | imp=%s | %s | period=%s | actual=%s forecast=%s previous=%s scale=%s unit=%s" % (
        t, r.get("importance"), r.get("title"), r.get("period"), r.get("actual"), r.get("forecast"), r.get("previous"),
        r.get("scale"), r.get("unit")), flush=True)
print("FIELDS " + ",".join(sorted(rows[0].keys())) if rows else "FIELDS -", flush=True)
up = pathlib.Path("/opt/gaemigtp-news/app/backend/services/r2_news_uploader.py").read_text(errors="replace")
for line in up.splitlines():
    if re.search(r"re\.compile|fullmatch|ALLOWED|object_key|startswith", line):
        print("UPLOADER " + line.strip()[:170], flush=True)
