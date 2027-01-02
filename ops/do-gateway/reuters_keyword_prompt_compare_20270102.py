"""One quota-accounted comparison on existing verified source. No article publication or code changes."""
import sys,json,time,sqlite3,urllib.request,urllib.error
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_reuters_weekend as r
from backend import us_alpaca_private as p
with sqlite3.connect("file:"+str(r.DB)+"?mode=ro",uri=True,timeout=3) as db:
    db.execute("PRAGMA query_only=ON")
    row=db.execute("SELECT input,result FROM news WHERE id=?",("tag:reuters.com,2027:newsml_L4N488036:0",)).fetchone()
inp=json.loads(row[0]);old=json.loads(row[1] or "{}")
assert r.classify_reuters(inp)==("시장","국제") and inp.get("body")
model_input={k:v for k,v in inp.items() if k!="provider_tickers" and not k.startswith("_")}
model_input["source_market_category"]="국제"
_,instruction=p.taxonomy_prompt([inp])
old_prompt=r.PROMPT
prefix,sep,tail=old_prompt.partition("키워드는 기사 제목과")
if not sep:
    prefix,sep,tail=old_prompt.partition("키워드는 제목과 요약 본문 전체의")
assert sep
simple=prefix+"키워드는 기사의 핵심 사건을 자연스러운 한국어 문구 하나로 써."
payload={"model":r.MODEL,"messages":[{"role":"system","content":simple+instruction},{"role":"user","content":json.dumps([model_input],ensure_ascii=False)}],"max_completion_tokens":p.MAX_OUTPUT,"temperature":0.2,"reasoning_effort":"low","response_format":{"type":"json_object"},"stream":False}
raw=json.dumps(payload,ensure_ascii=False).encode()
print("PROMPT_COMPARE_OLD="+json.dumps({"keyword_instructions":sep+tail,"old_keys":list(old),"old_keyword":old.get("keyword"),"old_lines":len(old.get("lines") or []),"new_keyword_instruction":"키워드는 기사의 핵심 사건을 자연스러운 한국어 문구 하나로 써."},ensure_ascii=False),flush=True)
key=p.first("GROQ_API_KEY")
if not key:raise SystemExit("credential unavailable")
with p.connect_db(r.QUOTA_DB) as quota:
    rid=r.reserve(quota,len(raw)+p.MAX_OUTPUT+256,time.time())
    if rid is None:
        print("PROMPT_COMPARE=quota_wait",flush=True);raise SystemExit(0)
    req=urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",data=raw,headers={"Authorization":"Bearer "+key,"Content-Type":"application/json","User-Agent":p.UA},method="POST")
    try:
        with urllib.request.urlopen(req,timeout=40) as res:reply=json.load(res)
    except urllib.error.HTTPError as e:
        print("PROMPT_COMPARE="+json.dumps({"http":e.code}),flush=True);raise SystemExit(0)
    except Exception as e:
        print("PROMPT_COMPARE="+json.dumps({"error":type(e).__name__}),flush=True);raise SystemExit(0)
    actual=reply.get("usage",{}).get("total_tokens")
    quota.execute("UPDATE usage SET actual=? WHERE id=?",(actual if type(actual) is int and actual>0 else None,rid));quota.commit()
    choice=reply["choices"][0];x=json.loads(choice["message"]["content"])["items"][0]
    print("PROMPT_COMPARE="+json.dumps({"finish":choice.get("finish_reason"),"fields":list(x),"publish":x.get("publish"),"title":x.get("title"),"keyword":x.get("keyword"),"markets":x.get("markets"),"line_lengths":[len(v) for v in x.get("lines",[])],"tokens":actual},ensure_ascii=False),flush=True)
