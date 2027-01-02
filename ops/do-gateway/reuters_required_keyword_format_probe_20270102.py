"""One quota-accounted verification of required fields on the same source. No article publication."""
import sys,json,time,sqlite3,urllib.request,urllib.error
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_reuters_weekend as r
from backend import us_alpaca_private as p
with sqlite3.connect("file:"+str(r.DB)+"?mode=ro",uri=True,timeout=3) as db:
    db.execute("PRAGMA query_only=ON");row=db.execute("SELECT input FROM news WHERE id=?",("tag:reuters.com,2027:newsml_L4N488036:0",)).fetchone()
inp=json.loads(row[0]);assert r.classify_reuters(inp)==("시장","국제") and inp.get("body")
model_input={k:v for k,v in inp.items() if k!="provider_tickers" and not k.startswith("_")}
model_input["source_market_category"]="국제"
_,instruction=p.taxonomy_prompt([inp])
prefix,sep,tail=r.PROMPT.partition("키워드는 제목과 요약 본문 전체의")
assert sep
prompt=prefix+"키워드는 기사의 핵심 사건을 3~6어절 내외의 자연스러운 한국어 문구 하나로 작성한다."
fields={"id":{"type":"integer"},"publish":{"type":"boolean"},"title":{"type":"string"},"lines":{"type":"array","items":{"type":"string"}},"keyword":{"type":"string"},"markets":{"type":"array","items":{"type":"string"}},"related_sectors":{"type":"array","items":{"type":"string"}},"related_themes":{"type":"array","items":{"type":"string"}}}
schema={"type":"object","properties":{"items":{"type":"array","items":{"type":"object","properties":fields,"required":list(fields),"additionalProperties":False}}},"required":["items"],"additionalProperties":False}
payload={"model":r.MODEL,"messages":[{"role":"system","content":prompt+instruction},{"role":"user","content":json.dumps([model_input],ensure_ascii=False)}],"max_completion_tokens":p.MAX_OUTPUT,"temperature":0.2,"reasoning_effort":"low","response_format":{"type":"json_schema","json_schema":{"name":"reuters_article","strict":True,"schema":schema}},"stream":False}
raw=json.dumps(payload,ensure_ascii=False).encode()
key=p.first("GROQ_API_KEY")
if not key:raise SystemExit("credential unavailable")
with p.connect_db(r.QUOTA_DB) as quota:
    rid=r.reserve(quota,len(raw)+p.MAX_OUTPUT+256,time.time())
    if rid is None:
        print("STRICT_PROBE=quota_wait",flush=True);raise SystemExit(0)
    req=urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",data=raw,headers={"Authorization":"Bearer "+key,"Content-Type":"application/json","User-Agent":p.UA},method="POST")
    try:
        with urllib.request.urlopen(req,timeout=40) as res:reply=json.load(res)
    except urllib.error.HTTPError as e:
        print("STRICT_PROBE="+json.dumps({"http":e.code}),flush=True);raise SystemExit(0)
    except Exception as e:
        print("STRICT_PROBE="+json.dumps({"error":type(e).__name__}),flush=True);raise SystemExit(0)
    actual=reply.get("usage",{}).get("total_tokens")
    quota.execute("UPDATE usage SET actual=? WHERE id=?",(actual if type(actual) is int and actual>0 else None,rid));quota.commit()
    choice=reply["choices"][0];x=json.loads(choice["message"]["content"])["items"][0]
    print("STRICT_PROBE="+json.dumps({"finish":choice.get("finish_reason"),"fields":list(x),"publish":x.get("publish"),"title":x.get("title"),"keyword":x.get("keyword"),"markets":x.get("markets"),"line_lengths":[len(v) for v in x.get("lines",[])],"tokens":actual},ensure_ascii=False),flush=True)
