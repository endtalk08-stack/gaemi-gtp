"""One-off diagnostic: public RSS metadata and TOP100 matching, no news storage or scheduling."""
import json, re, html, sys, datetime as dt
import urllib.request, urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_earnings_names import KO as earnings_names
from backend.us_analyst_names import KO as analyst_names
rank=json.loads(Path("/var/lib/gaemigtp-news/kiwoom-us-top100-news.json").read_text(encoding="utf-8"))
rows=rank["items"]
symbols={r["symbol"].upper():r for r in rows}
if len(rows)!=100 or len(symbols)!=100 or sorted(r["rank"] for r in rows)!=list(range(1,101)):
    raise ValueError("incomplete_top100")
print("TOP100="+json.dumps({"count":len(symbols),"captured_at":rank["captured_at"]}),flush=True)
url="https://kr.investing.com/rss/news_25.rss"
try:
    req=urllib.request.Request(url,headers={"User-Agent":"ChartistMJ RSS reader test/1.0","Accept":"application/rss+xml, application/xml, text/xml, */*"})
    with urllib.request.urlopen(req,timeout=20) as resp:
        print("RSS_HTTP="+json.dumps({"status":resp.status,"content_type":resp.headers.get("Content-Type"),"last_modified":resp.headers.get("Last-Modified")}),flush=True)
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
aliases={}
for sym,r in symbols.items():
    for name in (r.get("name"),earnings_names.get(sym),analyst_names.get(sym)):
        if name and len(name)>=3 and re.search(r"[가-힣]",name):
            key=re.sub(r"\s+","",name)
            aliases.setdefault(key,set()).add(sym)
matched=[]
dates=[]
for item in items:
    f=fields(item)
    title=f.get("title","")
    text=title+" "+f.get("description","")
    explicit={x.upper() for x in re.findall(r"(?i)\b(?:NASDAQ|NYSE|AMEX):\s*([A-Z][A-Z0-9.-]{0,14})\b",text)}
    compact=re.sub(r"\s+","",title)
    candidates=set()
    for name,syms in aliases.items():
        if name in compact:
            candidates.update(syms)
    hit=(explicit & symbols.keys()) if explicit else candidates
    if f.get("pubDate"): dates.append(f["pubDate"])
    # Titles are public headline metadata; limit examples to short excerpts for manual validation.
    if hit:
        matched.append({"symbols":sorted(hit),"method":"explicit" if explicit else "name_candidate","title_excerpt":title[:65],"pubDate":f.get("pubDate")})
print("RSS_REPORT="+json.dumps({"items":len(items),"matched_candidates":len(matched),"unmatched":len(items)-len(matched),"fields":sorted({k for x in items for k in fields(x)}),"dates":dates,"description_count":sum(bool(fields(x).get("description")) for x in items)},ensure_ascii=False),flush=True)
for row in matched[:5]:
    print("MATCH="+json.dumps(row,ensure_ascii=False),flush=True)
for item in items[:5]:
    f=fields(item)
    print("SAMPLE="+json.dumps({"title_excerpt":f.get("title","")[:65],"pubDate":f.get("pubDate")},ensure_ascii=False),flush=True)
print("READ_ONLY_COMPLETE",flush=True)
