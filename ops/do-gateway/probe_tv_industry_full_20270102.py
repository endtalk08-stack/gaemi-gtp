"""Private, read-only classification coverage check via the configured API.
No changes to production, prices, distribution or plan. No credentials in logs.
RapidAPI-backed provider terms permit caching for evaluation; upstream rights
must be independently confirmed before using resulting data as an operating registry.
"""
import sys, json, gzip,base64,time,collections,urllib.request,urllib.error,hashlib
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key
key=api_key()
if not key: print("TV_FULL_STOP=missing_key");sys.exit(0)
BASE="https://api.tradingviewapi.com/api/screener/scan"
HEAD={"Authorization":"Bearer "+key,"User-Agent":"gaemiGTP-news/1.0","Content-Type":"application/json"}
FIELDS=["ticker-view","name","description","sector","sector.tr","industry","industry.tr","type"]
calls=0
def batch(market,start,end):
    global calls
    if calls>=125:raise RuntimeError("request_cap")
    payload={"market":market,"lang":"ko","range":[start,end],"fields":FIELDS,"sort":{"sortBy":"name","sortOrder":"asc"}}
    req=urllib.request.Request(BASE,headers=HEAD,data=json.dumps(payload).encode(),method="POST")
    calls+=1
    with urllib.request.urlopen(req,timeout=25) as r:
        x=json.loads(r.read(12_000_001))
    d=x.get("data",{})
    if not x.get("success") or not isinstance(d.get("data"),list) or not isinstance(d.get("totalCount"),int): raise RuntimeError("unexpected_response")
    return d["totalCount"],d["data"]
for market in ("america","korea"):
    seen={};off=0;total=None;error=None
    while total is None or off<total:
        try:
            n,rows=batch(market,off,off+500)
            if total is not None and n!=total:raise RuntimeError("total_changed")
            total=n
            if not rows:raise RuntimeError("empty_page")
            for r in rows:
                sym=r.get("symbol")
                if not isinstance(sym,str) or not sym or sym in seen:raise RuntimeError("duplicate_or_missing_symbol")
                t=r.get("ticker_view") or {}
                seen[sym]=[sym,r.get("name"),r.get("description"),r.get("sector"),r.get("sector_tr"),r.get("industry"),r.get("industry_tr"),r.get("type"),t.get("typespecs",[])]
            off+=len(rows)
            if off>total:raise RuntimeError("over_total")
            time.sleep(.30)
        except urllib.error.HTTPError as e:
            error="http_"+str(e.code);break
        except Exception as e:
            error=type(e).__name__+":"+str(e)[:100];break
    allrows=list(seen.values())
    stock=[v for v in allrows if v[7]=="stock"]
    complete=(error is None and total==len(allrows))
    print("TV_FULL_SUMMARY="+json.dumps({"market":market,"total":total,"actual":len(allrows),"complete":complete,"error":error,"calls":calls,"types":dict(collections.Counter(str(v[7]) for v in allrows)),"stock_rows":len(stock),"stock_classified":sum(bool(v[3] and v[5]) for v in stock),"sector_count":len(set(v[3] for v in stock if v[3])),"industry_count":len(set(v[5] for v in stock if v[5]))},ensure_ascii=False),flush=True)
    if complete:
        raw=json.dumps(allrows,ensure_ascii=False,separators=(",",":")).encode()
        enc=base64.b64encode(gzip.compress(raw,compresslevel=9)).decode()
        print("TV_FULL_CHECKSUM="+json.dumps({"market":market,"sha256":hashlib.sha256(raw).hexdigest(),"length":len(raw),"chunks":(len(enc)+6999)//7000}),flush=True)
        for i in range(0,len(enc),7000):
            print("TV_FULL_DATA="+market+":"+str(i//7000)+":"+enc[i:i+7000],flush=True)
    else:
        if error in ("http_401","http_402","http_403","http_429") or calls>=125:break
