"""One-time direct source-list report for the three non-Korean top providers."""
import sys,json,time,datetime as dt
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_reuters_weekend import tv
now=time.time()
for name in ("reuters","globenewswire","beincrypto"):
    try:
        rows=[r for r in tv("",{"provider":name,"lang":"ko","paginate":"true","limit":100}).get("items",[]) if isinstance(r,dict) and (r.get("provider") or {}).get("id")==name]
        rows.sort(key=lambda r:r.get("published") or 0,reverse=True)
        recent=[r for r in rows if isinstance(r.get("published"),(int,float)) and now-86400 <= r["published"] <= now+300]
        stamp=lambda t:dt.datetime.fromtimestamp(t,dt.timezone(dt.timedelta(hours=9))).strftime("%m-%d %H:%M")
        print("TOPFOREIGN="+json.dumps({"provider":name,"total":len(rows),"recent24h":len(recent),"latest":[{"title":r.get("title"),"time":stamp(r["published"])} for r in (recent or rows)[:15]]},ensure_ascii=False),flush=True)
    except Exception as e:print("TOPFOREIGN="+json.dumps({"provider":name,"error":type(e).__name__}),flush=True)
