"""Read-only Berkshire identity and live delivery diagnostic. No new FE subscription."""
import asyncio, json, ssl, sys, time, urllib.request
from pathlib import Path
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.providers.kiwoom_us_quotes import credentials_configured, issue_access_token, fetch_us_quote
from backend.kiwoom_us_live_prices import _parse_price_event
DATA=Path("/var/lib/gaemigtp-news")
def emit(k,v): print(k+"="+json.dumps(v,ensure_ascii=False),flush=True)
def target(x): return str(x.get("symbol","")).upper().startswith("BRK") or "버크셔" in str(x.get("name",""))
def fields(x): return {k:x.get(k) for k in ("symbol","exchange","name","rank","price","change_pct","received_at_ms","stale","source")}
for name in ("kiwoom-us-top20-news.json","kiwoom-us-top100-news.json","us-industry-daily-picks.json"):
    try:
        data=json.loads((DATA/name).read_text())
        items=data.get("items",[])
        if isinstance(items,dict):
            emit("PICK_MEMBERSHIP",{"file":name,"day":data.get("day"),"rows":[dict(fields(x),sector=k,position=i+1) for k,v in items.items() for i,x in enumerate(v) if isinstance(x,dict) and target(x)]})
        else: emit("RANK_MEMBERSHIP",{"file":name,"captured_at":data.get("captured_at"),"rows":[fields(x) for x in items if isinstance(x,dict) and target(x)]})
    except Exception as e: emit("READ_ERROR",{"file":name,"error":type(e).__name__})
emit("REST_CREDENTIALS_AVAILABLE",credentials_configured())
if credentials_configured():
    try:
        token=issue_access_token()
        for sym in ("BRKB","BRK.B","BRK-B"):
            try:
                q=fetch_us_quote(sym,"NY",token=token)
                emit("REST_QUOTE",{"symbol":sym,"current":q.get("current"),"change_pct":q.get("change_pct"),"previous_close":q.get("previous_close")})
            except Exception as e: emit("REST_ERROR",{"symbol":sym,"error":str(e)[:120] if type(e).__name__=="KiwoomReadOnlyError" else type(e).__name__})
    except Exception as e: emit("REST_AUTH_ERROR",type(e).__name__)
for raw in ("BRKB","BRK.B","BRK-B","BRKB.NY","NY:BRKB"):
    event={"trnm":"REAL","data":[{"type":"FE","item":raw,"values":{"10":"580.00","12":"0.1"}}]}
    emit("PARSER_SYNTHETIC",{"received_code":raw,"accepted":bool(_parse_price_event(event,{"BRKB":"NY"}))})
async def inspect():
    import websockets
    ctx=ssl._create_unverified_context()
    async with websockets.connect("wss://quotes.gaemigtp.com/ws/us-live-quotes",host="127.0.0.1",port=443,ssl=ctx,origin="https://gaemigtp-main.pages.dev",open_timeout=8,close_timeout=2,max_size=2000000) as ws:
        end=time.monotonic()+22
        counts={}
        seen={}
        while time.monotonic()<end:
            try: msg=json.loads(await asyncio.wait_for(ws.recv(),timeout=max(.1,end-time.monotonic())))
            except asyncio.TimeoutError: break
            typ=msg.get("type")
            if typ not in ("industry-quotes","quotes"): continue
            for row in msg.get("items",[]):
                sym=row.get("symbol")
                if not target(row) and sym not in ("JPM","BAC"): continue
                key=typ+":"+str(sym)
                stamp=row.get("received_at_ms")
                counts.setdefault(key,set()).add(stamp)
                seen[key]=fields(row)
        emit("LIVE_SUMMARY",{"unique_updates":{k:len(v) for k,v in counts.items()},"last":seen})
try: asyncio.run(inspect())
except Exception as e: emit("LIVE_ERROR",type(e).__name__)
