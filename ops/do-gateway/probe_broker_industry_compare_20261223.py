"""Read-only KIS regular dated daily close and live reference sample; no writes."""
import json,os,shlex,sys,time,urllib.parse,urllib.request
from pathlib import Path
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.kis_night_futures_feed import get_access_token,REST_BASE
try:
    for line in Path("/var/lib/gaemigtp-news/kis.env").read_text().splitlines():
        for part in shlex.split(line,comments=True):
            if "=" in part:
                name,value=part.split("=",1)
                if name in ("KIS_APP_KEY","KIS_APP_SECRET"): os.environ.setdefault(name,value)
except (OSError,ValueError): pass
key,secret=os.getenv("KIS_APP_KEY","").strip(),os.getenv("KIS_APP_SECRET","").strip()
print("KIS_PRESENT="+str(bool(key and secret)),flush=True)
if not key or not secret: raise SystemExit(0)
try: token=get_access_token(key,secret)
except Exception as exc: print("KIS_AUTH_ERROR="+type(exc).__name__);raise SystemExit(0)
def query(path,tr,params):
    req=urllib.request.Request(REST_BASE+path+"?"+urllib.parse.urlencode(params),
       headers={"authorization":"Bearer "+token,"appkey":key,"appsecret":secret,"tr_id":tr,"custtype":"P"})
    try:
        with urllib.request.urlopen(req,timeout=12) as response:
            return json.load(response),response.headers.get("tr_cont","")
    except Exception as exc: return {"error":type(exc).__name__},""
import ssl, math
def emit(k,x): print(k+"="+json.dumps(x,ensure_ascii=False),flush=True)
try:
    rq=urllib.request.Request("https://127.0.0.1/market/us-industries?include_stocks=1&view=heatmap",headers={"Host":"quotes.gaemigtp.com"})
    with urllib.request.urlopen(rq,context=ssl._create_unverified_context(),timeout=35) as response: data=json.load(response)
    emit("KIWOOM_SECTORS",{"source":data.get("source"),"fetched_at":data.get("fetched_at"),"unmatched":data.get("unmatched_official_industries"),"items":[{"name":x.get("name"),"key":x.get("key"),"code":x.get("codes"),"official_name":x.get("official_name"),"change_pct":x.get("change_pct"),"method":x.get("change_method"),"mapping":x.get("mapping_status"),"stocks":[{k:s.get(k) for k in ("name","symbol","change_pct","market_cap_usd")} for s in x.get("featured_stocks",[])][:5]} for x in data.get("items",[])]})
except Exception as exc: emit("KIWOOM_ERROR",type(exc).__name__)
for ex in ("NYS","NAS","AMS"):
    data,cont=query("/uapi/overseas-price/v1/quotations/industry-price","HHDFS76370100",{"EXCD":ex,"AUTH":""})
    rows=data.get("output2") or []
    emit("KIS_SECTOR_CODES",{"exchange":ex,"result":data.get("rt_cd"),"error":data.get("error"),"count":len(rows),"more":cont,"rows":[{k:x.get(k) for k in ("icod","name")} for x in rows],"fields":list(rows[0]) if rows else []})
    time.sleep(.8)
