"""Verify US sector analysis service installed without invoking a live run."""
import sys,pathlib,hashlib,subprocess,json,datetime as dt
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_sector_why_up as worker
paths={"/opt/gaemigtp-news/app/backend/us_sector_why_up.py":"2f92fee924b1f4883dcc18181f1bfc67f6bbcd98","/etc/systemd/system/gaemigtp-us-sector-why-up.service":"e5de22284343c2226ba362b1f4c3f227a2cc81bf"}
def blob(p):
    b=pathlib.Path(p).read_bytes()
    return hashlib.sha1(("blob %d\0"%len(b)).encode()+b).hexdigest()
assert {k:blob(k) for k in paths}==paths
unit="gaemigtp-us-sector-why-up.service"
s=subprocess.check_output(["systemctl","show",unit,"--property=LoadState,ActiveState,ExecStart"],text=True)
assert "LoadState=loaded" in s and "backend.us_sector_why_up" in s
assert worker.slot_at(dt.datetime.fromisoformat("2027-01-04T15:00:00+00:00"))=="10"
assert worker.slot_at(dt.datetime.fromisoformat("2027-01-04T17:00:00+00:00"))=="12"
assert worker.slot_at(dt.datetime.fromisoformat("2027-01-04T19:00:00+00:00"))=="14"
assert worker.slot_at(dt.datetime.fromisoformat("2027-01-04T21:16:00+00:00"))=="close"
assert worker.slot_at(dt.datetime.fromisoformat("2027-01-01T15:00:00+00:00")) is None
print("US_SECTOR_SERVICE_VERIFIED="+json.dumps({"service":unit,"properties":s,"verified":True},ensure_ascii=False),flush=True)
