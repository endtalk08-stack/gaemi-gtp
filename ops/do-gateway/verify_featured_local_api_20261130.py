"""Read-only local TLS API and existing outbound quote snapshot (not Kiwoom registration)."""
import base64, http.client, json, os, socket, ssl, struct, time
from pathlib import Path
TARGET={"NVDA","TSM","AVGO","AMD","MU","SKHY","ANT","MSFT","AAPL","PLTR","ORCL","CRM"}
# Loopback only, no credentials. Origin TLS uses Cloudflare origin certificates.
ctx=ssl._create_unverified_context()
def emit(key,value): print(key+"="+json.dumps(value,ensure_ascii=False),flush=True)
def bare(s): return str(s or "").upper().removesuffix(".O").removesuffix(".N").removesuffix(".K")
def get(path):
    c=http.client.HTTPSConnection("127.0.0.1",443,context=ctx,timeout=20)
    try:
        c.request("GET",path,headers={"Host":"quotes.gaemigtp.com"})
        r=c.getresponse()
        data=json.loads(r.read())
        emit("HTTP",{"path":path,"status":r.status,"ok":data.get("ok")})
        return data
    finally: c.close()
data=get("/market/us-industries?include_stocks=1&view=heatmap")
for sector in data.get("items",[]):
    stocks=sector.get("stocks",[])
    emit("GROUP",{"key":sector.get("key"),"symbols":[bare(x.get("symbol")) for x in stocks],
        "featured":[{"symbol":x.get("symbol"),"exchange":x.get("exchange"),"name":x.get("name"),"price_present":type(x.get("price")) in (float,int),"change_present":type(x.get("change_pct")) in (float,int)} for x in stocks if bare(x.get("symbol")) in TARGET]})
for path in ("/market/us-etf-quotes","/market/us-industry-etf-quotes"):
    d=get(path);emit("ETF_COUNT",{"path":path,"count":len(d.get("items",[]))})
try:
    with ctx.wrap_socket(socket.create_connection(("127.0.0.1",443),timeout=5),server_hostname="quotes.gaemigtp.com") as s:
        s.settimeout(3)
        key=base64.b64encode(os.urandom(16)).decode()
        req=("GET /ws/us-live-quotes HTTP/1.1\r\nHost: quotes.gaemigtp.com\r\nOrigin: https://gaemigtp-main.pages.dev\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: "+key+"\r\n\r\n")
        s.sendall(req.encode())
        f=s.makefile("rb")
        status=f.readline().decode(errors="replace").strip()
        while True:
            line=f.readline()
            if line in (b"\r\n",b""): break
        emit("WS_STATUS",status)
        if " 101 " in status:
            groups={}
            deadline=time.monotonic()+6
            while time.monotonic()<deadline and not {"quotes","industry-quotes","market-etf-quotes"}.issubset(groups):
                h=f.read(2)
                if len(h)!=2: break
                n=h[1]&127
                if n==126:n=struct.unpack("!H",f.read(2))[0]
                elif n==127:n=struct.unpack("!Q",f.read(8))[0]
                if n>2000000:break
                payload=f.read(n)
                if h[0]&15!=1:continue
                obj=json.loads(payload)
                typ=obj.get("type")
                if typ in ("quotes","industry-quotes","market-etf-quotes"):
                    rows=obj.get("items",[])
                    groups[typ]=[{"symbol":bare(x.get("symbol")),"exchange":x.get("exchange"),"stale":x.get("stale"),"change_present":type(x.get("change_pct")) in (int,float)} for x in rows]
            for typ,rows in groups.items():
                emit("WS_GROUP",{"type":typ,"count":len(rows),"symbols":[x["symbol"] for x in rows],"featured":[x for x in rows if x["symbol"] in TARGET]})
except Exception as e:emit("WS_ERROR",type(e).__name__)
print("READ_ONLY_COMPLETE",flush=True)
