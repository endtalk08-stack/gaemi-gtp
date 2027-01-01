"""Isolated candidate quote verification: read only, no live ranking changes, no orders."""
import datetime as dt, os, shlex, json, sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.providers.broadcast_etf_ranks import auth, kr_daily_change
from backend.kis_broadcast_sector_etfs import _request_header_closes, _regular_header_close_row
for line in Path("/var/lib/gaemigtp-news/kis.env").read_text().splitlines():
    for part in shlex.split(line,comments=True):
        if "=" in part:
            name,value=part.split("=",1)
            if name in ("KIS_APP_KEY","KIS_APP_SECRET"):os.environ.setdefault(name,value)
creds=auth()
day=dt.date(2026,12,31)
for ticker,exchange in [["ICOP","NAS"],["CPXR","AMS"],["CPMN","AMS"],["BOTZ","NAS"],["ROBO","AMS"],["LIT","AMS"],["BATT","AMS"],["SRVR","AMS"],["ITA","AMS"],["PPA","AMS"],["NLR","AMS"],["URA","AMS"],["ICLN","NAS"],["XME","AMS"],["SLX","AMS"],["REMX","AMS"],["MOO","AMS"],["IYT","AMS"],["XHB","AMS"],["KRE","AMS"],["JETS","AMS"],["PHO","NAS"],["XOP","AMS"],["XHS","AMS"],["HACK","AMS"],["PAVE","AMS"],["XAR","AMS"],["TGB","AMS"],["ERO","NYS"],["IE","AMS"]]:
    try:
        payload=_request_header_closes(ticker,exchange,day,*creds)
        row=_regular_header_close_row(ticker,exchange,payload,day)
        result={"ticker":ticker,"exchange":exchange,"verified":row is not None,"session":"2026-12-31","data":row}
    except Exception as exc:
        result={"ticker":ticker,"exchange":exchange,"verified":False,"error":type(exc).__name__}
    print("CANDIDATE_US="+json.dumps(result,ensure_ascii=False),flush=True)
for ticker in ["103140","025820","012800"]:
    try:
        result={"ticker":ticker,"session":"2026-12-30","verified":True,"change_pct":kr_daily_change(ticker,"2026-12-30",creds)}
    except Exception as exc:
        result={"ticker":ticker,"verified":False,"error":type(exc).__name__}
    print("CANDIDATE_KR="+json.dumps(result,ensure_ascii=False),flush=True)
