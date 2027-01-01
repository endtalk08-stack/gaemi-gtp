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

from backend.kis_broadcast_sector_etfs import CLOSE_ETFS
from backend.providers.broadcast_us_etf_ranks import US_ETFS
from backend.kis_night_futures_feed import REST_BASE
import urllib.parse,urllib.request,time
day=dt.date(2026,12,31)
for ticker in US_ETFS:
    ex=CLOSE_ETFS[ticker]
    try:
        p=_request_header_closes(ticker,ex,day,*creds)
        row=_regular_header_close_row(ticker,ex,p,day)
        rows=[x for x in p.get("output2",[]) if x.get("xymd")=="20261231"]
        if not row or len(rows)!=1: raise ValueError("missing_exact_close")
        raw=rows[0]
        print("ETF22_QUOTE="+json.dumps({"ticker":ticker,"exchange":ex,"label":US_ETFS[ticker],"date":"2026-12-31","row":row,"daily":raw},ensure_ascii=False),flush=True)
    except Exception as e: print("ETF22_QUOTE="+json.dumps({"ticker":ticker,"error":type(e).__name__}),flush=True)
# Test provider continuation without assuming advertised page support.
token,key,secret=creds
for ex in ("NAS","NYS","AMS"):
 for direction in ("1","0"):
    previous=set(); keyb=""; cont=""
    for page in range(1,4):
      try:
        query=urllib.parse.urlencode({"EXCD":ex,"NDAY":"0","GUBN":direction,"VOL_RANG":"0","AUTH":"","KEYB":keyb})
        req=urllib.request.Request(REST_BASE+"/uapi/overseas-stock/v1/ranking/updown-rate?"+query,headers={"authorization":"Bearer "+token,"appkey":key,"appsecret":secret,"tr_id":"HHDFS76290000","tr_cont":cont,"custtype":"P"})
        time.sleep(.7)
        with urllib.request.urlopen(req,timeout=8) as res:
            hdr=res.headers.get("tr_cont","");p=json.load(res)
        rows=p.get("output2",[]) or []; metadata=p.get("output1",{}) or {};syms={r["symb"] for r in rows if "symb" in r}
        keyb=str(p.get("keyb") or metadata.get("keyb") or ""); overlap=len(syms&previous)
        print("ETF_RANK_PAGE="+json.dumps({"exchange":ex,"direction":direction,"page":page,"status":p.get("rt_cd"),"continuation":hdr,"key_present":bool(keyb),"metadata":metadata,"count":len(rows),"overlap":overlap,"first":rows[0].get("rank") if rows else None,"last":rows[-1].get("rank") if rows else None},ensure_ascii=False),flush=True)
        if page==1: print("ETF_RANK_ROW="+json.dumps({"exchange":ex,"direction":direction,"items":[{"ticker":r.get("symb"),"name":r.get("name"),"english":r.get("ename"),"rate":r.get("rate"),"last":r.get("last"),"volume":r.get("tvol"),"rank":r.get("rank")} for r in rows]},ensure_ascii=False),flush=True)
        if not rows or overlap or hdr not in ("M","F"): break
        previous |= syms;cont="N"
      except Exception as e: print("ETF_RANK_PAGE="+json.dumps({"exchange":ex,"direction":direction,"page":page,"error":type(e).__name__}),flush=True);break
print("PRODUCTION_WRITE=NONE",flush=True)
