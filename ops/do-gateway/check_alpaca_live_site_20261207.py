"""Read-only end-to-end check of the deployed site against the private accepted IDs."""
import json,hashlib,sqlite3,urllib.request,time
from pathlib import Path
db=Path("/var/lib/gaemigtp-news/alpaca-private/pilot.sqlite3")
with sqlite3.connect(db.as_uri()+"?mode=ro",uri=True) as con:
    ids={"macro:"+hashlib.sha256(("alpaca:"+str(r[0])).encode()).hexdigest()[:16] for r in con.execute("SELECT id FROM news WHERE status='private_ready' AND created>?",(time.time()-86400,))}
req=urllib.request.Request("https://gaemigtp-main.pages.dev/news/macro/us",headers={"User-Agent":"gaemiGTP-verification/1.0","Accept":"application/json","Cache-Control":"no-cache"})
with urllib.request.urlopen(req,timeout=15) as res:
    data=json.load(res)
    print("LIVE_API_HTTP="+str(res.status),flush=True)
rows=data.get("items",[])
hits=[{"id":r.get("id"),"title":r.get("title"),"keyword":r.get("keyword"),"category":r.get("category"),"tickers":r.get("tickers")} for r in rows if r.get("id") in ids]
print("LIVE_API_RESULT="+json.dumps({"ok":data.get("ok"),"total":len(rows),"expected_alpaca":len(ids),"visible_alpaca":len(hits),"rows":hits},ensure_ascii=False),flush=True)
