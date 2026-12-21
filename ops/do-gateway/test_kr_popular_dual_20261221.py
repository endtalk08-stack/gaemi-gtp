"""One-off private comparison of two article kinds on the same ten stocks."""
import datetime as dt
import json
import sys

sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import kr_popular_full10_test as worker
from backend.services.news_detail import read_selected_article_details
from backend.us_news_shared import read_r2_json

SOURCE = "private/broadcast-popular/kr-why-alpaca-six-sources-20261221.json"
OUTPUT = "private/broadcast-popular/kr-popular-dual-types-20261221.json"
worker.PROMPT = """관련 기사들에서 이 종목의 중요한 사건이나 재료를 골라 뉴스 기사체로 두 문장 써.
기사들을 종합해 주가 움직임을 설명할 수 있으면 kind=move로 쓰고 이유를 설명해. 업계의 해석은 단정하지 말고 해석으로 써.
주가 원인은 모르지만 중요한 사건이 있으면 kind=news로 쓰고 무슨 일이 있었는지만 설명해. 근거 없이 상승·하락과 연결하지 마.
관련 사건도 없으면 kind=skip. 키워드는 구체적인 재료를 2~4어절로 쓰고 전망·검토·계약 같은 사건 상태를 살려. 종목명, 시세, 등락률, 주가 방향은 키워드에 반복하지 마.
실제로 사용한 기사 번호를 source_ids에 넣어. 여러 기사도 가능해. JSON 형식: {"kind":"move 또는 news 또는 skip","headline_keyword":"키워드","lines":["첫째 문장","둘째 문장"],"source_ids":[1]}."""


def main():
    worker.preferred_match_self_test()
    worker.storage_environment()
    report = read_r2_json(SOURCE)
    if report.get("completed") is not True or report.get("started_at") != "2026-12-21T15:09:25.407196+09:00":
        raise ValueError("unexpected_six_source_snapshot")
    rows = report["rows"]
    if [r["rank"] for r in rows] != list(range(1, 11)):
        raise ValueError("unexpected_test_ranks")
    stocks = [{k:r[k] for k in ("rank","name","direction")} for r in rows]
    by_rank = {r["rank"]:r for r in rows}
    def collect(stock, mark):
        return [{"title":p["title"],"description":"","url":p["url"],"published_at":p["at"]}
                for p in by_rank[stock["rank"]].get("input_sources", [])[:6]]
    def enrich(articles):
        try:
            details = read_selected_article_details(articles, limit=len(articles), with_sources=True, skip_links=True)
            for article, detail in zip(articles, details):
                if isinstance(detail,dict):
                    excerpt=worker.clean(detail.get("text"))
                    if len(excerpt) >= 300:
                        article["body"] = excerpt[:1200]
                        article["body_enriched"] = True
        except Exception:
            pass
        return articles
    def save(report):
        data = {**report, "mode":"private_popular_dual_types"}
        worker.private_upload(data, OUTPUT)
    out = worker.run({}, dt.datetime.now(worker.KST), collect, enrich=enrich, save=save,
                     pinned=(worker.stamp(report["rank_as_of"]),stocks))
    print("KR_POPULAR_DUAL_TYPES=" + json.dumps({"calls":out["calls"],"completed":out["completed"],"stopped":out["stopped"]}),flush=True)

if __name__ == "__main__":
    main()
