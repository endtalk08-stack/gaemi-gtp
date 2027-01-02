"""Read-only CNBC provider and publisher feed check; maximum 2 TradingView list requests, no AI or writes."""
import sys,json,collections,datetime as dt,urllib.error,urllib.request,xml.etree.ElementTree as ET,email.utils
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_reuters_weekend import tv
now=dt.datetime.now(dt.timezone.utc)
def out(k,v):print(k+"="+json.dumps(v,ensure_ascii=False),flush=True)
for label,params in [("CNBC",{"provider":"cnbc","lang":"en","paginate":"true","limit":50}),("PROVIDERS",{"lang":"en","paginate":"true","limit":200})]:
    try:
        items=tv("",params).get("items",[])
        providers=dict(collections.Counter((r.get("provider") or {}).get("id") for r in items if isinstance(r,dict)))
        out(label,{"count":len(items),"providers":providers,"sample":[{"title":r.get("title"),"source":(r.get("provider") or {}).get("id"),"at":dt.datetime.fromtimestamp(r["published"],dt.timezone(dt.timedelta(hours=9))).isoformat()} for r in items[:5] if isinstance(r.get("published"),(int,float))] if label=="CNBC" else []})
    except urllib.error.HTTPError as e:out(label,{"http":e.code})
    except Exception as e:out(label,{"error":type(e).__name__})
for label,url in [("CNBC_TOP","https://www.cnbc.com/id/100003114/device/rss/rss.html"),("CNBC_MARKETS","https://www.cnbc.com/id/10001147/device/rss/rss.html")]:
    try:
        req=urllib.request.Request(url,headers={"User-Agent":"gaemiGTP-news/1.0"})
        with urllib.request.urlopen(req,timeout=12) as resp:root=ET.fromstring(resp.read());status=resp.status
        rows=[]
        for item in root.iter("item"):
            try:at=email.utils.parsedate_to_datetime(item.findtext("pubDate")).astimezone(dt.timezone.utc)
            except Exception:continue
            rows.append({"title":str(item.findtext("title") or "")[:180],"at":at.astimezone(dt.timezone(dt.timedelta(hours=9))).isoformat(),"fresh6h":0<=(now-at).total_seconds()<=21600})
        out(label,{"http":status,"count":len(rows),"fresh6h":sum(x["fresh6h"] for x in rows),"sample":rows[:5]})
    except urllib.error.HTTPError as e:out(label,{"http":e.code})
    except Exception as e:out(label,{"error":type(e).__name__})
