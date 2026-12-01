"""Read-only post-deploy smoke test for TradingView analyst-news formatter."""
import sys
import time

sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_analyst_news as job

def make_item(title, symbol):
    return {
        "id": "postdeploy-smoke",
        "title": title,
        "provider": {"id": "tradingview"},
        "published": time.time(),
        "relatedSymbols": [{"symbol": symbol}],
    }

row = job.build(make_item(
    "DA Davidson, Rubrik 투자의견 ‘매수’ 유지…목표주가 135달러→120달러 하향",
    "NYSE:RBRK",
))
assert row is not None, "RBRK sample not parsed"
assert row["title"] == "루브릭 목표주가 하향", row["title"]
assert row["summary"] == (
    "DA 데이비슨, 루브릭 목표주가를 135달러에서 120달러로 11.1% 내렸어요. "
    "투자의견 '매수'를 유지했어요. "
    "(증권사 DA 데이비슨 · 투자의견 매수 · 목표주가 120달러)"
), row["summary"]
assert "자료:" not in row["summary"]
assert row["data_source"] == "TradingView"
print("PASS_RBRK_KEYWORD_TITLE")
print("PASS_BROKER_KOREAN")
print("PASS_BODY_PRESERVED_WITHOUT_VISIBLE_SOURCE")
print("PASS_INTERNAL_SOURCE_RETAINED")

row = job.build(make_item(
    "Jefferies, Rubrik 투자의견 ‘매수’ 유지…목표주가 135달러→120달러 하향",
    "NYSE:RBRK",
))
assert row and "제프리스" in row["summary"], row
print("PASS_JEFFERIES_KOREAN")
print("POST_DEPLOY_ANALYST_NEWS=PASS")
