"""Bounded read-only count of Alpaca news for trailing 24 hours; no publication."""
import os,json,datetime,urllib.request,urllib.parse,urllib.error,time
from pathlib import Path
def first(*names): return next((os.environ[n] for n in names if os.environ.get(n)),None)
key=first("APCA_API_KEY_ID","ALPACA_API_KEY_ID","ALPACA_API_KEY","ALPACA_KEY_ID","ALPACA_KEY")
secret=first("APCA_API_SECRET_KEY","ALPACA_API_SECRET_KEY","ALPACA_API_SECRET","ALPACA_SECRET_KEY","ALPACA_SECRET")
if not key or not secret: raise SystemExit("credentials_missing")
now=datetime.datetime.now(datetime.timezone.utc)
start=now-datetime.timedelta(hours=24)
top=set()
try:
    d=json.loads(Path("/var/lib/gaemigtp-news/kiwoom-us-top100-news.json").read_text())
    if d.get("source")=="kiwoom" and d.get("market")=="US":
        top={str(x["symbol"]).upper() for x in d["items"]}
except Exception: pass
print("COUNT_WINDOW="+json.dumps({"start":start.isoformat(),"end":now.isoformat(),"top_symbols":len(top)}),flush=True)
seen=set(); matched=set(); counts={}; hourly={}; token=None; complete=False; pages=0
for i in range(100):
    params={"limit":50,"start":start.isoformat(),"end":now.isoformat(),"sort":"desc","include_content":"false"}
    if token: params["page_token"]=token
    req=urllib.request.Request("https://data.alpaca.markets/v1beta1/news?"+urllib.parse.urlencode(params),headers={"APCA-API-KEY-ID":key,"APCA-API-SECRET-KEY":secret,"Accept":"application/json"})
    try:
        with urllib.request.urlopen(req,timeout=10) as res: d=json.load(res)
    except urllib.error.HTTPError as e:
        print("COUNT_HTTP_ERROR="+str(e.code),flush=True);break
    except Exception as e:
        print("COUNT_ERROR="+type(e).__name__,flush=True);break
    pages+=1
    for r in d.get("news",[]):
        ident=r.get("id") or (r.get("headline"),r.get("created_at"))
        if ident in seen: continue
        seen.add(ident)
        hour=str(r.get("created_at",""))[:13]
        hourly[hour]=hourly.get(hour,0)+1
        symbols=top.intersection(str(s).upper() for s in r.get("symbols",[]))
        if symbols:
            matched.add(ident)
            for s in symbols: counts[s]=counts.get(s,0)+1
    nxt=d.get("next_page_token")
    if not nxt: complete=True;break
    if nxt==token: break
    token=nxt
    if pages%10==0: print("COUNT_PROGRESS="+str(pages)+" pages "+str(len(seen))+" unique",flush=True)
print("DAILY_COUNT="+json.dumps({"total":len(seen),"top100_matches":len(matched) if top else None,"top100_symbols":len(top),"complete":complete,"pages":pages,"top_counts":sorted(counts.items(),key=lambda x:-x[1])[:15],"hourly":hourly}),flush=True)
