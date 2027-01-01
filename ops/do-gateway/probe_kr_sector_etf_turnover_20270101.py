"""Bounded read-only quote probe using existing KIS client; no subscriptions, writes, orders or AI."""
import datetime as dt
import json
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.providers.broadcast_etf_ranks import auth, kr_daily_change
from backend.kis_broadcast_sector_etfs import _request_header_closes, _regular_header_close_row

# Reuse existing service credentials by the established read-only probe pattern.
import os, shlex
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/kis.env").read_text().splitlines():
    for part in shlex.split(line,comments=True):
        if "=" in part:
            name,value=part.split("=",1)
            if name in ("KIS_APP_KEY","KIS_APP_SECRET"):os.environ.setdefault(name,value)
creds=auth()

from backend.providers.broadcast_etf_ranks import read
import time
for ticker in ['139260','139270','139290','227550','227540','227560','139250','139240','0105D0','157490','266420','117460','091170','102970']:
    try:
        p=read("/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice","FHKST03010100",{"FID_COND_MRKT_DIV_CODE":"J","FID_INPUT_ISCD":ticker,"FID_INPUT_DATE_1":"20261201","FID_INPUT_DATE_2":"20261230","FID_PERIOD_DIV_CODE":"D","FID_ORG_ADJ_PRC":"1"},creds)
        rows=[r for r in p.get("output2",[]) if r.get("stck_bsop_date") and float(r.get("stck_clpr") or 0)>0]
        rows.sort(key=lambda r:r["stck_bsop_date"],reverse=True)
        assert len(rows)>1 and rows[0]["stck_bsop_date"]=="20261230"
        vals=[float(r.get("acml_tr_pbmn") or 0) for r in rows[:20]]
        info=p.get("output1") or {}
        print("KR_SECTOR_PROBE="+json.dumps({"ticker":ticker,"name":info.get("hts_kor_isnm"),"session":rows[0]["stck_bsop_date"],"rate":(float(rows[0]["stck_clpr"])/float(rows[1]["stck_clpr"])-1)*100,"turnover":vals[0],"avg20_turnover":sum(vals)/len(vals),"sessions":len(vals)},ensure_ascii=False),flush=True)
        if ticker in ('0105D0','157490'):
            p=read("/uapi/etfetn/v1/quotations/inquire-component-stock-price","FHKST121600C0",{"FID_COND_MRKT_DIV_CODE":"J","FID_INPUT_ISCD":ticker,"FID_COND_SCR_DIV_CODE":"11216"},creds)
            print("KR_SOFTWARE_MEMBERS="+json.dumps({"ticker":ticker,"members":[{"ticker":r.get("stck_shrn_iscd"),"name":r.get("hts_kor_isnm"),"cap":r.get("hts_avls")} for r in p.get("output2",[])]},ensure_ascii=False),flush=True)
        time.sleep(.1)
    except Exception as e:print("KR_SECTOR_PROBE="+json.dumps({"ticker":ticker,"error":type(e).__name__}),flush=True)
