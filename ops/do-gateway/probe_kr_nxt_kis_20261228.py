"""Read-only existing KIS multi-quote route validation; no orders or writes."""
import datetime as dt,json,os,shlex,sys
from pathlib import Path
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.providers.kiwoom_kr_sectors import FIXED_SYMBOLS
from backend.providers.broadcast_etf_ranks import auth,read
try:
    for line in Path("/var/lib/gaemigtp-news/kis.env").read_text().splitlines():
        for part in shlex.split(line,comments=True):
            if "=" in part:
                name,value=part.split("=",1)
                if name in ("KIS_APP_KEY","KIS_APP_SECRET"):os.environ.setdefault(name,value)
except (OSError,ValueError):pass
try: creds=auth()
except Exception as exc:
    print("PROBE_AUTH_ERROR="+type(exc).__name__,flush=True);raise SystemExit(1)
print("NOW_KST="+dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(),flush=True)
def probe(market,codes):
    p={}
    for i,sym in enumerate(codes,1):
        p.update({f"FID_COND_MRKT_DIV_CODE_{i}":market,f"FID_INPUT_ISCD_{i}":sym})
    try:
        d=read("/uapi/domestic-stock/v1/quotations/intstock-multprice","FHKST11300006",p,creds)
        rows=d.get("output",[])
        print("KIS_MULTI="+json.dumps({"market":market,"count":len(rows),"missing":sorted(set(codes)-{x.get("inter_shrn_iscd") for x in rows}),"rows":[{k:x.get(k) for k in ("inter_shrn_iscd","inter_kor_isnm","inter2_prpr","inter2_prdy_clpr","prdy_ctrt","prdy_vrss_sign","acml_vol")} for x in rows]},ensure_ascii=False),flush=True)
    except Exception as exc:print("KIS_MULTI_ERROR="+market+":"+type(exc).__name__,flush=True)
for m in ("J","NX","UN"):probe(m,["005930","000660","005380"])
for m in ("NX","UN"):probe(m,sorted(FIXED_SYMBOLS))
