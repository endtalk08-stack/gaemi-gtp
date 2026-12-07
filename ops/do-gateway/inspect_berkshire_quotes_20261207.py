"""Read-only existing origin snapshots; no new upstream Kiwoom subscription."""
import asyncio, json, ssl, time, urllib.request
ctx=ssl._create_unverified_context()
def emit(key,data):
    print(key+"="+json.dumps(data,ensure_ascii=False),flush=True)
def selected(row):
    return str(row.get("symbol","")).upper().startswith("BRK") or "버크셔" in str(row.get("name","")) or str(row.get("symbol","")).upper() in {"JPM","BAC"}
def fields(row):
    return {k:row.get(k) for k in ("symbol","name","exchange","price","change_pct","reference_close_date","received_at_ms","stale","source","market_session")}
def get_map():
    req=urllib.request.Request("https://127.0.0.1/market/us-industries?include_stocks=1&view=heatmap",headers={"Host":"quotes.gaemigtp.com"})
    with urllib.request.urlopen(req,context=ctx,timeout=30) as r:
        data=json.load(r)
    emit("MAP",{"ok":data.get("ok"),"rows":[fields(x) for sector in data.get("items",[]) for x in sector.get("stocks",[]) if selected(x)]})
async def inspect():
    import websockets
    async with websockets.connect("wss://quotes.gaemigtp.com/ws/us-live-quotes",host="127.0.0.1",port=443,ssl=ctx,origin="https://gaemigtp-main.pages.dev",open_timeout=8,close_timeout=2,max_size=2000000) as ws:
        end=time.monotonic()+12
        last={}
        while time.monotonic()<end:
            try: raw=await asyncio.wait_for(ws.recv(),timeout=max(.1,end-time.monotonic()))
            except asyncio.TimeoutError: break
            data=json.loads(raw)
            if data.get("type") not in ("industry-quotes","quotes"): continue
            rows=[fields(x) for x in data.get("items",[]) if selected(x)]
            if rows and rows!=last.get(data["type"]):
                last[data["type"]]=rows
                emit("WS",{"type":data["type"],"now_ms":int(time.time()*1000),"rows":rows})
        emit("END",{"groups":list(last)})
try: get_map()
except Exception as e: emit("MAP_ERROR",type(e).__name__)
try: asyncio.run(inspect())
except Exception as e: emit("WS_ERROR",str(e)[:200])
