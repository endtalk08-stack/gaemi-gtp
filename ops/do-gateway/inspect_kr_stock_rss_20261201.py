"""Read-only RSS comparison; no uploads or service actions."""
import hashlib,json,subprocess,urllib.request,urllib.parse,xml.etree.ElementTree as ET
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
base="https://news.google.com/rss/search?"
queries={
 "stock":'(코스피 OR 코스닥 OR 증시 OR 주식시장 OR 주가 OR 나스닥 OR 뉴욕증시 OR "S&P 500" OR 증권) when:1d',
 "macro":'(연준 OR 기준금리 OR 소비자물가지수 OR 고용지표 OR 달러환율 OR 국채금리) when:1d',
}
def inspect(pair):
 name,q=pair
 url=base+urllib.parse.urlencode({"q":q,"hl":"ko","gl":"KR","ceid":"KR:ko"})
 try:
  req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; gaemiGTP-news/1.0)"})
  with urllib.request.urlopen(req,timeout=20) as r:
   status=r.status;raw=r.read(3000000)
  root=ET.fromstring(raw)
  items=root.findall("./channel/item")
  return {"feed":name,"status":status,"count":len(items),"sample":[{"title":i.findtext("title"),"date":i.findtext("pubDate")} for i in items[:25]]}
 except Exception as e:return {"feed":name,"error":type(e).__name__,"detail":str(e)[:180]}
p=Path("/opt/gaemigtp-news/app/backend/kr_headlines.py")
raw=p.read_bytes()
print("SOURCE_SHA="+hashlib.sha1(b"blob "+str(len(raw)).encode()+bytes([0])+raw).hexdigest(),flush=True)
for unit in ("gaemigtp-kr-headlines.timer","gaemigtp-kr-headlines.service"):
 r=subprocess.run(["systemctl","show",unit,"--property=ActiveState,SubState,Result"],capture_output=True,text=True,timeout=10)
 print("UNIT="+json.dumps({"unit":unit,"state":r.stdout.splitlines()}),flush=True)
with ThreadPoolExecutor(max_workers=2) as pool:
 for result in pool.map(inspect,queries.items()):print("RSS_TEST="+json.dumps(result,ensure_ascii=False),flush=True)
