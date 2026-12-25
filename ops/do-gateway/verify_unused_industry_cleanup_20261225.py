"""Read-only: verify active broadcast route and preserved central stocks after cleanup."""
import http.client,json,socket,ssl,time
class Origin(http.client.HTTPSConnection):
    def connect(self):
        self.sock=self._context.wrap_socket(socket.create_connection(("127.0.0.1",443),timeout=12),server_hostname=self.host)
def get(path):
    ctx=ssl.create_default_context(cafile="/var/lib/gaemigtp-news/quotes-origin.crt")
    ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    c=Origin("quotes.gaemigtp.com",timeout=40,context=ctx)
    try:
        c.request("GET",path,headers={"Origin":"https://gaemigtp-main.pages.dev"})
        r=c.getresponse();return r.status,json.loads(r.read(2000000))
    finally:c.close()
def emit(key,d):print(key+"="+json.dumps(d,ensure_ascii=False),flush=True)
def board(view):
    for _ in range(10):
        code,data=get("/market/us-industries?view="+view)
        if code==200 and data.get("ok"):return data
        time.sleep(3)
    raise RuntimeError(view+" unavailable")
status,center=get("/market/us-industries?include_stocks=1&view=heatmap")
groups=center.get("items",[])
featured={s.get("symbol") for g in groups for s in g.get("featured_stocks",[]) if s.get("symbol")}
emit("US_CATALOG_ONLY",{"status":status,"source":center.get("source"),"groups":len(groups),"featured_count":len(featured),"ready":center.get("heatmap_ready")})
assert status==200 and center.get("ok") and center.get("source")=="kiwoom:usa10101" and len(groups)==16
kr=board("kr-etf-ranks")
us=board("us-etf-ranks")
for m,d,n in [("kr",kr,17),("us",us,22)]:
    rows=d["items"][:3]+d["weak_items"]
    emit("ETF_RANKS_PRESERVED",{"market":m,"count":d["sector_count"],"stocks":sum(len(r["stocks"]) for r in rows),"fixed_quotes":len(d.get("fixed_quotes",{})),"stale":d.get("stale")})
    assert d["sector_count"]==n and len(rows)==6 and all(len(r["stocks"])==3 for r in rows)
assert len(kr.get("fixed_quotes",{}))==30
assert all(any(x["id"]==k and x["change_pct"] is not None for x in kr["benchmarks"]) for k in ("kospi","kosdaq"))
emit("READ_ONLY_COMPLETE",True)
