"""Small read-only ETF data and holding-snapshot verification."""
import sys,json,urllib.request,urllib.error,urllib.parse
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key
k=api_key()
if not k: print("TV_ETF_STOP=missing_key");sys.exit(0)
h={"Authorization":"Bearer "+k,"User-Agent":"gaemiGTP-news/1.0","Content-Type":"application/json"}
def get(path,body=None):
 try:
  r=urllib.request.Request("https://api.tradingviewapi.com"+path,headers=h,data=None if body is None else json.dumps(body).encode(),method="GET" if body is None else "POST")
  with urllib.request.urlopen(r,timeout=25) as s:return json.loads(s.read(4_000_000)),s.status
 except urllib.error.HTTPError as e:return {},e.code
 except Exception:return {},0
x,status=get("/api/screener/etf/scan",{"lang":"ko","range":[0,10],"fields":["ticker-view","name","description","close","volume","change","Perf.1W","Perf.1M","Perf.3M","aum","focus","asset_class","leverage","etf_holdings_count"],"sort":{"sortBy":"aum","sortOrder":"desc"}})
d=x.get("data") or {}
print("TV_ETF_SCAN="+json.dumps({"status":status,"total":d.get("totalCount"),"sample":(d.get("data") or [])[:5]},ensure_ascii=False),flush=True)
if status in (401,402,403,429):sys.exit(0)
for sym in ("AMEX:SPY","NASDAQ:SOXX","KRX:069500"):
 x,status=get("/api/etf/"+urllib.parse.quote(sym,safe=":")+"?limit=100");d=x.get("data") or {}; holdings=d.get("holdings") or []
 print("TV_ETF_HOLDINGS="+json.dumps({"symbol":sym,"status":status,"keys":list(d),"is_etf":d.get("is_etf"),"holdings_count":d.get("holdings_count"),"returned":len(holdings),"sample":holdings[:3]},ensure_ascii=False),flush=True)
 if status in (401,402,403,429):break
