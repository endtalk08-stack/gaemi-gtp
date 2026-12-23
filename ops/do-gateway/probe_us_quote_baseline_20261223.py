"""Read-only verify date rollover and existing Yahoo reference-close source. No writes."""
import datetime as dt,json,urllib.request,urllib.parse,urllib.error,sys
from zoneinfo import ZoneInfo
NY=ZoneInfo("America/New_York")
now=dt.datetime.now(dt.timezone.utc)
local=now.astimezone(NY);day=local.date()
target=day if local.hour>=21 else day-dt.timedelta(days=1)
print("BASELINE_TIME="+json.dumps({"utc":now.isoformat(),"new_york":local.isoformat(),"target":target.isoformat()}),flush=True)
for symbol in ("QQQ","NVDA","XLK"):
    url="https://query1.finance.yahoo.com/v8/finance/chart/"+urllib.parse.quote(symbol,safe="")+"?range=10d&interval=1d"
    try:
        req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"})
        with urllib.request.urlopen(req,timeout=8) as response:
            data=json.load(response); result=(data.get("chart",{}).get("result") or [None])[0] or {}
            meta=result.get("meta",{});ticks=result.get("timestamp",[]);closes=result.get("indicators",{}).get("quote",[{}])[0].get("close",[])
            rows=[{"date":dt.datetime.fromtimestamp(t,NY).date().isoformat(),"close":c} for t,c in zip(ticks,closes)][-4:]
            print("BASELINE_SOURCE="+json.dumps({"symbol":symbol,"status":response.status,"meta":{"symbol":meta.get("symbol"),"currency":meta.get("currency"),"timezone":meta.get("exchangeTimezoneName")},"rows":rows,"target_present":any(r["date"]==target.isoformat() and isinstance(r["close"],(int,float)) for r in rows)},ensure_ascii=False),flush=True)
    except urllib.error.HTTPError as exc:
        print("BASELINE_SOURCE="+json.dumps({"symbol":symbol,"status":exc.code,"error":"HTTPError"}),flush=True)
    except Exception as exc:
        print("BASELINE_SOURCE="+json.dumps({"symbol":symbol,"error":type(exc).__name__}),flush=True)
