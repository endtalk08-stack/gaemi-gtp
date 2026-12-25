"""One-time read-only ETF comparison, no trading or server changes."""
import json, os, shlex, sys, time, urllib.parse, urllib.request, math, http.client, socket, ssl
from pathlib import Path
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.kis_night_futures_feed import get_access_token, REST_BASE

def emit(k,v): print(k+"="+json.dumps(v,ensure_ascii=False),flush=True)
def num(v):
    try:
        x=float(str(v).replace(",",""))
        return x if math.isfinite(x) else None
    except (ValueError,TypeError): return None
def signed(v,sign):
    n=num(v)
    if n is None:return None
    if str(sign) in ("4","5"):return -abs(n)
    if str(sign) in ("1","2"):return abs(n)
    return n

# Reuse the verified existing read-only service route, with its pinned origin certificate.
class Origin(http.client.HTTPSConnection):
    def connect(self):
        self.sock=self._context.wrap_socket(socket.create_connection(("127.0.0.1",443),timeout=12),server_hostname=self.host)
try:
    ctx=ssl.create_default_context(cafile="/var/lib/gaemigtp-news/quotes-origin.crt")
    ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    c=Origin("quotes.gaemigtp.com",timeout=25,context=ctx)
    try:
        c.request("GET","/market/us-industry-etf-quotes",headers={"Origin":"https://gaemigtp-main.pages.dev"})
        r=c.getresponse(); d=json.loads(r.read(1500000))
        h=d.get("sector_etf_header") or {}
        rows=[{k:x.get(k) for k in ("symbol","change_pct","session_date","price","source")} for x in h.get("items",[]) if x.get("symbol")!="IBIT" and num(x.get("change_pct")) is not None]
        emit("US_ETF_CLOSE",{"http":r.status,"session_date":h.get("session_date"),"mode":h.get("mode"),"count":len(rows),"ranked":sorted(rows,key=lambda x:num(x["change_pct"]),reverse=True)})
    finally:c.close()
except Exception as exc:emit("US_ETF_ERROR",type(exc).__name__)
# Existing credential path and shared token helper; never emit credentials.
try:
    for line in Path("/var/lib/gaemigtp-news/kis.env").read_text().splitlines():
        for part in shlex.split(line,comments=True):
            if "=" in part:
                name,value=part.split("=",1)
                if name in ("KIS_APP_KEY","KIS_APP_SECRET"):os.environ.setdefault(name,value)
except (OSError,ValueError):pass
key,secret=os.getenv("KIS_APP_KEY","").strip(),os.getenv("KIS_APP_SECRET","").strip()
if not key or not secret:emit("KIS_ERROR","credentials_unavailable");raise SystemExit(0)
try:token=get_access_token(key,secret)
except Exception as exc:emit("KIS_ERROR",type(exc).__name__);raise SystemExit(0)
def query(path,tr,params):
    req=urllib.request.Request(REST_BASE+path+"?"+urllib.parse.urlencode(params),headers={"authorization":"Bearer "+token,"appkey":key,"appsecret":secret,"tr_id":tr,"custtype":"P"})
    try:
        with urllib.request.urlopen(req,timeout=8) as r:return json.load(r)
    except Exception as e:return {"error":type(e).__name__}
    finally:time.sleep(.7)

# Explicit selected one-fund-per-theme sample, not an all-ETF rank.
universe={"091160":"반도체","0105D0":"AI소프트웨어","445290":"로봇","487240":"AI전력설비","0098F0":"원자력","305720":"2차전지","091180":"자동차","0115D0":"조선","463250":"방산·우주","266420":"헬스케어","102970":"증권","091170":"은행","0008T0":"화장품","117460":"에너지화학","139220":"건설","138530":"LG그룹","266360":"콘텐츠"}
rows=[]
for sym,label in universe.items():
    d=query("/uapi/etfetn/v1/quotations/inquire-price","FHPST02400000",{"FID_COND_MRKT_DIV_CODE":"J","FID_INPUT_ISCD":sym})
    x=d.get("output") or {}
    rate=signed(x.get("prdy_ctrt"),x.get("prdy_vrss_sign"))
    price=num(x.get("stck_prpr"))
    row={"ticker":sym,"label":label,"rate":rate,"price":price,"result":d.get("rt_cd"),"error":d.get("error"),"date":x.get("stck_bsop_date"),"change":x.get("prdy_vrss")}
    if d.get("rt_cd")=="0" and rate is not None and price is not None and price>0:rows.append(row)
    else:emit("KR_ETF_MISSING",row)
rows.sort(key=lambda x:x["rate"],reverse=True)
emit("KR_ETF_RANKS",{"sample":len(universe),"valid":len(rows),"rows":rows})
if len(rows)!=len(universe):raise SystemExit(0)
for rank,side,etf in [(i+1,"strong",x) for i,x in enumerate(rows[:3])]+[(i+1,"weak",x) for i,x in enumerate(reversed(rows[-3:]))]:
    d=query("/uapi/etfetn/v1/quotations/inquire-component-stock-price","FHKST121600C0",{"FID_COND_MRKT_DIV_CODE":"J","FID_INPUT_ISCD":etf["ticker"],"FID_COND_SCR_DIV_CODE":"11216"})
    parts=[]
    for x in d.get("output2") or []:
        sym=str(x.get("stck_shrn_iscd") or "").strip();name=x.get("hts_kor_isnm")
        cap=num(x.get("hts_avls"));rate=signed(x.get("tday_rsfl_rate"),x.get("prdy_vrss_sign"))
        if not sym or not name or rate is None or cap is None or cap<=0:continue
        parts.append({"ticker":sym,"name":name,"rate":rate,"cap":cap,"weight":num(x.get("etf_cnfg_issu_rlim"))})
    candidates=sorted(parts,key=lambda x:x["cap"],reverse=True)[:10]
    selected=sorted(candidates,key=lambda x:x["rate"],reverse=side=="strong")[:3]
    emit("KR_ETF_MEMBERS",{"side":side,"rank":rank,"etf":etf,"result":d.get("rt_cd"),"error":d.get("error"),"total":len(d.get("output2") or []),"valid":len(parts),"selected":selected})
