"""Read-only US/KR Reuters lists; persist private title metadata for date comparisons."""
import sys,json,datetime as dt,collections
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_reuters_weekend import tv
from backend import kr_popular_full10_test as kr
kr.storage_environment()
KST=dt.timezone(dt.timedelta(hours=9))
report={"collected_at":dt.datetime.now(KST).isoformat(),"filters":["US","KR"],"lists":{},"summary":{}}
for country in ("US","KR"):
    data=tv("",{"provider":"reuters","lang":"ko","market_country":country,"paginate":"true","limit":200})
    rows={}
    for r in data.get("items",[]):
        if not r.get("id") or (r.get("provider") or {}).get("id")!="reuters":continue
        try:t=dt.datetime.fromtimestamp(r["published"],KST).isoformat()
        except Exception:continue
        rows[r["id"]]={"id":r["id"],"title":r.get("title"),"time":t,"symbols":[x.get("symbol") for x in r.get("relatedSymbols",[]) if isinstance(x,dict)],"permission":r.get("permission")}
    report["lists"][country]=list(rows.values())
for day in ("2026-12-23","2026-12-24"):
    dayrows={c:{x["id"]:x for x in report["lists"][c] if x["time"].startswith(day)} for c in ("US","KR")}
    a,b=dayrows["US"],dayrows["KR"]
    both=set(a)&set(b)
    report["summary"][day]={"US":len(a),"KR":len(b),"duplicate_ids":len(both),"unique":len(set(a)|set(b)),"US_only":len(set(a)-set(b)),"KR_only":len(set(b)-set(a)),"US_earliest":min((x["time"] for x in a.values()),default=None),"KR_earliest":min((x["time"] for x in b.values()),default=None),"overlap_titles":[a[i]["title"] for i in sorted(both)]}
print("DAY_COMPARE="+json.dumps(report["summary"],ensure_ascii=False),flush=True)
kr.private_upload({"summary":report["summary"],"collected_at":report["collected_at"]},"private/broadcast-popular/reuters-us-kr-day-list-20261226.json")
for country,rows in report["lists"].items():
    for day in ("2026-12-23","2026-12-24"):
        subset=[{k:x[k] for k in ("id","title","time","permission")} for x in rows if x["time"].startswith(day)]
        kr.private_upload({"country":country,"day":day,"items":subset},"private/broadcast-popular/reuters-"+country.lower()+"-"+day+"-list.json")
