"""Read-only inspection of stored generated articles rejected on classification."""
import sqlite3,json,datetime as dt
from pathlib import Path
from collections import Counter
root=Path("/var/lib/gaemigtp-news/alpaca-private")
db=sqlite3.connect((root/"reuters.sqlite3").as_uri()+"?mode=ro",uri=True)
db.execute("PRAGMA query_only=ON")
kst=dt.timezone(dt.timedelta(hours=9))
rows=[]
for title,out,analyzed in db.execute("SELECT title,result,analyzed_at FROM news WHERE status='rejected' AND result IS NOT NULL"):
    x=json.loads(out)
    if x.get("publish") is not True:continue
    lines=x.get("lines")
    complete=bool(str(x.get("title") or "").strip() and str(x.get("keyword") or "").strip() and isinstance(lines,list) and lines and all(isinstance(v,str) and v.strip() for v in lines))
    tags={k:v for k,v in x.items() if k not in {"title","lines","summary","body","keyword","company_profiles","id","publish","usage"}}
    rows.append({"title":title,"ai_title":x.get("title"),"keyword":x.get("keyword"),"day":dt.datetime.fromtimestamp(analyzed,kst).date().isoformat(),"complete":complete,"tags":tags})
print("RESULT="+json.dumps({"total":len(rows),"complete":sum(r["complete"] for r in rows),"results":rows},ensure_ascii=False),flush=True)
