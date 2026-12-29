"""Read-only diagnosis of the broadcast ranking API; no secrets, no cache writes."""
import sys,os,json,datetime as dt,ssl,socket,http.client
from pathlib import Path
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.providers import broadcast_etf_ranks as kr
from backend.providers import broadcast_us_etf_ranks as us
from backend.kis_broadcast_sector_etfs import CLOSE_ETFS,_regular_header_close_row
now=dt.datetime.now(dt.timezone.utc)
class Origin(http.client.HTTPSConnection):
    def connect(self):
        self.sock=self._context.wrap_socket(socket.create_connection(("127.0.0.1",443),timeout=12),server_hostname=self.host)
def get(path):
    ctx=ssl.create_default_context(cafile="/var/lib/gaemigtp-news/quotes-origin.crt")
    ctx.verify_flags|=ssl.VERIFY_X509_PARTIAL_CHAIN
    c=Origin("quotes.gaemigtp.com",timeout=25,context=ctx)
    try:
        c.request("GET",path,headers={"Origin":"https://gaemigtp-main.pages.dev"})
        r=c.getresponse()
        return json.loads(r.read(4000000))
    finally:c.close()
def out(tag,x):print(tag+"="+json.dumps(x,ensure_ascii=False),flush=True)
def existing_env():
    p=Path("/var/lib/gaemigtp-news/kis.env")
    fields={"KIS_APP_KEY","KIS_APP_SECRET"}
    if all(os.environ.get(k) for k in fields):return
    if p.is_symlink() or not p.is_file() or not os.access(p,os.R_OK):raise RuntimeError("existing_service_env_unavailable")
    for l in p.read_text(encoding="utf-8").splitlines():
        k,sep,v=l.strip().removeprefix("export ").partition("=")
        if sep and k.strip() in fields and not os.environ.get(k.strip()):
            os.environ[k.strip()]=v.strip().strip("'\\\"")
for m in ("kr","us"):
    try:
        d=get("/market/us-industries?view="+m+"-etf-ranks")
        out(m+"_board",{k:d.get(k) for k in ("session_date","mode","as_of","fetched_at","stale","partial","error")}|{"items":[{k:r.get(k) for k in ("code","name","change_pct","rank")} for r in d.get("items",[])]})
    except Exception as e:out(m+"_board_error",type(e).__name__)
try:
    d=get("/market/us-industry-etf-quotes")
    h=d.get("sector_etf_header",{})
    out("us_header",{"keys":list(d),"session_date":h.get("session_date"),"expected":list(us.US_ETFS),"rows":[{k:x.get(k) for k in ("symbol","session_date","change_pct")} for x in h.get("items",[]) if x.get("symbol") in us.US_ETFS]})
except Exception as e:out("us_header_error",type(e).__name__)
existing_env()
creds=kr.auth()
params={}
for i,s in enumerate(kr.KR_ETFS,1):params.update({f"FID_COND_MRKT_DIV_CODE_{i}":"J",f"FID_INPUT_ISCD_{i}":s})
try:
    d=kr.read("/uapi/domestic-stock/v1/quotations/intstock-multprice","FHKST11300006",params,creds)
    out("kr_mult",{"keys":list(d),"rows":[{k:x.get(k) for k in ("inter_shrn_iscd","inter_kor_isnm","inter2_prpr","inter2_prdy_clpr","prdy_ctrt","prdy_vrss_sign")} for x in d.get("output",[])]})
    try:out("kr_parsed",kr.kr_etf_rows(creds,lambda *a:d))
    except Exception as e:out("kr_parse_error",str(e))
except Exception as e:out("kr_mult_error",type(e).__name__+":"+str(e)[:100])
for code in ("463250","487240","305720","091160"):
    try:
        d=kr.read("/uapi/etfetn/v1/quotations/inquire-component-stock-price","FHKST121600C0",{"FID_COND_MRKT_DIV_CODE":"J","FID_INPUT_ISCD":code,"FID_COND_SCR_DIV_CODE":"11216"},creds)
        out("kr_members_"+code,{"keys":list(d),"count":len(d.get("output2",[])),"sample":d.get("output2",[])[:2]})
        try:out("kr_members_parsed_"+code,kr.kr_members(code,creds,True,lambda *a:d))
        except Exception as e:out("kr_members_error_"+code,str(e))
    except Exception as e:out("kr_members_request_"+code,type(e).__name__+":"+str(e)[:100])
# Check 22 ETF daily responses on the actual target day, no use of stale prices.
mode,day=us.us_phase(now)
if mode=="close":
    results=[]
    for sym in us.US_ETFS:
        ex=CLOSE_ETFS.get(sym)
        if not ex:
            results.append({"symbol":sym,"error":"exchange_missing"});continue
        try:
            d=kr.read("/uapi/overseas-price/v1/quotations/dailyprice","HHDFS76240000",
                {"AUTH":"","EXCD":ex,"SYMB":sym,"GUBN":"0","BYMD":day.replace("-",""),"MODP":"0"},creds)
            exact=_regular_header_close_row(sym,ex,d,dt.date.fromisoformat(day))
            results.append({"symbol":sym,"exchange":ex,"exact":exact,"identity":(d.get("output1") or {}).get("rsym"),"dates":[x.get("xymd") for x in d.get("output2",[])[:3]]})
        except Exception as e:results.append({"symbol":sym,"error":type(e).__name__+":"+str(e)[:100]})
    out("us_dated_closes",{"day":day,"results":results})
