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
pairs = {"XLK":"AMS","XLV":"AMS","XLF":"AMS","XLY":"AMS","XLC":"AMS","XLI":"AMS","XLP":"AMS","XLE":"AMS","XLU":"AMS","XLRE":"AMS","XLB":"AMS","SOXX":"NAS","XBI":"AMS","IBIT":"NAS","IGV":"AMS","CIBR":"NAS","IYZ":"AMS","FDN":"AMS","UFO":"NAS","XRT":"AMS","DRIV":"NAS","AWAY":"AMS","VOLT":"NAS"}
for sym,ex in pairs.items():
    data,cont=query("/uapi/overseas-price/v1/quotations/dailyprice","HHDFS76240000",{"EXCD":ex,"AUTH":"","SYMB":sym,"GUBN":"0","BYMD":"20261222","MODP":"0"})
    rows={x.get("xymd"):x for x in data.get("output2") or []}
    a,b=rows.get("20261222",{}),rows.get("20261221",{})
    try: pct=(float(a["clos"])/float(b["clos"])-1)*100
    except (KeyError,ValueError,ZeroDivisionError): pct=None
    print("ETF_REGULAR_CLOSE="+json.dumps({"symbol":sym,"market":ex,"identity":(data.get("output1") or {}).get("rsym"),"code":data.get("rt_cd"),"close":a.get("clos"),"previous_close":b.get("clos"),"rate":pct,"vendor_rate":a.get("rate")}),flush=True)
    time.sleep(.6)
