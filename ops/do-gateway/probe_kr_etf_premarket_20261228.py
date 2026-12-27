"""Read-only premarket ETF price availability probe."""
import datetime as dt,json,os,shlex,sys
from pathlib import Path
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.providers.broadcast_etf_ranks import KR_ETFS,auth,read
for line in Path("/var/lib/gaemigtp-news/kis.env").read_text().splitlines():
    for part in shlex.split(line,comments=True):
        if "=" in part:
            name,val=part.split("=",1)
            if name in ("KIS_APP_KEY","KIS_APP_SECRET"):os.environ.setdefault(name,val)
creds=auth()
print("NOW_KST="+dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(),flush=True)
for market in ("J","NX","UN"):
    p={}
    for i,sym in enumerate(KR_ETFS,1):p.update({f"FID_COND_MRKT_DIV_CODE_{i}":market,f"FID_INPUT_ISCD_{i}":sym})
    try:
        d=read("/uapi/domestic-stock/v1/quotations/intstock-multprice","FHKST11300006",p,creds)
        rows=d.get("output",[])
        print("ETF_PROBE="+json.dumps({"market":market,"count":len(rows),"rows":[{k:x.get(k) for k in ("inter_shrn_iscd","inter2_prpr","inter2_prdy_clpr","prdy_ctrt","prdy_vrss_sign","acml_vol")} for x in rows]},ensure_ascii=False),flush=True)
    except Exception as e:print("ETF_PROBE_ERROR="+market+":"+type(e).__name__,flush=True)
for market in ("J","NX","UN"):
    try:
        d=read("/uapi/etfetn/v1/quotations/inquire-component-stock-price","FHKST121600C0",{"FID_COND_MRKT_DIV_CODE":market,"FID_INPUT_ISCD":"091160","FID_COND_SCR_DIV_CODE":"11216"},creds)
        rows=d.get("output2",[])
        print("MEMBER_PROBE="+json.dumps({"market":market,"count":len(rows),"sample":[{k:x.get(k) for k in ("stck_shrn_iscd","hts_kor_isnm","tday_rsfl_rate","prdy_vrss_sign","hts_avls")} for x in rows[:3]]},ensure_ascii=False),flush=True)
    except Exception as e:print("MEMBER_PROBE_ERROR="+market+":"+type(e).__name__,flush=True)
