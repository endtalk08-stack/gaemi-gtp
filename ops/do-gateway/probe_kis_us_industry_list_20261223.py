"""Read-only KIS overseas industry code list and a single power-sector constituent sample."""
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
for ex in ("NYS","NAS","AMS"):
    data,cont=query("/uapi/overseas-price/v1/quotations/industry-price","HHDFS76370100",{"EXCD":ex,"AUTH":""})
    rows=data.get("output2") or []
    print("KIS_INDUSTRIES="+json.dumps({"market":ex,"rt_cd":data.get("rt_cd"),"msg_cd":data.get("msg_cd"),"error":data.get("error"),"cont":cont,"count":len(rows),"rows":[{"code":r.get("icod"),"name":r.get("name")} for r in rows]},ensure_ascii=False),flush=True)
    matches=[r for r in rows if any(x in str(r.get("name","")).lower() for x in ("electrical equipment","전기장비","전기 장비","전력장비","전력기기"))]
    if matches:
        for row in matches[:1]:
            time.sleep(.4);r,c=query("/uapi/overseas-price/v1/quotations/industry-theme","HHDFS76370000",{"EXCD":ex,"ICOD":row.get("icod"),"VOL_RANG":"0","AUTH":"","KEYB":""})
            vals=r.get("output2") or [];head=r.get("output1") or {}
            print("KIS_SAMPLE="+json.dumps({"market":ex,"code":row.get("icod"),"name":row.get("name"),"rt_cd":r.get("rt_cd"),"msg_cd":r.get("msg_cd"),"error":r.get("error"),"cont":c,"output1":{k:head.get(k) for k in ("stat","crec","trec","nrec")},"count":len(vals),"rows":[{k:v.get(k) for k in ("symb","name","last","sign","rate","tvol")} for v in vals[:12]]},ensure_ascii=False),flush=True)
    time.sleep(.4)
