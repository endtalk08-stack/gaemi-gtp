"""Read-only aggregate Reuters publication and usage counts; no requests or writes."""
import sqlite3
import json
import datetime as dt
from collections import Counter, defaultdict
from pathlib import Path
root=Path("/var/lib/gaemigtp-news/alpaca-private")
kst=dt.timezone(dt.timedelta(hours=9))
def getdb(name):
    db=sqlite3.connect((root/name).as_uri()+"?mode=ro",uri=True,timeout=5)
    db.execute("PRAGMA query_only=ON")
    return db
def day(ts):
    return dt.datetime.fromtimestamp(ts,kst).date().isoformat()
data=defaultdict(Counter)
cats=defaultdict(Counter)
source_days=Counter()
times=[]
with getdb("reuters.sqlite3") as db:
    for created,recorded,status,analyzed,result in db.execute("SELECT created,recorded,status,analyzed_at,result FROM news"):
        if recorded:
            data[day(recorded)]["collected"]+=1
            data[day(recorded)]["collected_"+status]+=1
        if analyzed:
            data[day(analyzed)]["analyzed"]+=1
        if status=="private_ready" and analyzed and result:
            x=json.loads(result)
            if x.get("publish") is True and x.get("title") and x.get("keyword") and x.get("lines"):
                d=day(analyzed)
                data[d]["ready"]+=1
                cats[d][x.get("main_category","unknown")]+=1
                if created:source_days[day(created)]+=1
                times.append(analyzed)
with getdb("reuters-20b-quota.sqlite3") as db:
    for at,res,actual in db.execute("SELECT at,reserved,actual FROM usage"):
        d=day(at)
        data[d]["calls"]+=1
        data[d]["charged_tokens"]+=actual if type(actual) is int and actual>0 else res
def iso(t):return dt.datetime.fromtimestamp(t,kst).isoformat() if t else None
print("RESULT="+json.dumps({"by_day":{k:dict(v) for k,v in sorted(data.items())},"categories":{k:dict(v) for k,v in sorted(cats.items())},"source_day":dict(source_days),"earliest_ready":iso(min(times,default=None)),"latest_ready":iso(max(times,default=None)),"ready_total":len(times)},ensure_ascii=False),flush=True)
