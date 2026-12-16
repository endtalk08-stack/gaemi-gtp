"""One-off operator-approved removal of exactly two mistranslated wire items."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_macro_news as job

TARGETS = {
    "a6761042e74abc09": "South Korea official: potential Trump-Kim discussions may arise at Lee-Trump summit",
    "1d1c9d5464588e20": "South Korea's President Lee: Discussed restoring bilateral ties with China's Xi.",
}
SERVICE = "gaemigtp-us-macro-news.service"
TIMER = "gaemigtp-us-macro-news.timer"
KEY = "news/stocks/us/MACROFEED.json"

def safe_window(seconds):
    status = subprocess.check_output(
        ["systemctl", "show", SERVICE, "--property=ActiveState", "--value"], text=True
    ).strip()
    if status != "inactive":
        return False
    raw = subprocess.check_output([
        "busctl", "get-property", "org.freedesktop.systemd1",
        "/org/freedesktop/systemd1/unit/gaemigtp_2dus_2dmacro_2dnews_2etimer",
        "org.freedesktop.systemd1.Timer", "NextElapseUSecMonotonic",
    ], text=True).split()
    return int(raw[-1]) / 1_000_000 - time.monotonic() > seconds

def remove_targets(rows):
    kept, removed = [], []
    for row in rows:
        if isinstance(row, dict) and row.get("id") in TARGETS:
            if row.get("source") != "FinancialJuice" or row.get("title_en") != TARGETS[row["id"]]:
                raise RuntimeError("target_identity_mismatch")
            removed.append(row["id"])
        else:
            kept.append(row)
    return kept, removed

def main():
    if not set(TARGETS).issubset(job.RETRACTED_WIRE_IDS):
        raise RuntimeError("deployed_retraction_guard_missing")
    for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip().removeprefix("export ").strip(), v.strip().strip("'\""))
    for _ in range(30):
        if safe_window(55):
            break
        time.sleep(3)
    else:
        raise RuntimeError("no_safe_timer_window")
    state_path = Path(job.STATE_PATH)
    baseline = state_path.read_bytes()
    state = json.loads(baseline)
    if not isinstance(state.get("items"), list):
        raise RuntimeError("invalid_state")
    state_items, state_removed = remove_targets(state["items"])
    with job.retention_request("GET", KEY) as r:
        etag = r.headers.get("ETag")
        data = json.loads(r.read())
    if not etag or data.get("ok") is not True or not isinstance(data.get("items"), list):
        raise RuntimeError("invalid_public_snapshot")
    public_items, public_removed = remove_targets(data["items"])
    if state_path.read_bytes() != baseline or not safe_window(30):
        raise RuntimeError("state_changed_or_timer_near")
    if public_removed:
        data["items"] = public_items
        with job.retention_request("PUT", KEY, json.dumps(data, ensure_ascii=False).encode(), etag):
            pass
    if state_removed:
        if state_path.read_bytes() != baseline or not safe_window(5):
            raise RuntimeError("state_changed_after_public_retraction")
        state["items"] = state_items
        job.write_state(state, state_path)
    print("EXACT_WIRE_RETRACTION=" + json.dumps({
        "state_removed": state_removed, "public_removed": public_removed,
        "state_remaining": len(state_items), "public_remaining": len(public_items),
    }), flush=True)

if __name__ == "__main__":
    main()
