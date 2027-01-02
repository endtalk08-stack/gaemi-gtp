"""Read-only coverage of the two registered 11-sector maps at the existing origin."""
import hashlib,http.client,json,math,pathlib,socket,ssl
root=pathlib.Path("/opt/gaemigtp-news/app")
registry=json.loads((root/"backend/data/sector_map_representatives_v2.json").read_text())
class Origin(http.client.HTTPSConnection):
    def connect(self):
        self.sock=self._context.wrap_socket(socket.create_connection(("127.0.0.1",443),timeout=12),server_hostname=self.host)
ctx=ssl.create_default_context(cafile="/var/lib/gaemigtp-news/quotes-origin.crt")
ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
def get(path):
    c=Origin("quotes.gaemigtp.com",timeout=45,context=ctx)
    try:
        c.request("GET",path,headers={"Origin":"https://gaemigtp-main.pages.dev"})
        r=c.getresponse()
        return r.status,json.loads(r.read(2_000_000))
    finally:c.close()
def finite(n):return type(n) in (float,int) and math.isfinite(n)
def emit(key,data):print(key+"="+json.dumps(data,ensure_ascii=False),flush=True)
def assess(market,data,status):
    key="fixed_groups" if market=="KR" else "broad_sectors"
    groups=data.get(key,[]); wanted={s["ticker"]:s for g in registry["groups"] for s in g[market]}
    found={}; mismatches=[]
    actual_labels=[g.get("label" if market=="KR" else "name") for g in groups]
    expected_labels=[g["label"] for g in registry["groups"]]
    for g in groups:
        label=g.get("label" if market=="KR" else "name")
        for row in g.get("stocks",[]):
            s=row.get("ticker" if market=="KR" else "symbol")
            expected=wanted.get(s)
            if not expected or expected["sector"]!=label or s in found or (market=="US" and row.get("exchange")!=expected["exchange"]):
                mismatches.append(s);continue
            quote=data.get("fixed_quotes",{}).get(s,{}) if market=="KR" else row
            found[s]={"name":row.get("name"),"price":quote.get("price"),"change_pct":quote.get("change_pct"),"cap":row.get("market_cap_usd" if market=="US" else "market_cap"),"reference_close_date":quote.get("reference_close_date"),"market_session":quote.get("market_session")}
    valid=lambda r: bool(r["name"]) and finite(r["price"]) and r["price"]>0 and finite(r["change_pct"]) and finite(r["cap"]) and r["cap"]>0
    complete=sorted(s for s,r in found.items() if valid(r))
    emit(market+"_REGISTERED_MAP",{"http":status,"groups":len(groups),"labels_match":actual_labels==expected_labels,"mismatches":mismatches,"expected":len(wanted),"found":len(found),"complete":len(complete),"missing":sorted(set(wanted)-set(found)),"incomplete":{s:r for s,r in found.items() if not valid(r)},"mode":data.get("fixed_quotes_mode"),"broad_sector_version":data.get("broad_sector_version"),"rows":found})
for market,path in (("KR","/market/us-industries?view=kr-etf-ranks&part=stocks"),("US","/market/us-industries?include_stocks=1&view=heatmap")):
    try:
        status,data=get(path)
        assess(market,data,status)
    except Exception as exc:emit(market+"_ERROR",type(exc).__name__)
for path in ("backend/data/sector_map_representatives_v2.json","backend/providers/sector_map_registry.py","backend/providers/kiwoom_kr_sectors.py","backend/kiwoom_us_top20_api.py","backend/data/industry_etf_rank_registry.json"):
    emit("DEPLOYED_HASH",[path,hashlib.sha256((root/path).read_bytes()).hexdigest()])
