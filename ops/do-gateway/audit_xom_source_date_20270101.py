"""Read-only diagnostic for two specific XOM articles; no API, AI calls, or writes."""
import datetime as dt
import json
import sqlite3
from pathlib import Path

utc=dt.timezone.utc
targets=[dt.datetime(2027,1,1,11,31,36,tzinfo=utc).timestamp(),dt.datetime(2026,12,31,14,31,36,tzinfo=utc).timestamp()]
path=Path("/var/lib/gaemigtp-news/alpaca-private/pilot.sqlite3")
with sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=5) as db:
    db.execute("PRAGMA query_only=ON")
    for target in targets:
        rows=db.execute("SELECT id,created,recorded,analyzed_at,ticker,title,source_url,input,result,status FROM news WHERE created BETWEEN ? AND ? LIMIT 30",(target-1,target+1)).fetchall()
        for ident,created,recorded,analyzed,ticker,title,url,inp,res,status in rows:
            data=json.loads(inp or "{}")
            if ticker!="XOM" and "XOM" not in data.get("tickers",[]): continue
            out=json.loads(res or "{}")
            print("XOM_PROVENANCE="+json.dumps({"id":ident,"created":dt.datetime.fromtimestamp(created,utc).isoformat(),"recorded":dt.datetime.fromtimestamp(recorded,utc).isoformat(),"source_title":title,"source_url":url,"source_summary":data.get("summary","")[:1500],"source_body":data.get("body","")[:3600],"result_title":out.get("title"),"status":status},ensure_ascii=False),flush=True)
