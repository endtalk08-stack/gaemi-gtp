"""Read-only compare selected industry stocks with existing live stream; no Kiwoom login."""
import asyncio,json,ssl,time,urllib.request
from pathlib import Path
symbols={"INSM","F","BRKB","BRK.B","BRK-B","JPM","BAC"}
def emit(k,v): print(k+"="+json.dumps(v,ensure_ascii=False),flush=True)
def fields(x): return {k:x.get(k) for k in ("symbol","name","exchange","price","change_pct","received_at_ms","stale","source")}
ctx=ssl._create_unverified_context()
try:
    req=urllib.request.Request("https://127.0.0.1/market/us-industries?include_stocks=1&view=heatmap",headers={"Host":"quotes.gaemigtp.com"})
    with urllib.request.urlopen(req,context=ctx,timeout=15) as r: data=json.load(r)
    emit("MAP_TARGETS",[dict(fields(x),sector=s.get("key"),position=i+1) for s in data.get("items",[]) for i,x in enumerate(s.get("stocks",[])) if x.get("symbol") in symbols])
except Exception as e: emit("MAP_ERROR",type(e).__name__)
try:
    d=json.loads(Path("/var/lib/gaemigtp-news/us-industry-daily-picks.json").read_text())
    emit("PICKS",[dict(fields(x),sector=k,position=i+1) for k,v in d.get("items",{}).items() for i,x in enumerate(v) if x.get("symbol") in symbols])
except Exception as e: emit("PICKS_ERROR",type(e).__name__)
async def probe():
    import websockets
    async with websockets.connect("wss://quotes.gaemigtp.com/ws/us-live-quotes",host="127.0.0.1",port=443,ssl=ctx,origin="https://gaemigtp-main.pages.dev",open_timeout=8,close_timeout=2,max_size=2000000) as ws:
        deadline=time.monotonic()+15
        counts={};prices={};seen={}
        while time.monotonic()<deadline:
            try: m=json.loads(await asyncio.wait_for(ws.recv(),timeout=max(.1,deadline-time.monotonic())))
            except asyncio.TimeoutError: break
            if m.get("type") not in ("quotes","industry-quotes"): continue
            for x in m.get("items",[]):
                key=x.get("symbol")
                if not key: continue
                counts.setdefault(key,set()).add(x.get("received_at_ms"))
                prices.setdefault(key,set()).add(x.get("price"))
                seen[key]=fields(x)
        emit("LIVE_TARGETS",{s:{"updates":len(counts.get(s,set())),"distinct_prices":len(prices.get(s,set())),"last":seen.get(s)} for s in sorted(symbols)})
        emit("LIVE_ALL",{"count":len(seen),"symbols":sorted(seen)})
try: asyncio.run(probe())
except Exception as e: emit("LIVE_ERROR",type(e).__name__)
