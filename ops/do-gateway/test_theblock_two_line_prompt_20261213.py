"""One-off actual The Block RSS prompt test. No publication, state, DB, or timer writes."""
import os, json, re, html, urllib.request, urllib.error, xml.etree.ElementTree as ET
PROMPT = """원문에 있는 핵심 사실을 유지하여 자연스러운 한국어 뉴스 기사체로 두 문장으로 요약해.
keyword는 헤드라인에 쓸 수 있도록 핵심 주체와 핵심 사실을 포함한 짧은 한국어 문구 하나로 요약해."""
def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()
def field(el, name):
    return next((clean(x.text) for x in el if x.tag.rsplit("}",1)[-1].lower()==name),"")
req=urllib.request.Request("https://www.theblock.co/rss.xml",headers={"User-Agent":"Mozilla/5.0 (compatible; gaemiGTP-news/1.0)","Accept":"application/rss+xml, application/xml, text/xml, */*"})
with urllib.request.urlopen(req,timeout=25) as resp:
    root=ET.fromstring(resp.read(2000000))
rows=[]
items=[e for e in root.iter() if e.tag.rsplit("}",1)[-1]=="item"]
for e in items:
    title=field(e,"title")
    if not re.search(r"\b(bitcoin|btc)\b",title,re.I): continue
    description=field(e,"description")
    rows.append({"id":len(rows)+1,"title":title,"body":description,"url":field(e,"link"),"published_at":field(e,"pubdate")})
    if len(rows)==3: break
print("THEBLOCK_INPUT="+json.dumps({"feed_count":len(items),"selected":rows},ensure_ascii=False),flush=True)
if not rows: raise RuntimeError("no_bitcoin_items")
schema={"name":"bitcoin_news_test","strict":True,"schema":{"type":"object","additionalProperties":False,"required":["items"],"properties":{"items":{"type":"array","items":{"type":"object","additionalProperties":False,"required":["id","lines","keyword"],"properties":{"id":{"type":"integer"},"lines":{"type":"array","items":{"type":"string"}},"keyword":{"type":"string"}}}}}}}
key=os.environ.get("GROQ_API_KEY","").strip()
if not key: raise RuntimeError("groq_key_missing")
payload={"model":"openai/gpt-oss-20b","temperature":0.2,"reasoning_effort":"low","max_completion_tokens":2200,"response_format":{"type":"json_schema","json_schema":schema},"messages":[{"role":"system","content":PROMPT},{"role":"user","content":json.dumps({"items":[{k:r[k] for k in ("id","title","body")} for r in rows]},ensure_ascii=False)}]}
try:
    req=urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",data=json.dumps(payload,ensure_ascii=False).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json","User-Agent":"gaemiGTP-market-ai/1.0"},method="POST")
    with urllib.request.urlopen(req,timeout=60) as resp: result=json.load(resp)
    print("THEBLOCK_RESULT="+json.dumps({"model":result.get("model"),"finish":result["choices"][0].get("finish_reason"),"output":json.loads(result["choices"][0]["message"]["content"]),"usage":result.get("usage")},ensure_ascii=False),flush=True)
except urllib.error.HTTPError as e:
    print("GROQ_HTTP="+str(e.code),flush=True)
print("PRODUCTION_WRITE=NONE R2_WRITE=NONE DB_WRITE=NONE TIMER_CHANGE=NONE",flush=True)
