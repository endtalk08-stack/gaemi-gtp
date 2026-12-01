"""Back up the currently deployed US economic-calendar job before the narrow code deployment."""
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

SOURCE = Path("/opt/gaemigtp-news/app/backend/us_econ_calendar.py")
BACKUP_DIR = Path("/var/lib/gaemigtp-news/.us-econ-calendar-predeploy-20261201")
BACKUP = BACKUP_DIR / "us_econ_calendar.py"
EXPECTED_SOURCE_SHA = "9691ab135076fa42e3c4d20530881ae5d7d44605"


def blob_sha(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + bytes([0]) + raw).hexdigest()


def unit_state(name):
    result = subprocess.run(
        ["systemctl", "show", name, "--property=ActiveState,SubState,Result"],
        capture_output=True, text=True, timeout=10, check=False
    )
    values = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    return result.returncode, values, result.stderr.strip()[:300]


if SOURCE.is_symlink() or not SOURCE.is_file():
    raise RuntimeError("deployed_source_missing_or_unsafe")
source_raw = SOURCE.read_bytes()
source_sha = blob_sha(source_raw)
if source_sha != EXPECTED_SOURCE_SHA:
    raise RuntimeError("deployed_source_changed_since_inspection:" + source_sha)
if b"tv_news_collect.run()" not in source_raw:
    raise RuntimeError("expected_category_collector_call_not_found")

timer_rc, timer, timer_err = unit_state("gaemigtp-us-econ-calendar.timer")
service_rc, service, service_err = unit_state("gaemigtp-us-econ-calendar.service")
if timer_rc != 0 or timer.get("ActiveState") != "active":
    raise RuntimeError("economic_calendar_timer_not_active:" + json.dumps(timer))
if service_rc != 0 or service.get("ActiveState") == "active":
    raise RuntimeError("economic_calendar_service_not_idle:" + json.dumps(service))

if BACKUP_DIR.is_symlink():
    raise RuntimeError("unsafe_backup_directory")
BACKUP_DIR.mkdir(mode=0o700, parents=False, exist_ok=True)
if BACKUP.exists() or BACKUP.is_symlink():
    if BACKUP.is_symlink() or not BACKUP.is_file() or blob_sha(BACKUP.read_bytes()) != source_sha:
        raise RuntimeError("existing_backup_does_not_match_source")
else:
    shutil.copy2(SOURCE, BACKUP)
    os.chmod(BACKUP, 0o600)

backup_sha = blob_sha(BACKUP.read_bytes())
if backup_sha != source_sha or blob_sha(SOURCE.read_bytes()) != source_sha:
    raise RuntimeError("backup_verification_failed")

print("PREDEPLOY_BACKUP=" + json.dumps({
    "source": str(SOURCE), "source_sha": source_sha,
    "backup": str(BACKUP), "backup_sha": backup_sha,
    "backup_preserved": True, "econ_timer": timer,
    "econ_service": service
}, ensure_ascii=False), flush=True)
print("BACKUP_ONLY_COMPLETE", flush=True)
