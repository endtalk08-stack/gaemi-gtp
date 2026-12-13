"""One read-only RSS request; no AI or publication."""
import urllib.request, urllib.error, xml.etree.ElementTree as ET, json
url="https://www.coindesk.com/arc/outboundfeeds/rss/"
req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; gaemiGTP-news/1.0)","Accept":"application/rss+xml, application/xml, text/xml, */*"})
try:
    with urllib.request.urlopen(req,timeout=25) as r:
        data=r.read(2000000)
        root=ET.fromstring(data)
        rows=[e for e in root.iter() if e.tag.rsplit("}",1)[-1]=="item"]
        print("RSS_CHECK="+json.dumps({"status":r.status,"items":len(rows),"latest":[{"title":x.findtext("title"),"pubDate":x.findtext("pubDate")} for x in rows[:3]]},ensure_ascii=False),flush=True)
except urllib.error.HTTPError as e:
    print("RSS_CHECK="+json.dumps({"status":e.code,"headers":{k:v for k,v in e.headers.items() if k.lower() in ("retry-after","server","content-type","cf-mitigated","x-ratelimit-limit","x-ratelimit-remaining")},"body":e.read(400).decode("utf-8","replace")},ensure_ascii=False),flush=True)
except Exception as e:
    print("RSS_CHECK_ERROR="+type(e).__name__+":"+str(e)[:150],flush=True)
