"""Read-only verify the actual regular-close header payload independently of stock live rates."""
import json,ssl,urllib.request,math,datetime as dt
CTX=ssl._create_unverified_context()
def read(path):
    req=urllib.request.Request("https://127.0.0.1"+path,headers={"Host":"quotes.gaemigtp.com"})
    with urllib.request.urlopen(req,context=CTX,timeout=30) as response:return json.load(response)
def valid(x):return type(x.get("change_pct")) in (int,float) and math.isfinite(x["change_pct"])
def summarize(items):return {"count":len(items),"valid":sum(valid(x) for x in items),"missing_rate":[x.get("symbol") for x in items if not valid(x)]}
d=read("/market/us-industry-etf-quotes"); h=d.get("sector_etf_header") or {}
print("SECTOR_HEADER="+json.dumps({"mode":h.get("mode"),"session_date":h.get("session_date"),"valid_until_ms":h.get("valid_until_ms"),"count":len(h.get("items",[])),"rows":[{k:x.get(k) for k in ("symbol","price","change_pct","session_date","reference_close_date","source")} for x in h.get("items",[])]}),flush=True)
print("ORIGINAL_ETFS="+json.dumps(summarize(d.get("items",[]))),flush=True)
print("PROXY_ETFS="+json.dumps(summarize(d.get("proxy_items",[]))),flush=True)
m=read("/market/us-industries?include_stocks=1&view=heatmap")
stocks={x["symbol"]:x for row in m.get("items",[]) for x in row.get("featured_stocks",[])}
print("STOCKS="+json.dumps(summarize(list(stocks.values()))),flush=True)
mh=m.get("sector_etf_header") or {}
print("HEATMAP_HEADER="+json.dumps({"mode":mh.get("mode"),"session_date":mh.get("session_date"),"count":len(mh.get("items",[]))}),flush=True)
print("TRADING_VALUE="+json.dumps(summarize(read("/market/trading-value?market=us").get("items",[]))),flush=True)
