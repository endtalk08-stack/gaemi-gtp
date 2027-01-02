"""Read-only verification of existing InvestingLive RSS endpoint from actual news worker."""
import urllib.request,urllib.error,xml.etree.ElementTree as ET,datetime as dt,email.utils,json
url="https://investinglive.com/feed";kst=dt.timezone(dt.timedelta(hours=9));now=dt.datetime.now(kst)
try:
    req=urllib.request.Request(url,headers={"User-Agent":"gaemiGTP-investinglive-market-ai-test/1.0","Accept":"application/rss+xml, application/xml, text/xml, */*"})
    with urllib.request.urlopen(req,timeout=15) as resp:raw=resp.read();status=resp.status
    rows=[]
    for item in ET.fromstring(raw).iter("item"):
        try:at=email.utils.parsedate_to_datetime(item.findtext("pubDate")).astimezone(kst)
        except Exception:continue
        rows.append({"title":str(item.findtext("title") or "")[:180],"at":at.isoformat(),"fresh6h":0<=(now-at).total_seconds()<=21600,"url_exists":bool(item.findtext("link"))})
    rows.sort(key=lambda x:x["at"],reverse=True)
    print("INVESTINGLIVE="+json.dumps({"http":status,"count":len(rows),"new6h":sum(x["fresh6h"] for x in rows),"sample":rows[:8]},ensure_ascii=False),flush=True)
except urllib.error.HTTPError as e:print("INVESTINGLIVE="+json.dumps({"http":e.code}),flush=True)
except Exception as e:print("INVESTINGLIVE="+json.dumps({"error":type(e).__name__}),flush=True)
