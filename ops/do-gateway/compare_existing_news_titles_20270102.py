"""Audit existing published news title provenance; read-only, no AI or provider request."""
import sys,sqlite3,json,re
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_alpaca_private as a,us_reuters_weekend as r
for label,path in [("Alpaca",a.ROOT/"pilot.sqlite3"),("Reuters",r.DB)]:
 try:
  db=sqlite3.connect("file:"+str(path)+"?mode=ro",uri=True)
  rows=db.execute("SELECT title,input,result,analyzed_at FROM news WHERE result IS NOT NULL AND status='private_ready' ORDER BY analyzed_at DESC LIMIT 8").fetchall()
  for title,raw,result,_ in rows:
   src=json.loads(raw or "{}");out=json.loads(result or "{}")
   source=src.get("headline") or src.get("title") or title
   shown=out.get("title")
   if isinstance(shown,str) and shown:
    norm=lambda t:re.sub(r"[\W_]+","",str(t)).casefold()
    print("TITLE_CHECK="+json.dumps({"provider":label,"source_title":source,"generated_title":shown,"same":norm(source)==norm(shown)},ensure_ascii=False),flush=True)
 except Exception as e:print("TITLE_CHECK="+json.dumps({"provider":label,"error":type(e).__name__}),flush=True)
