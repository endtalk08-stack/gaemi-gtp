"""Read only: verify existing US/KR sector cause scheduling and macro quota.
No model calls, no credentials or article contents, no configuration writes."""
import datetime as dt, hashlib, json, pathlib, subprocess
props="LoadState,ActiveState,SubState,UnitFileState,NextElapseUSecRealtime,TimersCalendar,FragmentPath"
names=["gaemigtp-us-sector-why-up.timer","gaemigtp-us-sector-why-up.service","gaemigtp-kr-sector-why-up.service"]
units={}
for name in names:
    p=subprocess.run(["systemctl","show",name,"--property="+props],capture_output=True,text=True)
    units[name]={"result":p.returncode,"properties":dict(line.split("=",1) for line in p.stdout.splitlines() if "=" in line)}
paths=["/opt/gaemigtp-news/app/backend/us_sector_why_up.py","/opt/gaemigtp-news/app/backend/kr_sector_why_up.py","/etc/systemd/system/gaemigtp-us-sector-why-up.service","/etc/systemd/system/gaemigtp-us-sector-why-up.timer"]
files={}
for name in paths:
    path=pathlib.Path(name)
    if path.is_file():
        data=path.read_bytes()
        files[name]=hashlib.sha1(("blob %d\0"%len(data)).encode()+data).hexdigest()
    else:files[name]=None
state=pathlib.Path("/var/lib/gaemigtp-news/us-macro-news-state.json")
quota={}
if state.is_file():
    q=json.loads(state.read_text()).get("gemini_quota") or {}
    quota={k:q[k] for k in ("day","requests","tokens","disabled","disabled_reason") if k in q}
    events=q.get("token_events",[])
    quota["token_events_count"]=len(events)
    quota["input_tokens_total_recorded"]=sum(int(e.get("input_tokens") or 0) for e in events if isinstance(e,dict))
print("INDUSTRY_SOURCE_STATE="+json.dumps({"units":units,"files":files,"macro_quota":quota},ensure_ascii=False),flush=True)
