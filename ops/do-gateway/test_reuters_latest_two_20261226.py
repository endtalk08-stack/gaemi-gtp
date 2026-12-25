"""Private comparison of latest two Korean Reuters items with the deployed Alpaca free-summary model."""
import datetime as dt, json, os, sys, time, urllib.request, urllib.parse, urllib.error, sqlite3
from pathlib import Path
sys.path.insert(0,"/opt/gaemigtp-news/app");sys.dont_write_bytecode=True
from backend import us_alpaca_private as p
from backend.tv_news_collect import api_key
from backend.us_reuters_own_news import text_of
from backend.us_alpaca_public_export import cached_profiles,shared_profiles
from backend.us_stock_news_scope import canonical_news_symbol
KST=dt.timezone(dt.timedelta(hours=9));now=dt.datetime.now(dt.timezone.utc)
dbfile=Path("/var/lib/gaemigtp-news/alpaca-private/pilot.sqlite3")
def emit(k,v):print(k+"="+json.dumps(v,ensure_ascii=False),flush=True)
with sqlite3.connect(dbfile.as_uri()+"?mode=ro",uri=True) as db:
    db.execute("PRAGMA query_only=ON")
    profiles={**cached_profiles(db),**shared_profiles(dbfile)}
    calls=db.execute("SELECT count(*) FROM usage WHERE at>?",(now.timestamp()-86400,)).fetchone()[0]
    last=db.execute("SELECT coalesce(max(at),0) FROM usage").fetchone()[0]
if calls>98:emit("STOP","daily_headroom_low");sys.exit(0)
def tv(path,params=None):
    req=urllib.request.Request("https://api.tradingviewapi.com/api/news"+path+("?" + urllib.parse.urlencode(params) if params else ""),headers={"Authorization":"Bearer "+api_key(),"User-Agent":"gaemiGTP-news/1.0"})
    with urllib.request.urlopen(req,timeout=20) as r:return json.load(r).get("data") or {}
data=tv("",{"provider":"reuters","lang":"ko","paginate":"true","limit":10})
rows=[r for r in data.get("items",[]) if (r.get("provider") or {}).get("id")=="reuters" and r.get("id") and isinstance(r.get("published"),(float,int))]
rows=sorted({x["id"]:x for x in rows}.values(),key=lambda r:r["published"],reverse=True)[:2]
emit("LATEST",[{ "id":x["id"],"title":x["title"],"time":dt.datetime.fromtimestamp(x["published"],KST).isoformat(),"permission":x.get("permission"),"symbols":[s.get("symbol") for s in x.get("relatedSymbols",[]) if isinstance(s,dict)]} for x in rows])
groq=p.first("GROQ_API_KEY")
if not groq:raise RuntimeError("missing_groq")
names=p.ranking()
for i,row in enumerate(rows):
    nid=row["id"]
    detail=tv("/"+urllib.parse.quote(nid,safe=""))
    if detail.get("id")!=nid:
        emit("SKIP",{"article":i+1,"reason":"detail_id_mismatch"});continue
    body=text_of(detail.get("astDescription"))
    if not body or len(body)<20:
        emit("SKIP",{"article":i+1,"reason":"body_not_provided","permission":detail.get("permission",row.get("permission"))});continue
    syms=list(dict.fromkeys(canonical_news_symbol(s.get("symbol","").split(":")[-1]) for s in row.get("relatedSymbols",[]) if isinstance(s,dict) and canonical_news_symbol(s.get("symbol","").split(":")[-1]) in names))
    name=names[syms[0]] if syms else "시장"
    story=detail.get("storyPath") or row.get("storyPath") or ""
    emit("SOURCE",{"article":i+1,"title":row["title"],"body_chars":len(body),"permission":detail.get("permission",row.get("permission")),"paywall":detail.get("paywall",row.get("paywall")),"symbols":syms,"url":"https://www.tradingview.com"+story if story.startswith("/news/") else None})
    inp={"id":1,"ticker":syms[0] if syms else "MARKET","tickers":syms,"name":name,"headline":row["title"],"summary":"","body":body,"company_profiles":{s:profiles[s] for s in syms if s in profiles},"missing_profiles":[s for s in syms if s not in profiles],"company_names":{s:names[s] for s in syms}}
    _,raw_payload,_=p.request_payload([inp])
    payload=json.loads(raw_payload)
    assert "정확히 2개" not in payload["messages"][0]["content"]
    gap=max(0,65-(time.time()-last))
    if gap:time.sleep(gap)
    req=urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",data=raw_payload,headers={"Authorization":"Bearer "+groq,"Content-Type":"application/json","User-Agent":"gaemiGTP-private-reuters-test/1.0"},method="POST")
    last=time.time()
    try:
        with urllib.request.urlopen(req,timeout=40) as response:ans=json.load(response)
        choice=ans["choices"][0];a=json.loads(choice["message"]["content"])["items"][0]
        usage=ans.get("usage") or {}
        emit("SUMMARY",{"article":i+1,"title":a.get("title"),"keyword":a.get("keyword"),"category":a.get("category"),"lines":a.get("lines"),"publish":a.get("publish"),"related_sectors":a.get("related_sectors"),"related_themes":a.get("related_themes"),"usage":{k:usage.get(k) for k in ("prompt_tokens","completion_tokens","total_tokens")},"finish_reason":choice.get("finish_reason")})
    except urllib.error.HTTPError as e:
        emit("STOP",{"status":e.code,"retry_after":e.headers.get("retry-after")});break
emit("NO_PRODUCTION_WRITE",True)
