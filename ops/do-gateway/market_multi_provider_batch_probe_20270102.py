"""Read-only combined news list verification. Exactly two provider-list requests, no article detail/AI/writes."""
import sys,json,time,datetime as dt,collections,re,urllib.error
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_reuters_weekend import tv
now=time.time()
def stamp(x):return dt.datetime.fromtimestamp(x,dt.timezone(dt.timedelta(hours=9))).isoformat() if isinstance(x,(int,float)) else None
patterns=re.compile(r"비트코인|\bbitcoin\b|\bbtc\b",re.I)
for lang in ("ko","en"):
    try:
        rows=tv("",{"provider":"reuters,dow-jones,cointelegraph,benzinga,bloomingbit","lang":lang,"paginate":"true","limit":200}).get("items",[])
        rows=[x for x in rows if isinstance(x,dict)]; fresh=[x for x in rows if isinstance(x.get("published"),(int,float)) and now-21600<x["published"]<=now+300]
        p=lambda x:(x.get("provider") or {}).get("id")
        providers=collections.Counter(p(x) for x in rows);recent=collections.Counter(p(x) for x in fresh)
        btc=[{"provider":p(x),"title":x.get("title"),"at":stamp(x.get("published"))} for x in fresh if patterns.search(str(x.get("title")))]
        print("BATCH_"+lang+"="+json.dumps({"count":len(rows),"providers":providers,"recent6h":recent,"btc6h_count":len(btc),"btc6h_examples":btc[:5]},ensure_ascii=False),flush=True)
    except urllib.error.HTTPError as e:print("BATCH_"+lang+"="+json.dumps({"http":e.code}),flush=True)
    except Exception as e:print("BATCH_"+lang+"="+json.dumps({"error":type(e).__name__}),flush=True)
