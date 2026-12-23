"""Read-only verify original quotes and new proxy ETF responses from TLS service."""
import json,ssl,urllib.request,math,time
def read(path):
    req=urllib.request.Request("https://127.0.0.1"+path,headers={"Host":"quotes.gaemigtp.com"})
    with urllib.request.urlopen(req,context=ssl._create_unverified_context(),timeout=30) as response:
        return json.load(response)
def valid(x):
    return type(x.get("change_pct")) in (int,float) and math.isfinite(x["change_pct"])
def summary(items):
    return {"count":len(items),"valid":sum(valid(x) for x in items),"missing_rate":[x.get("symbol") for x in items if not valid(x)]}
data=read("/market/us-industry-etf-quotes")
print("ORIGINAL_SECTOR_ETFS="+json.dumps(summary(data.get("items",[]))),flush=True)
proxies=data.get("proxy_items",[])
print("PROXY_SECTOR_ETFS="+json.dumps({"count":len(proxies),"rows":[{k:x.get(k) for k in ("symbol","price","change_pct","reference_close_date","no_trade","received_at_ms","source")} for x in proxies]},ensure_ascii=False),flush=True)
m=read("/market/us-industries?include_stocks=1&view=heatmap")
stocks={x["symbol"]:x for row in m.get("items",[]) for x in row.get("featured_stocks",[])}
print("ORIGINAL_STOCKS="+json.dumps(summary(list(stocks.values()))),flush=True)
print("HEATMAP_PROXY_ETFS="+json.dumps(summary(m.get("proxy_etf_quotes",[]))),flush=True)
print("TRADING_VALUE="+json.dumps(summary(read("/market/trading-value?market=us").get("items",[]))),flush=True)
