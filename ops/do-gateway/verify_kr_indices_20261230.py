"""Verify the existing KRX benchmark feed without changing its source or service."""
import datetime as dt
import http.client
import json
import math
import socket
import ssl
import time

class Origin(http.client.HTTPSConnection):
    def connect(self):
        self.sock = self._context.wrap_socket(socket.create_connection(("127.0.0.1",443),timeout=10),server_hostname=self.host)

def get():
    ctx=ssl.create_default_context(cafile="/var/lib/gaemigtp-news/quotes-origin.crt")
    ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    c=Origin("quotes.gaemigtp.com",timeout=40,context=ctx)
    try:
        c.request("GET","/market/us-industries?view=kr-etf-ranks",headers={"Origin":"https://gaemigtp-main.pages.dev"})
        r=c.getresponse()
        return r.status,json.loads(r.read(2000000))
    finally:
        c.close()

for _ in range(3):
    try:
        status,data=get()
        rows={x["id"]:x for x in data.get("benchmarks",[]) if x["id"] in ("kospi","kosdaq")}
        good=(status==200 and data.get("ok") and data.get("market")=="kr" and set(rows)=={"kospi","kosdaq"} and
              all(type(r.get("price")) in (int,float) and math.isfinite(r["price"]) and r["price"]>0 and
                  type(r.get("change_pct")) in (int,float) and math.isfinite(r["change_pct"]) for r in rows.values()))
        print("KR_INDEX_CHECK="+json.dumps({"status":status,"benchmarks":rows,"session_date":data.get("session_date"),"mode":data.get("mode"),"stale":data.get("stale"),"as_of":data.get("as_of"),"checked_at":dt.datetime.now(dt.timezone.utc).isoformat()},ensure_ascii=False),flush=True)
        if good:
            print("KR_INDEX_VERIFIED",flush=True)
            break
    except Exception as exc:
        print("KR_INDEX_CHECK_ERROR="+type(exc).__name__,flush=True)
    time.sleep(5)
else:
    raise RuntimeError("two valid index benchmarks not returned")
