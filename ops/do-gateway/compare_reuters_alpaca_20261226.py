"""Read-only Reuters 30-stock list vs current Alpaca source titles, no AI or publishing."""
import datetime as dt,json,sys,re,urllib.parse,urllib.request,sqlite3,time
from pathlib import Path
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key
BASE="https://api.tradingviewapi.com/api"
KST=dt.timezone(dt.timedelta(hours=9)); now=time.time()
def get(path,params):
    req=urllib.request.Request(BASE+path+"?"+urllib.parse.urlencode(params),headers={"Authorization":"Bearer "+api_key(),"User-Agent":"gaemiGTP-news/1.0"})
    with urllib.request.urlopen(req,timeout=25) as r:return json.load(r)
def emit(label,obj):print(label+"="+json.dumps(obj,ensure_ascii=False),flush=True)
rank=(get("/leaderboard/stocks",{"tab":"large_cap","market_code":"america","count":30,"lang":"en"}).get("data") or {}).get("data") or []
symbols=list(dict.fromkeys(x.get("symbol") for x in rank if x.get("type")=="stock" and isinstance(x.get("symbol"),str)))[:30]
emit("TOP30",symbols)
if len(symbols)!=30:raise RuntimeError("ranking_incomplete")
data=get("/news",{"provider":"reuters","symbol":",".join(symbols),"lang":"en","paginate":"true","limit":200,"offset":0}).get("data") or {}
rows=data.get("items") or []
found={};all_matched=0
for x in rows:
    if (x.get("provider") or {}).get("id")!="reuters":continue
    syms=set(s.get("symbol") for s in x.get("relatedSymbols",[]) if isinstance(s,dict))
    match=[s for s in symbols if s in syms]
    if not match:continue
    nid=str(x.get("id") or "")
    if not nid or nid in found:continue
    found[nid]={"title":x.get("title"),"time":dt.datetime.fromtimestamp(x["published"],KST).isoformat(),"symbols":match,"published":x["published"],"id":nid}
recent=[{k:v for k,v in x.items() if k not in ("published","id")} for x in found.values() if now-86400<=x["published"]<=now+300]
emit("REUTERS_COUNTS",{"returned":len(rows),"match_all":len(found),"match_24h":len(recent),"total_available":data.get("total_available"),"has_more":data.get("has_more")})
emit("REUTERS_24H",recent)
p=Path("/var/lib/gaemigtp-news/alpaca-private/pilot.sqlite3")
with sqlite3.connect(p.as_uri()+"?mode=ro",uri=True) as db:
    db.execute("PRAGMA query_only=ON")
    rows=db.execute("SELECT title,ticker,created,status,input FROM news WHERE status='private_ready' AND created>=? ORDER BY created DESC",(now-86400,)).fetchall()
ticker_scope={s.split(":")[-1].replace("BRK.B","BRKB").replace("GOOG","GOOGL") for s in symbols}
out=[]
for title,ticker,created,status,inp in rows:
    try: related=json.loads(inp).get("tickers") or [ticker]
    except: related=[ticker]
    match=sorted(ticker_scope.intersection(related))
    if match:out.append({"title":title,"ticker":ticker,"symbols":match,"time":dt.datetime.fromtimestamp(created,KST).isoformat()})
emit("ALPACA_24H",out)
emit("NO_GENERATION_OR_WRITES",True)
