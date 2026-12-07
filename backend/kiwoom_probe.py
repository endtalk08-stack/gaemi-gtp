"""Standalone read-only Kiwoom diagnostic. Does not change the operating quote service."""
import asyncio, json, time
from collections import Counter
from backend.providers.kiwoom_us_quotes import issue_access_token, fetch_us_quote, KiwoomReadOnlyError
from backend.kiwoom_us_live_prices import _parse_price_event
def emit(k,v):
    print(k+"="+json.dumps(v,ensure_ascii=False),flush=True)
async def check(token):
    from websockets.asyncio.client import connect
    uri="wss://api.kiwoom.com:10000/api/us/websocket"
    async with connect(uri,open_timeout=7,close_timeout=2,ping_interval=None,max_size=262144) as ws:
        await ws.send(json.dumps({"trnm":"LOGIN","token":token}))
        end=time.monotonic()+7
        while time.monotonic()<end:
            m=json.loads(await asyncio.wait_for(ws.recv(),max(.1,end-time.monotonic())))
            if m.get("trnm")=="PING": await ws.send(json.dumps(m));continue
            if m.get("trnm")=="LOGIN":
                ok=str(m.get("return_code")) in ("0","0000");emit("LOGIN",ok)
                if not ok:return
                break
        else:return
        for i,symbol in enumerate(("BRKB","BRK.B","BRK-B"),1):
            await ws.send(json.dumps({"trnm":"REG","grp_no":str(i),"refresh":"1","data":[{"item":[{"jmcode":symbol,"stex_tp":"NY"},{"jmcode":"F","stex_tp":"NY"}],"type":["FE"]}]}))
            emit("REGISTER_SENT",symbol)
            end=time.monotonic()+7; counts=Counter();valid=Counter();examples={};ack=None
            while time.monotonic()<end:
                try:m=json.loads(await asyncio.wait_for(ws.recv(),max(.1,end-time.monotonic())))
                except asyncio.TimeoutError:break
                if m.get("trnm")=="PING":await ws.send(json.dumps(m));continue
                if m.get("trnm")=="REG":
                    ack=str(m.get("return_code"));emit("REGISTER_ACK",{"requested":symbol,"code":ack})
                    if ack not in ("0","0000"):break
                if m.get("trnm")!="REAL":continue
                for x in m.get("data",[]):
                    if not isinstance(x,dict) or x.get("type")!="FE":continue
                    raw=str(x.get("item",""))[:40]
                    if not raw.upper().startswith(("BRK","NY:BRK")) and raw not in ("F","F.NY","NY:F"):continue
                    counts[raw]+=1
                    v=x.get("values") or {}
                    if isinstance(v,dict):
                        parsed=_parse_price_event({"trnm":"REAL","data":[x]},{"BRKB":"NY","F":"NY"})
                        if parsed:valid[raw]+=1
                        examples[raw]={"price":str(v.get("10"))[:30],"pct":str(v.get("12"))[:30],"parsed":sorted(parsed)}
            emit("TRACE",{"requested":symbol,"ack":ack,"raw_counts":dict(counts),"parsed_counts":dict(valid),"samples":examples})
            # Remove only the probe's own group; never touch the existing service connection.
            await ws.send(json.dumps({"trnm":"REMOVE","grp_no":str(i),"data":[{"item":[{"jmcode":symbol,"stex_tp":"NY"},{"jmcode":"F","stex_tp":"NY"}],"type":["FE"]}]}))
def main():
    try:
        token=issue_access_token()
        for s in ("BRKB","BRK.B","BRK-B"):
            try:
                q=fetch_us_quote(s,"NY",token=token)
                emit("REST",{"symbol":s,"current":q.get("current"),"change_pct":q.get("change_pct")})
            except KiwoomReadOnlyError as e:emit("REST_ERROR",{"symbol":s,"error":str(e)})
        asyncio.run(check(token))
    except Exception as e:emit("PROBE_ERROR",type(e).__name__);return 1
    return 0
if __name__=="__main__":raise SystemExit(main())
