"""Read-only diagnostic: use already configured TV Data API key.
No order, news generation, production writes, or quota/plan changes; max three requests.
Log only response schema, counts and a small classification sample; never credentials.
"""
import sys, json, urllib.request, urllib.error, urllib.parse
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key
key=api_key()
if not key:
    print("TV_CLASSIFICATION_STOP=missing_existing_key")
    sys.exit(0)
base="https://api.tradingviewapi.com"
headers={"Authorization":"Bearer "+key,"User-Agent":"gaemiGTP-news/1.0","Content-Type":"application/json"}
def request(path,payload=None):
    req=urllib.request.Request(base+path,headers=headers,data=None if payload is None else json.dumps(payload).encode(),method="GET" if payload is None else "POST")
    try:
        with urllib.request.urlopen(req,timeout=25) as resp:
            return json.loads(resp.read(5_000_000)),resp.status
    except urllib.error.HTTPError as e:
        return {"error_status":e.code},e.code
    except Exception as e:
        return {"error_type":type(e).__name__},0
def safe_summary(x):
    if not isinstance(x,dict): return {"type":type(x).__name__}
    out={"keys":list(x)}
    for k in ("total","totalCount","total_count","count","columns","fields"):
        if k in x: out[k]=x[k]
    for k in ("data","items","results","rows"):
        v=x.get(k)
        if isinstance(v,dict):
            out[k]=safe_summary(v)
        elif isinstance(v,list):
            out[k]={"returned":len(v),"sample":v[:8]}
    if x.get("error_status") is not None:out["error_status"]=x["error_status"]
    return out
for market in ("america","korea"):
    payload={"market":market,"lang":"ko","range":[0,8],"fields":["ticker-view","name","description","sector","sector.tr","industry","industry.tr","type","market_cap_basic"],"sort":{"sortBy":"market_cap_basic","sortOrder":"desc"}}
    x,status=request("/api/screener/scan",payload)
    print("TV_CLASSIFICATION_SAMPLE="+json.dumps({"market":market,"status":status,"result":safe_summary(x)},ensure_ascii=False, separators=(",",":")),flush=True)
    if status in (401,402,403,429):break
else:
    x,status=request("/api/screener/filter-options?asset_type=stock&lang=ko&id=sector,industry")
    def shape(z,depth=0):
        if isinstance(z,dict):
            return {k:shape(v,depth+1) for k,v in list(z.items())[:12]}
        if isinstance(z,list):
            return {"count":len(z),"sample":z[:3]} if depth<6 else {"count":len(z)}
        return z if isinstance(z,(str,int,bool)) and (not isinstance(z,str) or len(z)<100) else type(z).__name__
    print("TV_CLASSIFICATION_ENUM_SAMPLE="+json.dumps({"status":status,"shape":shape(x)},ensure_ascii=False,separators=(",",":")),flush=True)
