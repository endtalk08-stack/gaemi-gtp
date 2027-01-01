import sys,json,urllib.request,urllib.error
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key
key=api_key()
if not key: print("STOP=missing_key");sys.exit(0)
BASE="https://api.tradingviewapi.com"
HEAD={"Authorization":"Bearer "+key,"Content-Type":"application/json"}
def fetch(path,payload=None):
    req=urllib.request.Request(BASE+path,headers=HEAD,data=json.dumps(payload).encode() if payload else None)
    with urllib.request.urlopen(req,timeout=30) as r:return json.load(r)
try:
    d=fetch("/api/screener/filter-options?asset_type=etf&lang=en&id=asset_class,focus,leveraged_flag,leverage")
    print("ETF_ENUM="+json.dumps(d,ensure_ascii=False),flush=True)
    fields=["ticker-view","name","description","close","currency","volume","aum","focus","focus.tr","asset_class","asset_class.tr","leverage","leverage.tr","leveraged_flag","etf_holdings_count","index_tracked"]
    x=fetch("/api/screener/etf/scan",{"lang":"en","range":[0,12],"fields":fields,"sort":{"sortBy":"aum","sortOrder":"desc"}})
    print("ETF_EXAMPLE="+json.dumps(x,ensure_ascii=False),flush=True)
except urllib.error.HTTPError as e:print("ETF_ERROR="+str(e.code),flush=True)
