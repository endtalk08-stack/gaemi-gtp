"""Read-only inspect the TradingView news service unit wiring before any server change."""
import hashlib
import json
import re
import subprocess
from pathlib import Path


def run(args):
    result = subprocess.run(args, capture_output=True, text=True, timeout=15, check=False)
    return {"returncode": result.returncode, "stdout": result.stdout.strip(), "stderr": result.stderr.strip()[:500]}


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
properties = (
    "LoadState,ActiveState,SubState,UnitFileState,FragmentPath,ExecStart,TriggeredBy,WantedBy,"
    "PartOf,Requires,Result,ExecMainStartTimestamp,ExecMainExitTimestamp,LastTriggerUSec,"
    "NextElapseUSecMonotonic,TimersMonotonic,NeedDaemonReload"
)
units = {}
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

print("TV_NEWS_UNITS=" + json.dumps(units, ensure_ascii=False), flush=True)
print("RELATED_UNIT_FILES=" + json.dumps(related, ensure_ascii=False), flush=True)
print("DEPLOYED_APP=" + json.dumps(deployed, ensure_ascii=False), flush=True)
print("READ_ONLY_COMPLETE", flush=True)
