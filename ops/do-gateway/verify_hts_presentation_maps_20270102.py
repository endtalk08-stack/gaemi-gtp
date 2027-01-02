"""Read-only verification of the production maps using existing TLS origin."""
import json,sys,ssl,http.client,socket,math
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.providers.sector_map_registry import korean_hts_presentation,load_registry,US_MAP_EXCLUDED_SYMBOLS
from backend.kiwoom_us_top20_api import _featured_approved
class Origin(http.client.HTTPSConnection):
    def connect(self):
        self.sock=self._context.wrap_socket(socket.create_connection(("127.0.0.1",443),timeout=12),server_hostname=self.host)
ctx=ssl.create_default_context(cafile="/var/lib/gaemigtp-news/quotes-origin.crt");ctx.verify_flags|=ssl.VERIFY_X509_PARTIAL_CHAIN
def get(path):
    c=Origin("quotes.gaemigtp.com",timeout=45,context=ctx)
    try:
        c.request("GET",path,headers={"Origin":"https://gaemigtp-main.pages.dev"});r=c.getresponse()
        return r.status,json.loads(r.read(2000000))
    finally:c.close()
def valid_rate(q):return type(q.get("change_pct")) in (int,float) and math.isfinite(q["change_pct"])
status,kr=get("/market/us-industries?view=kr-etf-ranks&part=stocks")
p=korean_hts_presentation();wanted={s["ticker"] for g in p["groups"] for s in g["stocks"]}
actual={s["ticker"] for g in kr.get("fixed_groups",[]) for s in g.get("stocks",[])}
print("KR_HTS_MAP="+json.dumps({"http":status,"view":kr.get("fixed_selection_view"),"groups":len(kr.get("fixed_groups",[])),"stock_count":len(actual),"match":actual==wanted,"actual_rates":len([t for t in actual if valid_rate(kr.get("fixed_quotes",{}).get(t,{}))]),"labels":[g["label"] for g in kr.get("fixed_groups",[])]},ensure_ascii=False),flush=True)
assert status==200 and actual==wanted and len(actual)==30 and kr.get("fixed_selection_view")==p["view"] and len(load_registry()["groups"])==11
status,us=get("/market/us-industries?include_stocks=1&view=heatmap")
approved=_featured_approved();rows={}
for g in us.get("items",[]):
    for row in g.get("stocks",[])+g.get("featured_stocks",[]):
        s=row.get("symbol")
        if s in approved and row.get("exchange")==approved[s]:
            rows[s]={**rows.get(s,{}),**{k:v for k,v in row.items() if v is not None}}
caps={s for s,r in rows.items() if type(r.get("market_cap_usd")) in (float,int) and r["market_cap_usd"]>0}
btc=[s["symbol"] for g in us.get("items",[]) if g.get("key")=="bitcoin_related" for s in g.get("featured_stocks",[])]
print("US_ORIGINAL_MAP="+json.dumps({"http":status,"approved":len(approved),"cap_count":len(caps),"rate_count":sum(valid_rate(r) for r in rows.values()),"missing_caps":sorted(set(approved)-caps),"bitcoin":btc,"excluded":sorted(set(rows)&US_MAP_EXCLUDED_SYMBOLS)},ensure_ascii=False),flush=True)
assert status==200 and len(approved)==50 and not set(approved)&US_MAP_EXCLUDED_SYMBOLS and set(btc)=={"MSTR","COIN","IREN"} and "HOOD" not in approved and caps==set(approved)
