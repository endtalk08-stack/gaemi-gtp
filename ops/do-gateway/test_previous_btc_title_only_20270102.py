"""Title-only experiment on the previously observed headline; no fetching or restoring deleted article."""
import json,os,sys,urllib.request,urllib.error
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_beincrypto_ko as b, us_alpaca_private as a
original="비트코인 ETF 매도 75% 감소…반등 올까?"
rule="제목은 기사 핵심 사실만 8어절 이하로 작성하고, 원문 제목에 덧붙인 질문은 제외한다."
payload={"model":b.MODEL,"messages":[{"role":"system","content":rule},{"role":"user","content":original}],"max_completion_tokens":256,"temperature":0.2,"reasoning_effort":"low","stream":False}
try:
    req=urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",data=json.dumps(payload,ensure_ascii=False).encode(),headers={"Authorization":"Bearer "+os.environ["GROQ_API_KEY"].strip(),"Content-Type":"application/json","User-Agent":a.UA},method="POST")
    with urllib.request.urlopen(req,timeout=30) as res:out=json.load(res)
    title=out["choices"][0]["message"]["content"].strip()
    print("BTC_TITLE_TEST="+json.dumps({"model":b.MODEL,"original":original,"new":title,"words":len(title.split()),"tokens":out.get("usage",{}).get("total_tokens"),"input":"previously observed headline only, source body deleted"},ensure_ascii=False),flush=True)
except urllib.error.HTTPError as e:print("BTC_TITLE_TEST_ERROR="+str(e.code),flush=True)
print("PRODUCTION_WRITE=NONE PROVIDER_COLLECTION=NONE",flush=True)
