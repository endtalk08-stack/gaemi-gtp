"""Read-only source evidence and saved market metadata, no new API or AI calls."""
import sys,sqlite3,json,re,time
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_reuters_weekend import DB
con=sqlite3.connect("file:"+str(DB)+"?mode=ro",uri=True)
for ident,title,inp,out,created in con.execute("SELECT id,title,input,result,created FROM news WHERE status='private_ready' AND created>? ORDER BY created DESC",(time.time()-86400,)):
    a=json.loads(inp or "{}");b=json.loads(out or "{}");body=a.get("body","")
    sentences=re.split(r"(?<=[.!?。])\s+|\n+",body)
    evidence=[s[:300] for s in sentences if re.search(r"유가|원유|WTI|브렌트|oil price|crude oil|oil futures|금값|달러|국채|비트코인",s,re.I)]
    print("SOURCE_MARKETS="+json.dumps({"id":ident,"title":title,"markets":b.get("markets"),"source_body_len":len(body),"evidence":evidence[:6]},ensure_ascii=False),flush=True)
