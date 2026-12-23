"""Verify new read-only domestic route and original US map without changes."""
import json,ssl,urllib.request
ctx=ssl._create_unverified_context()
def read(path):
    req=urllib.request.Request("https://127.0.0.1"+path,headers={"Host":"quotes.gaemigtp.com","Origin":"https://gaemigtp-main.pages.dev"})
    with urllib.request.urlopen(req,context=ctx,timeout=45) as r:
        return json.load(r)
kr=read("/market/us-industries?view=kr-strong")
assert kr.get("ok") and kr.get("source")=="kiwoom:ka20003+ka20002"
print("KR_SECTOR_ROUTE="+json.dumps(kr,ensure_ascii=False),flush=True)
assert len(kr["items"])==5 and sum(len(x["stocks"]) for x in kr["items"])==15
us=read("/market/us-industries?include_stocks=1&view=heatmap")
assert us.get("ok")
print("US_INDUSTRY_ROUTE="+json.dumps({"groups":len(us.get("items",[])),"stocks":sum(len(x.get("stocks",[])) for x in us.get("items",[])),"header_mode":(us.get("sector_etf_header") or {}).get("mode")},ensure_ascii=False),flush=True)
etf=read("/market/us-industry-etf-quotes")
assert etf.get("ok")
print("US_ETF_ROUTE="+json.dumps({"items":len(etf.get("items",[])),"proxy_items":len(etf.get("proxy_items",[])),"header":len((etf.get("sector_etf_header") or {}).get("items",[]))}),flush=True)
