"""Verify the deployed private pilot keyword rule on one unchanged test body."""
import sys

sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import kr_popular_full10_test as worker
from backend.us_news_shared import read_r2_json

worker.storage_environment()
base = read_r2_json("private/broadcast-popular/kr-why-alpaca-six-sources-20261221.json")
if base.get("started_at") != "2026-12-21T15:09:25.407196+09:00":
    raise ValueError("unexpected_snapshot")
stock = next(r for r in base["rows"] if r["rank"] == 5 and r["name"] == "안랩")
before = stock["reply"]["headline_keyword"]
rule = worker.PROMPT.split("headline_keyword에는 ",1)[1].split(" 단순 가격 변화나",1)[0]
if "본문에 나온 이유를 모두" not in rule:
    raise ValueError("keyword_prompt_not_staged")
worker.KEYWORD_PROMPT = "본문은 수정하지 말고 키워드만 만들어. headline_keyword에는 " + rule + ' JSON {"headline_keyword":"키워드"}만 반환해.'
response, usage = worker.call_groq(stock, [], keyword_only=True)
after = response.get("headline_keyword", "")
if not isinstance(after,str):
    raise ValueError("keyword_unavailable")
worker.private_upload({"mode":"private_ahn_multi_reason_keyword","before":before,"after":after,"usage_tokens":usage.get("tokens")},
                      "private/broadcast-popular/kr-popular-ahn-multi-keyword-20261221.json")
print("KR_POPULAR_AHN_MULTI_KEYWORD_SAVED=1",flush=True)
