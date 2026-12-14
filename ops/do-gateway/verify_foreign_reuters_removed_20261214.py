"""Read-only: check the public macro news API after removing 5 foreign Reuters items. No writes."""
import json,urllib.request
req=urllib.request.Request("https://gaemigtp-main.pages.dev/news/macro/us",headers={"User-Agent":"gaemiGTP-news/1.0","Accept":"application/json"})
with urllib.request.urlopen(req,timeout=20) as r:status=r.status;raw=r.read().decode("utf-8","replace")
print("STATUS="+str(status)+" BYTES="+str(len(raw))+" HEAD="+json.dumps(raw[:120],ensure_ascii=False),flush=True)
try:d=json.loads(raw)
except Exception as e:print("NOT_JSON",flush=True);raise SystemExit
items=d.get("items") or []
rs=[i for i in items if i.get("provider")=="Reuters"]
print("ITEMS="+str(len(items))+" REUTERS="+json.dumps([[i.get("id"),i.get("keyword"),i.get("published_at")] for i in rs],ensure_ascii=False),flush=True)
for w in ["인도","니케이","라텍스","남아프리카","금 가격"]:
    print("WORD="+json.dumps([w,sum(1 for i in rs if w in json.dumps(i,ensure_ascii=False))],ensure_ascii=False),flush=True)
print("PRODUCTION_WRITE=NONE",flush=True)
