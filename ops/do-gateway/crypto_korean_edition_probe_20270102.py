"""Read only: Korean edition API list plus current The Block RSS."""
import sys,json,time,datetime as dt,urllib.request,xml.etree.ElementTree as ET,email.utils
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_reuters_weekend import tv
now=time.time()
def stamp(x):return dt.datetime.fromtimestamp(x,dt.timezone(dt.timedelta(hours=9))).isoformat() if isinstance(x,(int,float)) else None
try:
    rows=[r for r in tv("",{"provider":"beincrypto","lang":"ko","paginate":"true","limit":50}).get("items",[]) if isinstance(r,dict)]
    fresh=[r for r in rows if isinstance(r.get("published"),(int,float)) and now-86400<r["published"]<=now+300]
    print("KOREAN_BEIN="+json.dumps({"count":len(rows),"fresh24h":len(fresh),"titles":[{"title":r.get("title"),"at":stamp(r.get("published"))} for r in fresh[:20]]},ensure_ascii=False),flush=True)
except Exception as e:print("KOREAN_BEIN="+json.dumps({"error":type(e).__name__}),flush=True)
try:
    req=urllib.request.Request("https://www.theblock.co/rss.xml",headers={"User-Agent":"Mozilla/5.0 (compatible; gaemiGTP-news/1.0)","Accept":"application/rss+xml, application/xml"})
    with urllib.request.urlopen(req,timeout=15) as res:root=ET.fromstring(res.read(2000000))
    rows=root.findall(".//item")
    def get(r,k):return r.findtext(k) or ""
    fresh=[]
    for r in rows:
        try:t=email.utils.parsedate_to_datetime(get(r,"pubDate")).timestamp()
        except Exception:continue
        if now-86400<t<=now+300:fresh.append({"title":get(r,"title"),"at":stamp(t)})
    print("THEBLOCK_RSS="+json.dumps({"count":len(rows),"fresh24h":len(fresh),"titles":fresh[:20],"latest":[{"title":get(r,"title"),"date":get(r,"pubDate")} for r in rows[:3]]},ensure_ascii=False),flush=True)
except Exception as e:print("THEBLOCK_RSS="+json.dumps({"error":type(e).__name__}),flush=True)
