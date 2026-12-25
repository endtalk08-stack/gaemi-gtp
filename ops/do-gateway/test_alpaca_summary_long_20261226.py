"""One-off three-call long-article Alpaca summary experiment. No production writes / publication."""
import collections, datetime as dt, os, json, sqlite3, sys, time, urllib.request, urllib.parse, urllib.error
from pathlib import Path
sys.path.insert(0,"/opt/gaemigtp-news/app")
sys.dont_write_bytecode=True
from backend import us_alpaca_private as p
from backend.us_stock_news_scope import ALPACA_NEWS_SYMBOLS,canonical_news_symbol
from backend.us_alpaca_public_export import cached_profiles,shared_profiles
now=dt.datetime.now(dt.timezone.utc); start=now-dt.timedelta(hours=24)
dbpath=Path("/var/lib/gaemigtp-news/alpaca-private/pilot.sqlite3")
def emit(k,v):print(k+"="+json.dumps(v,ensure_ascii=False),flush=True)
with sqlite3.connect(dbpath.as_uri()+"?mode=ro",uri=True) as db:
    db.execute("PRAGMA query_only=ON")
    stored={str(i):{"input":json.loads(data),"result":json.loads(result),"ticker":ticker} for i,data,result,ticker in db.execute("SELECT id,input,result,ticker FROM news WHERE status='private_ready' AND created>=? AND result IS NOT NULL",(start.timestamp(),))}
    profiles={**cached_profiles(db),**shared_profiles(dbpath)}
    calls=db.execute("SELECT COUNT(*) FROM usage WHERE at>?",(start.timestamp(),)).fetchone()[0]
emit("EXISTING_24H_REQUESTS",calls)
if calls>97:
    emit("PILOT_SKIPPED","insufficient_daily_headroom");sys.exit(0)
key=p.first("APCA_API_KEY_ID","ALPACA_API_KEY_ID","ALPACA_API_KEY","ALPACA_KEY_ID","ALPACA_KEY")
secret=p.first("APCA_API_SECRET_KEY","ALPACA_API_SECRET_KEY","ALPACA_API_SECRET","ALPACA_SECRET_KEY","ALPACA_SECRET")
groq=p.first("GROQ_API_KEY")
if not all((key,secret,groq)):raise RuntimeError("credentials_missing")
q={"start":start.isoformat(),"end":now.isoformat(),"limit":50,"include_content":"true","sort":"desc","symbols":",".join(ALPACA_NEWS_SYMBOLS)}
req=urllib.request.Request("https://data.alpaca.markets/v1beta1/news?"+urllib.parse.urlencode(q),headers={"APCA-API-KEY-ID":key,"APCA-API-SECRET-KEY":secret,"Accept":"application/json"})
with urllib.request.urlopen(req,timeout=20) as r: raw=json.load(r)
matches=[]
for r in raw.get("news",[]):
    if str(r.get("id")) not in stored:continue
    body=p.clean(r.get("content"));summary=p.clean(r.get("summary"))
    if not body or len(body)<80 or len(body)>12000:continue
    matches.append((len(body),r,body,summary))
if len(matches)<2:raise RuntimeError("not_enough_recent_originals")
matches.sort(key=lambda x:x[0])
selected=[matches[-1]]
time.sleep(20)  # cool down from the earlier provider rate limit
# Keep metadata rules and model settings identical; change only article body limits and writing instruction.
old_rule="lines는 정확히 2개, 각 1문장으로 쓴다. 첫 문장은 회사명으로 시작해 실제 사건, 둘째 문장은 기사에 나온 구체적 배경이나 영향을 설명한다."
free_rule="기사 전체를 읽고 중요한 사실과 배경을 빠뜨리지 않도록 독자가 사건을 이해할 수 있게 구체적인 한국어 기사체로 요약한다. lines 배열에 요약을 담는다. 기사에 없는 내용은 추가하지 않는다."
fixed_rule=free_rule+" lines는 3~5개 문장으로 작성한다."
assert old_rule in p.PROMPT
variants=[("기존_250자_2문장",None),("전체_자유요약",free_rule),("전체_3~5문장",fixed_rule)]
names=p.ranking()
for index,(length,original,body,summary) in enumerate(selected, start=1):
    ident=str(original["id"]); entry=stored[ident]; base=dict(entry["input"]); primary=canonical_news_symbol(entry["ticker"])
    symbols=sorted({primary}|{canonical_news_symbol(s) for s in base.get("tickers",[]) if canonical_news_symbol(s) in names})
    base.update(id=1,ticker=primary,tickers=symbols,name=names[primary],company_names={s:names.get(s,s) for s in symbols},company_profiles={s:profiles[s] for s in symbols if s in profiles},missing_profiles=[s for s in symbols if s not in profiles])
    emit("SAMPLE",{"sample":index+1,"title":original.get("headline"),"provider":original.get("source"),"source_url":original.get("url"),"body_chars":length,"summary_chars":len(summary),"stored_body_chars":len(base.get("body","")),"stored_title":entry["result"].get("title"),"stored_lines":entry["result"].get("lines")})
    for mode,rule in variants:
        inp=dict(base)
        if rule:inp.update(headline=p.clean(original.get("headline")),body=body,summary=summary)
        _,raw_payload,_=p.request_payload([inp]);payload=json.loads(raw_payload)
        if rule:
            msg=payload["messages"][0]["content"]
            payload["messages"][0]["content"]=msg.replace(old_rule,rule).replace('["첫 문장","둘째 문장"]','["기사 요약"]')
        req=urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",data=json.dumps(payload,ensure_ascii=False).encode(),headers={"Authorization":"Bearer "+groq,"Content-Type":"application/json","User-Agent":"gaemiGTP-private-summary-test/1.0"},method="POST")
        try:
            with urllib.request.urlopen(req,timeout=40) as resp:
                reply=json.load(resp); remaining=resp.headers.get("x-ratelimit-remaining-requests")
            choice=reply["choices"][0]; result=json.loads(choice["message"]["content"]); article=result.get("items",[{}])[0]; lines=article.get("lines",[]);usage=reply.get("usage") or {}
            emit("RESULT",{"sample":index+1,"variant":mode,"title":article.get("title"),"lines":lines,"publish":article.get("publish"),"chars":len(" ".join(lines)) if isinstance(lines,list) and all(isinstance(s,str) for s in lines) else None,"usage":{k:usage.get(k) for k in ("prompt_tokens","completion_tokens","total_tokens")},"finish":choice.get("finish_reason"),"remaining_requests":remaining})
            if remaining and remaining.isdigit() and int(remaining)<2:
                emit("PILOT_STOP","provider_daily_headroom_low");sys.exit(0)
        except urllib.error.HTTPError as e:
            emit("PILOT_STOP",{"status":e.code,"retry_after":e.headers.get("retry-after")});sys.exit(0)
        except Exception as e:
            emit("PILOT_STOP",type(e).__name__);sys.exit(0)
        if mode != variants[-1][0]: time.sleep(65)
emit("NO_PRODUCTION_WRITE",True)
