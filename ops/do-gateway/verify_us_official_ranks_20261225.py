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
status,d=get("/market/us-industries?view=us-official-ranks")
emit("US_OFFICIAL_RANKS",{"http":status,**d})
status,u=get("/market/us-industries?include_stocks=1&view=heatmap")
emit("US_CENTER_UNCHANGED",{"http":status,"ok":u.get("ok"),"count":len(u.get("items",[]))})
assert status==200 and u.get("ok")
status,k=get("/market/us-industries?view=kr-strong")
emit("KR_UNCHANGED",{"http":status,"ok":k.get("ok"),"fixed_count":len(k.get("fixed_quotes",{}))})
assert status==200 and k.get("ok")
