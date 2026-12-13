"""Read-only three-request BTC news capability probe. No AI, publish, or state writes."""
import sys, json, urllib.request, urllib.parse, urllib.error, datetime as dt, collections
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key, read_state
key=api_key()
base="https://api.tradingviewapi.com/api/news"
def get(url,params=None):
    if params: url+="?"+urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers={"Authorization":"Bearer "+key,"User-Agent":"gaemiGTP-news/1.0"}),timeout=25) as r: return json.load(r)
    except urllib.error.HTTPError as e:
        print("TV_HTTP="+str(e.code),flush=True)
        return {}
def items(d):
    return (d.get("data") or {}).get("items") or []
def provider(r):
    p=r.get("provider") or {}
    return (p.get("id"),p.get("name"))
def brief(r):
    return {"id":r.get("id"),"title":r.get("title"),"published":r.get("published"),"provider":provider(r),"permission":r.get("permission"),"paywall":r.get("paywall")}
params={"symbol":"BITSTAMP:BTCUSD","lang":"en","paginate":"true","limit":100}
d=get(base,params)
rows=items(d)
kst=dt.timezone(dt.timedelta(hours=9))
dates=collections.Counter(dt.datetime.fromtimestamp(r["published"],kst).date().isoformat() for r in rows if isinstance(r.get("published"),(float,int)))
print("BTC_LIST="+json.dumps({"count":len(rows),"dates":dict(dates),"providers":[{"id":i,"name":n,"count":c} for (i,n),c in collections.Counter(provider(r) for r in rows).most_common()],"examples":[brief(r) for r in rows[:8]],"data_fields":list((d.get("data") or {}).keys())},ensure_ascii=False),flush=True)
chosen=next((r for r in rows if "the block" in str(provider(r)[1]).lower()),None) or next((r for r in rows if "coindesk" in str(provider(r)[1]).lower()),None) or next((r for r in rows if provider(r)[0]),None)
if chosen:
    pid=provider(chosen)[0]
    filtered=items(get(base,{**params,"provider":pid,"limit":20}))
    print("BTC_PROVIDER_FILTER="+json.dumps({"requested":pid,"count":len(filtered),"providers":[{"id":i,"name":n,"count":c} for (i,n),c in collections.Counter(provider(r) for r in filtered).most_common()],"examples":[brief(r) for r in filtered[:3]]},ensure_ascii=False),flush=True)
    target=next((r for r in filtered if provider(r)[0]==pid and not r.get("paywall") and r.get("permission") not in ("headline",)),None)
    if target:
        detail=get(base+"/"+urllib.parse.quote(str(target["id"]),safe=""),{"lang":"en"})
        v=detail.get("data") or {}
        def sizes(x,depth=0):
            if depth>2 or not isinstance(x,dict): return {}
            return {k:(len(z) if isinstance(z,(str,list)) else sizes(z,depth+1) if isinstance(z,dict) else z if k in ("permission","paywall","success") else type(z).__name__) for k,z in x.items()}
        print("BTC_DETAIL="+json.dumps({"id":target["id"],"provider":pid,"fields":sizes(v),"success":detail.get("success")},ensure_ascii=False),flush=True)
print("NO_PRODUCTION_WRITE=1",flush=True)
