"""Independent The Block RSS -> Bitcoin own news. No other feeds are written."""
from __future__ import annotations

import datetime as dt
import email.utils
import hashlib
import html
import json
import os
import re
import tempfile
import urllib.error
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path

from backend.us_macro_news import _load_wire_taxonomy, _wire_taxonomy_instruction, article_related_fields
RSS_URL = "https://www.theblock.co/rss.xml"
MODEL = "openai/gpt-oss-20b"
OBJECT_KEY = "news/stocks/us/BITCOINOWN.json"
STATE_PATH = Path("/var/lib/gaemigtp-news/us-bitcoin-own-news-state.json")
EVERY = dt.timedelta(minutes=5)
KEEP = dt.timedelta(hours=24)
PROMPT = """원문에 있는 핵심 사실을 유지하여 자연스러운 한국어 뉴스 기사체로 작성해. 문장 수를 정하지 말고 중요한 사실과 세부 내용, 배경을 필요한 분량으로 충분히 설명해. 같은 내용을 반복하거나 원문에 없는 내용을 지어내지 마. lines 배열에는 완결된 본문 문장을 넣어.
keyword는 헤드라인에서 기사 전체의 중심 사실을 알 수 있도록 3~6어절 한국어 문구 하나로 요약해. 비트코인 또는 암호화폐와 직접 관련된 핵심 사건을 우선하고 장소·인물 등 주변 정보만 뽑지 마. 행위 주체와 방향, 혐의·전망·확정 등의 상태를 본문과 대조해 그대로 유지해. 수사·범죄 보도는 혐의와 실제 당국 조치(체포·기소·판결)를 구별해 함께 표현하고, 핵심 사건에 관계없는 국적·금액·장소는 생략해 3~6어절로 다듬어. 예: 비트코인 사기 혐의 용의자 체포."""
SCHEMA = {"name":"bitcoin_news_test","strict":True,"schema":{"type":"object","additionalProperties":False,"required":["items"],"properties":{"items":{"type":"array","items":{"type":"object","additionalProperties":False,"required":["id","lines","keyword","related_sectors","related_themes"],"properties":{"id":{"type":"integer"},"lines":{"type":"array","items":{"type":"string"}},"keyword":{"type":"string"},"related_sectors":{"type":"array","items":{"type":"string"}},"related_themes":{"type":"array","items":{"type":"string"}}}}}}}}

def clean(value):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(value or "")))).strip()

def date(value):
    try:
        return dt.datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone(dt.timezone.utc)
    except (TypeError, ValueError):
        return None

def parse_feed(raw, now):
    root = ET.fromstring(raw)
    rows = {}
    for item in root.iter():
        if item.tag.rsplit("}",1)[-1] != "item":
            continue
        def field(name):
            return next((clean(x.text) for x in item if x.tag.rsplit("}",1)[-1].lower()==name), "")
        title = field("title")
        if not re.search(r"\b(bitcoin|btc)\b", title, re.I):
            continue
        link = urllib.parse.urlsplit(field("link"))
        if link.scheme != "https" or link.hostname not in {"www.theblock.co", "theblock.co"}:
            continue
        url = urllib.parse.urlunsplit(("https", "www.theblock.co", link.path.rstrip("/"), "", ""))
        try:
            published = email.utils.parsedate_to_datetime(field("pubdate")).astimezone(dt.timezone.utc)
        except (ValueError, TypeError, OverflowError):
            continue
        if not now-KEEP <= published <= now+dt.timedelta(minutes=5):
            continue
        ident = hashlib.sha1(("theblock:"+url).encode()).hexdigest()[:16]
        rows[ident] = {"id":ident,"title":title,"body":field("description"),"url":url,"published_at":published.isoformat()}
    return sorted(rows.values(),key=lambda row:row["published_at"],reverse=True)

def fetch_feed():
    request = urllib.request.Request(RSS_URL,headers={"User-Agent":"Mozilla/5.0 (compatible; gaemiGTP-news/1.0)","Accept":"application/rss+xml, application/xml, text/xml, */*"})
    with urllib.request.urlopen(request,timeout=10) as response:
        return response.read(2000000)

def ask_groq(rows):
    key = os.environ.get("GROQ_API_KEY","").strip()
    if not key:
        raise RuntimeError("groq_key_missing")
    payload={"model":MODEL,"temperature":0.2,"reasoning_effort":"low","max_completion_tokens":2200,
             "response_format":{"type":"json_schema","json_schema":SCHEMA},
             "messages":[{"role":"system","content":PROMPT+_wire_taxonomy_instruction(_load_wire_taxonomy(),rows)},{"role":"user","content":json.dumps({"items":[{"id":i+1,"title":r["title"],"body":r["body"]} for i,r in enumerate(rows)]},ensure_ascii=False)}]}
    request=urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",data=json.dumps(payload,ensure_ascii=False).encode(),
        headers={"Authorization":"Bearer "+key,"Content-Type":"application/json","User-Agent":"gaemiGTP-market-ai/1.0"},method="POST")
    with urllib.request.urlopen(request,timeout=20) as response:
        result=json.load(response)
    choice=result["choices"][0]
    if choice.get("finish_reason")!="stop":
        raise ValueError("incomplete_response")
    return json.loads(choice["message"]["content"])["items"],result.get("usage",{})

def build_item(article, output, now):
    lines=output.get("lines")
    keyword=clean(output.get("keyword")).lstrip("#").strip()
    if not isinstance(lines,list) or not lines or not all(isinstance(line,str) and clean(line) for line in lines) or not keyword:
        return None
    summary="\n\n".join(clean(line) for line in lines)
    if len(summary)>900 or len(keyword)>80:
        return None
    return {**article_related_fields(output,article.get("title","")),"id":article["id"],"source":"개미지티피","provider":"The Block","category":"시장",
            "article_format":"bitcoin_two_sentence_summary","title":"","summary":summary,
            "source_url":article["url"],"url":article["url"],"published_at":article["published_at"],
            "ai_analyzed_at":now.isoformat(),"tickers":[],"issues":[keyword],"keyword":keyword,"markets":["비트코인"]}

def read_state(path):
    try:
        state=json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"items":[],"attempts":{},"dirty":False}
    if not isinstance(state,dict) or not isinstance(state.get("items"),list) or not isinstance(state.get("attempts"),dict):
        raise ValueError("invalid_bitcoin_state")
    return state

def write_state(state,path):
    path=Path(path)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=".bitcoin-own-",suffix=".json")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as out:
            json.dump(state,out,ensure_ascii=False)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def upload(payload):
    from backend.us_macro_news import upload_json
    upload_json(payload,OBJECT_KEY)

def run(now=None, *, state_path=STATE_PATH, fetcher=fetch_feed, analyzer=ask_groq, uploader=upload):
    now=now or dt.datetime.now(dt.timezone.utc)
    state=read_state(state_path)
    last=date(state.get("last_checked"))
    if last and now-last<EVERY:
        return {"status":"not_due","new":0}
    state["last_checked"]=now.isoformat()
    prior=state["items"]
    state["items"]=[row for row in prior if (date(row.get("published_at")) or now-KEEP-dt.timedelta(seconds=1))>=now-KEEP]
    state["attempts"]={k:v for k,v in state["attempts"].items() if (date(v.get("at")) or now-KEEP*8)>=now-KEEP*7}
    state["dirty"]=bool(state.get("dirty") or len(prior)!=len(state["items"]))
    write_state(state,state_path)
    if state["dirty"]:
        uploader({"ok":True,"generated_at":now.isoformat(),"items":state["items"]})
        state["dirty"]=False
        write_state(state,state_path)
    articles=parse_feed(fetcher(),now)
    seen={r["id"] for r in state["items"]}
    pending=[r for r in articles if r["id"] not in seen and state["attempts"].get(r["id"],{}).get("count",0)<2][:3]
    if not pending:
        return {"status":"no_new","new":0,"candidates":len(articles)}
    # Reserve attempts before the AI request to avoid repeat calls on a crash.
    for r in pending:
        state["attempts"][r["id"]]={"at":now.isoformat(),"count":state["attempts"].get(r["id"],{}).get("count",0)+1}
    write_state(state,state_path)
    outputs,usage=analyzer(pending)
    completed=dt.datetime.now(dt.timezone.utc)
    fresh=[]
    for i,r in enumerate(pending,1):
        matches=[x for x in outputs if isinstance(x,dict) and x.get("id")==i]
        if len(matches)==1:
            row=build_item(r,matches[0],completed)
            if row:
                fresh.append(row)
                state["attempts"][r["id"]]["count"]=2
    if fresh:
        state["items"]=sorted(state["items"]+fresh,key=lambda r:r["published_at"],reverse=True)
        state["dirty"]=True
        write_state(state,state_path)
        uploader({"ok":True,"generated_at":completed.isoformat(),"items":state["items"]})
        state["dirty"]=False
        write_state(state,state_path)
    return {"status":"published" if fresh else "invalid_output","new":len(fresh),"candidates":len(articles),"tokens":usage.get("total_tokens")}

if __name__=="__main__":
    print("[bitcoin-own-news] "+json.dumps(run(),ensure_ascii=False),flush=True)
