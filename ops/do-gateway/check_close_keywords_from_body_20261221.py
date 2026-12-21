import datetime as dt,json,sys
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import kr_popular_full10_test as m
from backend.us_news_shared import read_r2_json
m.storage_environment()
blob=read_r2_json("private/broadcast-popular/kr-why-alpaca-six-sources-20261221.json")
assert blob.get("completed") is True
names=("현대차","안랩")
rows=[{"name":n,"lines":next(row for row in blob["rows"] if row["name"]==n)["reply"]["lines"]} for n in names]
rows.append({"name":"대조 예시","lines":["회사는 내년 승용차 원격 진단을 확대한다고 밝혔다.","새 서비스는 차량 입고 전에 고장을 진단한다."]})
m.KEYWORD_PROMPT="headline_keyword는 본문에서 실제로 주가가 움직인 배경으로 설명한 대목을 짧은 한 문구로 압축해. 본문이 ‘무엇에 대한 기대감·우려가 주가에 반영됐다’고 썼다면, 기사에 같이 나온 사건명만 적지 말고 그 기대·우려가 무엇인지 그대로 담아. 주가 움직임과 연결하지 않은 같은 날 소식은 키워드에서 뺀다. 별개의 이유를 두 개 이상 실제로 설명했다면 모두 살려 한 문구로 묶고, 하나만 설명했으면 하나만 쓴다. 본문에 없는 이유는 추가하지 마. 입력 배열의 종목별 두 문장은 이미 확정된 본문이니 바꾸거나 다시 쓰지 마. 대답은 {\"items\":[{\"name\":\"종목명\",\"headline_keyword\":\"키워드\"}]} 한 객체로만. 설명된 이유가 없으면 빈 문자열. 종목명 및 등락률 반복 금지."
ans,usage=m.call_groq({"name":"마감 키워드 검증","direction":"상승","reply":{"lines":rows}},[],keyword_only=True)
print("CLOSE_SOURCE_KEYWORDS="+json.dumps({"input":rows,"answer":ans,"usage":usage,"published":False},ensure_ascii=False),flush=True)
