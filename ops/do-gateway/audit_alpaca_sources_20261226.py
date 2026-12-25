"""Read-only supplier attribution for the Dec 24–25 KST Alpaca articles. No AI, no publication."""
import sqlite3, json, datetime as dt, collections, os, sys, urllib.parse, urllib.request
from pathlib import Path
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_stock_news_scope import ALPACA_NEWS_SYMBOLS
KST=dt.timezone(dt.timedelta(hours=9))
start=dt.datetime(2026,12,24,tzinfo=KST)
end=dt.datetime(2026,12,26,tzinfo=KST)
db=Path("/var/lib/gaemigtp-news/alpaca-private/pilot.sqlite3")
with sqlite3.connect(db.as_uri()+"?mode=ro",uri=True) as con:
    con.execute("PRAGMA query_only=ON")
    rows=con.execute("SELECT id,created,status,source_url,title,ticker FROM news WHERE created>=? AND created<? ORDER BY created",(start.timestamp(),end.timestamp())).fetchall()
def day(ts):return dt.datetime.fromtimestamp(ts,KST).date().isoformat()
def domain(url):return urllib.parse.urlparse(url or "").hostname or "no_url"
def emit(key,val):print(key+"="+json.dumps(val,ensure_ascii=False),flush=True)
ready={str(x[0]):x for x in rows if x[2]=="private_ready"}
emit("STORED_COUNTS",dict(collections.Counter(day(x[1])+"|"+str(x[2]) for x in rows)))
emit("READY_SOURCE_DOMAINS",dict(collections.Counter(day(x[1])+"|"+domain(x[3]) for x in ready.values())))
def first(*names):return next((os.environ[n] for n in names if os.environ.get(n)),None)
key=first("APCA_API_KEY_ID","ALPACA_API_KEY_ID","ALPACA_API_KEY","ALPACA_KEY_ID","ALPACA_KEY")
secret=first("APCA_API_SECRET_KEY","ALPACA_API_SECRET_KEY","ALPACA_API_SECRET","ALPACA_SECRET_KEY","ALPACA_SECRET")
found={};seen=set();pages=0;token=None
if key and secret and ready:
    try:
        while pages<12:
            q={"start":start.astimezone(dt.timezone.utc).isoformat(),"end":end.astimezone(dt.timezone.utc).isoformat(),"limit":50,"include_content":"false","sort":"desc","symbols":",".join(ALPACA_NEWS_SYMBOLS)}
            if token:q["page_token"]=token
            req=urllib.request.Request("https://data.alpaca.markets/v1beta1/news?"+urllib.parse.urlencode(q),headers={"APCA-API-KEY-ID":key,"APCA-API-SECRET-KEY":secret,"Accept":"application/json"})
            with urllib.request.urlopen(req,timeout=15) as response:data=json.load(response)
            pages+=1
            for a in data.get("news",[]):
                ident=str(a.get("id"))
                if ident in ready:found[ident]=a.get("source") or "source_missing"
            token=data.get("next_page_token")
            if not token or token in seen or len(found)==len(ready):break
            seen.add(token)
    except Exception as e:emit("API_ERROR",type(e).__name__)
emit("API_PAGES",pages)
emit("VERIFIED_PROVIDERS",dict(collections.Counter(day(ready[i][1])+"|"+source for i,source in found.items())))
emit("UNMATCHED_READY",dict(collections.Counter(day(x[1])+"|"+domain(x[3]) for i,x in ready.items() if i not in found)))
emit("TOTAL_READY",len(ready))
emit("VERIFIED_COUNT",len(found))
emit("SAMPLE",[{ "day":day(ready[i][1]),"title":ready[i][4],"provider":s,"domain":domain(ready[i][3])} for i,s in list(found.items())[:8]])
