"""One-time missing company intros for existing accepted Alpaca articles.
Uses the same model and atomic budget reservation; does not regenerate news."""
import json,sys,time,urllib.request,urllib.error
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.us_alpaca_private import ROOT, MODEL, UA, DAY, MAX_OUTPUT, MINUTE_TOKENS, first, ranking, connect_db, reserve
from backend.us_alpaca_public_export import valid_profile, shared_profiles, cached_profiles
path=ROOT/"pilot.sqlite3"
names=ranking()
groq=first("GROQ_API_KEY")
assert groq,"credentials_missing"
db=connect_db(path)
profiles={**cached_profiles(db),**shared_profiles(path)}
symbols=set()
for (raw,) in db.execute("SELECT input FROM news WHERE status='private_ready' AND created>?",(time.time()-DAY,)):
    obj=json.loads(raw)
    symbols.update(obj.get("tickers") or [obj.get("ticker")])
missing={s:names[s] for s in sorted(symbols) if s in names and s not in profiles}
if not missing:
    print("PROFILE_BACKFILL="+json.dumps({"missing":0,"saved":0}),flush=True)
    raise SystemExit(0)
# Bounded one-time request; no extra call if provider throttles.
missing=dict(list(missing.items())[:20])
payload={"model":MODEL,"temperature":0.2,"reasoning_effort":"none","max_completion_tokens":MAX_OUTPUT,
"response_format":{"type":"json_object"},"stream":False,"messages":[
{"role":"system","content":"미국 종목 소개 편집기. 입력 JSON의 종목코드와 회사명을 함께 확인하고 무슨 회사인지 핵심 사업을 짧은 한국어 한 문장으로 작성한다. 사실만 30~75자 내외로 쓴다. 투자 의견, 실적 전망, 뉴스 요약, 시세는 금지한다. 회사 식별이나 사업 내용이 불확실하면 해당 종목을 생략한다. 종목코드로 다른 회사에 대해 작성하지 않는다. JSON {\\\"company_profiles\\\":{\\\"종목코드\\\":\\\"한 문장\\\"}}만 출력한다."},
{"role":"user","content":json.dumps(missing,ensure_ascii=False)}]}
raw=json.dumps(payload,ensure_ascii=False).encode()
amount=len(raw)+MAX_OUTPUT+256
assert amount<=MINUTE_TOKENS,"request_too_large"
usage_id=None
for _ in range(15):
    usage_id=reserve(db,amount,time.time())
    if usage_id is not None:break
    time.sleep(5)
if usage_id is None:
    print("PROFILE_BACKFILL="+json.dumps({"missing":len(missing),"saved":0,"reason":"budget_blocked"}),flush=True)
    raise SystemExit(0)
req=urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",data=raw,headers={"Authorization":"Bearer "+groq.strip(),"Content-Type":"application/json","User-Agent":UA},method="POST")
try:
    with urllib.request.urlopen(req,timeout=30) as res:
        reply=json.load(res)
        remaining=res.headers.get("x-ratelimit-remaining-tokens")
        requests=res.headers.get("x-ratelimit-remaining-requests")
    actual=reply.get("usage",{}).get("total_tokens")
    db.execute("UPDATE usage SET actual=? WHERE id=?",(actual,usage_id))
    if (remaining is not None and int(remaining)<2000) or (requests is not None and int(requests)<50):
        db.execute("INSERT OR REPLACE INTO control VALUES('pause',?)",(time.time()+3600,))
    db.commit()
    choice=reply["choices"][0]
    if choice.get("finish_reason")=="length":raise ValueError("truncated")
    result=json.loads(choice["message"]["content"])["company_profiles"]
    assert isinstance(result,dict)
    saved=[]
    for symbol in missing:
        value=result.get(symbol)
        if valid_profile(value):
            row=db.execute("INSERT OR IGNORE INTO company_profiles VALUES(?,?)",(symbol,value.strip()))
            if row.rowcount:saved.append(symbol)
    db.commit()
    print("PROFILE_BACKFILL="+json.dumps({"missing":len(missing),"saved":len(saved),"symbols":saved,"actual":actual},ensure_ascii=False),flush=True)
except urllib.error.HTTPError as e:
    db.execute("INSERT OR REPLACE INTO control VALUES('pause',?)",(time.time()+(3600 if e.code==429 else DAY),))
    db.commit()
    print("PROFILE_BACKFILL_HTTP="+str(e.code),flush=True)
    raise SystemExit(1)
finally:db.close()
