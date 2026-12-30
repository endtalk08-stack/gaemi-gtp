"""Read-only API probe: large-cap ranking and filtered Reuters lists. No detail, AI or publication."""
import sys,json,urllib.parse,urllib.request,urllib.error
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key
def get(path,params):
    url="https://api.tradingviewapi.com"+path+"?"+urllib.parse.urlencode(params)
    req=urllib.request.Request(url,headers={"Authorization":"Bearer "+api_key(),"User-Agent":"gaemiGTP-news/1.0"})
    with urllib.request.urlopen(req,timeout=25) as r:
        return json.load(r).get("data") or {}
def output(label,value):print(label+"="+json.dumps(value,ensure_ascii=False),flush=True)
rank=get("/api/leaderboard/stocks",{"tab":"large_cap","market_code":"america","count":30,"columnset":"overview","lang":"en"})
items=rank.get("data",[])
rows=[{"symbol":i.get("symbol"),"description":i.get("description"),"name":i.get("name"),"marketcap":i.get("marketcap"),"type":i.get("type"),"rank":i.get("rank")} for i in items]
output("RANK",{"rows":rows,"total":rank.get("totalCount")})
if len(rows)!=30 or any(not x["symbol"] for x in rows):raise RuntimeError("not_30")
params={"provider":"reuters","lang":"ko","market_country":"US","paginate":"true","limit":200}
for label,path,extra in [("TOP30","/api/news",{"symbol":",".join(x["symbol"] for x in rows)}),("INDEX","/api/news/index",{}),("ECONOMIC","/api/news/economic",{})]:
    try:
        d=get(path,{**params,**extra});rr=d.get("items") or []
        output(label,{"count":len(rr),"keys":list(d),"sample":[{"title":x.get("title"),"provider":(x.get("provider") or {}).get("id"),"symbols":[y.get("symbol") for y in x.get("relatedSymbols",[]) if isinstance(y,dict)]} for x in rr[:8] ]})
    except urllib.error.HTTPError as e:output(label,{"http":e.code})
