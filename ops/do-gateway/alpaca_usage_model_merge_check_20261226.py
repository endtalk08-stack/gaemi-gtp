"""Read-only Alpaca model usage for historical KST days; no AI or writes."""
import sys,sqlite3,datetime as dt,json
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_alpaca_private as p
KST=dt.timezone(dt.timedelta(hours=9))
db=sqlite3.connect("file:"+str(p.ROOT/"pilot.sqlite3")+"?mode=ro",uri=True)
for day in (23,24,25,26):
    start=dt.datetime(2026,12,day,tzinfo=KST).timestamp()
    end=start+86400
    n,res,act,charged=db.execute("SELECT count(*),coalesce(sum(reserved),0),coalesce(sum(actual),0),coalesce(sum("+p.CHARGED_TOKENS+"),0) FROM usage WHERE at>=? AND at<?",(start,end)).fetchone()
    print("ALPACA_DAY_USAGE="+json.dumps({"day":day,"calls":n,"actual":act,"charged":charged,"reserved":res,"mixed_reuters":day==26}),flush=True)
db.close()
