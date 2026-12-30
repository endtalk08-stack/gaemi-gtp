"""Read-only installation/source verification: no AI, R2 writes or service start."""
import datetime as dt, hashlib, json, subprocess, sys, time
from pathlib import Path
APP=Path("/opt/gaemigtp-news/app");sys.path.insert(0,str(APP))
from backend import kr_sector_why_up as m
from backend.providers import broadcast_etf_ranks as ranks
now=dt.datetime.now(dt.timezone.utc)
assert m.SLOTS=={10,12,14,16,18,20}
assert m.slot_at(dt.datetime(2026,12,30,15,30,tzinfo=ranks.KST))=="close"
assert m.slot_at(dt.datetime(2026,12,31,10,0,tzinfo=ranks.KST)) is None
props=subprocess.check_output(["systemctl","show","gaemigtp-kr-sector-why-up.service","--property=LoadState,FragmentPath,ExecStart,ActiveState"],text=True)
assert "LoadState=loaded" in props and "backend.kr_sector_why_up" in props
print("KR_SECTOR_UNIT",props,flush=True)
payload=(APP/"backend/kr_sector_why_up.py").read_bytes()
print("KR_SECTOR_BLOB="+hashlib.sha1(("blob "+str(len(payload))+"\0").encode()+payload).hexdigest(),flush=True)
selected=[]
for _ in range(3):
    now=dt.datetime.now(dt.timezone.utc)
    data=m.get_rank()
    selected=m.select_rank(data,dt.datetime.now(dt.timezone.utc))
    if selected:break
    time.sleep(12)
print("KR_SECTOR_RANK="+json.dumps({"session_date":data.get("session_date"),"mode":data.get("mode"),"stale":data.get("stale"),"as_of":data.get("as_of"),"selected":selected},ensure_ascii=False),flush=True)
if selected:
    rows=m.gather(selected[0],dt.datetime.now(dt.timezone.utc))
    print("KR_SECTOR_SOURCE="+json.dumps({"sector":selected[0]["name"],"actual_bodies":len(rows),"articles":[{"title":x["title"],"url":x["url"],"at":x["at"],"body_length":len(x["body"])} for x in rows]},ensure_ascii=False),flush=True)
print("KR_SECTOR_INSTALL_VERIFY_PASS no_ai=1 no_publication=1",flush=True)
