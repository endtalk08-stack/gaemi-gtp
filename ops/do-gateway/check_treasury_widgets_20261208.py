#!/usr/bin/env python3
"""Read-only: compare production Treasury widget endpoints with their sources."""
import datetime as dt, json, ssl, urllib.request, urllib.error, csv, io
from zoneinfo import ZoneInfo
print("NOW_KST", dt.datetime.now(ZoneInfo("Asia/Seoul")).isoformat())
def get(url, ctx=None):
    req=urllib.request.Request(url, headers={"User-Agent":"gaemiGTP/1.0","Origin":"https://gaemigtp-main.pages.dev","Cache-Control":"no-cache"})
    with urllib.request.urlopen(req,timeout=15,context=ctx) as r:
        return r.read().decode(), r.status, r.headers
def summarize(label,url,ctx=None):
    try:
        raw,status,headers=get(url,ctx)
        d=json.loads(raw)
        print(label, json.dumps({"http":status,"ok":d.get("ok"),"source":d.get("source"),"as_of":d.get("as_of"),"price":d.get("price"),"change_pct":d.get("change_pct"),"stale":d.get("stale"),"retrieved_at":d.get("retrieved_at"),"rows":(d.get("rows") or [])[-5:],"error":d.get("error"),"age":headers.get("Age")},ensure_ascii=False))
    except Exception as e:
        print(label, type(e).__name__, getattr(e,"code",""))
base="https://gaemigtp-main.pages.dev"
summarize("SITE_TREASURY",base+"/market/us-treasury")
summarize("SITE_KIS",base+"/market/us-etf-quotes?indicator=us-10y")
summarize("LOCAL_KIS","https://127.0.0.1/market/us-etf-quotes?indicator=us-10y",ssl._create_unverified_context())
try:
    y=dt.datetime.now(dt.timezone.utc).year
    raw,status,headers=get("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"+str(y)+"/all?type=daily_treasury_yield_curve&field_tdr_date_value="+str(y)+"&_format=csv")
    rows=list(csv.DictReader(io.StringIO(raw)))
    rows=sorted(rows,key=lambda r:dt.datetime.strptime(r["Date"],"%m/%d/%Y"))
    print("OFFICIAL",json.dumps([{"date":r["Date"],"y2":r.get("2 Yr"),"y10":r.get("10 Yr")} for r in rows[-5:]],ensure_ascii=False))
except Exception as e: print("OFFICIAL",type(e).__name__,getattr(e,"code",""),str(e)[:120])
