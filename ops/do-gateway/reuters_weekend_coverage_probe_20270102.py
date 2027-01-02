"""Read-only Reuters coverage audit: 4 list requests, at most 2 detail requests, no AI or R2/DB writes."""
import sys,json,sqlite3,time,datetime as dt,re,collections,urllib.error,os
from pathlib import Path
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_reuters_weekend as r
now=time.time()
def iso(n):
    try:return dt.datetime.fromtimestamp(float(n),dt.timezone(dt.timedelta(hours=9))).isoformat()
    except Exception:return None
def report(label,value):print(label+"="+json.dumps(value,ensure_ascii=False),flush=True)
def matches(title):return bool(re.search(r"이란|호르무즈|중동|유가|원유|\bIran\b|\bHormuz\b|\bOil\b|\bCrude\b",str(title),re.I))
with sqlite3.connect("file:"+str(r.DB)+"?mode=ro",uri=True,timeout=3) as db:
    db.execute("PRAGMA query_only=ON")
    report("DB_latest", [{"title":x[0],"status":x[1],"source_at":iso(x[2]),"stored_at":iso(x[3])} for x in db.execute("SELECT title,status,created,recorded FROM news ORDER BY recorded DESC LIMIT 8")])
    report("DB_recent",dict(db.execute("SELECT status,count(*) FROM news WHERE created>? GROUP BY status",(now-24*3600,))))
    report("DB_iran_24h",[{"title":x[0],"status":x[1],"source_at":iso(x[2])} for x in db.execute("SELECT title,status,created FROM news WHERE created>? ORDER BY created DESC",(now-24*3600,)) if matches(x[0])][:15])
variants=[("ko_us","ko","US"),("en_us","en","US"),("ko_all","ko",None),("en_all","en",None)]
found={}
for label,lang,country in variants:
    params={"provider":"reuters","lang":lang,"paginate":"true","limit":200}
    if country:params["market_country"]=country
    try:
        data=r.tv("",params);rows=data.get("items") or []
        rows=[x for x in rows if isinstance(x,dict) and (x.get("provider") or {}).get("id")=="reuters"]
        rows.sort(key=lambda x:x.get("published") or 0,reverse=True)
        recent=[x for x in rows if isinstance(x.get("published"),(int,float)) and now-6*3600<x["published"]<=now+300]
        hits=[x for x in rows if matches(x.get("title")) and isinstance(x.get("published"),(int,float)) and now-24*3600<x["published"]<=now+300]
        for x in hits:
            if x["published"]>now-6*3600:found.setdefault(x.get("id"),x)
        report(label,{"count":len(rows),"last":iso(rows[0].get("published")) if rows else None,"new6h":len(recent),"headlines":[{"title":x.get("title"),"at":iso(x.get("published"))} for x in rows[:5]],"matches24h":[{"id":x.get("id"),"title":x.get("title"),"at":iso(x.get("published"))} for x in hits[:12]]})
    except urllib.error.HTTPError as e:report(label,{"http":e.code})
    except Exception as e:report(label,{"error":type(e).__name__})
for x in list(found.values())[:2]:
    try:
        import urllib.parse
        detail=r.tv("/"+urllib.parse.quote(x["id"],safe=""))
        body=r.clean_body(detail.get("astDescription"))
        report("detail",{"id":x["id"],"title":x.get("title"),"at":iso(x.get("published")),"body_len":len(body),"classified":r.classify_reuters({"headline":x.get("title"),"body":body}),"symbol_count":len(r.symbols(x))})
    except Exception as e:report("detail_error",{"type":type(e).__name__})
