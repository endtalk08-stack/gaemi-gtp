"""One-time read-only foreign crypto provider list probe; no publishing, no AI."""
import sys,json,time,datetime as dt,urllib.error
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_reuters_weekend import tv
now=time.time()
def stamp(x):return dt.datetime.fromtimestamp(x,dt.timezone(dt.timedelta(hours=9))).isoformat() if isinstance(x,(int,float)) else None
for names in [("cointelegraph",),("the-block","theblock"),("beincrypto","be-in-crypto")]:
    for name in names:
        try:
            rows=[r for r in tv("",{"provider":name,"lang":"en","paginate":"true","limit":50}).get("items",[]) if isinstance(r,dict)]
            rows.sort(key=lambda r:r.get("published") or 0,reverse=True)
            fresh=[r for r in rows if isinstance(r.get("published"),(int,float)) and now-86400<r["published"]<=now+300]
            print("CRYPTO_LIST="+json.dumps({"requested":name,"count":len(rows),"fresh24h":len(fresh),"titles":[{"provider":(r.get("provider") or {}).get("id"),"title":r.get("title"),"at":stamp(r.get("published"))} for r in fresh[:20]]},ensure_ascii=False),flush=True)
            if rows:break
        except Exception as e:print("CRYPTO_LIST="+json.dumps({"requested":name,"error":type(e).__name__}),flush=True)
