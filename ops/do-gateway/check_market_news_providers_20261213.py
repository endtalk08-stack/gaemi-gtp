"""Read-only sample of existing TradingView Data API market symbol news. No AI, no publication."""
import sys, json, urllib.request, urllib.parse, urllib.error, datetime as dt, collections
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key
key=api_key()
base="https://api.tradingviewapi.com/api/news"
symbols={"nasdaq":"NASDAQ:NDX","sp500":"SP:SPX","sox":"NASDAQ:SOX","wti":"NYMEX:CL1!","gold":"OANDA:XAUUSD","us10y":"TVC:US10Y","dxy":"TVC:DXY","usdkrw":"FX_IDC:USDKRW"}
def get(symbol):
    params={"symbol":symbol,"lang":"en","paginate":"true","limit":30}
    url=base+"?"+urllib.parse.urlencode(params)
    try:
        req=urllib.request.Request(url,headers={"Authorization":"Bearer "+key,"User-Agent":"gaemiGTP-news/1.0"})
        with urllib.request.urlopen(req,timeout=18) as r: data=json.load(r)
        d=data.get("data") or {}
        rows=d.get("items") or []
        providers=collections.Counter((str((r.get("provider") or {}).get("id")),str((r.get("provider") or {}).get("name"))) for r in rows)
        return {"symbol":symbol,"count":len(rows),"total_available":d.get("total_available"),"providers":[{"id":i,"name":n,"count":c} for (i,n),c in providers.most_common()],"articles":[{"title":r.get("title"),"provider":(r.get("provider") or {}).get("name"),"published":dt.datetime.fromtimestamp(r["published"],dt.timezone(dt.timedelta(hours=9))).isoformat() if isinstance(r.get("published"),(int,float)) else None,"paywall":r.get("paywall"),"permission":r.get("permission")} for r in rows]}
    except urllib.error.HTTPError as e: return {"symbol":symbol,"http":e.code}
    except Exception as e: return {"symbol":symbol,"error":type(e).__name__}
for name,symbol in symbols.items():
    print("MARKET_NEWS="+json.dumps({"asset":name,**get(symbol)},ensure_ascii=False),flush=True)
print("NO_AI_NO_PRODUCTION_WRITE=1",flush=True)
