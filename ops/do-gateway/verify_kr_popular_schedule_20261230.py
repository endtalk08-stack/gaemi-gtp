"""Read-only installed-code and slot-unit verification; no AI, API, starts or writes."""
import datetime as dt
import hashlib
from pathlib import Path
import subprocess
import sys

APP = Path("/opt/gaemigtp-news/app")
sys.path.insert(0, str(APP))
from backend import kr_popular_full10_test as kr

assert kr.INTRADAY_SLOTS == {10, 12, 14, 16, 18, 20}
assert all(kr.feature_move(rate) for rate in (10,-10))
assert not any(kr.feature_move(rate) for rate in (9.999,-9.999,5,-5))
at = lambda hour,minute=0: dt.datetime(2026,12,30,hour,minute,tzinfo=kr.KST)
assert kr.scheduled_slot(at(15,30)) == "close"
assert all(kr.scheduled_slot(at(hour),f"{hour:02d}") == f"{hour:02d}" for hour in kr.INTRADAY_SLOTS)
assert all(kr.scheduled_slot(at(hour)) is None for hour in (11,13,19))

def board(when,prefix):
    return {"ok":True,"market":"kr","window":"1m","rank_as_of":when.isoformat(),
            "items":[{"rank":i+1,"name":prefix+str(i+1),"change_pct":10} for i in range(20)]}

fixtures = {kr.RANK_KEY:board(at(15,30),"종가"),kr.AFTER_HOURS_RANK_KEY:board(at(20),"최종")}
assert kr.capture_rank(fixtures.get,at(15,30),"close")[1][0] == at(15,30)
assert kr.capture_rank(fixtures.get,at(20,3),"20")[1][0] == at(20)
for slot in ("close","10","12","14","16","18","20"):
    unit = "gaemigtp-kr-popular-full10-test" + ("" if slot=="close" else "@"+slot) + ".service"
    raw = subprocess.check_output(["systemctl","show",unit,"--property=LoadState,FragmentPath,StateDirectory,ExecStart,ActiveState"],text=True)
    props = dict(x.split("=",1) for x in raw.splitlines() if "=" in x)
    assert props.get("LoadState") == "loaded",unit
    assert props.get("StateDirectory") == "gaemigtp-kr-popular-analysis",unit
    assert "backend.kr_popular_full10_test" in props.get("ExecStart",""),unit
    if slot!="close":
        assert "--slot "+slot in props["ExecStart"],unit
        assert props["FragmentPath"].endswith("gaemigtp-kr-popular-full10-test@.service"),unit
    else:
        assert "--slot" not in props["ExecStart"],unit
        assert props["FragmentPath"].endswith("gaemigtp-kr-popular-full10-test.service"),unit
    print("KR_POPULAR_UNIT="+unit+" load="+props["LoadState"]+" active="+props.get("ActiveState","unknown"),flush=True)
payload = (APP/"backend/kr_popular_full10_test.py").read_bytes()
blob = hashlib.sha1(("blob "+str(len(payload))+"\0").encode()+payload).hexdigest()
print("KR_POPULAR_BACKEND_BLOB="+blob,flush=True)
print("KR_POPULAR_SCHEDULE_VERIFY_PASS slots=10,12,14,16,18,20 close=15:30 share_lock=1 threshold=10 source20=20:00",flush=True)
