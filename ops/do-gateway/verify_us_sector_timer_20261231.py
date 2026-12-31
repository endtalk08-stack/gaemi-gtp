"""Read-only verification for the approved US sector schedule. No API/AI calls."""
import sys, pathlib, subprocess, datetime as dt, json, hashlib
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_sector_why_up as worker
def git_blob(p):
    data=pathlib.Path(p).read_bytes()
    return hashlib.sha1(("blob %d\0"%len(data)).encode()+data).hexdigest()
expected={
    "/opt/gaemigtp-news/app/backend/us_sector_why_up.py":"2f92fee924b1f4883dcc18181f1bfc67f6bbcd98",
    "/etc/systemd/system/gaemigtp-us-sector-why-up.service":"e5de22284343c2226ba362b1f4c3f227a2cc81bf",
    "/etc/systemd/system/gaemigtp-us-sector-why-up.timer":"dd3df968385cab6c3eeee3476bbeb69e5145aabe",
}
checked={p:git_blob(p) for p in expected}
assert checked==expected, checked
unit="gaemigtp-us-sector-why-up.timer"
properties=subprocess.check_output(["systemctl","show",unit,"--property=ActiveState,SubState,UnitFileState,NextElapseUSecRealtime,TimersCalendar"],text=True)
assert "ActiveState=active" in properties and "UnitFileState=enabled" in properties, properties
assert worker.slot_at(dt.datetime.fromisoformat("2027-01-04T15:00:00+00:00"))=="10"
assert worker.slot_at(dt.datetime.fromisoformat("2027-01-04T17:00:00+00:00"))=="12"
assert worker.slot_at(dt.datetime.fromisoformat("2027-01-04T19:00:00+00:00"))=="14"
assert worker.slot_at(dt.datetime.fromisoformat("2027-01-04T21:16:00+00:00"))=="close"
assert worker.slot_at(dt.datetime.fromisoformat("2027-01-01T15:00:00+00:00")) is None
print("US_SECTOR_TIMER_VERIFIED="+json.dumps({"verified":True,"unit":unit,"properties":properties,"slots":["10:00","12:00","14:00","16:15"]},ensure_ascii=False),flush=True)
