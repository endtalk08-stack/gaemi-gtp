"""Read-only 30-stock batch cadence verification; no production changes."""
import datetime as dt,json,os,shlex,sys,time
from pathlib import Path
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.providers.kiwoom_kr_sectors import unified_fixed_quotes
from backend.providers.broadcast_etf_ranks import auth
for line in Path("/var/lib/gaemigtp-news/kis.env").read_text().splitlines():
    for part in shlex.split(line,comments=True):
        if "=" in part:
            name,val=part.split("=",1)
            if name in ("KIS_APP_KEY","KIS_APP_SECRET"):os.environ.setdefault(name,val)
creds=auth()
previous=None
for n in range(3):
    start=time.monotonic()
    q=unified_fixed_quotes(creds)
    changed=[k for k in q if previous and q[k]["change_pct"]!=previous[k]["change_pct"]]
    print("FIVE_SECOND_BATCH="+json.dumps({"at":dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(),"count":len(q),"elapsed":round(time.monotonic()-start,3),"changed":len(changed),"samsung":q["005930"],"hynix":q["000660"]}),flush=True)
    previous=q
    if n<2:time.sleep(max(0,5-(time.monotonic()-start)))
