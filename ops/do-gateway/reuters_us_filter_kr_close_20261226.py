"""Read-only US-filter Reuters list: check domestic Korean closing reports."""
import sys,json,datetime as dt,re
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_reuters_weekend import tv
KST=dt.timezone(dt.timedelta(hours=9))
data=tv("",{"provider":"reuters","lang":"ko","market_country":"US","paginate":"true","limit":200})
rows=data.get("items",[]);direct=[];related=[];dates=[]
for r in rows:
    if (r.get("provider") or {}).get("id")!="reuters":continue
    title=str(r.get("title") or "")
    t=dt.datetime.fromtimestamp(r["published"],KST).isoformat()
    dates.append(t)
    syms=[x.get("symbol","") for x in r.get("relatedSymbols",[]) if isinstance(x,dict)]
    item={"title":title,"time":t,"id":r.get("id"),"symbols":syms[:20]}
    if re.search(r"코스피|코스닥|한국 증시|국내 증시|서울 증시|KOSPI|KOSDAQ",title,re.I):
        if "15:30"<=t[11:16]<="17:15":direct.append(item)
        else:related.append(item)
    elif any(s.startswith("KRX:") for s in syms):related.append(item)
print("US_KR_CLOSE="+json.dumps({"count":len(rows),"oldest":min(dates,default=None),"newest":max(dates,default=None),"direct_close_count":len(direct),"direct_close":direct,"other_korea_count":len(related),"other_korea_titles":[x["title"] for x in related]},ensure_ascii=False),flush=True)
