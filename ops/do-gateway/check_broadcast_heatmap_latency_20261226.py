"""Read-only latency and completeness check of the actual existing quote ingress routes."""
import json, ssl, urllib.request, time
from pathlib import Path
ctx=ssl._create_unverified_context()
def mem():
    d={}
    for l in Path("/proc/meminfo").read_text().splitlines():
        k,_,v=l.partition(":")
        if k in ("MemTotal","MemAvailable","SwapFree","SwapTotal"):d[k]=v.strip()
    return d
print("HOST="+json.dumps({"mem":mem(),"loadavg":Path("/proc/loadavg").read_text().strip()}),flush=True)
def read(label,path):
    started=time.monotonic()
    try:
        req=urllib.request.Request("https://127.0.0.1"+path,headers={"Host":"quotes.gaemigtp.com"})
        with urllib.request.urlopen(req,context=ctx,timeout=45) as response:
            raw=response.read();data=json.loads(raw)
            items=data.get("items",[])
            rows=[s for x in items for s in x.get("featured_stocks",[])]
            print("LATENCY="+json.dumps({"label":label,"time_seconds":round(time.monotonic()-started,3),"status":response.status,"bytes":len(raw),"ok":data.get("ok"),"items":len(items),"featured":len(rows),"caps":sum(isinstance(x.get("market_cap_usd"),(int,float)) and x["market_cap_usd"]>0 for x in rows),"rates":sum(isinstance(x.get("change_pct"),(int,float)) for x in rows),"stale":data.get("stale"),"heatmap_ready":data.get("heatmap_ready"),"as_of":data.get("as_of"),"cache_control":response.headers.get("Cache-Control")}),flush=True)
    except Exception as e:print("LATENCY="+json.dumps({"label":label,"seconds":round(time.monotonic()-started,3),"error":type(e).__name__}),flush=True)
read("heatmap_first","/market/us-industries?include_stocks=1&view=heatmap")
read("heatmap_repeat","/market/us-industries?include_stocks=1&view=heatmap")
read("us_side_ranks","/market/us-industries?view=us-etf-ranks")
print("HOST_AFTER="+json.dumps({"mem":mem(),"loadavg":Path("/proc/loadavg").read_text().strip()}),flush=True)
