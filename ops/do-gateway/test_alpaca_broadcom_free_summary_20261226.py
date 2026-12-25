"""Private one-call test of the exact latest published Broadcom article, no writes."""
import datetime as dt, json, os, sqlite3, sys, urllib.request, urllib.parse, urllib.error, time
from pathlib import Path
sys.path.insert(0,"/opt/gaemigtp-news/app");sys.dont_write_bytecode=True
from backend import us_alpaca_private as p
from backend.us_alpaca_public_export import cached_profiles,shared_profiles
now=dt.datetime.now(dt.timezone.utc)
dbpath=Path("/var/lib/gaemigtp-news/alpaca-private/pilot.sqlite3")
def emit(k,v):print(k+"="+json.dumps(v,ensure_ascii=False),flush=True)
with sqlite3.connect(dbpath.as_uri()+"?mode=ro",uri=True) as db:
    db.execute("PRAGMA query_only=ON")
    selected=db.execute("SELECT id,created,input,result,ticker,analyzed_at FROM news WHERE status='private_ready' AND ticker='AVGO' AND created>=? ORDER BY created DESC LIMIT 1",(now.timestamp()-86400,)).fetchone()
    if not selected:raise RuntimeError("latest_broadcom_article_not_found")
    ident,created,raw_input,raw_result,ticker,analyzed=selected
    base=json.loads(raw_input);prev=json.loads(raw_result)
    if prev.get("keyword")!="반도체 수출규제 강화":raise RuntimeError("article_changed")
    profiles={**cached_profiles(db),**shared_profiles(dbpath)}
    tokens=db.execute("SELECT actual,at FROM usage WHERE at<=? AND at>=? AND actual IS NOT NULL ORDER BY at DESC LIMIT 2",(analyzed,analyzed-40)).fetchall()
    calls=db.execute("SELECT COUNT(*) FROM usage WHERE at>?",(now.timestamp()-86400,)).fetchone()[0]
    most_recent=db.execute("SELECT coalesce(max(at),0) FROM usage").fetchone()[0]
emit("BASELINE",{"title":prev.get("title"),"keyword":prev.get("keyword"),"category":prev.get("category"),"lines":prev.get("lines"),"tokens":tokens[0][0] if len(tokens)==1 else None,"body_chars":len(base.get("body","")),"analyzed_at":analyzed})
if calls>=99:emit("STOP","daily_limit");sys.exit(0)
key=p.first("APCA_API_KEY_ID","ALPACA_API_KEY_ID","ALPACA_API_KEY","ALPACA_KEY_ID","ALPACA_KEY");secret=p.first("APCA_API_SECRET_KEY","ALPACA_API_SECRET_KEY","ALPACA_API_SECRET","ALPACA_SECRET_KEY","ALPACA_SECRET");groq=p.first("GROQ_API_KEY")
if not all((key,secret,groq)):raise RuntimeError("credentials_missing")
q={"start":dt.datetime.fromtimestamp(created-120,dt.timezone.utc).isoformat(),"end":now.isoformat(),"limit":50,"include_content":"true","sort":"desc","symbols":"AVGO"}
req=urllib.request.Request("https://data.alpaca.markets/v1beta1/news?"+urllib.parse.urlencode(q),headers={"APCA-API-KEY-ID":key,"APCA-API-SECRET-KEY":secret,"Accept":"application/json"})
with urllib.request.urlopen(req,timeout=20) as r:raw=json.load(r)
source=next((a for a in raw.get("news",[]) if str(a.get("id"))==str(ident)),None)
if not source:raise RuntimeError("exact_original_not_found")
body=p.clean(source.get("content"));summary=p.clean(source.get("summary"))
if not body:raise RuntimeError("original_body_unavailable")
emit("SOURCE",{"title":source.get("headline"),"provider":source.get("source"),"url":source.get("url"),"body_chars":len(body),"summary_chars":len(summary)})
names=p.ranking();syms=base.get("tickers") or ["AVGO"]
base.update(id=1,name=names[ticker],company_names={s:names.get(s,s) for s in syms},company_profiles={s:profiles[s] for s in syms if s in profiles},missing_profiles=[s for s in syms if s not in profiles],headline=p.clean(source.get("headline")),body=body,summary=summary)
_,raw_payload,_=p.request_payload([base]);payload=json.loads(raw_payload)
old_rule="lines는 정확히 2개, 각 1문장으로 쓴다. 첫 문장은 회사명으로 시작해 실제 사건, 둘째 문장은 기사에 나온 구체적 배경이나 영향을 설명한다."
new_rule="기사 전체를 읽고 중요한 사실과 배경을 빠뜨리지 않도록 독자가 사건을 이해할 수 있게 구체적인 한국어 기사체로 요약한다. lines 배열에 요약을 담는다. 기사에 없는 내용은 추가하지 않는다."
assert old_rule in payload["messages"][0]["content"]
payload["messages"][0]["content"]=payload["messages"][0]["content"].replace(old_rule,new_rule).replace('["첫 문장","둘째 문장"]','["기사 요약"]')
delay=max(0,65-(time.time()-most_recent))
if delay:time.sleep(delay)
req=urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",data=json.dumps(payload,ensure_ascii=False).encode(),headers={"Authorization":"Bearer "+groq,"Content-Type":"application/json","User-Agent":"gaemiGTP-private-summary-test/1.0"},method="POST")
try:
    with urllib.request.urlopen(req,timeout=40) as resp:reply=json.load(resp)
    choice=reply["choices"][0];article=json.loads(choice["message"]["content"])["items"][0]
    emit("FREE",{"title":article.get("title"),"keyword":article.get("keyword"),"category":article.get("category"),"lines":article.get("lines"),"usage":reply.get("usage"),"finish_reason":choice.get("finish_reason")})
except urllib.error.HTTPError as e:emit("STOP",{"status":e.code,"retry_after":e.headers.get("retry-after")})
emit("NO_PRODUCTION_WRITE",True)
