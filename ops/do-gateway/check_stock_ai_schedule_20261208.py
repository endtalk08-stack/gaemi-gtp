#!/usr/bin/env python3
"""Read-only verification of deployed stock AI schedule; no AI/API calls."""
import datetime as dt
import hashlib
import os
import subprocess
from pathlib import Path
from zoneinfo import ZoneInfo

def git_blob(path):
    data = Path(path).read_bytes()
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

expected = {
    "/opt/gaemigtp-news/app/backend/us_news_ai_daily.py": "94c9e9ade136cef9f97050fbf735a03444f85354",
    "/opt/gaemigtp-news/app/backend/us_news_ai_rerun.py": "586d79e6cb8277fcef4c9ae750c5e6bf805884d2",
    "/etc/systemd/system/gaemigtp-us-news-ai.timer": "9def55518ed3dba0841d1f6e7314f3fc61b9f386",
    "/etc/systemd/system/gaemigtp-us-stock-analysis.service": "74fecd34d428bcff2849b2ade815ab56ca932a78",
    "/etc/systemd/system/gaemigtp-us-stock-analysis.timer": "04d7177bda737d3c4235da0ad671859d2ee9c842",
}
for path, digest in expected.items():
    actual = git_blob(path)
    print("FILE", Path(path).name, actual, "MATCH" if actual == digest else "MISMATCH")
    assert actual == digest, path

def show(unit, props):
    print("UNIT", unit)
    out = subprocess.check_output(["systemctl", "show", unit, "--property=" + ",".join(props)], text=True, env=dict(os.environ, TZ="Asia/Seoul"))
    print(out.strip())
    return dict(line.split("=", 1) for line in out.splitlines() if "=" in line)

print("NOW_KST", dt.datetime.now(ZoneInfo("Asia/Seoul")).isoformat())
c = show("gaemigtp-us-news-ai.timer", ["ActiveState","SubState","Wants","UnitFileState","TimersCalendar","NextElapseUSecRealtime"])
a = show("gaemigtp-us-stock-analysis.timer", ["ActiveState","SubState","PartOf","TimersCalendar","NextElapseUSecRealtime","Unit"])
show("gaemigtp-us-news-ai.service", ["ActiveState","SubState","MainPID","ExecStart"])
show("gaemigtp-us-stock-analysis.service", ["ActiveState","SubState","MainPID","ExecStart"])
print(subprocess.check_output(["systemctl","list-timers","--all","--no-pager","gaemigtp-us-news-ai.timer","gaemigtp-us-stock-analysis.timer"],text=True,env=dict(os.environ,TZ="Asia/Seoul")).strip())
assert c.get("ActiveState") == "active" and "gaemigtp-us-stock-analysis.timer" in c.get("Wants","")
assert a.get("ActiveState") == "active" and a.get("SubState") == "waiting"
assert "00:30:00" in a.get("TimersCalendar","")
assert a.get("Unit") == "gaemigtp-us-stock-analysis.service"
print("STOCK_AI_SCHEDULE_VERIFIED")
