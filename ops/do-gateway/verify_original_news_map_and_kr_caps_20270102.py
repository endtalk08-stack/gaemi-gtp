"""Read-only existing news-map verification and two missing KR sample caps.
No orders, classification changes or direct subscriptions."""
import sys, os, json, ssl, http.client, socket, pathlib, shlex, math
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.kiwoom_us_top20_api import _featured_approved, _FEATURED_INDUSTRY_STOCKS
from backend.providers.sector_map_registry import US_MAP_EXCLUDED_SYMBOLS
approved=_featured_approved()
assert len(approved)==50 and not set(approved)&US_MAP_EXCLUDED_SYMBOLS
assert not "HOOD" in approved and {"MSTR","COIN","IREN","NVDA","MU","AVGO","AMD"} <= set(approved)
class Origin(http.client.HTTPSConnection):
    def connect(self):
        self.sock=self._context.wrap_socket(socket.create_connection(("127.0.0.1",443),timeout=12),server_hostname=self.host)
try:
    ctx=ssl.create_default_context(cafile="/var/lib/gaemigtp-news/quotes-origin.crt")
    ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    c=Origin("quotes.gaemigtp.com",timeout=45,context=ctx)
    try:
        c.request("GET","/market/us-industries?include_stocks=1&view=heatmap",headers={"Origin":"https://gaemigtp-main.pages.dev"})
        res=c.getresponse();d=json.loads(res.read(2_000_000))
    finally:c.close()
    by={}
    for g in d.get("items",[]):
        for row in g.get("stocks",[])+g.get("featured_stocks",[]):
            s=row.get("symbol")
            if s in approved and row.get("exchange")==approved[s]:
                old=by.get(s,{})
                by[s]={**old,**{k:v for k,v in row.items() if v is not None}}
    caps={s:row.get("market_cap_usd") for s,row in by.items() if type(row.get("market_cap_usd")) in (int,float) and row["market_cap_usd"]>0}
    rates={s:row.get("change_pct") for s,row in by.items() if type(row.get("change_pct")) in (int,float) and math.isfinite(row["change_pct"])}
    btc=[s.get("symbol") for g in d.get("items",[]) if g.get("key")=="bitcoin_related" for s in g.get("featured_stocks",[])]
    print("LEGACY_MAP_CHECK="+json.dumps({"requested":len(approved),"groups":len(_FEATURED_INDUSTRY_STOCKS),"http":res.status,"actual_cap_count":len(caps),"actual_rate_count":len(rates),"bitcoin":btc,"missing_caps":sorted(set(approved)-set(caps)),"groups_received":sorted(set(x.get("key") for x in d.get("items",[]))&set(_FEATURED_INDUSTRY_STOCKS))},ensure_ascii=False),flush=True)
except Exception as exc:print("LEGACY_MAP_ERROR="+type(exc).__name__,flush=True)
try:
    for line in pathlib.Path("/var/lib/gaemigtp-news/kis.env").read_text().splitlines():
        for part in shlex.split(line,comments=True):
            if "=" in part:
                k,v=part.split("=",1)
                if k in ("KIS_APP_KEY","KIS_APP_SECRET"):os.environ.setdefault(k,v)
    from backend.providers.broadcast_etf_ranks import auth,read,number
    creds=auth()
    for symbol in ("005930","298040","316140"):
        try:
            q=read("/uapi/domestic-stock/v1/quotations/inquire-price","FHKST01010100",{"FID_COND_MRKT_DIV_CODE":"J","FID_INPUT_ISCD":symbol},creds).get("output",{})
            returned=str(q.get("stck_shrn_iscd") or symbol).strip()
            cap=number(q.get("hts_avls"))
            if returned!=symbol or cap is None or cap<=0:raise ValueError("invalid_cap")
            print("KR_SAMPLE_CAP="+json.dumps({"symbol":symbol,"cap_hundred_million_krw":cap,"price":number(q.get("stck_prpr")),"shares":number(q.get("lstn_stcn"))},ensure_ascii=False),flush=True)
        except Exception as exc:print("KR_SAMPLE_CAP_ERROR="+symbol+":"+type(exc).__name__,flush=True)
except Exception as exc:print("KR_SAMPLE_CAP_AUTH_ERROR="+type(exc).__name__,flush=True)
