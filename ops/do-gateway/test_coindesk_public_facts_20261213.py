"""One-off CoinDesk RSS prompt test; no publish, state, DB, or timer changes."""
import os, sys, json, re, html, urllib.request, urllib.error, xml.etree.ElementTree as ET
sys.path.insert(0, "/opt/gaemigtp-news/app")
PROMPT = """원문에 있는 핵심 사실을 유지하여 자연스러운 한국어 뉴스 기사체로 두 문장으로 요약해.
keyword는 헤드라인에 쓸 수 있도록 핵심 주체와 핵심 사실을 포함한 짧은 한국어 문구 하나로 요약해."""
# Publicly reported article facts, manually paraphrased; not RSS or full-body input.
rows=json.loads("[{\"id\":1,\"title\":\"Bitcoin rebounds toward $48,000 as it closes in on snapping nine-week slide\",\"body\":\"Bitcoin rebounded toward $48,000 on December 12, with the bulk of the gains occurring after Friday's U.S. equity close, when it was around $46,730. The recovery followed a technology stock selloff and the Federal Reserve's quarter-point rate increase. The nine-week losing streak could end depending on the Sunday close.\"},{\"id\":2,\"title\":\"Bitcoin staking pioneer Babylon sees deposits plunge 92% in 17 days as Kraken exits\",\"body\":\"Babylon's deposits dropped 92% over 17 days amid Kraken's exit. The amount of bitcoin staked on the platform declined from about 41,600 BTC on November 25 to 5,400 BTC on December 3. The decline in bitcoin's price also contributed to the fall in dollar-valued deposits.\"},{\"id\":3,\"title\":\"Goldman pulls the plug on its Bitcoin income ETF before it ever launches\",\"body\":\"Goldman Sachs filed a request with the SEC to withdraw registration for its planned Bitcoin Premium Income ETF before launch. The proposed fund would use covered calls and spot bitcoin exchange-traded products to generate monthly income without directly holding bitcoin. Goldman recently completed its acquisition of NEOS Investments, an options ETF specialist, on December 2 in a transaction worth up to $2.25 billion.\"}]")
print('INPUT_SOURCE=public_article_fact_excerpts',flush=True)
schema={"name":"bitcoin_news_test","strict":True,"schema":{"type":"object","additionalProperties":False,"required":["items"],"properties":{"items":{"type":"array","items":{"type":"object","additionalProperties":False,"required":["id","lines","keyword"],"properties":{"id":{"type":"integer"},"lines":{"type":"array","items":{"type":"string"}},"keyword":{"type":"string"}}}}}}}
key=os.environ.get("GROQ_API_KEY","").strip()
if not key: raise RuntimeError("groq_key_missing")
payload={"model":"openai/gpt-oss-20b","temperature":0.2,"reasoning_effort":"low","max_completion_tokens":2200,"response_format":{"type":"json_schema","json_schema":schema},"messages":[{"role":"system","content":PROMPT},{"role":"user","content":json.dumps({"items":[{k:r[k] for k in ("id","title","body")} for r in rows]},ensure_ascii=False)}]}
try:
    req=urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",data=json.dumps(payload,ensure_ascii=False).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json","User-Agent":"gaemiGTP-market-ai/1.0"},method="POST")
    with urllib.request.urlopen(req,timeout=60) as resp: result=json.load(resp)
    print("COINDESK_RESULT="+json.dumps({"model":result.get("model"),"finish":result["choices"][0].get("finish_reason"),"output":json.loads(result["choices"][0]["message"]["content"]),"usage":result.get("usage")},ensure_ascii=False),flush=True)
except urllib.error.HTTPError as e:
    print("GROQ_HTTP="+str(e.code),flush=True)
print("PRODUCTION_WRITE=NONE R2_WRITE=NONE DB_WRITE=NONE TIMER_CHANGE=NONE",flush=True)
