"""Read-only broadcast route verification; no writes, orders, or restarts."""
import datetime as dt,hashlib,http.client,json,socket,ssl,time
from pathlib import Path
class Origin(http.client.HTTPSConnection):
    def connect(self):
        self.sock=self._context.wrap_socket(socket.create_connection(("127.0.0.1",443),timeout=10),server_hostname=self.host)
def get():
    ctx=ssl.create_default_context(cafile="/var/lib/gaemigtp-news/quotes-origin.crt")
    ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    c=Origin("quotes.gaemigtp.com",timeout=40,context=ctx)
    try:
        c.request("GET","/market/us-industries?view=kr-etf-ranks",headers={"Origin":"https://gaemigtp-main.pages.dev"})
        r=c.getresponse();return r.status,json.loads(r.read(2000000))
    finally:c.close()
src=Path("/opt/gaemigtp-news/app/backend/providers/kiwoom_kr_sectors.py").read_bytes()
print("SOURCE_BLOB="+hashlib.sha1(b"blob "+str(len(src)).encode()+b"\0"+src).hexdigest(),flush=True)
for _ in range(5):
    code,d=get()
    q=d.get("fixed_quotes",{})
    print("CENTER_VERIFY="+json.dumps({"http":code,"ok":d.get("ok"),"source":d.get("fixed_quotes_source"),"as_of":d.get("fixed_quotes_as_of"),"count":len(q),"samsung":q.get("005930"),"hynix":q.get("000660"),"stale":d.get("dashboard_stale"),"side_count":d.get("sector_count"),"rank":[r.get("rank") for r in d.get("items",[])]}),flush=True)
    if code==200 and len(q)==30 and d.get("fixed_quotes_source")=="kis:intstock-multprice:UN" and not d.get("dashboard_stale"):
        assert d.get("sector_count")==17
        stamp=dt.datetime.fromisoformat(d["fixed_quotes_as_of"])
        assert abs((dt.datetime.now(dt.timezone.utc)-stamp).total_seconds())<150
        print("CENTER_VERIFIED",flush=True);break
    time.sleep(5)
else:raise RuntimeError("center not ready")
