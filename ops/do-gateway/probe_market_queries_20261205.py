#!/usr/bin/env python3
"""Read-only research: per market asset, run many Naver queries and list today's articles with their
domain, so we can see which headline families explain the move. Writes nothing."""
import collections, datetime as dt, os, sys, time
from pathlib import Path
from urllib.parse import urlparse
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_market_ai as m
from backend.providers.naver_news import search_news
QUERIES = {
 "nasdaq": ["뉴욕증시 마감", "[뉴욕증시]", "나스닥 마감", "뉴욕증시 하락 이유", "해외시황 뉴욕증시"],
 "sox": ["필라델피아 반도체지수", "반도체지수 하락", "반도체주 뉴욕증시", "SOX 지수"],
 "btc": ["비트코인 급락 이유", "비트코인 시황", "[비트코인 시황]", "비트코인 하락 원인"],
 "us10y": ["[뉴욕채권]", "뉴욕채권 마감", "미 국채 10년물 금리", "미국 국채금리 하락 이유"],
 "dxy": ["[뉴욕환시]", "뉴욕환시 달러", "달러인덱스 하락", "달러지수 마감"],
 "gold": ["[뉴욕 금값]", "국제 금값 마감", "뉴욕상품거래소 금", "금 선물 마감", "국제 금값 상승 이유"],
 "wti": ["[뉴욕유가]", "[국제유가]", "뉴욕상업거래소 WTI", "WTI 마감", "국제유가 하락 이유"],
 "usdkrw": ["[서울환시]", "서울외환시장 마감", "원·달러 환율 마감", "원달러 환율 하락 이유", "[환율]"],
}
now = dt.datetime.now(dt.timezone.utc)
for asset, qs in QUERIES.items():
    seen, fams = {}, collections.Counter()
    for q in qs:
        try:
            rows = search_news(q, display=50, raise_on_error=True) or []
        except Exception as exc:
            print("QUERYFAIL", asset, q, type(exc).__name__); continue
        for r in rows:
            title = m._clean(r.get("title")); url = str(r.get("originallink") or r.get("link") or "")
            if title and url and url not in seen:
                seen[url] = (str(r.get("pubDate")), title, urlparse(url).netloc, q)
        time.sleep(0.5)
    print("######## %s unique=%d" % (asset, len(seen)))
    shown = 0
    for url, (pub, title, dom, q) in sorted(seen.items(), key=lambda kv: kv[1][0], reverse=True):
        if not m.title_ok(asset, title):
            continue
        print("  %s | %s | q=%s | %s" % (pub[5:22], dom, q, title))
        shown += 1
        if shown >= 14:
            break
