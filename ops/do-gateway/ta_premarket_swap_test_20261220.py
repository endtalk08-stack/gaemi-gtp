"""Test article swap (owner 2026-12-20: "이걸로 올려"): add one Anthropic pre-market technical-signal
row with the deployed wording, and take the earlier Apple test row (862e9c9d9e1e13e1) off the own-news
file. Two TradingView GETs, one R2 upload. Keys never printed."""
import datetime as dt
import os
import sys
from pathlib import Path
sys.path.insert(0, "/opt/gaemigtp-news/app")
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip().removeprefix("export ").strip(), v.strip().strip("'\""))
import backend.us_ta_premarket_news as job
from backend import us_econ_calendar as cal
from backend.us_macro_news import upload_json

OLD = "862e9c9d9e1e13e1"
now = dt.datetime.now(dt.timezone.utc)
day = now.astimezone(job.NEW_YORK).date()
tv = job.TradingView()
quote = tv.quote("ANT")
full = str(quote.get("pro_name") or "NASDAQ:ANT")
row = job.build_row({"rank": 1, "symbol": "ANT", "name": "앤트로픽", "exchange": "ND"}, "앤트로픽",
                    tv.indicators(full), quote, day, now)
row["id"] = job.hashlib.sha1(("tapremarket:test:%s" % now.isoformat()).encode()).hexdigest()[:16]
with open(str(job.STATE_PATH) + ".lock", "a") as lock:
    job.fcntl.flock(lock, job.fcntl.LOCK_EX)
    state = job.read_state()
    state["rows"] = [r for r in state.get("rows") or [] if isinstance(r, dict) and r.get("id") != OLD] + [row]
    job.write_state(state)
cs = cal.read_state()
before = len(cs.get("news") or [])
cs["news"] = [r for r in cs.get("news") or [] if not (isinstance(r, dict) and r.get("id") == OLD)]
upload_json({"ok": True, "generated_at": now.isoformat(), "items": cs["news"]}, cal.NEWS_KEY)
cal.write_state(cs)
print("OUT removed", before - len(cs["news"]), "new", row["id"], "keyword", row["keyword"])
print("TEXT", row["title"])
