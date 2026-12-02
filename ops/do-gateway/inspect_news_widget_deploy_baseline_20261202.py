"""Read-only baseline inspection for the three US own-news generator files."""
import hashlib
import json
import os
import subprocess
from pathlib import Path

APP = Path("/opt/gaemigtp-news/app")
TARGETS = (
    "backend/us_analyst_news.py",
    "backend/us_econ_calendar.py",
    "backend/us_corp_calendar.py",
)
UNITS = (
    "gaemigtp-us-econ-calendar.timer",
    "gaemigtp-us-econ-calendar.service",
)

def git_blob_sha(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()

files = {}
for relative in TARGETS:
    path = APP / relative
    try:
        if path.is_symlink() or not path.is_file():
            files[relative] = {"exists": path.exists(), "symlink": path.is_symlink(), "regular_file": False}
            continue
        raw = path.read_bytes()
        st = path.stat()
        files[relative] = {
            "exists": True,
            "size": len(raw),
            "git_blob_sha": git_blob_sha(raw),
            "mode": oct(st.st_mode & 0o777),
            "owner_uid": st.st_uid,
            "owner_gid": st.st_gid,
            "mtime_ns": st.st_mtime_ns,
        }
    except OSError as exc:
        files[relative] = {"exists": False, "error": type(exc).__name__}

units = {}
properties = (
    "LoadState,ActiveState,SubState,UnitFileState,Result,ExecStart,"
    "ExecMainStartTimestamp,ExecMainExitTimestamp,LastTriggerUSec,"
    "NextElapseUSecMonotonic,NeedDaemonReload"
)
for name in UNITS:
    result = subprocess.run(
        ["systemctl", "show", name, "--property=" + properties],
        capture_output=True, text=True, timeout=15, check=False
    )
    units[name] = {
        "returncode": result.returncode,
        "properties": result.stdout.strip().splitlines(),
        "stderr": result.stderr.strip()[:300],
    }

timers = subprocess.run(
    ["systemctl", "list-timers", "--all", "--no-pager"],
    capture_output=True, text=True, timeout=15, check=False
)
timer_lines = [
    line for line in timers.stdout.splitlines()
    if "gaemigtp-us-econ-calendar" in line
]

print("NEWS_WIDGET_SERVER_BASELINE=" + json.dumps({
    "files": files,
    "units": units,
    "timer_lines": timer_lines,
}, ensure_ascii=False), flush=True)
print("READ_ONLY_COMPLETE", flush=True)
