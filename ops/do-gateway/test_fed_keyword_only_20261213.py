#!/usr/bin/env python3
"""Read-only live GPT-OSS 20B keyword-only test against two stored Fed news articles."""
import json
import os
import sys
import urllib.request
sys.dont_write_bytecode = True
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_fed_own_news as fed

IDS = ("efd6621b27f7ee49", "ffd5b5da40495b9c")
PROMPT = "keyword는 헤드라인에 쓸 수 있도록 핵심 주체와 핵심 사실을 포함한 짧은 한국어 문구 하나로 요약해. 원문에 없는 정보를 추가하지 마. 요약할 구체적인 사실이 없으면 빈 문자열로 반환해. 각 항목의 id와 keyword만 포함한 items 배열의 JSON으로 응답해."
def main():
    assert fed.MODEL == "openai/gpt-oss-20b", "unexpected_model"
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        raise RuntimeError("groq_key_missing")
    req = urllib.request.Request("https://gaemigtp-main.pages.dev/news/macro/us", headers={"Accept":"application/json","Cache-Control":"no-cache","User-Agent":"gaemi-fed-keyword-only-test/1.0"})
    with urllib.request.urlopen(req, timeout=25) as response:
        payload = json.load(response)
    indexed = {r["id"]:r for r in payload["items"] if r.get("source")=="개미지티피" and r.get("category")=="연준"}
    rows = []
    for ident in IDS:
        r = indexed.get("macro:"+ident) or indexed.get(ident)
        assert r and r.get("body_only") and r.get("body") and r.get("keyword"), "missing_fed_row:"+ident
        rows.append({"id":ident,"body":r["body"],"old_keyword":r["keyword"]})
    inputs = [{"id":r["id"],"body":r["body"]} for r in rows]
    request = urllib.request.Request(fed.ENDPOINT, data=json.dumps({
        "model":fed.MODEL, "temperature":0.2, "reasoning_effort":"low",
        "max_completion_tokens":1800,"response_format":{"type":"json_object"},
        "messages":[{"role":"system","content":PROMPT},{"role":"user","content":json.dumps({"items":inputs},ensure_ascii=False)}]
    },ensure_ascii=False).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"},method="POST")
    with urllib.request.urlopen(request,timeout=60) as response:
        result=json.load(response)
    choice=result["choices"][0]
    assert choice["finish_reason"]=="stop","incomplete_response"
    output=json.loads(choice["message"]["content"])
    new={r["id"]:r["keyword"] for r in output["items"]}
    assert set(new)==set(IDS) and all(isinstance(k,str) and k.strip() for k in new.values()),"invalid_keyword_result"
    print("FED_KEYWORD_ONLY_TEST="+json.dumps({"model":fed.MODEL,"prompt":PROMPT,"api_calls":1,"usage":result.get("usage"),"results":[dict(r,new_keyword=new[r["id"]]) for r in rows],"production_write":False,"body_changed":False},ensure_ascii=False),flush=True)
if __name__=="__main__":
    main()
