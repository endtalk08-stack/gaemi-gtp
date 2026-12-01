"""Read-only inspect of TradingView category-news wiring and relevant server units."""
import hashlib
import json
import re
import subprocess
from pathlib import Path


def run(args):
    result = subprocess.run(args, capture_output=True, text=True, timeout=15, check=False)
    return {"returncode": result.returncode, "stdout": result.stdout.strip(), "stderr": result.stderr.strip()[:500]}


gateway = Path("/usr/local/sbin/gaemi-do-gateway")
if gateway.is_file() and not gateway.is_symlink():
    lines = gateway.read_text(errors="replace").splitlines()
    matches = []
    for index, line in enumerate(lines):
        if re.search(r"stop-tradingview-news|enable-tradingview-news", line, re.I):
            matches.append({"line": index + 1, "context": lines[max(0, index - 3):min(len(lines), index + 7)]})
else:
    matches = [{"error": "gateway_script_unavailable"}]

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

listed = run(["systemctl", "list-unit-files", "--type=service", "--type=timer", "--no-legend"])
related = [line.strip() for line in listed["stdout"].splitlines()
           if re.search(r"tradingview|tv-news|us-econ-calendar|us-macro-news", line, re.I)]

app_file = Path("/opt/gaemigtp-news/app/backend/us_econ_calendar.py")
if app_file.is_file() and not app_file.is_symlink():
    raw = app_file.read_bytes()
    source = raw.decode("utf-8", errors="replace")
    deployed = {"exists": True, "size": len(raw),
                "git_blob_sha": hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\\0" + raw).hexdigest(),
                "calls_category_collector": "tv_news_collect.run()" in source}
else:
    deployed = {"exists": False}

for name in ("tv-news-raw.json", "us-econ-calendar-state.json"):
    path = Path("/var/lib/gaemigtp-news") / name
    try:
        stat = path.stat()
        deployed[name] = {"exists": True, "size": stat.st_size, "mtime": stat.st_mtime}
    except OSError:
        deployed[name] = {"exists": False}

print("TV_NEWS_GATEWAY=" + json.dumps(matches, ensure_ascii=False), flush=True)
print("TV_NEWS_UNITS=" + json.dumps(units, ensure_ascii=False), flush=True)
print("RELATED_UNIT_FILES=" + json.dumps(related, ensure_ascii=False), flush=True)
print("DEPLOYED_APP=" + json.dumps(deployed, ensure_ascii=False), flush=True)
print("READ_ONLY_COMPLETE", flush=True)
