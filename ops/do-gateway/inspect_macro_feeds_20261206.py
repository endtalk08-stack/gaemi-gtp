#!/usr/bin/env python3
"""Read-only: stored macro feed vs what the Fed / White House / BEA feeds hold now."""
import datetime as dt, json, os, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
import json, collections, datetime as dt
from backend import us_macro_news as mn
from backend import us_news_ai_daily as job
now = dt.datetime.now(dt.timezone.utc)
print("SERVER_FEEDS=" + json.dumps([f[0] for f in mn.FEEDS], ensure_ascii=False))
print("SERVER_FILE=" + mn.__file__)
data = job.read_r2_json("news/stocks/us/MACROFEED.json")
items = data.get("items") or []
print("R2_GENERATED_AT=%s TOTAL=%d" % (data.get("generated_at"), len(items)))
print("R2_BY_SOURCE=" + json.dumps(collections.Counter(i.get("source") for i in items), ensure_ascii=False))
state = mn.read_state()
st = state.get("items") or []
print("STATE_TOTAL=%d BY_SOURCE=%s" % (len(st), json.dumps(collections.Counter(i.get("source") for i in st), ensure_ascii=False)))
for source, category, url, rule, summary in mn.FEEDS:
    if source == "FinancialJuice":
        continue
    try:
        rows = mn.parse_feed(mn.fetch(url), source, category, rule, now, summary)
        newest = max((r["published_at"] for r in rows), default=None)
        stored = {i.get("id") for i in st}
        print("FEED %s %s kept_in_last_3_days=%d newest=%s already_stored=%d" % (source, url.split("/")[-2] if url.endswith("/") else url.split("/")[-1], len(rows), newest, sum(1 for r in rows if r["id"] in stored)))
    except Exception as exc:
        print("FEED %s %s error=%s" % (source, url, type(exc).__name__))
