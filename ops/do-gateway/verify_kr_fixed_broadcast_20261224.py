"""Read-only verification of deployed domestic dashboard and US route."""
import http.client,json,socket,ssl
class Origin(http.client.HTTPSConnection):
    def connect(self):
        s=socket.create_connection(("127.0.0.1",443),timeout=12)
        self.sock=self._context.wrap_socket(s,server_hostname=self.host)
def get(path):
    ctx=ssl.create_default_context(cafile="/var/lib/gaemigtp-news/quotes-origin.crt")
    ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    c=Origin("quotes.gaemigtp.com",timeout=25,context=ctx)
    try:
        c.request("GET",path,headers={"Origin":"https://gaemigtp-main.pages.dev"})
        r=c.getresponse()
        return r.status,json.loads(r.read(1500000))
    finally:c.close()
def emit(k,d):print(k+"="+json.dumps(d,ensure_ascii=False),flush=True)
status,d=get("/market/us-industries?view=kr-strong")
f=d.get("fixed_quotes",{}); w=d.get("weak_items",[])
emit("KR_DASHBOARD_LIVE",{"http":status,"ok":d.get("ok"),"as_of":d.get("as_of"),"stale":d.get("stale"),"dashboard_stale":d.get("dashboard_stale"),"fixed_count":len(f),"fixed_valid":sum(isinstance(v.get("change_pct"),(int,float)) and v.get("price",0)>0 for v in f.values()),"ranks":[[x.get("rank"),x.get("name"),x.get("change_pct"),len(x.get("stocks",[]))] for x in d.get("items",[])],"weak":[[x.get("rank"),x.get("name"),x.get("change_pct"),len(x.get("stocks",[]))] for x in w],"benchmarks":d.get("benchmarks")})
assert status==200 and d.get("ok") and len(f)==30 and len(w)==3
status,u=get("/market/us-industries?include_stocks=1&view=heatmap")
emit("US_UNCHANGED",{"http":status,"ok":u.get("ok"),"count":len(u.get("items",[]))})
assert status==200 and u.get("ok")
for i in ("sox","us-10y"):
    status,u=get("/market/us-etf-quotes?indicator="+i)
    emit("INDICATOR",{"id":i,"http":status,"ok":u.get("ok"),"price":u.get("price"),"as_of":u.get("as_of"),"change_pct":u.get("change_pct")})
