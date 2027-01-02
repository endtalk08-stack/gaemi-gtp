"""Read-only news sector-map roster check against the existing TLS origin."""
import json, math, pathlib, ssl, http.client, socket, sys
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.providers.sector_map_registry import load_registry, us_roster, US_MAP_EXCLUDED_SYMBOLS
class Origin(http.client.HTTPSConnection):
    def connect(self):
        self.sock=self._context.wrap_socket(socket.create_connection(("127.0.0.1",443),timeout=12),server_hostname=self.host)
registry=load_registry()
roster=us_roster(registry)
wanted={symbol: exchange for group in roster.values() for symbol, exchange in group.items()}
ctx=ssl.create_default_context(cafile="/var/lib/gaemigtp-news/quotes-origin.crt")
ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
c=Origin("quotes.gaemigtp.com",timeout=45,context=ctx)
try:
    c.request("GET","/market/us-industries?include_stocks=1&view=heatmap",headers={"Origin":"https://gaemigtp-main.pages.dev"})
    res=c.getresponse(); data=json.loads(res.read(2_000_000)); status=res.status
finally:
    c.close()
groups=data.get("broad_sectors",[])
rows=[s for group in groups for s in group.get("stocks",[])]
symbols={s["symbol"]:s.get("exchange") for s in rows}
legacy=[s for group in data.get("items",[]) for s in group.get("stocks",[])+group.get("featured_stocks",[])]
excluded=sorted(set(s.get("symbol") for s in rows+legacy)&US_MAP_EXCLUDED_SYMBOLS)
bitcoin=[s.get("symbol") for group in data.get("items",[]) if group.get("key")=="bitcoin_related" for s in group.get("stocks",[])+group.get("featured_stocks",[])]
incomplete=sorted(s["symbol"] for s in rows if type(s.get("change_pct")) not in (int,float) or not math.isfinite(s["change_pct"]))
print("NEWS_MAP_CHECK="+json.dumps({"http":status,"groups":len(groups),"registered":len(wanted),"present":len(rows),"excluded_present":excluded,"bitcoin_contains_hood":"HOOD" in bitcoin,"bitcoin_symbols":sorted(set(bitcoin)),"bitcoin_caps":{s.get("symbol"):s.get("market_cap_usd") for s in legacy if s.get("symbol") in ("MSTR","COIN","IREN")},"membership_match":symbols==wanted,"missing_actual_rates":incomplete,"counts":{g["key"]:len(g.get("stocks",[])) for g in groups}},ensure_ascii=False),flush=True)
assert status==200 and len(groups)==11 and len(rows)==21 and symbols==wanted and not excluded and set(bitcoin)=={"MSTR","COIN","IREN"} and "HOOD" not in bitcoin
