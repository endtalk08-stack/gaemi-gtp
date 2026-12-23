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
# Read-only theme quote sample, no registration, services, or publication changes.
from statistics import median
groups={"rare_earth":[("MP","NYS"),("CRML","NAS"),("USAR","NAS")],"shale_oil":[("XOM","NYS"),("CVX","NYS"),("OXY","NYS")],"natural_gas":[("EQT","NYS"),("COP","NYS"),("OXY","NYS")],"ev":[("TSLA","NAS"),("RIVN","NAS"),("LCID","NAS")],"solid_state":[("QS","NYS"),("SLDP","NAS"),("MVST","NAS")],"social":[("META","NAS"),("SNAP","NYS"),("PINS","NYS")]}
results={}
for sym,ex in sorted({pair for group in groups.values() for pair in group}):
    data,cont=query("/uapi/overseas-price/v1/quotations/dailyprice","HHDFS76240000",{"EXCD":ex,"AUTH":"","SYMB":sym,"GUBN":"0","BYMD":"20261222","MODP":"0"})
    ident=(data.get("output1") or {}).get("rsym","")
    rows={r.get("xymd"):r for r in data.get("output2") or []}
    rates={}
    try:
        if data.get("rt_cd")!="0" or ident!={"NYS":"DNYS","NAS":"DNAS","AMS":"DAMS"}[ex]+sym: raise ValueError("identity")
        closes={}
        for day in ("20261218","20261221","20261222"):
            row=rows[day]; close=float(row["clos"])
            if not 0<float(row["low"])<=close<=float(row["high"]): raise ValueError("bounds")
            closes[day]=close
        rates={"21":round((closes["20261221"]/closes["20261218"]-1)*100,2),"22":round((closes["20261222"]/closes["20261221"]-1)*100,2)}
        results[sym]=rates
    except (ValueError,TypeError,KeyError,ZeroDivisionError): pass
    print("THEME_QUOTE="+json.dumps({"ticker":sym,"market":ex,"result":data.get("rt_cd"),"identity":ident,"rates":rates}),flush=True)
    time.sleep(.8)
for name,group in groups.items():
    vals=[results[sym] for sym,ex in group if sym in results]
    print("THEME_SAMPLE="+json.dumps({"theme":name,"valid":len(vals),"total":len(group),"median21":round(median(x["21"] for x in vals),2) if len(vals)==len(group) else None,"median22":round(median(x["22"] for x in vals),2) if len(vals)==len(group) else None}),flush=True)
