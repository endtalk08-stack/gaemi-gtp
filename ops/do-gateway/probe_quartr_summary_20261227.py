"""Read-only: test current paid news API for Quartr earnings-call summaries.
At most 9 GETs; no AI calls, persistence, configuration, publication or trading.
"""
import sys,json,urllib.parse,urllib.error,collections,datetime as dt
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_reuters_weekend import tv, clean_body
KST=dt.timezone(dt.timedelta(hours=9))
def output(tag,data):
    print(tag+"="+json.dumps(data,ensure_ascii=False),flush=True)
def get(path="",params=None):
    try:return tv(path,params)
    except urllib.error.HTTPError as exc:
        output("HTTP",{"path":path,"params":params,"status":exc.code})
    except Exception as exc:
        output("ERROR",{"path":path,"params":params,"type":type(exc).__name__,"message":str(exc)[:150]})
    return {}
def when(v):
    try:return dt.datetime.fromtimestamp(v,KST).isoformat()
    except (ValueError,TypeError,OverflowError):return None
def brief(r):
    return {"id":r.get("id"),"title":r.get("title"),"time":when(r.get("published")),"provider":r.get("provider"),
            "symbols":[x.get("symbol") for x in r.get("relatedSymbols",[]) if isinstance(x,dict)],"path":r.get("storyPath")}
def is_quartr(r):
    p=r.get("provider") or {}
    return "quartr" in (str(p.get("id"))+" "+str(p.get("name"))+" "+str(r.get("id"))).lower()
def is_summary(r):
    return "summary_document_transcript" in str(r.get("id")) or "summary_document_transcript" in str(r.get("storyPath"))
rows={}
def listing(lang,country=None,provider="quartr",symbol=None):
    q={"lang":lang,"provider":provider,"paginate":"true","limit":100}
    if country:q["market_country"]=country
    if symbol:q["symbol"]=symbol
    data=get("",q);items=data.get("items",[])
    if not isinstance(items,list):items=[]
    pc=collections.Counter(str((r.get("provider") or {}).get("id")) for r in items if isinstance(r,dict))
    matched=[r for r in items if isinstance(r,dict) and is_quartr(r)]
    summaries=[r for r in matched if is_summary(r)]
    output("LIST",{"query":q,"count":len(items),"providers":dict(pc),"quartr_count":len(matched),"summaries":len(summaries),
      "sample":[brief(r) for r in summaries[:4]],"other_quartr":[brief(r) for r in matched if not is_summary(r)][:2]})
    for r in summaries:
        if r.get("id"):rows.setdefault(r["id"],r)
def detail(ident,lang=None):
    d=get("/"+urllib.parse.quote(ident,safe=""),{"lang":lang} if lang else None)
    if not d:return None
    body=clean_body(d.get("astDescription"))
    short=str(d.get("shortDescription") or "")
    output("DETAIL",{"requested_id":ident,"returned_id":d.get("id"),"title":d.get("title"),"provider":d.get("provider"),
       "body_chars":len(body),"body_head":body[:700],"short_chars":len(short),
       "keys":sorted(d.keys()),"lang":lang})
    return d
listing("en","US")
listing("ko")
listing("en")
# Known public TradingView Quartr earnings-summary article (Qnity Nov. 4).
known="urn:summary_document_transcript:quartr.com:4449001:0"
d=detail(known)
# If the list's provider filter name differs from the guessed ID, retry with confirmed provider.
pid=(d.get("provider") or {}).get("id") if d else None
if not rows and isinstance(pid,str) and pid and pid!="quartr":
    listing("en","US",pid)
if not rows:
    listing("en","US",pid or "quartr",symbol="NASDAQ:NVDA")
for ident in list(rows)[:2]:
    if ident!=known:detail(ident)
output("DONE",{"summary_ids_found":len(rows),"no_ai_or_production_write":True})
