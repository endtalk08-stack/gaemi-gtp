"""One existing read-only news-map origin request; no additional paid lookup."""
import json,sys,socket,ssl,http.client,math
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.providers.sector_map_registry import us_cap30_presentation,US_MAP_EXCLUDED_SYMBOLS
from backend.kiwoom_us_top20_api import _featured_approved
class Origin(http.client.HTTPSConnection):
    def connect(self):
        self.sock=self._context.wrap_socket(socket.create_connection(("127.0.0.1",443),timeout=12),server_hostname=self.host)
ctx=ssl.create_default_context(cafile="/var/lib/gaemigtp-news/quotes-origin.crt")
ctx.verify_flags|=ssl.VERIFY_X509_PARTIAL_CHAIN
c=Origin("quotes.gaemigtp.com",timeout=45,context=ctx)
try:
    c.request("GET","/market/us-industries?include_stocks=1&view=heatmap",headers={"Origin":"https://gaemigtp-main.pages.dev"})
    res=c.getresponse();data=json.loads(res.read(2000000));status=res.status
finally:c.close()
groups=data.get("presentation_groups",[])
manifest=us_cap30_presentation()
wanted={s["ticker"]:s["exchange"] for g in manifest["groups"] for s in g["stocks"]}
btc={s["ticker"]:s["exchange"] for s in manifest["supplemental_bitcoin"]["stocks"]}
actual={s["symbol"]:s.get("exchange") for g in groups for s in g["stocks"]}
rows=[s for g in groups for s in g["stocks"]]
caps=[s["symbol"] for s in rows if type(s.get("market_cap_usd")) in (int,float) and s["market_cap_usd"]>0]
rates=[s["symbol"] for s in rows if type(s.get("change_pct")) in (int,float) and math.isfinite(s["change_pct"])]
print("CAP30_MAP_CHECK="+json.dumps({"http":status,"groups":len(groups),"ordinary":len(wanted),"bitcoin":sorted(btc),"actual":len(rows),"dedicated_quote_count":len(_featured_approved()),"market_cap_count":len(caps),"actual_rate_count":len(rates),"missing_rates":sorted(set(actual)-set(rates)),"all_match":actual=={**wanted,**btc},"excluded_present":sorted(set(actual)&(US_MAP_EXCLUDED_SYMBOLS|{"HOOD"}))},ensure_ascii=False),flush=True)
assert status==200 and data.get("presentation_version")=="us-cap30-presentation-v1" and len(rows)==33 and actual=={**wanted,**btc}==_featured_approved() and len(caps)==33 and not set(actual)&(US_MAP_EXCLUDED_SYMBOLS|{"HOOD"})
