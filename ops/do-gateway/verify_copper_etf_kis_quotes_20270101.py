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
day=dt.date(2026,12,31)
for ticker,exchange in [('COPX','AMS'),('CPER','AMS'),('COPJ','NAS'),('COPP','NAS'),('XLE','AMS')]:
    try:
        payload=_request_header_closes(ticker,exchange,day,*creds)
        row=_regular_header_close_row(ticker,exchange,payload,day)
        result={'ticker':ticker,'exchange':exchange,'verified':row is not None,'data':row}
    except Exception as exc:
        result={'ticker':ticker,'exchange':exchange,'verified':False,'error':type(exc).__name__}
    print('COPPER_KIS_US='+json.dumps(result,ensure_ascii=False),flush=True)
for ticker in ['160580','138910']:
    try:
        rate=kr_daily_change(ticker,'2026-12-30',creds)
        result={'ticker':ticker,'session_date':'2026-12-30','verified':True,'change_pct':rate}
    except Exception as exc:
        result={'ticker':ticker,'verified':False,'error':type(exc).__name__}
    print('COPPER_KIS_KR='+json.dumps(result,ensure_ascii=False),flush=True)
