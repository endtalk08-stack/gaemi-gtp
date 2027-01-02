"""Read-only verification of flow-rule deployment from the recent private records."""
import datetime as dt
import hashlib
import json
import sqlite3
import sys
sys.path.insert(0, '/opt/gaemigtp-news/app')
from backend.us_alpaca_public_export import DB, build_feed, alpaca_category, paragraphs

now=dt.datetime.now(dt.timezone.utc)
feed=build_feed(DB,now)
public={r["id"]:r for r in feed["items"]}
with sqlite3.connect(DB.resolve().as_uri()+"?mode=ro",uri=True) as db:
    rows=db.execute("SELECT id,input,result,status FROM news WHERE created>=? AND created<=? AND result IS NOT NULL ORDER BY created DESC",(now.timestamp()-86400,now.timestamp()+300)).fetchall()
    for ident,inp,out,status in rows:
        raw,result=json.loads(inp),json.loads(out)
        title=result.get("title") or ""
        body="\n\n".join(paragraphs(result))
        rid=hashlib.sha256(("alpaca:"+str(ident)).encode()).hexdigest()[:16]
        category=alpaca_category(result,raw,title,body,result.get("keyword") or "")
        if result.get("category") in {"수급","정책","원자재"} or category in {"수급","정책","원자재"} or any(s in title for s in ("AIXTRON","실트로닉","정제동")):
            item=public.get(rid)
            print("FLOW_CHECK="+json.dumps({"id":rid,"title":title,"stored":result.get("category"),"corrected":category,"public":item and item["category"],"tickers":item and item["tickers"],"status":status},ensure_ascii=False))
            if category is None and item is not None: raise SystemExit("invalid flow exported")
            if item and item.get("main_category")!="종목": raise SystemExit("main category not independent")
print("FLOW_FEED_COUNT="+str(len(public)))
