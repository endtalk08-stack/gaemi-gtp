"""Read-only check of the active KR rank refresh; no AI or order actions."""
import datetime as dt
import http.client,json,socket,ssl,sys,time
from unittest.mock import patch
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.providers import broadcast_etf_ranks as kr
from backend.providers import broadcast_us_etf_ranks as us
with patch.object(kr,"cached",return_value={}) as cached:
    kr.kr_snapshot()
    assert cached.call_args.kwargs["ttl"]==60
with patch.object(us,"cached",return_value={}) as cached:
    us.us_snapshot()
    assert cached.call_args.kwargs["ttl"]==300
class Origin(http.client.HTTPSConnection):
    def connect(self):
        self.sock=self._context.wrap_socket(socket.create_connection(("127.0.0.1",443),timeout=12),server_hostname=self.host)
ctx=ssl.create_default_context(cafile="/var/lib/gaemigtp-news/quotes-origin.crt")
ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
def read():
    c=Origin("quotes.gaemigtp.com",timeout=25,context=ctx)
    try:
        c.request("GET","/market/us-industries?view=kr-etf-ranks&part=rank",headers={"Origin":"https://gaemigtp-main.pages.dev"})
        r=c.getresponse()
        data=json.loads(r.read(2_000_000))
        if r.status==200 and data.get("ok"):
            assert data["sector_count"]==17 and "fixed_quotes" not in data and "benchmarks" not in data
            return data
    finally:c.close()
def fresh(after=None):
    for _ in range(6):
        d=read()
        if d and not d.get("stale") and (after is None or d["fetched_at"]>after):
            return d
        time.sleep(5)
    raise RuntimeError("KR rank freshness unavailable")
first=fresh()
print("KR_RANK_FIRST",first["mode"],first["fetched_at"],flush=True)
if first["mode"]=="live":
    age=(dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(first["fetched_at"])).total_seconds()
    time.sleep(max(0,61-age))
    second=fresh(first["fetched_at"])
    delta=(dt.datetime.fromisoformat(second["fetched_at"])-dt.datetime.fromisoformat(first["fetched_at"])).total_seconds()
    print("KR_RANK_REFRESH_PASS",second["fetched_at"],"interval_s",round(delta,1),flush=True)
    assert 55<=delta<=100
print("KR_SECTOR_CADENCE_PASS kr=60 us=300",flush=True)
