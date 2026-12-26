"""Private one-article smoke test using deployed production functions; no publication or settings changes."""
import sys, json, time, urllib.parse, urllib.request, io
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_alpaca_private as p
from backend import us_earnings_calls as q
names,symbols=p.turnover_scope()
def out(k,v): print(k+"="+json.dumps(v,ensure_ascii=False),flush=True)
def candidates(data):
    return sorted([r for r in data.get("items",[]) if str(r.get("id") or "").startswith(q.SUMMARY_ID) and (r.get("provider") or {}).get("id")=="quartr" and q.get_symbols(r,names) and isinstance(r.get("published"),(int,float)) and r["published"]<=time.time()+300], key=lambda r:r["published"],reverse=True)
rows=candidates(q.tv("",{"provider":"quartr","lang":"en","market_country":"US","paginate":"true","limit":200}))
out("LIST",{"top100":len(symbols),"candidate_count":len(rows)})
if not rows:
    rows=candidates(q.tv("",{"symbol":"NASDAQ:MU","provider":"quartr","lang":"en","market_country":"US","paginate":"true","limit":50}))
chosen=None
for row in rows[:12]:
    ident=row["id"]
    d=q.tv("/"+urllib.parse.quote(ident,safe=""))
    if d.get("id")!=ident or (d.get("provider") or {}).get("id")!="quartr" or not q.is_earnings_call(d):continue
    body=q.source_body(d)
    if not body:continue
    ticker=q.get_symbols(row,names)[0]
    story=row.get("storyPath") or ""
    chosen={"id":ident,"ticker":ticker,"name":names[ticker],"body":body,"created":row["published"],"url":"https://www.tradingview.com"+story if story.startswith("/news/") else "","fingerprint":"private-test"}
    out("SOURCE",{"ticker":ticker,"name":names[ticker],"source_time":q.iso(row["published"]),"source_title":row.get("title"),"source_chars":len(body),"url":chosen["url"]})
    break
if not chosen:raise RuntimeError("no_recent_eligible_earnings_call")
groq=p.first("GROQ_API_KEY")
if not groq:raise RuntimeError("groq_missing")
db=p.connect_db(p.ROOT/"pilot.sqlite3")
usage={}
def capture(req,timeout):
    with urllib.request.urlopen(req,timeout=timeout) as resp: raw=resp.read()
    usage.update(json.loads(raw).get("usage",{}))
    return io.BytesIO(raw)
try:
    r=q.request_translation(chosen,groq,db,opener=capture)
finally: db.close()
if not r:raise RuntimeError("shared_quota_busy_or_provider_unavailable")
out("RESULT",{"model":q.MODEL,"title":r["title"],"keyword":r["keyword"],"body":r["body"],"category":r["main_category"]+" > "+r["category"],"ticker":r["tickers"][0],"source_published_at":r["source_published_at"],"usage":{k:usage.get(k) for k in ("prompt_tokens","completion_tokens","total_tokens")},"published":False})
