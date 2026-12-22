import json, sys, time
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import kr_popular_full10_test as m
from backend.us_news_shared import read_r2_json
m.storage_environment()
report = read_r2_json("private/broadcast-popular/kr-popular-pilot-2026-12-22.json")
assert report.get("completed") is True and report.get("mode") == "private_admin_popular_pilot" and report.get("slot") == "close"
assert report.get("rank_as_of") == "2026-12-22T15:30:00+09:00"
names = ["AP위성"]
rule = """분석 본문은 수정하지 마세요. headline_keyword는 분석 본문의 직접 원인과 상승·하락 방향을 함께 담은 간결한 완성된 문구 하나만 작성하세요. 원인이 하나면 하나를, 두 개 이상이면 본문에 나온 직접 원인을 모두 한 문구에 포함하세요. 원인은 한 단계만 쓰세요. 계약명·기술명 전체를 나열하지 말고 각 원인의 핵심 재료만 투자자가 한눈에 이해할 수 있는 말로 압축하세요. 종목명과 등락률 숫자는 제외하고 본문에 없는 원인은 추가하지 마세요. 예: 반도체 수요 확대 기대에 상승, 실적 부진과 비용 증가 우려로 하락. 이유가 없으면 빈 문자열로 답하세요. JSON 형식: {"headline_keyword":"키워드"}."""
for ix, name in enumerate(names):
    row = next(x for x in report["rows"] if x["name"] == name)
    assert row["reply"].get("lines") and row["reply"].get("headline_keyword") and row.get("selected_sources")
    assert row["direction"] in ("상승", "하락")
    if ix: time.sleep(8)
    m.KEYWORD_PROMPT = rule + " 오늘 움직임: " + row["direction"]
    try:
        ans, usage = m.call_groq(row, [], keyword_only=True)
    except Exception as exc:
        print("KEYWORD_TEST_STOP=" + str(exc), flush=True)
        break
    print("KEYWORD_TEST=" + json.dumps({"name":name,"before":row["reply"]["headline_keyword"],"answer":ans,"usage":usage,"published":False}, ensure_ascii=False),flush=True)
