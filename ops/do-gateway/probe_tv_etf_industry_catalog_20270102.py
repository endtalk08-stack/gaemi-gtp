"""One-time internal ETF candidate catalog, no operational changes."""
import sys,json,urllib.request,urllib.error,time,gzip,base64,hashlib,collections
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key
key=api_key()
if not key:print("ETF_CATALOG_STOP=missing_key");sys.exit(0)
BASE="https://api.tradingviewapi.com/api/screener/etf/scan"
HEAD={"Authorization":"Bearer "+key,"Content-Type":"application/json"}
FIELDS=["ticker-view","name","description","close","currency","volume","aum","focus","focus.tr","asset_class.tr","leverage.tr","leveraged_flag","etf_holdings_count","index_tracked","average_volume_30d_calc"]
FOCUS=["2127","105","106","59","2135","54","68","61","63","115","62","70","58"]
filters={"asset_class":"c05f85d35d1cd0be6ebb2af4be16e06a","leveraged_flag":"Non-leveraged","focus":FOCUS}
seen=set();rows=[];calls=0;total=None;error=None;counts=collections.Counter()
while total is None or len(seen)<total:
    try:
        if calls>=50:raise RuntimeError("request_cap")
        start=len(seen);p={"lang":"en","range":[start,start+500],"fields":FIELDS,"filters":filters,"sort":{"sortBy":"name","sortOrder":"asc"}}
        req=urllib.request.Request(BASE,headers=HEAD,data=json.dumps(p).encode(),method="POST");calls+=1
        with urllib.request.urlopen(req,timeout=35) as r:d=json.load(r)["data"]
        if total is not None and d["totalCount"]!=total:raise RuntimeError("total_changed")
        total=d["totalCount"]
        if not d["data"]:raise RuntimeError("empty_page")
        for row in d["data"]:
            sym=row["symbol"];ex=sym.split(":",1)[0]
            if sym in seen:raise RuntimeError("duplicate_symbol")
            seen.add(sym);counts[ex]+=1
            if str(row.get("focus")) not in FOCUS or row.get("asset_class_tr")!="Equity" or row.get("leveraged_flag")!="Non-leveraged":raise RuntimeError("filter_not_applied")
            if ex in {"NASDAQ","NYSE","AMEX","CBOE","KRX","NYSEARCA","BATS"}:
                rows.append([sym,row.get("name"),row.get("description"),row.get("close"),row.get("currency"),row.get("volume"),row.get("aum"),row.get("focus_tr"),row.get("index_tracked"),row.get("etf_holdings_count"),row.get("average_volume_30d_calc")])
        time.sleep(.25)
    except urllib.error.HTTPError as e:error="http_"+str(e.code);break
    except Exception as e:error=type(e).__name__+":"+str(e)[:120];break
raw=json.dumps(rows,ensure_ascii=False,separators=(",",":")).encode();enc=base64.b64encode(gzip.compress(raw,compresslevel=9)).decode()
print("ETF_CATALOG_SUMMARY="+json.dumps({"total":total,"scanned":len(seen),"complete":error is None and len(seen)==total,"selected":len(rows),"calls":calls,"error":error,"exchanges":dict(counts),"sha256":hashlib.sha256(raw).hexdigest(),"chunks":(len(enc)+6999)//7000}),flush=True)
for i in range(0,len(enc),7000):print("ETF_CATALOG_DATA="+str(i//7000)+":"+enc[i:i+7000],flush=True)
