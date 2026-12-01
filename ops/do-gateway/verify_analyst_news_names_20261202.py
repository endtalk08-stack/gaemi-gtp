"""Read-only post-deploy verification for analyst-news Korean company names."""
import datetime as dt
import sys
import time

APP = "/opt/gaemigtp-news/app"
sys.path.insert(0, APP)

from backend import us_analyst_news as job

CASES = {
    "EGP": ("EastGroup Properties", "이스트그룹 프로퍼티스"),
    "DYN": ("Dyne Therapeutics", "다인 테라퓨틱스"),
    "USAR": ("USA Rare Earth", "USA 레어어스"),
    "COMP": ("Compass", "컴패스"),
    "DG": ("Dollar General", "달러 제너럴"),
    "IREN": ("IREN", "아이렌"),
    "HMR": ("Heidmar Maritime Holdings", "하이드마 마리타임"),
    "GRRR": ("Gorilla Technology", "고릴라 테크놀로지"),
    "ZION": ("Zions Bancorp", "자이언스 뱅코프"),
}

for ticker, (english, korean) in CASES.items():
    item = {
        "id": "postdeploy-" + ticker,
        "title": "Morgan Stanley, %s 투자의견 ‘매수’ 유지" % english,
        "provider": {"id": "tradingview"},
        "published": time.time(),
        "relatedSymbols": [{"symbol": "NYSE:" + ticker}],
    }
    row = job.build(item)
    if not row or not row["title"].startswith(korean + ", "):
        raise SystemExit("FAIL %s: %r" % (ticker, row and row["title"]))
    print("PASS %s -> %s" % (ticker, korean))

# Existing shared Korean name and unknown-name fallback remain intact.
known = job.build({
    "id": "postdeploy-ZS",
    "title": "B. Riley Securities, Zscaler 투자의견 ‘매수’ 유지",
    "provider": {"id": "tradingview"},
    "published": time.time(),
    "relatedSymbols": [{"symbol": "NASDAQ:ZS"}],
})
if not known or not known["title"].startswith("지스케일러, "):
    raise SystemExit("FAIL existing-name fallback")

unknown = job.build({
    "id": "postdeploy-ZZZZ",
    "title": "Morgan Stanley, Example Systems 투자의견 ‘매수’ 유지",
    "provider": {"id": "tradingview"},
    "published": time.time(),
    "relatedSymbols": [{"symbol": "NYSE:ZZZZ"}],
})
if not unknown or not unknown["title"].startswith("Example Systems, "):
    raise SystemExit("FAIL unknown-name fallback")

print("PASS existing and unknown name fallbacks")
print("POST_DEPLOY_ANALYST_NAME_CHECK=11/11")
