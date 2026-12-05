#!/usr/bin/env python3
"""Read-only: which of today's repo changes are on the server (marker strings only)."""
import datetime as dt
from pathlib import Path

APP = Path("/opt/gaemigtp-news/app")
CHECKS = [
    ("backend/data/us/stock_move_analysis_prompt.json", ["각 1문장, 해요체.", "5. 기사에서 이 종목이 상승 또는 하락한 이유를 찾지 못하면"]),
    ("backend/us_news_ai_daily.py", ["The prompt's \"no reason in the articles\" answer", "Korea"]),
    ("backend/us_market_ai.py", ["all_naver_news_queries_failed", "각 1문장, 해요체."]),
    ("frontend/widgets/market-ai/market-ai.js", ["GaemiGTPMarketAi"]),
    ("ops/systemd/gaemigtp-us-news-ai.timer", ["Asia/Seoul"]),
    ("ops/systemd/gaemigtp-us-market-news.timer", ["Asia/Seoul"]),
    ("ops/systemd/gaemigtp-us-market-ai.timer", ["Asia/Seoul"]),
]
for rel, markers in CHECKS:
    p = APP / rel
    if not p.is_file():
        print("FILE %s MISSING" % rel)
        continue
    text = p.read_text(encoding="utf-8")
    mtime = dt.datetime.fromtimestamp(p.stat().st_mtime, dt.timezone.utc).strftime("%m-%d %H:%M")
    print("FILE %s mtime_utc=%s %s" % (rel, mtime, " ".join("%s=%s" % (i, m in text) for i, m in enumerate(markers))))
