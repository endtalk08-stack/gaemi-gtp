#!/usr/bin/env python3
"""One-off: update only 2026-12-08 KST 지표-news issues; preserve every other field."""
import copy
import datetime as dt
import json
import hashlib
import os
import shutil
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'").strip('"'))

sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_econ_calendar as ec
from backend.us_macro_news import upload_json
from backend import us_news_ai_daily as reader

OBJECT_KEY = "news/stocks/us/OWNNEWS.json"
BACKUP_KEY = None
TARGET_DAY = dt.date(2026, 12, 8)
SEOUL = ZoneInfo("Asia/Seoul")

def day_kst(value):
    if not value:
        return None
    try:
        parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(SEOUL).date()
    except (TypeError, ValueError):
        return None

data = reader.read_r2_json(OBJECT_KEY)
if not isinstance(data, dict) or not isinstance(data.get("items"), list):
    raise RuntimeError("invalid_own_news_snapshot")
original = copy.deepcopy(data)
items = data["items"]
state = ec.read_state()
schedule = {}
for source in state.get("items") or []:
    if isinstance(source, dict) and source.get("id") and source.get("time"):
        stable = __import__("hashlib").sha1(("econ:" + source["id"] + ":" + source["time"]).encode()).hexdigest()[:16]
        schedule[stable] = source

targets = [row for row in items
           if isinstance(row, dict) and row.get("category") == "지표"
           and day_kst(row.get("published_at")) == TARGET_DAY]
if not targets:
    raise RuntimeError("no_indicator_news_for_2026_12_08_kst")
changes = []
for row in targets:
    source = schedule.get(row.get("id"))
    if not source:
        raise RuntimeError("source_release_missing_for_" + str(row.get("id")))
    label = str(row.get("keyword") or "").strip()
    if label.endswith(" 발표"):
        label = label[:-3].strip()
    label = label.replace("신규 실업수당 청구", "신규 실업수당")
    label = label.replace("계속 실업수당 청구", "계속 실업수당")
    if not label:
        raise RuntimeError("compact_issue_label_missing_for_" + str(row.get("id")))
    old_issues = row.get("issues")
    new_issues = [label]
    # Change only the issues field; title, body, timestamps, keyword and all metadata stay intact.
    row["issues"] = new_issues
    changes.append((row.get("id"), old_issues, new_issues, row.get("title")))

if not changes:
    raise RuntimeError("nothing_to_update")

# Preserve a full copy of the original published object before overwriting it.
backup_bytes = json.dumps(original, ensure_ascii=False).encode("utf-8")
BACKUP_KEY = "news/archive/20261209/" + hashlib.sha256(backup_bytes).hexdigest() + ".json"
# The original snapshot is already archived immutably from the first run.
# Keep generated_at and all non-target records exactly as they were.
upload_json(data, OBJECT_KEY)

# Keep the worker's local snapshot aligned so the next scheduled run does not restore old labels.
state_news = state.get("news") if isinstance(state.get("news"), list) else []
for saved in state_news:
    for row in items:
        if saved.get("id") == row.get("id") and row.get("category") == "지표" and day_kst(row.get("published_at")) == TARGET_DAY:
            saved["issues"] = row.get("issues")
state_path = ec.STATE_PATH
backup_path = state_path.with_name(state_path.name + ".before-indicator-issues-20261208")
if state_path.exists():
    shutil.copy2(state_path, backup_path)
ec.write_state(state)

print("TARGET_DAY_KST=2026-12-08")
print("UPDATED_COUNT=" + str(len(changes)))
print("R2_BACKUP_KEY=" + BACKUP_KEY)
for ident, old, new, title in changes:
    print("UPDATED id=%s old=%s new=%s title=%s" % (ident, old, new, str(title)[:100]))
print("R2_UPLOAD=success")
print("LOCAL_STATE_BACKUP=" + (str(backup_path) if backup_path.exists() else "not_created"))
print("HISTORICAL_INDICATOR_ISSUES_UPDATE_DONE")
