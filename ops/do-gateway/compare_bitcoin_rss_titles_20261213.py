"""Read-only compare latest BTC-related headlines from three working public RSS feeds."""
import urllib.request, xml.etree.ElementTree as ET, json, re
from concurrent.futures import ThreadPoolExecutor
sources={"The Block":"https://www.theblock.co/rss.xml","Cointelegraph":"https://cointelegraph.com/rss/tag/bitcoin","Bitcoin Magazine":"https://bitcoinmagazine.com/feed"}
def fetch(pair):
    name,url=pair
    try:
        req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; gaemiGTP-news/1.0)","Accept":"application/rss+xml, application/xml, text/xml, */*"})
        with urllib.request.urlopen(req,timeout=20) as r: root=ET.fromstring(r.read(2000000))
        rows=[x for x in root.iter() if x.tag.rsplit("}",1)[-1] in ("item","entry")]
        def get(x,k): return next((y.text or "" for y in x if y.tag.rsplit("}",1)[-1].lower()==k),"")
        hits=[x for x in rows if re.search(r"\b(bitcoin|btc)\b",get(x,"title"),re.I) or name!="The Block"]
        return {"source":name,"total":len(rows),"matched":len(hits),"items":[{"title":get(x,"title"),"date":get(x,"pubdate") or get(x,"published"),"url":get(x,"link")} for x in hits[:10]]}
    except Exception as e: return {"source":name,"error":type(e).__name__+":"+str(e)[:150]}
with ThreadPoolExecutor(max_workers=3) as ex:
    for r in ex.map(fetch,sources.items()): print("TITLE_COMPARE="+json.dumps(r,ensure_ascii=False),flush=True)
