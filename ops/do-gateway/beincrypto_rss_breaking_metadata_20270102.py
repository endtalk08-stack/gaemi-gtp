"""Check whether entries in the permitted regular Korean RSS carry an explicit breaking-news label."""
import urllib.request,xml.etree.ElementTree as ET,json
url="https://kr.beincrypto.com/feed/"
req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; gaemiGTP-news/1.0)","Accept":"application/rss+xml, application/xml, text/xml"})
with urllib.request.urlopen(req,timeout=15) as res:root=ET.fromstring(res.read(3000000))
for item in root.findall(".//item"):
 tags=[{"name":x.tag,"value":(x.text or "").strip()[:100],"attrs":x.attrib} for x in item if x.tag.rsplit("}",1)[-1] in ("category","tag","label","type")]
 print("BEIN_LABEL="+json.dumps({"title":item.findtext("title"),"tags":tags,"metadata_fields":[x.tag for x in item]},ensure_ascii=False),flush=True)
