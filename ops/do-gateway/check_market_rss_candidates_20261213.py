"""One-off RSS comparison for market-news candidates. No AI or state writes."""
import urllib.request,urllib.error,xml.etree.ElementTree as ET,json
from concurrent.futures import ThreadPoolExecutor
sources={
"Barchart equity":"https://www.barchart.com/news/rss/financials/equity",
"Barchart energy":"https://www.barchart.com/news/rss/commodities/energy",
"Barchart metals":"https://www.barchart.com/news/rss/commodities/metals",
"Barchart rates":"https://www.barchart.com/news/rss/financials/rates",
"Barchart FX":"https://www.barchart.com/news/rss/financials/fx",
"OilPrice":"https://oilprice.com/rss/main",
"S&P Global crude oil":"https://www.spglobal.com/content/spglobal/energy/us/en/rss/oil-crude.xml",
}
def check(pair):
    name,url=pair
    out={"source":name,"url":url}
    try:
        req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; gaemiGTP-news/1.0)","Accept":"application/rss+xml, application/xml, text/xml, */*"})
        with urllib.request.urlopen(req,timeout=20) as r:
            out.update(http=r.status,content_type=r.headers.get("Content-Type"))
            raw=r.read(2000000)
        root=ET.fromstring(raw)
        rows=[x for x in root.iter() if x.tag.rsplit("}",1)[-1] in ("item","entry")]
        def f(x,k):return next((y.text or "" for y in x if y.tag.rsplit("}",1)[-1].lower()==k),"")
        out.update(count=len(rows),articles=[{"title":f(x,"title"),"date":f(x,"pubdate") or f(x,"published") or f(x,"updated"),"summary_chars":len(f(x,"description") or f(x,"summary"))} for x in rows[:10]])
    except urllib.error.HTTPError as e:out.update(http=e.code)
    except Exception as e:out.update(error=type(e).__name__,detail=str(e)[:120])
    return out
with ThreadPoolExecutor(max_workers=5) as ex:
    for d in ex.map(check,sources.items()):print("MARKET_RSS="+json.dumps(d,ensure_ascii=False),flush=True)
print("NO_PRODUCTION_WRITE=1",flush=True)
