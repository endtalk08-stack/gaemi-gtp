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
for sym,ex,dayex in (("QQQ","NAS","BAQ"),("NVDA","NAS","BAQ"),("SOXX","NAS","BAQ"),("XLK","AMS","BAA"),("MSFT","NAS","BAQ")):
    data,cont=query("/uapi/overseas-price/v1/quotations/dailyprice","HHDFS76240000",{"EXCD":ex,"AUTH":"","SYMB":sym,"GUBN":"0","BYMD":"20261222","MODP":"0"})
    rows=data.get("output2") or []
    print("KIS_DAILY="+json.dumps({"symbol":sym,"code":data.get("rt_cd"),"error":data.get("error"),"rows":[{k:r.get(k) for k in ("xymd","clos","open","high","low","tvol","rate")} for r in rows if r.get("xymd") in ("20261221","20261222")]},ensure_ascii=False),flush=True)
    time.sleep(.5)
    d,c=query("/uapi/overseas-price/v1/quotations/price","HHDFS00000300",{"EXCD":dayex,"AUTH":"","SYMB":sym})
    r=d.get("output") or {}
    print("KIS_PRICE="+json.dumps({"symbol":sym,"code":d.get("rt_cd"),"error":d.get("error"),"quote":{k:r.get(k) for k in ("base","last","diff","rate","sign","tvol","rsym")}},ensure_ascii=False),flush=True)
    time.sleep(.5)
