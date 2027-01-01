"""Read only three Korean ETFs whose KIS holdings list was capped at 30."""
import sys,json,urllib.request,urllib.error,urllib.parse
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key
key=api_key()
if not key:raise SystemExit("missing_key")
for code in ("244580","385510","117460"):
 try:
  sym="KRX:"+code
  url="https://api.tradingviewapi.com/api/etf/"+urllib.parse.quote(sym,safe=":")+"?limit=100"
  req=urllib.request.Request(url,headers={"Authorization":"Bearer "+key,"User-Agent":"gaemiGTP-news/1.0"})
  with urllib.request.urlopen(req,timeout=15) as r:d=json.load(r)
  data=d.get("data") or {}; h=data.get("holdings") or []
  print("KR_CAPPED_HOLDING="+code+":"+json.dumps({"reported":data.get("holdings_count"),"as_of":data.get("as_of") or data.get("holdings_as_of"),"items":[{"symbol":x.get("symbol"),"name":x.get("name"),"weight":x.get("weight")} for x in h]},ensure_ascii=False,separators=(",",":")),flush=True)
 except urllib.error.HTTPError as e:
  print("KR_CAPPED_ERROR="+code+":"+str(e.code),flush=True)
  if e.code in (401,402,403,429):break
 except Exception as e:print("KR_CAPPED_ERROR="+code+":"+type(e).__name__,flush=True)
