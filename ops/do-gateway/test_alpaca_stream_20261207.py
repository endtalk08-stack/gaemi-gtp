"""Bounded private news stream test; no publishing, no AI calls, no credential output."""
import os,json,time,datetime,asyncio,importlib.util
from pathlib import Path
from collections import Counter
def first(*names): return next((os.environ[n] for n in names if os.environ.get(n)),None)
key=first("APCA_API_KEY_ID","ALPACA_API_KEY_ID","ALPACA_API_KEY","ALPACA_KEY_ID","ALPACA_KEY")
secret=first("APCA_API_SECRET_KEY","ALPACA_API_SECRET_KEY","ALPACA_API_SECRET","ALPACA_SECRET_KEY","ALPACA_SECRET")
if not key or not secret: raise SystemExit("missing_credentials")
r=json.loads(Path("/var/lib/gaemigtp-news/kiwoom-us-top100-news.json").read_text())
if r.get("source")!="kiwoom" or r.get("market")!="US" or len(r.get("items",[]))!=100: raise SystemExit("ranking_invalid")
top={str(x["symbol"]).upper() for x in r["items"]}
URL="wss://stream.data.alpaca.markets/v1beta1/news"
print("STREAM_CLIENTS="+json.dumps({n:importlib.util.find_spec(n) is not None for n in ("websocket","websockets","aiohttp")}),flush=True)
seen=set();stats=Counter();samples=[]
def inspect(raw,stage):
    obj=json.loads(raw)
    for m in obj if isinstance(obj,list) else [obj]:
        t=m.get("T")
        if t=="error":
            print("STREAM_PROVIDER_ERROR="+json.dumps({"stage":stage,"code":m.get("code")}),flush=True)
            raise RuntimeError("provider_error")
        if t=="success":
            msg=m.get("msg")
            if msg in ("connected","authenticated"):
                print("STREAM_"+msg.upper()+"=true",flush=True)
                stats[msg]+=1
        elif t=="subscription":
            ok="*" in m.get("news",[])
            print("STREAM_SUBSCRIBED="+json.dumps({"all_news":ok}),flush=True)
            if ok: stats["subscription"]+=1
        elif t=="n":
            stats["messages"]+=1
            i=m.get("id")
            if not isinstance(i,int):stats["invalid_id"]+=1;continue
            if i in seen:stats["duplicate_id"]+=1;continue
            seen.add(i)
            match=top.intersection(str(s).upper() for s in m.get("symbols",[]))
            if match:stats["top100"]+=1
            delay=None
            try:delay=round((datetime.datetime.now(datetime.timezone.utc)-datetime.datetime.fromisoformat(m["created_at"].replace("Z","+00:00"))).total_seconds(),2)
            except Exception:stats["invalid_timestamp"]+=1
            if len(samples)<5:
                sample={"id":i,"source":m.get("source"),"symbols":m.get("symbols"),"top100":sorted(match),"created_at":m.get("created_at"),"provider_age_seconds":delay,"headline_present":bool(m.get("headline")),"summary_present":bool(m.get("summary")),"body_present":bool(m.get("content"))}
                samples.append(sample)
                print("STREAM_SAMPLE="+json.dumps(sample),flush=True)
auth=json.dumps({"action":"auth","key":key,"secret":secret})
subscribe=json.dumps({"action":"subscribe","news":["*"]})
async def run():
    if importlib.util.find_spec("websockets"):
        import websockets
        async with websockets.connect(URL,open_timeout=10,close_timeout=2,max_size=2**21,ping_interval=15,ping_timeout=8) as ws:
            inspect(await asyncio.wait_for(ws.recv(),8),"connect")
            await ws.send(auth)
            inspect(await asyncio.wait_for(ws.recv(),8),"auth")
            if not stats["authenticated"]: raise RuntimeError("no_auth_ack")
            await ws.send(subscribe)
            deadline=time.monotonic()+45
            while time.monotonic()<deadline:
                try: inspect(await asyncio.wait_for(ws.recv(),min(5,max(.1,deadline-time.monotonic()))),"receive")
                except asyncio.TimeoutError: pass
    elif importlib.util.find_spec("aiohttp"):
        import aiohttp
        async with aiohttp.ClientSession() as session:
            async with session.ws_connect(URL,timeout=10,heartbeat=15,max_msg_size=2**21) as ws:
                inspect((await ws.receive(timeout=8)).data,"connect")
                await ws.send_str(auth)
                inspect((await ws.receive(timeout=8)).data,"auth")
                if not stats["authenticated"]: raise RuntimeError("no_auth_ack")
                await ws.send_str(subscribe)
                deadline=time.monotonic()+45
                while time.monotonic()<deadline:
                    try:
                        msg=await ws.receive(timeout=min(5,max(.1,deadline-time.monotonic())))
                        if msg.type==aiohttp.WSMsgType.TEXT:inspect(msg.data,"receive")
                        else:raise RuntimeError("connection_closed")
                    except asyncio.TimeoutError:pass
    elif importlib.util.find_spec("websocket"):
        import websocket
        ws=websocket.create_connection(URL,timeout=8)
        try:
            inspect(ws.recv(),"connect");ws.send(auth);inspect(ws.recv(),"auth")
            if not stats["authenticated"]:raise RuntimeError("no_auth_ack")
            ws.send(subscribe)
            deadline=time.monotonic()+45
            while time.monotonic()<deadline:
                ws.settimeout(min(5,max(.1,deadline-time.monotonic())))
                try:inspect(ws.recv(),"receive")
                except websocket.WebSocketTimeoutException:pass
        finally:ws.close()
    else:raise RuntimeError("no_installed_websocket_client")
try:asyncio.run(run())
except Exception as e:
    print("STREAM_TEST_ERROR="+type(e).__name__,flush=True)
    raise SystemExit(2)
finally:print("STREAM_RESULT="+json.dumps({"counts":dict(stats),"unique_news":len(seen),"published":False,"ai_calls":0}),flush=True)
if not stats["subscription"]:raise SystemExit("subscription_unconfirmed")
