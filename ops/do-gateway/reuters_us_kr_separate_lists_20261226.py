"""Read-only comparison of separate US and KR Korean-language Reuters API lists."""
import sys,json,datetime as dt,collections,re
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_reuters_weekend import tv
KST=dt.timezone(dt.timedelta(hours=9));now=dt.datetime.now(KST);allrows={}
for country in ("US","KR"):
    data=tv("",{"provider":"reuters","lang":"ko","market_country":country,"paginate":"true","limit":200})
    rows={}
    for r in data.get("items",[]):
        if (r.get("provider") or {}).get("id")!="reuters" or not r.get("id"):continue
        try:stamp=dt.datetime.fromtimestamp(r["published"],KST)
        except Exception:continue
        rows[r["id"]]={"title":str(r.get("title") or ""),"time":stamp.isoformat(),"symbols":[x.get("symbol") for x in r.get("relatedSymbols",[]) if isinstance(x,dict)],"at":stamp}
    allrows[country]=rows
    direct=[r for r in rows.values() if re.search(r"코스피|코스닥" if country=="KR" else r"월가|뉴욕증시|뉴욕 증시|미 증시|미국 증시",r["title"]) and (("15:30"<=r["time"][11:16]<="17:00") if country=="KR" else re.search(r"마감|월가 상승|월가 하락|미 증시",r["title"]))]
    recent=[r for r in rows.values() if now-dt.timedelta(hours=24)<=r["at"]<=now]
    print("COUNTRY_LIST="+json.dumps({"country":country,"count":len(rows),"recent24":len(recent),"by_day":dict(collections.Counter(r["at"].date().isoformat() for r in rows.values())),"recent_titles":[r["title"] for r in recent],"close_sample":[{k:v for k,v in r.items() if k!="at"} for r in direct[:5]],"first_five":[r["title"] for r in list(rows.values())[:5]]},ensure_ascii=False),flush=True)
a,b=allrows["US"],allrows["KR"];overlap=a.keys()&b.keys()
r24=lambda q:{i for i,r in q.items() if now-dt.timedelta(hours=24)<=r["at"]<=now}
print("COUNTRY_UNION="+json.dumps({"overlap":len(overlap),"unique":len(a.keys()|b.keys()),"recent_overlap":len(r24(a)&r24(b)),"recent_unique":len(r24(a)|r24(b)),"sample":[a[i]["title"] for i in sorted(overlap)[:8]]},ensure_ascii=False),flush=True)
