"""Read-only MRVL earnings-calendar diagnosis. Makes one TradingView earnings API request."""
import datetime as dt
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_econ_calendar as job

def load_env(path):
    p = Path(path)
    if not p.is_file() or p.is_symlink():
        return False
    loaded = False
    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            parts = shlex.split(line, comments=True)
        except ValueError:
            continue
        for part in parts:
            if "=" in part:
                k, v = part.split("=", 1)
                if k.strip() == "TRADINGVIEW_API_KEY" and v:
                    os.environ["TRADINGVIEW_API_KEY"] = v
                    loaded = True
    return loaded

now = dt.datetime.now(dt.timezone.utc)
print("SERVER_NOW_UTC=" + now.isoformat())
print("SERVER_NOW_KST=" + now.astimezone(job.KST).isoformat())

state = job.read_state()
print("STATE_META=" + json.dumps({
    "day": state.get("day"),
    "requests": state.get("requests"),
    "fetched_at": state.get("fetched_at"),
    "earnings_fetched_at": state.get("earnings_fetched_at"),
}, ensure_ascii=False))
state_mrvl = [x for x in state.get("earnings", []) if x.get("ticker") == "MRVL"]
print("STATE_MRVL=" + json.dumps(state_mrvl, ensure_ascii=False))

key_loaded = bool(os.environ.get("TRADINGVIEW_API_KEY"))
if not key_loaded:
    key_loaded = load_env("/var/lib/gaemigtp-news/tradingview.env")
if not key_loaded:
    key_loaded = load_env("/etc/gaemigtp/news-worker.env")
print("TRADINGVIEW_KEY_AVAILABLE=" + str(key_loaded))
if key_loaded:
    rows = job.fetch_earnings(now)
    raw = [x for x in rows if str(x.get("symbol", "")).endswith(":MRVL")]
    print("TRADINGVIEW_EARNINGS_ROW_COUNT=" + str(len(rows)))
    print("TRADINGVIEW_MRVL_RAW=" + json.dumps(raw, ensure_ascii=False))
    normalized = [x for x in job.build_earnings(rows, now) if x.get("ticker") == "MRVL"]
    print("TRADINGVIEW_MRVL_NORMALIZED=" + json.dumps(normalized, ensure_ascii=False))
else:
    print("TRADINGVIEW_API_CHECK=SKIPPED_NO_KEY")

timer = subprocess.run(["systemctl", "show", "gaemigtp-us-econ-calendar.timer",
                        "--property=ActiveState,LastTriggerUSec,NextElapseUSecMonotonic"],
                       capture_output=True, text=True, timeout=10)
service = subprocess.run(["systemctl", "show", "gaemigtp-us-econ-calendar.service",
                          "--property=ActiveState,SubState,Result,ExecMainStartTimestamp,ExecMainExitTimestamp"],
                         capture_output=True, text=True, timeout=10)
print("TIMER=" + json.dumps(timer.stdout.splitlines(), ensure_ascii=False))
print("SERVICE=" + json.dumps(service.stdout.splitlines(), ensure_ascii=False))
logs = subprocess.run(["journalctl", "--utc", "-u", "gaemigtp-us-econ-calendar.service",
                       "--since", "2026-12-01 19:30:00", "--no-pager", "-o", "short-iso"],
                      capture_output=True, text=True, timeout=20)
relevant = [x for x in logs.stdout.splitlines()
            if any(k in x.lower() for k in ("earnings", "published=", "skip=", "fetch_error", "failed=", "exception"))]
print("RECENT_CALENDAR_LOGS=" + json.dumps(relevant[-80:], ensure_ascii=False))
print("MRVL_DIAGNOSTIC_COMPLETE")
