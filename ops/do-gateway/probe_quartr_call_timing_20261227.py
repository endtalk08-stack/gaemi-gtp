"""Read-only comparison of call-start alerts and transcript-summary timestamps, no AI or writes."""
import sys,json,datetime as dt,urllib.parse
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_reuters_weekend import tv
KST=dt.timezone(dt.timedelta(hours=9))
def out(tag,data):print(tag+"="+json.dumps(data,ensure_ascii=False),flush=True)
def safe(path="",params=None):
    try:return tv(path,params)
    except Exception as e:out("ERROR",{"path":path,"params":params,"type":type(e).__name__,"http":getattr(e,"code",None)});return {}
def when(value):
    try:return dt.datetime.fromtimestamp(value,KST).isoformat()
    except Exception:return None
def brief(r):return {"id":r.get("id"),"title":r.get("title"),"time":when(r.get("published")),"url":r.get("storyPath")}
def links(ast):
    if isinstance(ast,list):return [v for n in ast for v in links(n)]
    if not isinstance(ast,dict):return []
    typ=ast.get("type")
    if typ in ("a","link","reference") or "href" in ast:return [{k:v for k,v in ast.items() if k not in ("body",)}]
    return links(ast.get("children",[]))
for symbol,range_ in [("NASDAQ:MU",("2026-12-17","2026-12-19")),("NASDAQ:AVGO",("2026-12-09","2026-12-12"))]:
    data=safe("",{"symbol":symbol,"lang":"en","provider":"quartr","paginate":"true","limit":100})
    rows=[r for r in data.get("items",[]) if (r.get("provider") or {}).get("id")=="quartr" and range_[0]<=(when(r.get("published")) or "")[:10]<=range_[1]]
    out("WINDOW",{"symbol":symbol,"rows":[brief(r) for r in rows]})
    for row in [r for r in rows if "summary_document_transcript" in str(r.get("id") or "")][:4]:
        d=safe("/"+urllib.parse.quote(row["id"],safe=""))
        if d:out("SUMMARY_META",{"symbol":symbol,"id":row["id"],"time":when(d.get("published")),"title":d.get("title"),"tags":d.get("tags"),"source_links":links(d.get("astDescription"))})
out("DONE",{"no_ai_or_production_write":True})
