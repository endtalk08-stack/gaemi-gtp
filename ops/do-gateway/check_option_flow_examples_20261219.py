"""Read-only: today's option-flow state plus current volume of its 5,000+ candidates,
to build example sentences. GET only; one or two Alpaca requests. No key values printed."""
import datetime as dt
import json
import sys
sys.path.insert(0, "/opt/gaemigtp-news/app")

from backend import us_option_flow_news as job

now = dt.datetime.now(dt.timezone.utc)
state = job.read_state()
day = now.astimezone(job.NEW_YORK).date().isoformat()
rec = (state.get("days") or {}).get(day) or {}
print("now", now.isoformat(), "ny_day", day)
print("record", json.dumps({k: v for k, v in rec.items() if k not in ("oi", "fired")}, ensure_ascii=False))
print("fired", rec.get("fired"))
rows = [r for r in state.get("rows") or [] if (r.get("option") or {}).get("trade_date") == day]
print("rows_today", len(rows))
for r in rows[:10]:
    print("  ", r["published_at"], r["title"], json.dumps(r.get("option")))
oi = rec.get("oi") or {}
cands = sorted(oi)[:40]
print("candidates", len(oi))
if cands:
    client = job.Alpaca()
    data = client.get(job.DATA + "/v1beta1/options/snapshots?feed=indicative&limit=100&symbols=" + ",".join(cands))
    for o, s in sorted((data.get("snapshots") or {}).items()):
        b = s.get("dailyBar") or {}
        print("  cand", o, "oi", oi[o], "bar_t", b.get("t"), "v", b.get("v"), "vw", b.get("vw"), "c", b.get("c"))
    print("calls", client.calls)
