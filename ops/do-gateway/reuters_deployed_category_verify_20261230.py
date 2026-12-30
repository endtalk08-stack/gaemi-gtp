"""Verify deployed Reuters category rules with the stored December 29 records, read-only."""
import sqlite3,json,datetime as dt,sys,hashlib
from pathlib import Path
from collections import Counter
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_reuters_weekend as r
data=Path(r.__file__).read_bytes()
blob=hashlib.sha1(("blob %d\0"%len(data)).encode()+data).hexdigest()
db=sqlite3.connect(Path("/var/lib/gaemigtp-news/alpaca-private/reuters.sqlite3").as_uri()+"?mode=ro",uri=True)
db.execute("PRAGMA query_only=ON")
kst=dt.timezone(dt.timedelta(hours=9));start=dt.datetime(2026,12,29,tzinfo=kst).timestamp();end=start+86400
rows=[]
for title,raw,out,status in db.execute("SELECT title,input,result,status FROM news WHERE recorded>=? AND recorded<?",(start,end)):
 if not out:
  rows.append({"title":title,"before":status,"after":status,"text_unchanged":True});continue
 inp,x=json.loads(raw or "{}"),json.loads(out)
 old=[x.get("title"),x.get("keyword"),x.get("lines")]
 new=r.classify_generated(x,inp)
 rows.append({"title":title,"before":status,"after":new,"category":[x.get("main_category"),x.get("category")],"text_unchanged":old==[x.get("title"),x.get("keyword"),x.get("lines")]})
print("RESULT="+json.dumps({"blob":blob,"total":len(rows),"counts":dict(Counter(x["before"]+"->"+x["after"] for x in rows)),"all_text_unchanged":all(x["text_unchanged"] for x in rows),"review":[x for x in rows if x["after"]=="needs_classification"],"categories":[x for x in rows if x["after"]=="private_ready"]},ensure_ascii=False),flush=True)
