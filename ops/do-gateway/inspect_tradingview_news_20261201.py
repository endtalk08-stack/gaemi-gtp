"""Read-only inspect of TradingView category-news wiring and relevant server units."""
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path


def run(args):
    result = subprocess.run(args, capture_output=True, text=True, timeout=15, check=False)
    return {"returncode": result.returncode, "stdout": result.stdout.strip(), "stderr": result.stderr.strip()[:500]}


gateway = Path("/usr/local/sbin/gaemi-do-gateway")
try:
    st = gateway.stat()
    gateway_info = {"exists": True, "mode": oct(st.st_mode & 0o777), "owner_uid": st.st_uid,
                    "readable_by_job": os.access(gateway, os.R_OK)}
except OSError as exc:
    gateway_info = {"exists": False, "error": type(exc).__name__}

unit_names = [
    "gaemigtp-us-econ-calendar.timer",
    "gaemigtp-us-econ-calendar.service",
    "gaemigtp-us-macro-news.timer",
    "gaemigtp-us-macro-news.service",
    "gaemigtp-tradingview-news.timer",
    "gaemigtp-tradingview-news.service",
    "gaemigtp-tv-news.timer",
    "gaemigtp-tv-news.service",
]
units = {}
properties = (
    "LoadState,ActiveState,SubState,Result,ExecMainStartTimestamp,ExecMainExitTimestamp,"
    "LastTriggerUSec,NextElapseUSecMonotonic,TimersMonotonic,NeedDaemonReload"
)
for name in unit_names:
    result = run(["systemctl", "show", name, "--property=" + properties])
    units[name] = {"returncode": result["returncode"], "properties": result["stdout"].splitlines(),
                   "error": result["stderr"]}

listed = run(["systemctl", "list-unit-files", "--no-legend"])
related = [line.strip() for line in listed["stdout"].splitlines()
           if re.search(r"tradingview|tv-news|us-econ-calendar|us-macro-news", line, re.I)]

app_file = Path("/opt/gaemigtp-news/app/backend/us_econ_calendar.py")
try:
    raw = app_file.read_bytes()
    source = raw.decode("utf-8", errors="replace")
    deployed = {"exists": True, "size": len(raw),
                "git_blob_sha": hashlib.sha1(b"blob " + str(len(raw)).encode() + bytes([0]) + raw).hexdigest(),
                "calls_category_collector": "tv_news_collect.run()" in source}
except OSError as exc:
    deployed = {"exists": False, "error": type(exc).__name__}

data_dir = Path("/var/lib/gaemigtp-news")
for name in ("tv-news-raw.json", "us-econ-calendar-state.json"):
    try:
        stat = (data_dir / name).stat()
        deployed[name] = {"exists": True, "size": stat.st_size, "mtime": stat.st_mtime}
    except OSError:
        deployed[name] = {"exists": False}

try:
    deployed["matching_backup_dirs"] = sorted(p.name for p in data_dir.glob(".us-econ-calendar-predeploy-*")
                                                if p.is_dir() and not p.is_symlink())
except OSError:
    deployed["matching_backup_dirs"] = []

print("GATEWAY_FILE=" + json.dumps(gateway_info, ensure_ascii=False), flush=True)
print("TV_NEWS_UNITS=" + json.dumps(units, ensure_ascii=False), flush=True)
print("RELATED_UNIT_FILES=" + json.dumps(related, ensure_ascii=False), flush=True)
print("DEPLOYED_APP=" + json.dumps(deployed, ensure_ascii=False), flush=True)
print("READ_ONLY_COMPLETE", flush=True)
