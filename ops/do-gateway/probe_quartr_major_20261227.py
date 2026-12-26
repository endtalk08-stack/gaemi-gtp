"""Read-only representative earnings call summary check: maximum 6 GETs."""
import sys,json,datetime as dt,urllib.parse,urllib.error
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_reuters_weekend import tv, clean_body
KST=dt.timezone(dt.timedelta(hours=9))
def out(tag,data):print(tag+"="+json.dumps(data,ensure_ascii=False),flush=True)
def safe(path="",params=None):
    try:return tv(path,params)
    except Exception as e:
        out("ERROR",{"path":path,"params":params,"error":type(e).__name__,"status":getattr(e,"code",None)})
        return {}
for symbol in ("NASDAQ:MU","NASDAQ:AVGO","NASDAQ:NVDA"):
    q={"symbol":symbol,"lang":"en","provider":"quartr","paginate":"true","limit":50}
    d=safe("",q);items=d.get("items") or []
    matches=[r for r in items if "summary_document_transcript" in str(r.get("id")) and (r.get("provider") or {}).get("id")=="quartr" and symbol in [s.get("symbol") for s in r.get("relatedSymbols",[]) if isinstance(s,dict)]]
    def brief(r):
        return {"id":r.get("id"),"title":r.get("title"),"time":dt.datetime.fromtimestamp(r["published"],KST).isoformat(),"path":r.get("storyPath")}
    out("STOCK",{"symbol":symbol,"count":len(items),"summary_count":len(matches),"latest":[brief(r) for r in matches[:3]]})
    if not matches:continue
    r=matches[0];ident=r["id"];data=safe("/"+urllib.parse.quote(ident,safe=""))
    if not data:continue
    body=clean_body(data.get("astDescription"))
    out("BODY",{"symbol":symbol,"id":ident,"title":data.get("title"),"body_chars":len(body),"body_preview":body[:850],"tags":data.get("tags"),"lang":data.get("language")})
out("DONE",{"no_ai_or_production_write":True})
