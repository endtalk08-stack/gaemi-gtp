"""One-time read-only market news sampling. No publication or stored data changes."""
import os,json,datetime,urllib.request,urllib.parse,urllib.error
def first(*names):
    return next((os.environ[n] for n in names if os.environ.get(n)),None)
key=first("APCA_API_KEY_ID","ALPACA_API_KEY_ID","ALPACA_API_KEY","ALPACA_KEY_ID","ALPACA_KEY")
secret=first("APCA_API_SECRET_KEY","ALPACA_API_SECRET_KEY","ALPACA_API_SECRET","ALPACA_SECRET_KEY","ALPACA_SECRET")
if not key or not secret:
    print("MARKET_TEST_BLOCKED=credentials_missing")
    raise SystemExit(2)
start=(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=3)).isoformat()
for label,symbols,limit in [("ALL","",30),("INDEX_ETF","SPY,QQQ,DIA,IWM",15),("SECTOR_ETF","SOXX,SMH,XLF,XLE,XLK",10),("MACRO_ETF","TLT,GLD,USO,UUP,IBIT",10)]:
    params={"limit":limit,"include_content":"true","sort":"desc","start":start}
    if symbols: params["symbols"]=symbols
    req=urllib.request.Request("https://data.alpaca.markets/v1beta1/news?"+urllib.parse.urlencode(params),headers={"APCA-API-KEY-ID":key,"APCA-API-SECRET-KEY":secret,"Accept":"application/json"})
    try:
        with urllib.request.urlopen(req,timeout=10) as res: data=json.load(res)
        rows=data.get("news",[])
        print("MARKET_SAMPLE="+json.dumps({"group":label,"count":len(rows),"more":bool(data.get("next_page_token")),"items":[{"headline":x.get("headline"),"source":x.get("source"),"created_at":x.get("created_at"),"symbols":x.get("symbols"),"summary_present":bool(x.get("summary")),"content_present":bool(x.get("content"))} for x in rows]},ensure_ascii=False),flush=True)
    except urllib.error.HTTPError as e:
        print("MARKET_HTTP_ERROR="+str(e.code)+" group="+label,flush=True)
        if e.code in (401,403,429): break
    except Exception as e: print("MARKET_QUERY_ERROR="+type(e).__name__+" group="+label,flush=True)
