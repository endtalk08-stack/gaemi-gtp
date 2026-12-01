"""Read-only post-deploy verification for the US economic-calendar and TradingView headline collector."""
import hashlib
import json
import subprocess
import time
from pathlib import Path

APP = Path("/opt/gaemigtp-news/app/backend/us_econ_calendar.py")
BACKUP = Path("/var/lib/gaemigtp-news/.us-econ-calendar-predeploy-20261201/us_econ_calendar.py")
EXPECTED_APP = "9b1ccc4d273248c6a1db3155b6e2d11ee91a5594"
EXPECTED_BACKUP = "9691ab135076fa42e3c4d20530881ae5d7d44605"


def blob_sha(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + bytes([0]) + raw).hexdigest()


def unit(name):
    result = subprocess.run(
        ["systemctl", "show", name, "--property=ActiveState,SubState,UnitFileState,Result,LastTriggerUSec,NextElapseUSecMonotonic,ExecMainStartTimestamp,ExecMainExitTimestamp"],
        capture_output=True, text=True, timeout=10, check=False
    )
    values = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    return {"returncode": result.returncode, "values": values, "error": result.stderr.strip()[:300]}


if APP.is_symlink() or not APP.is_file():
    raise RuntimeError("deployed_app_file_missing_or_unsafe")
if BACKUP.is_symlink() or not BACKUP.is_file():
    raise RuntimeError("predeploy_backup_missing_or_unsafe")

app_raw = APP.read_bytes()
backup_raw = BACKUP.read_bytes()
app_sha, backup_sha = blob_sha(app_raw), blob_sha(backup_raw)
source_checks = {
    "matches_main": app_sha == EXPECTED_APP,
    "backup_matches_original": backup_sha == EXPECTED_BACKUP,
    "category_collector_call_absent": b"tv_news_collect.run()" not in app_raw,
    "own_analyst_news_retained": b"us_analyst_news.new_items" in app_raw,
    "economic_calendar_fetch_retained": b"def fetch(" in app_raw,
    "earnings_fetch_retained": b"def fetch_earnings(" in app_raw,
    "run_entrypoint_retained": b"def main():" in app_raw and b"run()" in app_raw,
}
if not all(source_checks.values()):
    raise RuntimeError("deployed_source_verification_failed:" + json.dumps(source_checks))

service = unit("gaemigtp-us-econ-calendar.service")
for _ in range(45):
    if service["values"].get("ActiveState") != "active":
        break
    time.sleep(2)
    service = unit("gaemigtp-us-econ-calendar.service")

timer = unit("gaemigtp-us-econ-calendar.timer")
tv_service = unit("gaemigtp-tradingview-news.service")
if timer["values"].get("ActiveState") != "active":
    raise RuntimeError("economic_calendar_timer_not_active:" + json.dumps(timer))
if service["values"].get("ActiveState") == "active":
    raise RuntimeError("economic_calendar_service_did_not_finish:" + json.dumps(service))
if tv_service["values"].get("ActiveState") == "active":
    raise RuntimeError("standalone_tradingview_service_unexpectedly_active:" + json.dumps(tv_service))

print("SOURCE_VERIFY=" + json.dumps({
    "app_sha": app_sha, "backup_sha": backup_sha, "checks": source_checks
}, ensure_ascii=False), flush=True)
print("ECON_TIMER=" + json.dumps(timer, ensure_ascii=False), flush=True)
print("ECON_SERVICE=" + json.dumps(service, ensure_ascii=False), flush=True)
print("TRADINGVIEW_SERVICE=" + json.dumps(tv_service, ensure_ascii=False), flush=True)
print("POST_DEPLOY_READ_ONLY_COMPLETE", flush=True)
