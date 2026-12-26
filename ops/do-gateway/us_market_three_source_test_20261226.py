"""Private single request: same model, newest three direct last-session Nasdaq stories."""
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.request
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import kr_popular_full10_test as kr
from backend import us_market_ai as m
KEY="private/broadcast-popular/us-market-three-source-20261226.json"
def main():
    kr.storage_environment()
    report={"mode":"private_market_three_sources","session":"2026-12-24","completed":False}
    def save(): kr.private_upload(report,KEY)
    save()
    now=dt.datetime.now(dt.timezone.utc)
    # The exact three direct session stories from the first seven-story test.
    all_rows,_=m.collect_naver("nasdaq",now)
    match=("idxno=855255","20261226500003","_ln/0104_202612252236331142")
    rows=[next((r for r in all_rows if key in r["url"]),None) for key in match]
    if any(r is None for r in rows):
        report.update(status="missing_source",completed=True);save();return
    report["sources"]=[{"title":h["title"],"body_chars":len(h.get("body") or ""),"url":h["url"]} for h in rows]
    if not any(len(h.get("body") or "")>=300 for h in rows):
        report.update(status="no_full_body",completed=True);save();return
    msg="분석 대상 거래일: 미국 현지 2026-12-24 성탄절 전 단축 거래일\n"+m.build_user_message("nasdaq",{"nasdaq":{"change_pct":0.63,"change":157.55}},rows)
    report["input_chars"]=len(msg)
    old="""3. lines는 정확히 2개, 각 1문장, 뉴스 기사체로 쓰세요. 원인은 한 단계만 쓰세요.
   - lines[0]: 대상 이름으로 시작해서, 가격이 움직인 직접 원인
   - lines[1]: lines[0]을 반복하지 말고, 그 원인이 대상에 어떻게 영향을 주었는지 한 가지만"""
    new="""3. lines는 문장 수 제한 없이 기사 내용에 맞는 분량으로 설명하세요. 첫 문장은 대상 이름으로 시작해서 실제 움직임의 직접 원인을 설명하세요. 이후에는 그 원인과 관련된 구체적인 사실, 수치, 시장 배경을 기사에 근거하여 추가하세요. 반복, 무관한 내용, 예상과 실제 혼동, 본문 안의 출처 번호는 제외하세요. 각 항목은 반드시 '했다.' 또는 '이다.'처럼 끝나는 완전한 뉴스 기사체 문장으로 작성하세요."""
    assert old in m.SYSTEM_PROMPT
    prompt=m.SYSTEM_PROMPT.replace(old,new,1)+"\nJSON 형식: {\"keywords\":[\"원인과 방향\"],\"lines\":[\"완결된 기사 문장\"],\"source_ids\":[1]}."
    # Strict schema failed with HTTP 400 on the earlier free-text test. JSON-object
    # mode still requires the same keys and is independently validated here.
    payload={"model":m.MODEL,"temperature":0.2,"max_completion_tokens":1500,"reasoning_effort":"low","response_format":{"type":"json_object"},"messages":[{"role":"system","content":prompt},{"role":"user","content":msg}]}
    request=urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",data=json.dumps(payload,ensure_ascii=False).encode(),headers={"Authorization":"Bearer "+os.environ["GROQ_API_KEY"],"Content-Type":"application/json","User-Agent":"gaemiGTP-market-ai/1.0"},method="POST")
    try:
        with urllib.request.urlopen(request,timeout=60) as f:
            raw=json.load(f)
            report["remaining_limits"]={k:v for k,v in f.headers.items() if k.lower().startswith("x-ratelimit-")}
        choice=raw["choices"][0]
        x=json.loads(choice["message"]["content"])
        report.update(status="complete",answer=x,usage=raw.get("usage"),finish_reason=choice.get("finish_reason"),polite=m.polite(x))
    except urllib.error.HTTPError as e:
        try:
            err=json.loads(e.read()).get("error",{})
            report.update(status="http_"+str(e.code),error_type=err.get("type"),error_code=err.get("code"),error_message=str(err.get("message",""))[:160])
        except Exception:report.update(status="http_"+str(e.code))
    except Exception as e:report.update(status=type(e).__name__,error=str(e)[:100])
    report["completed"]=True;save()
    print("MARKET_THREE_TEST="+json.dumps({"status":report["status"],"tokens":(report.get("usage") or {}).get("total_tokens")},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
