"""Read-only aggregate Alpaca source, receipt and analysis timing; no provider calls."""
import datetime as dt
import json
import sqlite3
import time
from collections import Counter, defaultdict

KST = dt.timezone(dt.timedelta(hours=9))
def iso(ts):
    return dt.datetime.fromtimestamp(ts, KST).isoformat(timespec="seconds") if ts else None

now = time.time()
db = sqlite3.connect("file:/var/lib/gaemigtp-news/alpaca-private/pilot.sqlite3?mode=ro", uri=True, timeout=5)
db.execute("PRAGMA query_only=ON")
rows = db.execute("SELECT created,recorded,analyzed_at,status FROM news WHERE recorded>? OR created>? ORDER BY recorded", (now-86400, now-86400)).fetchall()
hours = defaultdict(Counter)
for origin, receipt, ai, status in rows:
    hours[iso(receipt)[:13]]["accepted"] += 1
    hours[iso(receipt)[:13]][status] += 1
    if ai:
        hours[iso(ai)[:13]]["analyzed"] += 1
requests = defaultdict(Counter)
for at, actual in db.execute("SELECT at,actual FROM usage WHERE at>? ORDER BY at", (now-48*3600,)):
    requests[iso(at)[:13]]["attempts"] += 1
    if actual:
        requests[iso(at)[:13]]["with_response_usage"] += 1
print("ALPACA_GAP_HOURS=" + json.dumps(dict(hours), ensure_ascii=False))
print("ALPACA_GAP_CALLS=" + json.dumps(dict(requests), ensure_ascii=False))
print("ALPACA_GAP_ROWS=" + json.dumps([[iso(origin), iso(receipt), iso(ai), status] for origin,receipt,ai,status in rows[-20:]], ensure_ascii=False))
db.close()
