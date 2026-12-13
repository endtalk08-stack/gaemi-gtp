"""One-off OilPrice RSS summary test; no publication or production state writes."""
import os,json,re,html,urllib.request,urllib.error,xml.etree.ElementTree as ET
PROMPT="""원문에 있는 핵심 사실을 유지하여 자연스러운 한국어 뉴스 기사체로 두 문장으로 요약해.
keyword는 헤드라인에 쓸 수 있도록 핵심 주체와 핵심 사실을 포함한 짧은 한국어 문구 하나로 요약해."""
def clean(s):
    return re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>"," ",s or ""))).strip()
def f(e,k):
    return next((clean(x.text) for x in e if x.tag.rsplit("}",1)[-1].lower()==k),"")
req=urllib.request.Request("https://oilprice.com/rss/main",headers={"User-Agent":"Mozilla/5.0 (compatible; gaemiGTP-news/1.0)","Accept":"application/rss+xml, application/xml, text/xml, */*"})
with urllib.request.urlopen(req,timeout=20) as r:root=ET.fromstring(r.read(2000000))
items=[x for x in root.iter() if x.tag.rsplit("}",1)[-1]=="item"]
rows=[]
# Select factual supply/demand and production headlines for this sample; not a production filter.
for e in items:
    title=f(e,"title")
    if not re.search(r"\b(?:oil|crude|petroleum|opec)\b",title,re.I):continue
    if not re.search(r"\b(?:demand|supply|production|output|drilling|rigs?|inventor(?:y|ies)|exports?|imports?|refin(?:er|ery|ing)|cuts?|prices?)\b",title,re.I):continue
    if re.search(r"\b(?:drilling|rig count)\b",title,re.I) and any(re.search(r"\b(?:drilling|rig count)\b",x["title"],re.I) for x in rows):continue
    rows.append({"id":len(rows)+1,"title":title,"body":f(e,"description"),"url":f(e,"link"),"published_at":f(e,"pubdate")})
    if len(rows)==3:break
print("OIL_INPUT="+json.dumps({"feed_count":len(items),"selected":rows},ensure_ascii=False),flush=True)
if not rows:raise RuntimeError("no_matching_items")
schema={"name":"oil_news_test","strict":True,"schema":{"type":"object","additionalProperties":False,"required":["items"],"properties":{"items":{"type":"array","items":{"type":"object","additionalProperties":False,"required":["id","lines","keyword"],"properties":{"id":{"type":"integer"},"lines":{"type":"array","items":{"type":"string"}},"keyword":{"type":"string"}}}}}}}
key=os.environ.get("GROQ_API_KEY","").strip()
if not key:raise RuntimeError("groq_key_missing")
payload={"model":"openai/gpt-oss-20b","temperature":0.2,"reasoning_effort":"low","max_completion_tokens":2200,"response_format":{"type":"json_schema","json_schema":schema},"messages":[{"role":"system","content":PROMPT},{"role":"user","content":json.dumps({"items":[{k:r[k] for k in ("id","title","body")} for r in rows]},ensure_ascii=False)}]}
try:
    req=urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",data=json.dumps(payload,ensure_ascii=False).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json","User-Agent":"gaemiGTP-market-ai/1.0"},method="POST")
    with urllib.request.urlopen(req,timeout=45) as r:result=json.load(r)
    print("OIL_RESULT="+json.dumps({"model":result.get("model"),"finish":result["choices"][0].get("finish_reason"),"output":json.loads(result["choices"][0]["message"]["content"]),"usage":result.get("usage")},ensure_ascii=False),flush=True)
except urllib.error.HTTPError as e:print("GROQ_HTTP="+str(e.code),flush=True)
print("PRODUCTION_WRITE=NONE",flush=True)
