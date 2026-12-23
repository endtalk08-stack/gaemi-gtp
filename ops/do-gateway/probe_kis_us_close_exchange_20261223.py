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
for sym,ex in (("XLK","NYS"),("XLK","AMS"),("SPY","NYS"),("SPY","AMS"),("BRK.B","NYS"),("BRKB","NYS"),("BRK/B","NYS")):
    data,cont=query("/uapi/overseas-price/v1/quotations/dailyprice","HHDFS76240000",{"EXCD":ex,"AUTH":"","SYMB":sym,"GUBN":"0","BYMD":"20261222","MODP":"0"})
    rows=data.get("output2") or []
    print("KIS_DAILY_MAP="+json.dumps({"symbol":sym,"exchange":ex,"code":data.get("rt_cd"),"error":data.get("error"),"identity":{k:(data.get("output1") or {}).get(k) for k in ("rsym","symb","excd")},"rows":[{k:x.get(k) for k in ("xymd","clos","low","high")} for x in rows if x.get("xymd")=="20261222"]}),flush=True)
    time.sleep(.6)
