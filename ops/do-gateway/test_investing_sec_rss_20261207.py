"""One-off read-only RSS availability/coverage check; no publication, AI, DB or scheduling."""
import json, re, html, datetime as dt
import urllib.request, urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path

rank=json.loads(Path("/var/lib/gaemigtp-news/kiwoom-us-top100-news.json").read_text(encoding="utf-8"))
rows=rank["items"]
symbols={r["symbol"].upper():r for r in rows}
if len(rows)!=100 or len(symbols)!=100 or sorted(r["rank"] for r in rows)!=list(range(1,101)):
    raise ValueError("incomplete_top100")
print("TOP100="+json.dumps({"count":len(symbols),"captured_at":rank["captured_at"]},ensure_ascii=False),flush=True)
url="https://kr.investing.com/rss/news_1064.rss"
try:
    req=urllib.request.Request(url,headers={"User-Agent":"ChartistMJ RSS reader test/1.0","Accept":"application/rss+xml, application/xml, text/xml, */*"})
    with urllib.request.urlopen(req,timeout=20) as resp:
        print("RSS_HTTP="+json.dumps({"status":resp.status,"content_type":resp.headers.get("Content-Type"),"last_modified":resp.headers.get("Last-Modified"),"etag_present":bool(resp.headers.get("ETag"))}),flush=True)
        raw=resp.read(2000000)
except urllib.error.HTTPError as exc:
    print("RSS_HTTP_ERROR="+str(exc.code),flush=True)
    raise SystemExit(0)
except Exception as exc:
    print("RSS_FETCH_ERROR="+type(exc).__name__,flush=True)
    raise SystemExit(0)
try:
    root=ET.fromstring(raw)
except ET.ParseError:
    print("RSS_INVALID_XML",flush=True)
    raise SystemExit(0)
items=root.findall(".//item")
def clean(s):
    return re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]*>"," ",s or ""))).strip()
def fields(item):
    return {c.tag.split("}")[-1]:clean("".join(c.itertext())) for c in item}
print("RSS_FIELDS="+json.dumps(sorted({k for item in items for k in fields(item)})),flush=True)
matched=[]
ticker_known=0
dates=[]
for item in items:
    f=fields(item)
    title=f.get("title","")
    desc=f.get("description","")+" "+f.get("summary","")
    ticker=set(re.findall(r"(?i)\b(?:NASDAQ|NYSE|NYSE\s+ARCA|AMEX|NYSEAMERICAN|OTC(?:ID|QX|QB)?):\s*([A-Z][A-Z0-9.-]{0,14})\b",title+" "+desc))
    ticker={t.upper() for t in ticker}
    if ticker: ticker_known+=1
    hit=ticker & symbols.keys()
    method="explicit_ticker"
    if not ticker:
        # Conservative fallback: full Korean/English name at the start of title.
        hit={sym for sym,r in symbols.items() if len(r.get("name",""))>=3 and title.startswith(r["name"]+",")}
        method="exact_title_prefix"
    if f.get("pubDate"): dates.append(f["pubDate"])
    if hit:
        matched.append({"symbols":sorted(hit),"method":method,"title":title,"pubDate":f.get("pubDate"),"link":f.get("link")})
print("RSS_REPORT="+json.dumps({"items":len(items),"explicit_ticker_items":ticker_known,"matched":len(matched),"unmatched":len(items)-len(matched),"dates":dates[:3],"description_count":sum(bool(fields(x).get("description")) for x in items),"title_count":sum(bool(fields(x).get("title")) for x in items)},ensure_ascii=False),flush=True)
for row in matched[:8]:
    print("MATCH="+json.dumps(row,ensure_ascii=False),flush=True)
print("READ_ONLY_COMPLETE",flush=True)
