import sys, datetime as dt
from unittest.mock import patch
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import kr_popular_full10_test as m
clock=[0.0]; calls=[]; published=[]
ranked=[{"rank":i,"name":"테스트"+str(i),"direction":"상승"} for i in (1,2,3)]
paper={"id":1,"title":"테스트","url":"https://example.com/story","at":"2026-12-22T15:30:00+09:00"}
def sleep(s): clock[0]+=s
def groq(row,papers):
    calls.append(clock[0])
    clock[0]+=2
    return {"lines":["첫 문장.","둘째 문장."],"headline_keyword":"계약 체결에 상승","source_ids":[1]}, {"tokens":0}
def publish(report,rank): published.append((rank,clock[0]))
with patch.object(m.time,"monotonic",lambda:clock[0]), patch.object(m.time,"sleep",sleep), patch.object(m,"sources",lambda *a,**kw:[paper]):
    result=m.run({},dt.datetime(2026,12,22,15,30,tzinfo=m.KST),lambda *a:[],groq=groq,pinned=(dt.datetime(2026,12,22,15,30,tzinfo=m.KST),ranked),publish_row=publish)
assert result["completed"] is True and result["calls"] == 3
assert calls==[0,302,604] and published==[(1,2),(2,304),(3,606)], (calls,published)
print("CLOSE_SPACING_TEST=PASS calls="+str(calls)+" publications="+str(published),flush=True)

import json,sys,time
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import kr_popular_full10_test as m
from backend.us_news_shared import read_r2_json
m.storage_environment()
m.KEYWORD_PROMPT = """본문은 변경하지 마세요. headline_keyword는 본문에 요약한 핵심 소식이 무엇인지 키워드만 읽어도 이해할 수 있는 구체적이고 자연스러운 완성된 문구 하나로 작성해. 사건의 대상과 핵심 내용을 살리고, 단어만 나열하거나 의미를 잃을 만큼 축약하지 마. 종목명은 반복하지 마. 가능성·전망·검토와 확정을 구분하고 본문에 없는 사실은 넣지 마. JSON 형식: {"headline_keyword":"키워드"}."""
for ix,(slot,name) in enumerate([("09","데스틴파워"),("13","현대차")]):
    report=read_r2_json("private/broadcast-popular/kr-popular-summary-2026-12-22-"+slot+".json")
    assert report.get("completed") is True
    row=next(x for x in report["rows"] if x["name"]==name and x["status"]=="raw_response")
    if ix: time.sleep(8)
    try:
        answer,usage=m.call_groq(row,[],keyword_only=True)
    except Exception as exc:
        print("SUMMARY_KEYWORD_STOP="+str(exc),flush=True)
        break
    print("SUMMARY_KEYWORD_TEST="+json.dumps({"name":name,"before":row["reply"]["headline_keyword"],"answer":answer,"usage":usage,"published":False},ensure_ascii=False),flush=True)
