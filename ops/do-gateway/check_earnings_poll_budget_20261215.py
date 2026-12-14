"""Read-only: TradingView request use per KST day and how fast earnings result news appeared. No writes."""
import datetime as dt
import json
import re
import subprocess
from pathlib import Path

u = "gaemigtp-us-econ-calendar.service"
for day in ("2026-12-10", "2026-12-11", "2026-12-12", "2026-12-13", "2026-12-14"):
    end = dt.datetime.fromisoformat(day + "T14:59:00+00:00")  # 23:59 KST
    j = subprocess.run(["journalctl", "-u", u, "--since", (end - dt.timedelta(minutes=6)).strftime("%Y-%m-%d %H:%M:%S UTC"),
                        "--until", (end + dt.timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M:%S UTC"),
                        "--no-pager", "-o", "short-iso"], capture_output=True, text=True)
    vals = re.findall(r"requests_today=(\d+)", j.stdout)
    print("KST_DAY_END=%s requests_today=%s" % (day, vals[-1] if vals else "none"), flush=True)
j = subprocess.run(["journalctl", "-u", u, "--since", "-5days", "--no-pager", "-o", "short-iso"],
                   capture_output=True, text=True)
polls = [l for l in j.stdout.splitlines() if "earnings_news=" in l or "earnings_poll=" in l]
print("EARNINGS_POLL_LINES=%d" % len(polls), flush=True)
for l in polls[-25:]:
    print("POLL=" + l[:200], flush=True)
state = json.loads(Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json").read_text(encoding="utf-8"))
for row in state.get("news") or []:
    if row.get("category") == "실적" or "실적에서" in str(row.get("title", "")):
        try:
            ev = dt.datetime.fromisoformat(str(row.get("event_time")).replace("Z", "+00:00"))
            pub = dt.datetime.fromisoformat(str(row.get("published_at")).replace("Z", "+00:00"))
            delay = int((pub - ev).total_seconds() // 60)
        except (TypeError, ValueError):
            delay = None
        print("RESULT_NEWS=%s event=%s published=%s delay_min=%s" % (
            ",".join(row.get("tickers") or []), row.get("event_time"), row.get("published_at"), delay), flush=True)
print("REQUESTS_NOW=%s DAY=%s" % (state.get("requests"), state.get("requests_day") or state.get("day")), flush=True)
print("PRODUCTION_WRITE=NONE", flush=True)
