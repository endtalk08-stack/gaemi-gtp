"""Check the public Korean RSS endpoints using the existing news server; no changes."""
import urllib.request,urllib.error,xml.etree.ElementTree as ET,json,datetime as dt,email.utils,re
now=dt.datetime.now(dt.timezone.utc)
for url in ("https://kr.beincrypto.com/feed/","https://kr.beincrypto.com/label/breaking/feed/"):
 try:
    req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; gaemiGTP-news/1.0)","Accept":"application/rss+xml, application/xml, text/xml, */*"})
    with urllib.request.urlopen(req,timeout=15) as res:
        status=res.status;ctype=res.headers.get("Content-Type");raw=res.read(3000000)
    root=ET.fromstring(raw)
    rows=root.findall(".//item")
    def txt(item,name):return next((e.text or "" for e in item if e.tag.rsplit("}",1)[-1]==name),"")
    output=[]
    for item in rows:
        title=txt(item,"title");date=txt(item,"pubDate")
        try:fresh=(now-email.utils.parsedate_to_datetime(date)).total_seconds()<86400
        except Exception:fresh=False
        body=txt(item,"encoded") or txt(item,"description")
        output.append({"title":title,"date":date,"fresh24h":fresh,"body_len":len(re.sub("<[^>]+>","",body)),"link":bool(txt(item,"link"))})
    print("BEIN_RSS="+json.dumps({"url":url,"status":status,"type":ctype,"count":len(rows),"recent24h":sum(x["fresh24h"] for x in output),"latest":output[:8]},ensure_ascii=False),flush=True)
 except urllib.error.HTTPError as e:print("BEIN_RSS="+json.dumps({"url":url,"http":e.code}),flush=True)
 except Exception as e:print("BEIN_RSS="+json.dumps({"url":url,"error":type(e).__name__}),flush=True)
