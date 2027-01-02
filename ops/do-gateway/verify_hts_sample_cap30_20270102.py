"""One exact-symbol metadata batch for the user's existing cap-map sample.
Existing paid metadata service, no live-price provider change, no order API."""
import json,sys,urllib.request,urllib.error
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key
key=api_key()
if not key:raise RuntimeError("missing_existing_key")
symbols=["KRX:005930","KRX:000660","KRX:032830","KRX:105560","KRX:055550","KRX:086790","KRX:000810","KRX:138040","KRX:316140","KRX:402340","KRX:028260","KRX:034730","KRX:005490","KRX:009150","KRX:066570","KRX:018260","KRX:012450","KRX:329180","KRX:011200","KRX:005380","KRX:000270","KRX:012330","KRX:034020","KRX:010120","KRX:298040","KRX:207940","KRX:068270","KRX:373220","KRX:006400","KRX:035420","NYSE:KO","NYSE:LNG","NYSE:VRT"]
fields=["name","description","market_cap_basic"]
req=urllib.request.Request("https://api.tradingviewapi.com/api/screener/scan",data=json.dumps({"symbols":symbols,"fields":fields,"lang":"ko"}).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"},method="POST")
with urllib.request.urlopen(req,timeout=28) as response:
    result=json.load(response)
print("HTS_SAMPLE_CAP_RESULT="+json.dumps(result,ensure_ascii=False,separators=(",",":")),flush=True)
