"""Read-only inspect actual post-resume classification-review headlines."""
import sqlite3,json,datetime as dt
from pathlib import Path
db=sqlite3.connect(Path("/var/lib/gaemigtp-news/alpaca-private/reuters.sqlite3").as_uri()+"?mode=ro",uri=True)
db.execute("PRAGMA query_only=ON")
start=dt.datetime(2026,12,30,13,29,57,tzinfo=dt.timezone.utc).timestamp()
out=[]
for title,raw,recorded in db.execute("SELECT title,input,recorded FROM news WHERE status='needs_classification' AND recorded>=? ORDER BY recorded",(start,)):
    x=json.loads(raw or "{}")
    out.append({"title":title,"tickers":x.get("tickers",[]),"provider_tickers":x.get("provider_tickers",[]),"lead":(x.get("body") or "").split("\n\n")[0][:200]})
print("RESULT="+json.dumps(out,ensure_ascii=False),flush=True)
