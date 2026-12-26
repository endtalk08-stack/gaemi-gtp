"""One Nasdaq close comparison only. Same source inputs, same model; no publication."""
import datetime as dt
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import kr_popular_full10_test as kr
from backend import us_market_ai as m

KEY="private/broadcast-popular/us-market-sentence-comparison-20261226.json"
OLD=m.SYSTEM_PROMPT
OLD_RULE="""3. lines는 정확히 2개, 각 1문장, 뉴스 기사체로 쓰세요. 원인은 한 단계만 쓰세요.
   - lines[0]: 대상 이름으로 시작해서, 가격이 움직인 직접 원인
   - lines[1]: lines[0]을 반복하지 말고, 그 원인이 대상에 어떻게 영향을 주었는지 한 가지만"""
NEW_RULE="""3. lines는 문장 수 제한 없이 기사 내용에 맞는 분량으로 뉴스 기사체로 쓰세요.
   - 첫 문장은 대상 이름으로 시작해서 가격이 움직인 직접 원인을 설명하세요.
   - 이후에는 해당 움직임과 직접 관련된 구체적 사실, 수치, 배경과 영향을 기사에 근거해 설명하세요. 반복하지 말고 무관한 내용이나 근거 없는 추측, 본문의 출처 번호 표기는 넣지 마세요."""
assert OLD_RULE in OLD

def main():
    kr.storage_environment()
    report={"mode":"private_market_comparison","asset":"nasdaq","name":"나스닥","session":"2026-12-24","direction":"상승","completed":False,"results":[]}
    def save(): kr.private_upload(report,KEY)
    save()
    now=dt.datetime.now(dt.timezone.utc)
    headlines,stats=m.collect_naver("nasdaq",now)
    report["sources"]=[{"id":i,"title":h["title"],"published_at":h["_published"].isoformat(),"body_chars":len(h.get("body") or ""),"url":h["url"]} for i,h in enumerate(headlines,1)]
    report["diagnostics"]=stats
    if not headlines or not any(len(h.get("body") or "")>=300 for h in headlines):
        report.update(status="no_full_body",completed=True);save();return
    # Historical direction from last regular US trading session; do not use holiday futures.
    message=m.build_user_message("nasdaq",{"nasdaq":{"change_pct":0.63,"change":157.55}},headlines)
    message="분석 대상 거래일: 미국 현지 2026-12-24 성탄절 전 단축 거래일\n"+message
    report["input_chars"]=len(message);save()
    for idx,(label,prompt) in enumerate([("기존 2문장",OLD),("자유문장",OLD.replace(OLD_RULE,NEW_RULE,1))]):
        if idx:time.sleep(m.PACE_SECONDS)
        row={"mode":label,"status":"calling"}
        report["results"].append(row);save()
        usage={}
        def opener(req,timeout=60):
            with urllib.request.urlopen(req,timeout=timeout) as response:
                raw=response.read()
            body=json.loads(raw);usage.update(body.get("usage") or {})
            row["finish_reason"]=body["choices"][0].get("finish_reason")
            return io.BytesIO(raw)
        m.SYSTEM_PROMPT=prompt
        try:
            result,tokens=m.call_groq(message,opener=opener)
            row.update(status="complete",answer=result,usage=usage,polite=m.polite(result),legacy_validation=m.validate(result,len(headlines)))
        except Exception as e:
            row.update(status=type(e).__name__,error=str(e)[:100])
            save();break
        save()
        print("MARKET_TEST="+json.dumps({"mode":label,"status":row["status"],"tokens":usage.get("total_tokens")},ensure_ascii=False),flush=True)
    report["completed"]=True;save()
if __name__=="__main__":main()
