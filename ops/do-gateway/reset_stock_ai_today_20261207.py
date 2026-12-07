#!/usr/bin/env python3
"""One-off (owner 2026-12-07): delete today's stock AI results from the site list (TOP20.json) and
reserve nothing for today, so the next service start analyses the TOP50 again with the new rules.
Backs up the state file and the list first."""
import datetime as dt, json, os, shutil, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_news_ai_daily as job

CUT = dt.datetime(2026, 12, 7, 15, 0, tzinfo=dt.timezone.utc)   # today's run started 16:00 UTC
data = job.read_r2_json("news/ai/us/TOP20.json") or {}
items = data.get("items") or []
def when(item):
    try:
        return dt.datetime.fromisoformat(str(item.get("generated_at")).replace("Z", "+00:00"))
    except ValueError:
        return CUT
kept = [i for i in items if when(i) < CUT]
print("R| list before=%d kept=%d removed=%d" % (len(items), len(kept), len(items) - len(kept)))
Path("/var/lib/gaemigtp-news/top20-backup-20261207.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
job.upload_json(dict(data, items=kept, complete=False, counts={}), "news/ai/us/TOP20.json")
state = job.read_state()
print("R| state last_day before=%s" % state.get("last_day"))
shutil.copy2(job.STATE_PATH, str(job.STATE_PATH) + ".bak-20261207")
state["last_day"] = "2026-12-06"
job.write_state(state)
print("R| state last_day after=%s" % job.read_state().get("last_day"))
check = job.read_r2_json("news/ai/us/TOP20.json") or {}
print("R| list now=%d" % len(check.get("items") or []))
