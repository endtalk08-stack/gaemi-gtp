"""Read-only: 일정 rows and the schedule items in today's 07:10 KST window after PR #864. No writes."""
import datetime as dt
import json
from pathlib import Path

KST = dt.timezone(dt.timedelta(hours=9))
state = json.loads(Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json").read_text(encoding="utf-8"))
news = [n for n in state.get("news") or [] if isinstance(n, dict)]
schedule = [n for n in news if n.get("source") == "개미지티피" and n.get("category") == "일정"]
print("SCHEDULE_ROWS=%d" % len(schedule), flush=True)
for n in schedule:
    print("SCHEDULE=" + json.dumps({k: n.get(k) for k in ("published_at", "event_time", "event_id", "issues", "title")},
                                   ensure_ascii=False), flush=True)
now = dt.datetime.now(dt.timezone.utc)
local = now.astimezone(KST)
start = dt.datetime.combine(local.date(), dt.time(7, 10), tzinfo=KST)
if local < start:
    start -= dt.timedelta(days=1)
end = start + dt.timedelta(days=1)
print("WINDOW=%s..%s NOW=%s" % (start.isoformat(), end.isoformat(), local.isoformat()), flush=True)
reminded = set(state.get("reminded") or [])
for item in (state.get("items") or []) + (state.get("earnings") or []):
    try:
        when = dt.datetime.fromisoformat(str(item.get("time")).replace("Z", "+00:00"))
    except ValueError:
        continue
    if start - dt.timedelta(hours=12) <= when < end + dt.timedelta(hours=12):
        print("ITEM=" + json.dumps({"kst": when.astimezone(KST).strftime("%m-%d %H:%M"), "id": item.get("id"),
                                    "kind": item.get("kind"), "title": item.get("title"),
                                    "session": item.get("session"), "tbd": item.get("time_tbd"),
                                    "actual": item.get("actual") if item.get("kind") != "earnings" else item.get("eps_actual"),
                                    "reminded": item.get("id") in reminded}, ensure_ascii=False), flush=True)
print("PRODUCTION_WRITE=NONE", flush=True)
