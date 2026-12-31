"""One-shot read-only crypto news flow coverage probe; no publication or AI."""
import sys, json, re, time, urllib.parse
from collections import Counter
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_reuters_weekend import tv, clean_body
now=time.time()
flow=re.compile(r"순유입|순유출|자금\s*(?:유입|유출)|현물\s*ETF|청산|기관.*매입|거래소.*(?:유입|유출)")
asset=re.compile(r"비트코인|이더리움|\bBTC\b|\bETH\b",re.I)
common={"lang":"ko","paginate":"true","limit":200}
seen={}
for provider in ["coinness","tokenpost","reuters"]:
    try:
        d=tv("",{**common,"provider":provider,"market":"crypto"})
        rows=[r for r in d.get("items",[]) if isinstance(r,dict)]
        rows=[r for r in rows if (r.get("provider") or {}).get("id")==provider]
        recent=[r for r in rows if isinstance(r.get("published"),(int,float)) and now-86400<=r["published"]<=now+300]
        cand=[r for r in recent if asset.search(str(r.get("title",""))) and flow.search(str(r.get("title","")))]
        print("CRYPTO_FLOW_LIST="+json.dumps({"provider":provider,"returned":len(rows),"last24h":len(recent),"btc_eth_flow_candidates":len(cand),"samples":[{"id":r["id"],"title":r.get("title"),"published":r.get("published"),"symbols":[x.get("symbol") for x in (r.get("relatedSymbols") or []) if isinstance(x,dict)]} for r in cand[:12]]},ensure_ascii=False),flush=True)
        for r in cand[:2]:seen[r["id"]]=r
    except Exception as e:print("FLOW_ERROR="+json.dumps({"provider":provider,"type":type(e).__name__}),flush=True)
for ident,r in seen.items():
    try:
        d=tv("/"+urllib.parse.quote(ident,safe=""));body=clean_body(d.get("astDescription"))
        print("CRYPTO_FLOW_DETAIL="+json.dumps({"id":ident,"title":r.get("title"),"matched":d.get("id")==ident,"body_chars":len(body),"paragraphs":len(body.split("\n\n")),"excerpt":body[:90]},ensure_ascii=False),flush=True)
    except Exception as e:print("DETAIL_ERROR="+json.dumps({"id":ident,"type":type(e).__name__}),flush=True)
print("NO_AI_OR_PRODUCTION_WRITES=1",flush=True)
