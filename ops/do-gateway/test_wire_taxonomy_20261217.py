
"""One isolated real Gemini test via the existing environment's secret. No production changes."""
import copy,datetime as dt,json,os,sys,tempfile
from pathlib import Path
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from backend import us_macro_news as job
TAX=json.loads((ROOT/"backend/data/sector_theme.json").read_text())
ROWS=json.loads("[{\"id\":\"50cdc5328e01801b\",\"title_en\":\"White House: Colombia pledges to remove remaining tariffs and quotas on U.S. agricultural imports\",\"title\":\"백악관은 콜롬비아가 미국산 농산물 수입에 남아있는 관세와 쿼터를 철폐하기로 약속했다고 밝혔다.\",\"headline_keyword\":\"콜롬비아, 미국산 농산물 관세 및 쿼터 철폐\",\"published_at\":\"2026-12-16T22:56:07+00:00\"},{\"id\":\"99df6f66c2af67f1\",\"title_en\":\"Colombia president: agreement includes zero reciprocal tariffs for flowers, apparel, palm oil, emeralds, and handicrafts among other products\",\"title\":\"콜롬비아 대통령: 이번 합의에는 꽃, 의류, 팜유, 에메랄드, 수공예품 등 여러 제품에 대한 무관세 조항이 포함되어 있다.\",\"headline_keyword\":\"콜롬비아 주요 수출품 상호 관세 제로화 합의\",\"published_at\":\"2026-12-16T22:51:05+00:00\"},{\"id\":\"b16f9d141e407b32\",\"title_en\":\"Trump: Xi is 'inclined to do something' on AI guardrails, we'll make a decision to do them together or separately\",\"title\":\"트럼프는 시진핑 주석이 인공지능 안전장치 마련에 의지를 보였으며 함께 혹은 따로 결정할 것이라고 밝혔다\",\"headline_keyword\":\"트럼프, 시진핑과 인공지능 안전장치 논의\",\"published_at\":\"2026-12-16T21:06:44+00:00\"},{\"id\":\"18fde6ecd04311ae\",\"title_en\":\"Taiwan overnight interbank rate starts at 0.805% vs 0.805% at previous session open\",\"title\":\"대만 익일물 은행 간 금리가 전 거래일 개장 시와 같은 0.805%로 시작했다\",\"headline_keyword\":\"대만 익일물 은행 간 금리 0.805%로 시작\",\"published_at\":\"2026-12-17T01:01:09+00:00\"}]")
SECTORS={s["label"]:s["id"] for s in TAX["sectors"]}
THEMES={}
for t in TAX["themes"]:
    for name in [t["id"],t["label"],*t.get("aliases",[])]:
        THEMES.setdefault(name.strip().casefold(),set()).add(t["id"])
FIELDS=("related_sectors","related_themes","candidate_themes")
ADD=("\n기존 번역과 핵심키워드 규칙은 그대로 유지. 각 항목에 related_sectors(산업명 배열), related_themes(테마명 배열), candidate_themes(새 테마 후보 배열)만 추가. 제목에 직접 근거가 있는 사업·기술·정책·규제·수요·공급 이슈를 분류. 관련성이 불명확하거나 일반적인 금리·외교 발언만 있으면 빈 배열. 산업명="+ "|".join(SECTORS)+"\n테마는 구체적 명칭을 자유롭게 제안. 제목에 없는 사실이나 인과는 지어내지 않는다.")
def main():
    key=os.environ.get("GEMINI_API_KEY","").strip()
    if not key:
        print("WIRE_TAXONOMY_TEST="+json.dumps({"status":"skipped","reason":"existing_gemini_secret_missing"}));return
    captured=[];orig=job._gemini_generate
    def fake(prompt,**kwargs):
        captured.append(prompt)
        return json.dumps({"items":[{"id":r["id"],"title":r["title"],"headline_keyword":r["headline_keyword"]} for r in ROWS]},ensure_ascii=False),100,120
    try:
        job._gemini_generate=fake
        with tempfile.TemporaryDirectory() as temp:
            job.generate_gemini_wire_keywords(ROWS,state={},now=dt.datetime.now(dt.timezone.utc),state_path=Path(temp)/"state.json",api_key="placeholder",translate_titles=True)
    finally:job._gemini_generate=orig
    assert len(captured)==1
    prefix,sep,rest=captured[0].partition("입력=");assert sep
    prompt=prefix+ADD+"\n입력="+rest
    # The server read-only quota audit immediately before this test found 104/500 requests and
    # 59,770/150,000 tokens, with no pause. This test makes one bounded call, with no retries.
    estimate=job._estimate_gemini_tokens(prompt)+job.GEMINI_MAX_OUTPUT_TOKENS
    assert estimate<6000
    try:out,inp,tot=orig(prompt,api_key=key)
    except job.GeminiAPIError as e:
        print("WIRE_TAXONOMY_TEST="+json.dumps({"status":"provider_error","http":e.status}));return
    entries=json.loads(out)["items"]
    byid={r.get("id"):r for r in entries if isinstance(r,dict)}
    old=job._parse_gemini_wire_output(out,{r["id"] for r in ROWS})
    samples=[]
    for r in ROWS:
        v=byid.get(r["id"],{})
        def get(k):return [x for x in v.get(k,[]) if isinstance(x,str)] if isinstance(v.get(k),list) else []
        matched=[];pending=[]
        for s in get("related_themes")+get("candidate_themes"):
            ids=THEMES.get(s.strip().casefold(),set())
            if len(ids)==1:
                i=next(iter(ids))
                if i not in matched:matched.append(i)
            elif s not in pending:pending.append(s)
        samples.append({"input_title":r["title_en"],"before_title":r["title"],"before_keyword":r["headline_keyword"],
            "after_title":v.get("title"),"after_keyword":v.get("headline_keyword"),"old_parser_ok":r["id"] in old,
            "all_extra_arrays":all(isinstance(v.get(k),list) for k in FIELDS),"sectors":get("related_sectors"),
            "sector_ids":[SECTORS[s] for s in get("related_sectors") if s in SECTORS],
            "theme_labels":get("related_themes"),"theme_ids":matched,"pending":pending})
    print("WIRE_TAXONOMY_TEST="+json.dumps({"status":"tested","model":job.GEMINI_MODEL,"samples":samples,"input_tokens":inp,"total_tokens":tot,"provider_calls":1,"production_write":False},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
