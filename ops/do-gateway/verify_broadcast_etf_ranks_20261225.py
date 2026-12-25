"""Read-only verification of both new rank routes and unchanged central quotes."""
import http.client,json,socket,ssl,time
class Origin(http.client.HTTPSConnection):
    def connect(self):
        self.sock=self._context.wrap_socket(socket.create_connection(("127.0.0.1",443),timeout=12),server_hostname=self.host)
def get(path):
    ctx=ssl.create_default_context(cafile="/var/lib/gaemigtp-news/quotes-origin.crt")
    ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    c=Origin("quotes.gaemigtp.com",timeout=25,context=ctx)
    try:
        c.request("GET",path,headers={"Origin":"https://gaemigtp-main.pages.dev"})
        r=c.getresponse();return r.status,json.loads(r.read(1500000))
    finally:c.close()
def emit(k,d):print(k+"="+json.dumps(d,ensure_ascii=False),flush=True)
# Warm only the existing quote cache, then trigger each new lazy rank path once.
started=time.monotonic()
while time.monotonic()-started<40:
    code,etf=get("/market/us-industry-etf-quotes")
    h=etf.get("sector_etf_header") or {}
    rows=[x for x in h.get("items",[]) if x.get("session_date")==h.get("session_date")]
    if code==200 and len(rows)>=23:break
    time.sleep(3)
emit("ETF_HEADER",{"count":len(rows),"date":h.get("session_date"),"mode":h.get("mode")})
markets={"kr":"kr-etf-ranks","us":"us-etf-ranks"};done={}
while time.monotonic()-started<110 and len(done)<2:
    for m,view in markets.items():
        if m in done:continue
        status,d=get("/market/us-industries?view="+view)
        if status==200 and d.get("ok"):
            rows=d["items"][:3]+d["weak_items"]
            assert len(rows)==6 and all(len(r["stocks"])==3 for r in rows)
            if m=="kr":assert len(d.get("fixed_quotes",{}))==30
            emit("ETF_BOARD_VERIFIED",{"market":m,"source":d["source"],"count":d["sector_count"],"session_date":d["session_date"],
               "stale":d["stale"],"partial":d.get("partial"),"center":len(d.get("fixed_quotes",{})),
               "rows":[{"name":r["name"],"code":r["code"],"change":r["change_pct"],"members_valid":r.get("member_valid_count"),"stocks":r["stocks"]} for r in rows]})
            done[m]=True
        else:emit("ETF_BOARD_PENDING",{"market":m,"status":status,"error":d.get("error")})
    if len(done)<2:time.sleep(4)
status,u=get("/market/us-industries?include_stocks=1&view=heatmap")
emit("US_CENTER_UNCHANGED",{"status":status,"ok":u.get("ok"),"groups":len(u.get("items",[]))})
assert status==200 and u.get("ok")
assert len(done)==2
