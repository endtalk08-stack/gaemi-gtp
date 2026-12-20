"""Remove only the owner-confirmed Anthropic test row from its queue and own-news feed."""
import fcntl
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, "/opt/gaemigtp-news/app")
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip().removeprefix("export ").strip(), v.strip().strip("'\""))

from backend import us_econ_calendar as cal
from backend import us_ta_premarket_news as ta
from backend.us_macro_news import upload_json
from backend.us_news_shared import read_r2_json

TARGET = "c6e84c8aa16bc0b1"
PUBLISHED = "2026-12-20T04:53:46.279220+00:00"
EXPECTED = "장전 개미 인기종목 앤트로픽의 일봉 기술적 신호는 스트롱 바이다."
SERVICE = "gaemigtp-us-econ-calendar.service"
TIMER = "gaemigtp-us-econ-calendar.timer"


def run_cmd(args):
    return subprocess.check_output(args, text=True, timeout=3).strip()


def active():
    return run_cmd(["systemctl", "show", "-p", "ActiveState", "--value", SERVICE])


def quiet_window(min_seconds):
    if active() != "inactive":
        return False
    timers = run_cmd(["env", "LC_ALL=C", "systemctl", "list-timers", "--all", "--no-legend", "--no-pager", TIMER])
    fields = timers.split()
    # list-timers converts even OnUnitActiveSec (monotonic) timers to the next wall time.
    if len(fields) < 6 or fields[-2] != TIMER or len(fields[0]) != 3 or fields[1].count("-") != 2:
        return False
    when = int(run_cmd(["date", "-d", " ".join(fields[:4]), "+%s"]))
    return when - time.time() >= min_seconds


def fingerprint(path):
    s = path.stat()
    return s.st_ino, s.st_size, s.st_mtime_ns


def filtered(items):
    if not isinstance(items, list):
        raise RuntimeError("invalid_item_list")
    kept, removed = [], []
    for row in items:
        if not isinstance(row, dict) or row.get("id") != TARGET:
            kept.append(row)
            continue
        if (row.get("source") != "개미지티피" or row.get("category") != "기술적"
                or row.get("article_format") != "ta_premarket"
                or row.get("published_at") != PUBLISHED or row.get("tickers") != ["ANT"]
                or not str(row.get("title", "")).startswith(EXPECTED)):
            raise RuntimeError("unexpected_target_shape")
        removed.append(row)
    if len(removed) > 1:
        raise RuntimeError("unexpected_duplicate_target")
    return kept, removed


def cloud():
    data = read_r2_json(cal.NEWS_KEY)
    if not isinstance(data, dict) or data.get("ok") is not True or not isinstance(data.get("items"), list):
        raise RuntimeError("own_news_read_failed")
    return data


def perform():
    stop_at = time.monotonic() + 76
    with open(str(ta.STATE_PATH) + ".lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        while time.monotonic() < stop_at:
            if not quiet_window(35):
                time.sleep(1.5)
                continue

            state_mark = fingerprint(cal.STATE_PATH)
            qs = json.loads(ta.STATE_PATH.read_text(encoding="utf-8"))
            cs = json.loads(cal.STATE_PATH.read_text(encoding="utf-8"))
            live = cloud()
            qkeep, qrow = filtered(qs.get("rows"))
            ckeep, crow = filtered(cs.get("news"))
            rkeep, rrow = filtered(live["items"])
            if fingerprint(cal.STATE_PATH) != state_mark or not quiet_window(24):
                continue

            if qrow or crow or rrow:
                backup_dir = Path(tempfile.mkdtemp(prefix=".ta-test-remove-", dir=ta.STATE_PATH.parent))
                (backup_dir / "removed_row.json").write_text(
                    json.dumps({"queued": qrow, "state": crow, "published": rrow}, ensure_ascii=False),
                    encoding="utf-8",
                )
            if qrow:
                qs["rows"] = qkeep
                ta.write_state(qs)
            if crow:
                cs["news"] = ckeep
                cal.write_state(cs)
            if rrow:
                if active() != "inactive":
                    raise RuntimeError("publisher_started_before_upload")
                # Preserve every other row and all other top-level fields from the live object.
                upload_json({**live, "items": rkeep}, cal.NEWS_KEY)

            verified = cloud()
            for items in (verified["items"], cal.read_state().get("news"), ta.read_state().get("rows")):
                if filtered(items)[1]:
                    raise RuntimeError("target_still_present")
            print("TA_TEST_ROW_ABSENT=1", "id=" + TARGET, "queue_removed=" + str(len(qrow)),
                  "state_removed=" + str(len(crow)), "published_removed=" + str(len(rrow)), flush=True)
            return
        raise RuntimeError("no_safe_calendar_window")


if __name__ == "__main__":
    perform()
