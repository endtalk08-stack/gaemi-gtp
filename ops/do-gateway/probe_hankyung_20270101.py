"""One-shot read-only Hankyung coverage probe; no DB, R2, AI or publish writes."""
import sys, json, time, re, datetime as dt, urllib.parse
from collections import Counter
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_reuters_weekend import tv, clean_body
BASE={"provider":"hankyung","lang":"ko","paginate":"true","limit":200}
now=time.time()
def ts(x):
    try:
        if isinstance(x,(float,int)):return x/1000 if x>1e12 else x
        return dt.datetime.fromisoformat(str(x).replace("Z","+00:00")).timestamp()
    except Exception:return 0
def rowinfo(r):
    return {"id":r.get("id"),"title":r.get("title"),"published":r.get("published"),"symbols":[s.get("symbol") for s in (r.get("relatedSymbols") or []) if isinstance(s,dict)],"provider":(r.get("provider") or {}).get("id")}
results={}
for label,params in [("all",BASE),("kr",{**BASE,"market_country":"KR"})]:
    d=tv("",params)
    rows=[r for r in d.get("items",[]) if isinstance(r,dict)]
    accepted=[r for r in rows if (r.get("provider") or {}).get("id")=="hankyung"]
    results[label]=accepted
    print("HANKYUNG_LIST="+json.dumps({"scope":label,"total":len(rows),"provider_counts":dict(Counter((r.get("provider") or {}).get("id") for r in rows)),"hankyung":len(accepted),"last24h":sum(now-86400<=ts(r.get("published"))<=now+300 for r in accepted),"last6h":sum(now-21600<=ts(r.get("published"))<=now+300 for r in accepted),"samples":[rowinfo(r) for r in accepted[:30]]},ensure_ascii=False),flush=True)
seen=set()
priorities=[r"자사주|배당소득|상법|세금|절세",r"IRP|ISA|퇴직연금|IMA|ETF",r"코스피|코스닥|환율|금리",r"보안|로봇|의료\s*AI|반도체",r"삼성전자|SK하이닉스|에이피알",r"정부|정책|제도|보험"]
combined=results["kr"]+results["all"]
for pat in priorities:
    r=next((r for r in combined if r.get("id") not in seen and re.search(pat,str(r.get("title","")),re.I)),None)
    if not r:continue
    ident=r.get("id");seen.add(ident)
    try:
        d=tv("/"+urllib.parse.quote(ident,safe=""))
        body=clean_body(d.get("astDescription"))
        # Print metadata only, plus first 100 characters to distinguish a body from a disclaimer.
        print("HANKYUNG_DETAIL="+json.dumps({**rowinfo(r),"matched_id":d.get("id")==ident,"body_chars":len(body),"body_paragraphs":len(body.split("\n\n")),"first_excerpt":body[:100]},ensure_ascii=False),flush=True)
    except Exception as e:print("HANKYUNG_DETAIL_ERROR="+json.dumps({"id":ident,"error":type(e).__name__}),flush=True)
print("NO_AI_OR_PRODUCTION_WRITES=1",flush=True)
