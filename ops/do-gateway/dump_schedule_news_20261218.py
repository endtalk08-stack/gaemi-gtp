"""Read-only: count own 일정 rows (and NKE/MU ones) after PR #863. No writes."""
import json
from pathlib import Path

state = json.loads(Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json").read_text(encoding="utf-8"))
news = [n for n in state.get("news") or [] if isinstance(n, dict)]
schedule = [n for n in news if n.get("source") == "개미지티피" and n.get("category") == "일정"]
print("SCHEDULE_ROWS=%d" % len(schedule), flush=True)
for n in schedule:
    print("SCHEDULE=" + json.dumps({k: n.get(k) for k in ("published_at", "event_time", "event_id", "tickers", "issues", "title")},
                                   ensure_ascii=False), flush=True)
for ticker in ("NKE", "MU"):
    rows = [n for n in news if ticker in (n.get("tickers") or [])]
    print("%s=%s" % (ticker, json.dumps([[n.get("category"), n.get("published_at"), (n.get("title") or "")[:40]] for n in rows],
                                        ensure_ascii=False)), flush=True)
print("NEWS_ROWS=%d" % len(news), flush=True)
print("PRODUCTION_WRITE=NONE", flush=True)
