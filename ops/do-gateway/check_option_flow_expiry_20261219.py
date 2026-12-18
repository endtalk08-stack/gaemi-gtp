"""Read-only: expiry dates of today's option-flow news rows. No Alpaca calls, no key values."""
import datetime as dt
import json
import sys
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_option_flow_news as job

now = dt.datetime.now(dt.timezone.utc)
state = job.read_state()
day = dt.date.fromisoformat(now.astimezone(job.NEW_YORK).date().isoformat())
print("now", now.isoformat(), "session", day, "next_trading_day", job.next_trading_day(day))
rec = (state.get("days") or {}).get(day.isoformat()) or {}
print("record", json.dumps({k: v for k, v in rec.items() if k not in ("oi", "top20")}, ensure_ascii=False))
rows = [r for r in state.get("rows") or [] if (r.get("option") or {}).get("trade_date") == day.isoformat()]
print("rows_today", len(rows))
for r in rows:
    o = r["option"]
    print("ROW", r["published_at"], o["contract"], "expiry", o["expiry"], "vol", o["volume"], "oi", o["open_interest"])
