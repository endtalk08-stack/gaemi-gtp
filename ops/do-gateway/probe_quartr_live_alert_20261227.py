"""Read-only: existing API detail of two publicly listed Micron Q1 live alerts."""
import sys,json,datetime as dt,urllib.parse
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_reuters_weekend import tv
KST=dt.timezone(dt.timedelta(hours=9))
for ident in ("urn:live_audio:quartr.com:831833:0","urn:live_audio:quartr.com:760097:0"):
    try:
        d=tv("/"+urllib.parse.quote(ident,safe=""))
        info={"id":d.get("id"),"title":d.get("title"),"provider":d.get("provider"),"tags":d.get("tags"),"time":dt.datetime.fromtimestamp(d["published"],KST).isoformat(),"keys":sorted(d.keys())}
        print("LIVE="+json.dumps(info,ensure_ascii=False),flush=True)
    except Exception as e:
        print("ERROR="+json.dumps({"id":ident,"status":getattr(e,"code",None),"type":type(e).__name__}),flush=True)
