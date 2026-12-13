#!/usr/bin/env python3
"""Read-only live GPT-OSS 20B keyword-only test against two stored Fed news articles."""
import json
import os
import sys
import urllib.request
import urllib.error
import re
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
    # Exact current production R2 article bodies, read-only snapshot.
    rows = json.loads("[{\"id\":\"efd6621b27f7ee49\",\"body\":\"케빈 워시 연준 의장은 기자회견에서 FOMC가 만장일치로 연방기금금리를 0.25%포인트 인상해 4.00~4.25%로 조정했다고 밝혔다.\\n\\n연준은 실질 GDP 성장률을 2026년 2.9%, 2027년 2.5%로 전망했고, PCE 물가상승률은 2026년 3.7%에서 2027년 2.4%로 낮아질 것으로 내다봤다.\",\"old_keyword\":\"연방기금금리 인상\"},{\"id\":\"ffd5b5da40495b9c\",\"body\":\"미셸 보먼 연준 감독 담당 부의장은 미 하원 금융서비스위원회 증언에서 커뮤니티 은행 지원과 스트레스 테스트 개편, 실리콘밸리은행(SVB) 실패에 대한 독립 검토 결과를 반영한 감독 기능 재편을 설명했다.\\n\\n또한 CAMELS 등급과 은행 자산 기준, 임원·이사 대출 규정(Regulation O)을 현대화하고, GENIUS Act에 따른 스테이블코인 규제안과 바젤Ⅲ·대형은행 추가자본(GSIB) 규정의 최종화를 추진한다고 밝혔다.\",\"old_keyword\":\"연방준비제도 감독 구조 재편\"}]")
    inputs = [{"id":r["id"],"body":r["body"]} for r in rows]
    request = urllib.request.Request(fed.ENDPOINT, data=json.dumps({
        "model":fed.MODEL, "temperature":0.2, "reasoning_effort":"low",
        "max_completion_tokens":1800,"response_format":{"type":"json_object"},
        "messages":[{"role":"system","content":PROMPT},{"role":"user","content":json.dumps({"items":inputs},ensure_ascii=False)}]
    },ensure_ascii=False).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json","User-Agent":"gaemiGTP-market-ai/1.0"},method="POST")
    try:
        with urllib.request.urlopen(request,timeout=60) as response:
            result=json.load(response)
    except urllib.error.HTTPError as exc:
        raw=exc.read(2048).decode("utf-8","replace").replace(key,"[REDACTED]")
        try:
            error=json.loads(raw).get("error",{})
            detail={k:error.get(k) for k in ("message","code","type")} if isinstance(error,dict) else str(error)
        except (ValueError,AttributeError):
            detail=re.sub(r"<[^>]+>"," ",raw)
        print("GROQ_ERROR="+json.dumps({"status":exc.code,"detail":detail,"retry_after":exc.headers.get("Retry-After")},ensure_ascii=False),flush=True)
        raise RuntimeError("groq_http_"+str(exc.code)) from None
    choice=result["choices"][0]
    assert choice["finish_reason"]=="stop","incomplete_response"
    output=json.loads(choice["message"]["content"])
    new={r["id"]:r["keyword"] for r in output["items"]}
    assert set(new)==set(IDS) and all(isinstance(k,str) and k.strip() for k in new.values()),"invalid_keyword_result"
    print("FED_KEYWORD_ONLY_TEST="+json.dumps({"model":fed.MODEL,"prompt":PROMPT,"api_calls":1,"usage":result.get("usage"),"results":[dict(r,new_keyword=new[r["id"]]) for r in rows],"production_write":False,"body_changed":False},ensure_ascii=False),flush=True)
if __name__=="__main__":
    main()
