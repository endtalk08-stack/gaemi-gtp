"""Read-only deployed quote verification: no orders, AI calls, or writes."""
import http.client, inspect, json, math, socket, ssl, sys, time
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import kiwoom_us_top20_api as api, kr_sector_why_up
from backend.providers import kiwoom_kr_sectors as kr
assert kr.CENTER_STOCK_TTL == 30
assert "_start_kis_night_futures_feed()" not in inspect.getsource(api.main)
assert "night-futures-quote" not in inspect.getsource(api.Handler._serve_qqq_websocket)
assert "&part=rank" in inspect.getsource(kr_sector_why_up.get_rank)

class Origin(http.client.HTTPSConnection):
    def connect(self):
        self.sock=self._context.wrap_socket(socket.create_connection(("127.0.0.1",443),timeout=12),server_hostname=self.host)

ctx=ssl.create_default_context(cafile="/var/lib/gaemigtp-news/quotes-origin.crt")
ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
def read(path):
    c=Origin("quotes.gaemigtp.com",timeout=30,context=ctx)
    try:
        c.request("GET",path,headers={"Origin":"https://gaemigtp-main.pages.dev"})
        r=c.getresponse()
        return r.status,json.loads(r.read(4_000_000))
    finally:c.close()

def valid_number(x):
    return type(x) in (int,float) and math.isfinite(x)
def check(part,verify):
    path="/market/us-industries?view=kr-etf-ranks&part="+part
    for attempt in range(5):
        status,d=read(path)
        if status==200 and d.get("ok") and verify(d):
            print("KR_QUOTE_PART_PASS",part,"fields",sorted(d.keys()),flush=True)
            return d
        print("KR_QUOTE_PART_WAIT",part,status,flush=True)
        time.sleep(5)
    raise RuntimeError("invalid part: "+part)
stocks=check("stocks",lambda d: len(d.get("fixed_quotes",{}))==30 and not any(k in d for k in ("items","weak_items","benchmarks")) and all(valid_number(x["price"]) and valid_number(x["change_pct"]) for x in d["fixed_quotes"].values()))
indices=check("indices",lambda d: not any(k in d for k in ("fixed_quotes","items","weak_items")) and all(any(x.get("id")==i and valid_number(x.get("price")) and valid_number(x.get("change_pct")) for x in d.get("benchmarks",[])) for i in ("kospi","kosdaq")))
rank=check("rank",lambda d:d.get("sector_count")==17 and len(d.get("items",[]))>=3 and not any(k in d for k in ("fixed_quotes","benchmarks")))
status,us=read("/market/us-industries?include_stocks=1&view=heatmap")
assert status==200 and us.get("ok") and us.get("source")=="kiwoom:usa10101" and len(us.get("items",[]))==16
print("QUOTE_CLEANUP_LIVE_PASS stocks=30 indices=2 etf_count=17 us_map_groups=16 night_feed=disabled",flush=True)
