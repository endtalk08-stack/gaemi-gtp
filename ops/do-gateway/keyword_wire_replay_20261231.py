"""One call to existing Gemini model for real previous wire headlines. No publication."""
import json, sys, os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from backend import us_macro_news as w
rows=json.loads("[{\"id\":\"afa283a56768cb95\",\"title\":\"Fed bids for 4-Week bills total $7.8 bln\",\"before\":\"미국 연방준비제도 4주 만기 국채 매입 규모\"},{\"id\":\"0569794ce2e6f984\",\"title\":\"China top legislature approves updated banking oversight law, effective April 1 - Xinhua\",\"before\":\"중국 개정 은행 감독법 4월 1일 시행\"},{\"id\":\"025290161dcf69f4\",\"title\":\"S. Korea FX authorities purchased net $18 billion in market in 3Q\",\"before\":\"한국 외환 당국 3분기 180억 달러 순매수\"},{\"id\":\"ef210f2618298f7c\",\"title\":\"China finance ministry: will not apply 25% tariffs on Canadian sea cucumber, geoduck and other shellfish, some shrimp, prawns, pork and fish\",\"before\":\"중국 캐나다산 수산물 및 돼지고기 관세 면제\"},{\"id\":\"0e68c569e3b820f1\",\"title\":\"Taiwan overnight interbank rate starts at 0.930% (vs 0.930% at previous session open)\",\"before\":\"대만 익일물 은행 간 금리 0.930% 시작\"},{\"id\":\"a19f507f121ba5a8\",\"title\":\"China PBOC likely to set yuan midpoint at 6.6659 per dollar: Estimate\",\"before\":\"중국 인민은행 위안화 기준 환율 설정 전망\"}]")
rule="headline_keyword는 제목의 핵심 주체와 핵심 사실을 3~6어절 한국어 문구 하나로 요약해. 긴 제목은 부수 설명을 덜어내고 사건·행위·상태를 유지해. 조사를 억지로 생략하거나 글자를 자르지 말고 자연스러운 완결된 문구로 써. 주체와 행위 방향이 원문과 일치하는지 확인해.  이미 포함된 의미를 반복하지 말고 원문의 중요한 사건 상태와 주체를 보존한 채 3~6어절로 다시 읽고 다듬어. "
key=os.environ.get("GEMINI_API_KEY","").strip()
if not key: raise SystemExit("TEST_KEY_UNAVAILABLE")
prompt=rule+" 검토·전망·발언·확정 등 제목의 표현을 유지하고 새로운 정보나 해석을 추가하지 마. JSON {items:[{id,headline_keyword}]}만 반환해. 입력="+json.dumps({"items":[{k:v for k,v in x.items() if k!="before"} for x in rows]},ensure_ascii=False)
out, input_tokens, total_tokens=w._gemini_generate(prompt,api_key=key)
byid={str(x["id"]):x.get("headline_keyword") for x in json.loads(out)["items"]}
for row in rows: print("KEYWORD_WIRE_REPLAY="+json.dumps({"id":row["id"],"before":row["before"],"after":byid.get(str(row["id"]))},ensure_ascii=False),flush=True)
print("TEST_MODEL="+w.GEMINI_MODEL+", tokens="+str(total_tokens),flush=True)
