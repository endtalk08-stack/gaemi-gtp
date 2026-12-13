"""Read-only live feed audit. No AI, collection, restart or data writes."""
import datetime as dt
import json
import urllib.request
from zoneinfo import ZoneInfo
zone=ZoneInfo("Asia/Seoul")
def kst(value):
    try: return dt.datetime.fromisoformat(value.replace("Z","+00:00")).astimezone(zone).isoformat(timespec="seconds")
    except (TypeError,ValueError,AttributeError): return ""
req=urllib.request.Request("https://gaemigtp-main.pages.dev/news/macro/us",headers={"User-Agent":"gaemiGTP-verification/1.0","Accept":"application/json","Cache-Control":"no-cache"})
with urllib.request.urlopen(req,timeout=20) as res:
    data=json.load(res)
    print("LIVE_HTTP="+str(res.status),flush=True)
rows=data.get("items",[])
def group(r):
    if r.get("article_format")=="ai_body": return "Alpaca"
    if r.get("provider"): return r["provider"]
    return str(r.get("category")) if r.get("source")=="개미지티피" else str(r.get("source"))
def item(r):
    return {"group":group(r),"category":r.get("category"),"title":str(r.get("title") or r.get("body") or r.get("summary") or "")[:160],"published_kst":kst(r.get("published_at")),"ai_kst":kst(r.get("ai_analyzed_at")),"format":r.get("article_format"),"sort_kst":kst(r.get("ai_analyzed_at") if group(r)=="Alpaca" else r.get("published_at"))}
parsed=[item(r) for r in rows]
print("LIVE_AUDIT="+json.dumps({"ok":data.get("ok"),"total":len(rows),"top_by_current_sort":sorted(parsed,key=lambda r:r["sort_kst"],reverse=True)[:8],"analyzed_after_1111":[r for r in parsed if r["ai_kst"]>="2026-12-13T11:12" and r["ai_kst"]<"2026-12-14"]},ensure_ascii=False),flush=True)
print("PRODUCTION_WRITE=NONE",flush=True)
