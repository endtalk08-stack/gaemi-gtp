"""Read-only exact-symbol coverage test, no price storage or production write."""
import json,sys,urllib.request,urllib.error
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key
key=api_key()
if not key:
    print("TV_MISSING_STOP=missing_key");sys.exit(0)
symbols=["NASDAQ:GOOG","NYSE:BRK.B","NASDAQ:ASML","NYSE:NVO","NYSE:TSM","NASDAQ:SKHY","NYSE:BRKB","NASDAQ:NVDA","KRX:005930","NYSE:FCX"]
payload={"symbols":symbols,"fields":["name","description","type","typespecs","sector","sector.tr","industry","industry.tr","close","change","Perf.1W","Perf.1M","Perf.3M","market_cap_basic","volume"],"lang":"ko"}
req=urllib.request.Request("https://api.tradingviewapi.com/api/screener/scan",data=json.dumps(payload).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"},method="POST")
try:
    with urllib.request.urlopen(req,timeout=25) as response:
        result=json.load(response)
    print("TV_MISSING_RESULT="+json.dumps(result,ensure_ascii=False),flush=True)
except urllib.error.HTTPError as exc:
    print("TV_MISSING_ERROR="+str(exc.code),flush=True)
