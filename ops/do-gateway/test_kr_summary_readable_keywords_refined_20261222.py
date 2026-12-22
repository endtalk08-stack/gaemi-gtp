import json,sys,time
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import kr_popular_full10_test as m
from backend.us_news_shared import read_r2_json
m.storage_environment()
m.KEYWORD_PROMPT = """본문은 변경하지 마세요. headline_keyword는 본문에 요약한 핵심 소식이 무엇인지 키워드만 읽어도 이해할 수 있는 구체적이고 자연스러운 완성된 문구 하나로 작성해. 사건의 대상과 핵심 내용을 살리고, 단어만 나열하거나 의미를 잃을 만큼 축약하지 마. 종목명은 화면에 이미 별도로 표시돼. headline_keyword에는 해당 종목명이나 종목코드를 쓰지 말고 핵심 사건만 써. 사건을 이해하는 데 불필요한 세부 수치와 수식어는 빼되 사건의 대상과 의미는 남겨. 가능성·전망·검토와 확정을 구분하고 본문에 없는 사실은 넣지 마. JSON 형식: {"headline_keyword":"키워드"}."""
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
