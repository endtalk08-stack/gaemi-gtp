"""One-off public feed availability check; no AI, publication or state writes."""
import urllib.request, urllib.error, xml.etree.ElementTree as ET, json, re, datetime as dt, email.utils, collections
from concurrent.futures import ThreadPoolExecutor
sources={
"The Block":"https://www.theblock.co/rss.xml",
"Cointelegraph BTC":"https://cointelegraph.com/rss/tag/bitcoin",
"Bitcoin Magazine":"https://bitcoinmagazine.com/feed",
"CryptoSlate BTC":"https://cryptoslate.com/news/bitcoin/feed/",
"CoinDesk Data":"https://data-api.coindesk.com/news/v1/article/list?lang=EN&categories=BTC&limit=10",
}
def check(pair):
    name,url=pair
    result={"name":name,"url":url}
    try:
        req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; gaemiGTP-news/1.0)","Accept":"application/rss+xml, application/xml, application/json, */*"})
        with urllib.request.urlopen(req,timeout=20) as r:
            raw=r.read(2000000)
            result["http"]=r.status
        if name=="CoinDesk Data":
            obj=json.loads(raw)
            rows=obj.get("Data") or []
            if not isinstance(rows,list): rows=[]
            result.update(count=len(rows),examples=[{"title":x.get("TITLE"),"date":x.get("PUBLISHED_ON"),"source":x.get("SOURCE_DATA",{}).get("NAME"),"body_chars":len(x.get("BODY") or "")} for x in rows[:3]],message=str(obj.get("Message") or "")[:150])
        else:
            root=ET.fromstring(raw)
            rows=[x for x in root.iter() if x.tag.rsplit("}",1)[-1] in ("item","entry")]
            def get(x,k):
                return next((y.text or "" for y in x if y.tag.rsplit("}",1)[-1].lower()==k),"")
            btc=[x for x in rows if re.search(r"\b(bitcoin|btc)\b",get(x,"title"),re.I)]
            result.update(count=len(rows),btc_title_count=len(btc),examples=[{"title":get(x,"title"),"date":get(x,"pubdate") or get(x,"published"),"description_chars":len(get(x,"description") or get(x,"summary"))} for x in (btc or rows)[:3]])
    except urllib.error.HTTPError as e:
        result.update(http=e.code,server=e.headers.get("Server"),retry_after=e.headers.get("Retry-After"))
    except Exception as e:
        result.update(error=type(e).__name__,detail=str(e)[:150])
    return result
with ThreadPoolExecutor(max_workers=5) as ex:
    for result in ex.map(check,sources.items()):
        print("SOURCE_CHECK="+json.dumps(result,ensure_ascii=False),flush=True)
print("NO_PRODUCTION_WRITE=1",flush=True)
