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
import ssl,math
from statistics import median
def emit(k,x): print(k+"="+json.dumps(x,ensure_ascii=False),flush=True)
def num(v):
    try: n=float(str(v).replace(",","").replace("%",""));return n if math.isfinite(n) else None
    except (TypeError,ValueError): return None
try:
    rq=urllib.request.Request("https://127.0.0.1/market/us-industries?include_stocks=1&view=heatmap",headers={"Host":"quotes.gaemigtp.com"})
    with urllib.request.urlopen(rq,context=ssl._create_unverified_context(),timeout=35) as response: d=json.load(response)
    rows=[x for x in d.get("items",[]) if num(x.get("change_pct")) is not None]
    for x in sorted(rows,key=lambda a:num(a["change_pct"]),reverse=True)[:3]:
        stocks=[s for s in x.get("stocks",[]) if num(s.get("change_pct")) is not None]
        stocks.sort(key=lambda s:num(s["change_pct"]),reverse=True)
        emit("KIWOOM_GROUP_SAMPLE",{"time":d.get("fetched_at"),"name":x.get("name"),"rate":x.get("change_pct"),"candidates":len(stocks),"top":[{k:s.get(k) for k in ("symbol","name","change_pct")} for s in stocks[:3]]})
except Exception as e: emit("KIWOOM_ERROR",type(e).__name__)
for code,label in (("310","자동차"),("130","금속·채광"),("410","음식료·담배")):
    stocks={}
    complete=True
    for ex in ("NYS","NAS","AMS"):
        data,cont=query("/uapi/overseas-price/v1/quotations/industry-theme","HHDFS76370000",{"EXCD":ex,"ICOD":code,"VOL_RANG":"0","AUTH":"","KEYB":""})
        rows=data.get("output2") or []
        meta=data.get("output1") or {}
        all_rows=data.get("rt_cd")=="0" and cont not in ("M","F") and (num(meta.get("trec")) is None or len(rows)>=num(meta.get("trec")))
        complete=complete and all_rows
        for x in rows:
            n=num(x.get("rate")); p=num(x.get("last")); sym=x.get("symb"); sign=x.get("sign")
            if n is None or p is None or p<=0 or not sym: continue
            if sign in ("4","5"): n=-abs(n)
            elif sign in ("1","2"): n=abs(n)
            elif sign=="3": n=0
            stocks[sym]={"symbol":sym,"name":x.get("name"),"rate":n}
        emit("KIS_INDUSTRY_PAGE",{"code":code,"exchange":ex,"result":data.get("rt_cd"),"more":cont,"count":len(rows),"total":meta.get("trec"),"valid":all_rows})
        time.sleep(.8)
    rs=sorted(stocks.values(),key=lambda x:x["rate"],reverse=True)
    emit("KIS_GROUP_SAMPLE",{"code":code,"name":label,"sample_count":len(rs),"complete":complete,"top":rs[:3],"median_sample":round(median(x["rate"] for x in rs),2) if rs else None})
