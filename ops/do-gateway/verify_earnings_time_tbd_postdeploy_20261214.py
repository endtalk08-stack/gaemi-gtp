"""Read-only check after PR #757 deploy: calendar job healthy, new code in place, ORCL item state. No writes."""
import json
import subprocess
from pathlib import Path

u = "gaemigtp-us-econ-calendar.service"
r = subprocess.run(["systemctl", "show", u, "--property=Result,ExecMainStatus,ExecMainExitTimestamp"],
                   capture_output=True, text=True)
print("UNIT=" + r.stdout.replace("\n", " "), flush=True)
src = Path("/opt/gaemigtp-news/app/backend/us_econ_calendar.py")
print("CODE_HAS_TBD=%s" % ("def earnings_time_tbd" in src.read_text(encoding="utf-8")), flush=True)
j = subprocess.run(["journalctl", "-u", u, "--since", "-6min", "--no-pager", "-o", "short-iso"],
                   capture_output=True, text=True)
lines = j.stdout.splitlines()
for l in [l for l in lines if "Traceback" in l or "Error" in l or "failed" in l.lower()][-10:]:
    print("FAIL=" + l[:240], flush=True)
for l in lines[-8:]:
    print("JOURNAL=" + l[:240], flush=True)
state = json.loads(Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json").read_text(encoding="utf-8"))
print("EARNINGS_FETCHED_AT=%s" % state.get("earnings_fetched_at"), flush=True)
for item in state.get("earnings") or []:
    if item.get("ticker") in ("ORCL", "MU", "GIS", "ACN", "NKE"):
        print("EARN=%s %s session=%s tbd=%s" % (item.get("ticker"), item.get("time"), item.get("session"),
                                              item.get("time_tbd")), flush=True)
print("PRODUCTION_WRITE=NONE", flush=True)
