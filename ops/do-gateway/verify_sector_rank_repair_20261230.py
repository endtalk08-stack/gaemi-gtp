"""Read-only verification of current sector rankings via the actual broadcast route."""
import sys,json,ssl,socket,http.client,time,datetime as dt
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.providers import broadcast_etf_ranks as kr,broadcast_us_etf_ranks as us
class Origin(http.client.HTTPSConnection):
    def connect(self):
        self.sock=self._context.wrap_socket(socket.create_connection(("127.0.0.1",443),timeout=12),server_hostname=self.host)
def get(market):
    ctx=ssl.create_default_context(cafile="/var/lib/gaemigtp-news/quotes-origin.crt")
    ctx.verify_flags|=ssl.VERIFY_X509_PARTIAL_CHAIN
    c=Origin("quotes.gaemigtp.com",timeout=25,context=ctx)
    try:
        c.request("GET","/market/us-industries?view="+market+"-etf-ranks",headers={"Origin":"https://gaemigtp-main.pages.dev"})
        r=c.getresponse()
        return r.status,json.loads(r.read(4000000))
    finally:c.close()
expect={"kr":(kr.KR_SOURCE,len(kr.KR_ETFS),kr.kr_phase),"us":(us.US_SOURCE,len(us.US_ETFS),us.us_phase)}
result={}
done=set()
deadline=time.monotonic()+160
while time.monotonic()<deadline and len(done)<2:
    for m,(source,count,phase) in expect.items():
        if m in done:continue
        try:
            status,d=get(m);now=dt.datetime.now(dt.timezone.utc);mode,day=phase(now)
            result[m]={k:d.get(k) for k in ("session_date","mode","as_of","fetched_at","stale","partial","members_partial","valid_count","sector_count","error")}
            result[m]["status"]=status
            if status==200 and d.get("mode")==mode and d.get("session_date")==day and d.get("stale") is False and kr.valid_snapshot(d,m,source,count,now):
                result[m]["top3"]=[{k:r.get(k) for k in ("code","name","change_pct","rank","stocks")} for r in d["items"][:3]]
                result[m]["weak3"]=[{k:r.get(k) for k in ("code","name","change_pct","rank","stocks")} for r in d["weak_items"]]
                done.add(m)
        except Exception as e:result[m]={"error":type(e).__name__+":"+str(e)[:100]}
    if len(done)<2:time.sleep(5)
print("ETF_RANK_REPAIR="+json.dumps({"ok":len(done)==2,"verified":sorted(done),"markets":result},ensure_ascii=False),flush=True)
raise SystemExit(0 if len(done)==2 else 1)
