"""Internal Korean ETF component read only; no orders, streaming, or changes."""
import sys,json,time,gzip,base64,hashlib,urllib.error
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.providers.broadcast_etf_ranks import auth,read
import os,shlex
from pathlib import Path
try:
    for line in Path('/var/lib/gaemigtp-news/kis.env').read_text().splitlines():
        for part in shlex.split(line,comments=True):
            if '=' in part:
                name,value=part.split('=',1)
                if name in ('KIS_APP_KEY','KIS_APP_SECRET'):os.environ.setdefault(name,value)
except (OSError,ValueError):pass
codes=["396500","091160","462900","244580","143860","091170","091220","102970","157500","140700","0154F0","466930","091180","117700","117680","462010","461950","487240","0117V0","466920","494670","0080G0","449450","0207G0","421320","228790","0008T0","266390","266410","0219B0","298770","363580","157490","0105D0","300640","300950","228810","395290","388280","329200","476800","228800","140710","385510","377990","117460","0148J0","445290","305720","364980","0209D0","0005D0","365000","314700","0256E0","381560","102960","0241R0","0098F0","0115D0","463250","266420","139220","266360"]
out=[];err=[];calls=0
try:credentials=auth()
except Exception as e:print("KR_ETF_STOP="+type(e).__name__);sys.exit(0)
started=time.monotonic()
for code in codes:
    if time.monotonic()-started>280:err.append([code,"time_cap"]);break
    try:
        calls+=1
        d=read("/uapi/etfetn/v1/quotations/inquire-component-stock-price","FHKST121600C0",
            {"FID_COND_MRKT_DIV_CODE":"J","FID_INPUT_ISCD":code,"FID_COND_SCR_DIV_CODE":"11216"},credentials)
        rows=d.get("output2") or []
        if not isinstance(rows,list):raise ValueError("invalid_rows")
        out.append({"symbol":"KRX:"+code,"metadata":d.get("output1"),"holdings":rows})
    except urllib.error.HTTPError as e:
        err.append([code,e.code])
        if e.code in (401,403,429):break
    except Exception as e:err.append([code,type(e).__name__])
    time.sleep(.15)
raw=json.dumps(out,ensure_ascii=False,separators=(",",":")).encode();enc=base64.b64encode(gzip.compress(raw,compresslevel=9)).decode()
print("KR_ETF_SUMMARY="+json.dumps({"requested":len(codes),"calls":calls,"returned":len(out),"errors":err,"sha256":hashlib.sha256(raw).hexdigest(),"chunks":(len(enc)+6999)//7000}),flush=True)
for i in range(0,len(enc),7000):print("KR_ETF_DATA="+str(i//7000)+":"+enc[i:i+7000],flush=True)
