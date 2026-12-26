"""Private, two-case 120B comparison. No public publication or production changes."""
import sys, os, json, time, urllib.request, urllib.error
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import kr_popular_full10_test as kr
from backend.us_news_shared import read_r2_json
from backend.services.news_detail import read_selected_article_details

KEY="private/broadcast-popular/feature-long-summary-comparison-20261226.json"
CASES=[
    ("국내","private/broadcast-popular/kr-popular-summary-2026-12-24-11.json","비에이치"),
    ("미국","private/broadcast-popular/us-popular-close-2026-12-23.json","앤트로픽")
]
def main():
    kr.storage_environment()
    report={"mode":"private_feature_long_summary_comparison","completed":False,"rows":[]}
    def store():
        kr.private_upload(report,KEY)
    store()
    last=None
    for market,key,name in CASES:
        previous=read_r2_json(key)
        row=next(x for x in previous["rows"] if x["name"]==name)
        old=row["reply"]
        historical_tokens=row.get("tokens") or row["usage"]["tokens"]
        old_papers=row["input_sources"]
        sources=[{**p,"kind":p.get("kind","보도")} for p in old_papers]
        details=read_selected_article_details(sources,limit=len(sources),with_sources=True,skip_links=True)
        bodies=[]
        sources_data=[]
        for source,detail in zip(sources,details):
            body=kr.clean(detail.get("text"))[:1200] if isinstance(detail,dict) else ""
            bodies.append({"id":source["id"],"chars":len(body),"type":detail.get("source","") if isinstance(detail,dict) else ""})
            sources_data.append({k:v for k,v in {**source,"body":body}.items() if k!="url"})
        result={"market":market,"name":name,"direction":row.get("direction") or ("상승" if row["change_pct"]>0 else "하락"),
                "change_pct":row["change_pct"],"rank_as_of":previous["rank_as_of"],"historical_tokens":historical_tokens,
                "historical_answer":old,"reconstructed_sources":bodies,"same_source_urls":len(old_papers),
                "status":"ready"}
        report["rows"].append(result)
        store()
        if not any(x["chars"]>=300 for x in bodies):
            result["status"]="no_full_body";store();continue
        if last is not None:
            time.sleep(max(0,300-(time.monotonic()-last)))
        context={"name":name,"direction":result["direction"],"sources":sources_data}
        prompt=kr.PROMPT.replace("뉴스 기사체로 두 문장 써.","뉴스 기사체로 구체적으로 분석해. 문장 수를 정하지 말고 관련 자료에 따라 필요한 분량으로 설명해.")
        assert prompt!=kr.PROMPT
        if market=="미국":
            context={"name":name,"ticker":row["ticker"],"direction":result["direction"],"observed_at":previous["rank_as_of"],"sources":sources_data}
            prompt+="\n미국 현지 거래일 "+previous["session_date"]+"의 관측시점으로 분석해. 입력한 실제 미국 종목 또는 ETF의 방향이며 다른 시장의 등락과 혼동하지 마. 기사 시각과 내용을 함께 읽고 실제 원인을 설명해. 신용등급 변경 보도의 이전과 이후 등급이 동일하다고 적혀 있으면 등급을 나열하지 말고 기사에 나온 강등·상향 사실만 표현해. JSON 형태: {kind: news 또는 skip, headline_keyword, lines: 기사 길이에 맞는 문장 배열, source_ids: 기사 번호 배열, related_tickers: ETF 관련 티커 배열(있을 때)}."
        payload={"model":kr.MODEL,"temperature":0.2,"reasoning_effort":"low","max_completion_tokens":900,
                 "response_format":{"type":"json_object"},"messages":[{"role":"system","content":prompt},
                 {"role":"user","content":json.dumps(context,ensure_ascii=False)}]}
        req=urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",data=json.dumps(payload,ensure_ascii=False).encode(),
            headers={"Authorization":"Bearer "+os.environ["GROQ_API_KEY"],"Content-Type":"application/json","User-Agent":"gaemiGTP-market-ai/1.0"},method="POST")
        result["status"]="calling";store();last=time.monotonic()
        try:
            with urllib.request.urlopen(req,timeout=60) as response:
                raw=json.load(response)
            choice=raw["choices"][0]
            result["usage"]=raw.get("usage")
            result["model"]=raw.get("model")
            result["finish_reason"]=choice.get("finish_reason")
            if choice.get("finish_reason")=="stop":
                result["answer"]=json.loads(choice["message"]["content"])
                result["status"]="complete"
            else:
                result["status"]="incomplete"
        except urllib.error.HTTPError as exc:
            result["status"]="http_"+str(exc.code)
            store()
            print("FEATURE_TEST_PROVIDER_STOP="+str(exc.code),flush=True)
            if exc.code in (401,403,429):break
        except Exception as exc:
            result["status"]="error_"+type(exc).__name__
        store()
        print("FEATURE_TEST="+json.dumps({"market":market,"status":result["status"],"source_bodies":sum(x["chars"]>=300 for x in bodies),"tokens":(result.get("usage") or {}).get("total_tokens")},ensure_ascii=False),flush=True)
    report["completed"]=True;store()
if __name__=="__main__":
    main()
