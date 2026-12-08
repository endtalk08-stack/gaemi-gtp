"""Read-only production check: confirmed heatmap identities and existing quote stream."""
import asyncio,json,ssl,time,urllib.request,math
from pathlib import Path
expected=set("NVDA MU SNDK AMD AVGO INTC TSM MRVL ASML LRCX AMAT SKHY ANT AAPL MSFT PANW CRWD ORCL CSCO PLTR LLY GILD MRNA UNH MSTR COIN HOOD IREN GEV LNG XOM CVX SPCX META GOOGL APP JPM V BRKB MA WMT COST KO PEP BE UBER CAT VRT TSLA AMZN HD BKNG".split())
ctx=ssl._create_unverified_context()
def emit(k,v): print(k+"="+json.dumps(v,ensure_ascii=False),flush=True)
def valid(x): return type(x.get("change_pct")) in (float,int) and math.isfinite(x["change_pct"])
try:
    req=urllib.request.Request("https://127.0.0.1/market/us-industries?include_stocks=1&view=heatmap",headers={"Host":"quotes.gaemigtp.com"})
    with urllib.request.urlopen(req,context=ctx,timeout=35) as r: data=json.load(r)
    rows={x["symbol"]:x for s in data.get("items",[]) for x in s.get("featured_stocks",[]) if x.get("symbol") in expected}
    emit("FEATURED",{"count":len(rows),"missing":sorted(expected-rows.keys()),"with_change":sorted(k for k,x in rows.items() if valid(x))})
except Exception as e: emit("MAP_ERROR",type(e).__name__)
try:
    data=json.loads(Path("/var/lib/gaemigtp-news/kiwoom-us-top100-news.json").read_text())
    rows={x["symbol"]:x.get("exchange") for x in data.get("items",[]) if x.get("symbol") in expected}
    emit("RANK_IDENTITIES",rows)
except Exception as e: emit("RANK_ERROR",type(e).__name__)
async def probe():
    import websockets
    async with websockets.connect("wss://quotes.gaemigtp.com/ws/us-live-quotes",host="127.0.0.1",port=443,ssl=ctx,origin="https://gaemigtp-main.pages.dev",open_timeout=8,close_timeout=2,max_size=2000000) as ws:
        deadline=time.monotonic()+20
        seen={}
        while time.monotonic()<deadline:
            try: m=json.loads(await asyncio.wait_for(ws.recv(),timeout=max(.1,deadline-time.monotonic())))
            except asyncio.TimeoutError: break
            if m.get("type") not in ("quotes","industry-quotes"): continue
            for x in m.get("items",[]):
                k=x.get("symbol")
                if k in expected:
                    seen[k]=x
        emit("LIVE",{"seen":len(seen),"with_change":len([x for x in seen.values() if valid(x)]),"missing":sorted(expected-seen.keys()),"no_change":sorted(k for k,x in seen.items() if not valid(x)),"stale":sorted(k for k,x in seen.items() if x.get("stale"))})
try: asyncio.run(probe())
except Exception as e: emit("LIVE_ERROR",type(e).__name__)
