"""Market AI analysis (나스닥, S&P500, 다우, 반도체, 비트코인, 금, WTI, 달러인덱스,
달러/원, 미국 10년물), made the same way as the retired stock AI:

  --collect (its own unit and timer, same times as the stock news): Naver search per asset, 24 hours
  kept in R2 news/stocks/us/MKT-{ASSET}.json
  analysis: the newest 10 stored articles, bodies read without link text
  -> "대상: 이름 (기호)", authoritative observed quote and direction, and the articles
  -> one Groq request, never asked again -> validate.

--dry writes the results to a local file only; --publish also uploads the 'ok' ones to
R2 news/ai/us/MARKET.json for the site (functions/news/ai/us/market.js).
"""
from __future__ import annotations

import datetime as dt
import html
import json
import math
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
from backend.us_macro_news import _load_wire_taxonomy, _wire_taxonomy_instruction, article_related_fields
MODEL = "openai/gpt-oss-120b"   # shared stock / market movement analysis
TV_API = "https://api.tradingviewapi.com/api/"
TV_KEY_PATH = Path("/var/lib/gaemigtp-news/tradingview.env")
INDUSTRY_URL = "https://127.0.0.1/market/us-industries?include_stocks=1&view=heatmap"
DRY_OUTPUT = Path("/var/lib/gaemigtp-news/us-market-ai-dry.json")
PACE_SECONDS = 180         # 3 minutes between assets (Groq 8k tokens/min; owner 2026-12-04)

# name and symbol are what the AI is told ("대상: 이름 (기호)"), like "종목: 이름 (심볼)".
# naver_words: an article title must contain one of these (like the stock name check).
ASSETS = {
    "kospi": {"name": "코스피", "symbol": "KOSPI", "quote": ("tv", "KRX:KOSPI"),
              "naver_queries": ["코스피 마감", "코스피"],
              "naver_words": re.compile(r"코스피(?!\s*200)|유가증권시장|\bKOSPI\b(?!\s*200)", re.I),
              "market": "KR"},
    "kosdaq": {"name": "코스닥", "symbol": "KOSDAQ", "quote": ("tv", "KRX:KOSDAQ"),
               "naver_queries": ["코스닥 마감", "코스닥"],
               "naver_words": re.compile(r"코스닥(?!\s*150)|\bKOSDAQ\b(?!\s*150)", re.I),
               "market": "KR"},
    "nasdaq": {"name": "나스닥", "symbol": "IXIC", "quote": ("tv", "NASDAQ:IXIC"),
              "naver_queries": ["뉴욕증시", "뉴욕증시 마감", "나스닥"],
              "naver_words": re.compile("나스닥|뉴욕증시|뉴욕 증시|미 증시|미국 증시|월가|3대 지수", re.I)},
    "sp500": {"name": "S&P 500", "symbol": "SPX", "quote": ("tv", "SP:SPX"),
              "naver_queries": ["뉴욕증시", "뉴욕증시 마감", "S&P500"],
              "naver_words": re.compile("s&p|뉴욕증시|뉴욕 증시|미 증시|미국 증시|월가|3대 지수", re.I)},
    "dow": {"name": "다우존스", "symbol": "DJI", "quote": ("tv", "DJ:DJI"),
              "naver_queries": ["뉴욕증시", "뉴욕증시 마감", "다우지수"],
              "naver_words": re.compile("다우|뉴욕증시|뉴욕 증시|미 증시|미국 증시|월가|3대 지수", re.I)},
    "sox": {"name": "필라델피아 반도체", "symbol": "SOX", "quote": ("tv", "NASDAQ:SOX"),
              "naver_queries": ["필라델피아 반도체", "뉴욕증시 반도체주", "미국 반도체주", "뉴욕증시 마감"],
              "naver_words": re.compile("반도체|필라델피아|엔비디아|마이크론|브로드컴|amd", re.I)},
    "btc": {"name": "비트코인", "symbol": "BTCUSD", "quote": ("tv", "BITSTAMP:BTCUSD"),
              "naver_queries": ["비트코인", "비트코인 급락", "비트코인 급등", "가상자산 시황"],
              "naver_words": re.compile("비트코인|가상자산|암호화폐|btc", re.I)},
    "us10y": {"name": "미국 10년물 국채 금리", "symbol": "US10Y", "quote": ("tv", "TVC:US10Y"),
              "naver_queries": ["미국 국채 금리", "뉴욕채권", "미 국채 10년물", "미 국채 금리 마감"],
              "naver_words": re.compile("미 국채|미국 국채|美 국채|美국채|뉴욕채권|10년물|국채 금리|국채금리", re.I), "unit": "%p"},
    "dxy": {"name": "달러 인덱스", "symbol": "DXY", "quote": ("tv", "TVC:DXY"),
              "naver_queries": ["달러 인덱스", "뉴욕환시", "달러화 가치", "달러인덱스 마감"],
              "naver_words": re.compile("달러\\s?인덱스|달러\\s?지수|달러화|뉴욕환시|강달러|약달러|달러 강세|달러 약세", re.I)},
    "gold": {"name": "금", "symbol": "GOLD", "quote": ("tv", "TVC:GOLD"),
              "naver_queries": ["국제 금값", "금 선물", "금값 하락", "금값 상승", "뉴욕 금값 마감"],
              "naver_words": re.compile("금값|금 가격|국제 금|금 선물|금 현물|귀금속", re.I)},
    "wti": {"name": "WTI", "symbol": "USOIL", "quote": ("tv", "TVC:USOIL"),
              "naver_queries": ["국제유가", "WTI 유가", "뉴욕유가", "국제유가 마감"],
              "naver_words": re.compile("유가|원유|wti|브렌트|opec", re.I)},
    "usdkrw": {"name": "달러 환율", "symbol": "USDKRW", "quote": ("tv", "FX_IDC:USDKRW"),
              "naver_queries": ["원달러 환율", "환율 마감", "원·달러 환율", "서울외환시장", "원·달러 환율 마감"],
              "naver_words": re.compile("환율|원·달러|원/달러|원달러|원화", re.I)},
}

DEFAULT_ASSETS = ("nasdaq", "sp500", "dow", "sox", "btc", "us10y", "dxy", "gold", "wti", "usdkrw")   # all 10 existing market-widget assets
# Exclude individual Dow/S&P closes and SOX (covered by separate sector analysis).
# USD/KRW is now published by the Korean 15:30 close job, not the US close.
# Keep its existing quote/source collection and explicit dry-run support unchanged.
EXCLUDED_CLOSE_ASSETS = frozenset(("sp500", "dow", "sox", "usdkrw"))
US_CLOSE_INDEXES = ("nasdaq", "sp500", "dow")
US_CLOSE_ASSET = "usclose"
US_CLOSE_NAME = "뉴욕증시"


# ------------------------------------------------------------------ quotes --

def tv_key():
    try:
        for line in TV_KEY_PATH.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("TRADINGVIEW_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return os.environ.get("TRADINGVIEW_API_KEY", "").strip()


def tv_get(path, *, key=None, opener=urllib.request.urlopen):
    key = key or tv_key()
    if not key:
        raise RuntimeError("tradingview_key_missing")
    request = urllib.request.Request(TV_API + path, headers={
        "Authorization": "Bearer " + key, "User-Agent": "gaemiGTP-market-ai/1.0"})
    with opener(request, timeout=30) as response:
        return json.load(response)


def tv_quote(symbol, *, get=tv_get):
    """Regular-session change of a TradingView symbol: {"price", "change_pct", "change", "session"}."""
    data = get("quote/" + urllib.parse.quote(symbol, safe=":!"))
    q = ((data or {}).get("data") or {}).get("data") or {}
    price, prev = q.get("lp"), q.get("prev_close_price")
    if type(price) not in (int, float) or type(prev) not in (int, float) or not prev:
        return None
    change = q.get("ch") if type(q.get("ch")) in (int, float) else price - prev
    pct = q.get("chp") if type(q.get("chp")) in (int, float) else change / prev * 100
    return {"price": price, "change": round(change, 4), "change_pct": round(pct, 2),
            "session": q.get("current_session"), "at": q.get("lp_time")}


def fetch_quotes(asset_ids, *, get=tv_get):
    """{asset id: quote}; the fetched observation is authoritative for the AI."""
    out = {}
    for asset_id in asset_ids:
        symbol = ASSETS[asset_id]["quote"][1]
        try:
            quote = tv_quote(symbol, get=get)
        except Exception as exc:
            print("[market-ai] quote_error=%s %s" % (symbol, type(exc).__name__), flush=True)
            quote = None
        if quote:
            out[asset_id] = quote
    return out


# -------------------------------------------------------------------- news --

def _clean(value):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", "", str(value or "")))).strip()


NAVER_MAX = 10
BODY_CHARS = 1200
TOTAL_CHARS = 9000


# -------------------------------------------------------------- collection --
# Every collection run searches Naver
# for each asset and keeps 24 hours of articles in R2 news/stocks/us/MKT-{ASSET}.json.
# The analysis reads only what is stored.

COLLECT_PACE_SECONDS = 10


def market_news_key(asset_id):
    return f"news/stocks/us/MKT-{asset_id.upper()}.json"  # the server uploader only accepts news/stocks|ai/us/<UPPERCASE>.json


def read_stored_market_news(asset_id, reader=None):
    from backend.us_news_shared import read_r2_json
    try:
        data = (reader or read_r2_json)(market_news_key(asset_id))
    except Exception as exc:
        print("[market-news-collect] %s previous_unavailable=%s" % (asset_id, type(exc).__name__), flush=True)
        return []
    items = data.get("items") if isinstance(data, dict) else None
    return items if isinstance(items, list) else []


# Market news filter (own design, not the stock one). The title must
#   1. name the asset (naver_words),
#   2. for the stock indexes also say the market moved (MOVE_WORDS): "야간거래 도입" is not a reason,
#   3. not match naver_skip: articles that use the word but are about something else
#      (주유소 기름값 is not WTI, 원·엔 환율 is not 원/달러, 국고채 is not the US 10 year).
MOVE_WORDS = re.compile("마감|하락|상승|급락|급등|혼조|출렁|약세|강세|반등|보합|폭락|폭등|랠리|쇼크|충격|내려|올라|떨어|뛰|밀려|꺾|사상", re.I)
SKIP_ALL = re.compile("야간\\s?거래|23시간|서학개미|무료\\s?(?:세미나|강의)|광고", re.I)
SKIP = {
    "wti": re.compile("주유소|기름값|휘발유|경유|등유|LPG|연료비|유류세", re.I),
    "usdkrw": re.compile("원·엔|원/엔|엔화|위안|유로|원·위안|파운드|비트코인|코인", re.I),
    "dxy": re.compile("원·엔|원/엔|엔화환율|비트코인|코인", re.I),
    "us10y": re.compile("국고채|국채선물|한국 국채|비트코인|코인", re.I),
    "gold": re.compile("비트코인|코인|돌반지\\s?이벤트", re.I),
}
NEEDS_MOVE = {"nasdaq", "sp500", "dow", "sox", "btc", "kospi", "kosdaq"}
# The daily market-wrap articles ("[뉴욕유가] ...", "[국제유가] ...", "뉴욕증시 마감") explain the move: they come first.
WRAP_TITLE = re.compile("^\\s*\\[(?:뉴욕|국제|해외|미국|美)[^\\]]{0,12}\\]|뉴욕\\s?(?:증시|채권|환시|유가)[^\\n]{0,12}(?:마감|종합|상보)|마감\\s?시황|해외\\s?시황", re.I)


def title_ok(asset_id, title):
    title = str(title or "")
    if not ASSETS[asset_id]["naver_words"].search(title) or SKIP_ALL.search(title):
        return False
    skip = SKIP.get(asset_id)
    if skip and skip.search(title):
        return False
    if asset_id in NEEDS_MOVE and not MOVE_WORDS.search(title):
        return False
    return True


def collect_asset(asset_id, *, search=None, read_stored=read_stored_market_news, upload=None, now=None):
    """Search Naver for one asset, add it to the stored 24 hours and upload. Returns the count."""
    from backend.us_news_shared import merge_news, news_item, upload_json
    if search is None:
        from backend.providers.naver_news import search_news as search
    now = now or dt.datetime.now(dt.timezone.utc)
    fresh, failures = [], 0
    queries = ASSETS[asset_id]["naver_queries"]
    for query in queries:
        try:
            rows = search(query, display=50, raise_on_error=True) or []
        except Exception:
            failures += 1
            continue
        for row in rows:
            item = news_item({"title": _clean(row.get("title")), "description": _clean(row.get("description")),
                              "url": str(row.get("originallink") or row.get("link") or "").strip(),
                              "published_at": str(row.get("pubDate") or ""), "source": "네이버"}, now)
            if item and title_ok(asset_id, item["title"]):
                fresh.append(item)
    if failures == len(queries):
        # Like the stock news: when every search failed it is an error, not "0 articles".
        raise RuntimeError("all_naver_news_queries_failed")
    stored = [x for x in (read_stored(asset_id) or []) if isinstance(x, dict) and title_ok(asset_id, x.get("title"))]
    items = merge_news(stored, fresh, now)
    if not items:
        return 0
    (upload or upload_json)({"ok": True, "source": "naver", "market": ASSETS[asset_id].get("market", "US"), "asset": asset_id,
                             "name": ASSETS[asset_id]["name"], "generated_at": now.isoformat(),
                             "count": len(items), "items": items}, market_news_key(asset_id))
    return len(items)


def collect(asset_ids=DEFAULT_ASSETS, *, collect_one=collect_asset, sleeper=time.sleep):
    counts = {"ok": 0, "empty": 0, "failed": 0}
    for index, asset_id in enumerate(asset_ids):
        if index:
            sleeper(COLLECT_PACE_SECONDS)
        try:
            kept = collect_one(asset_id)
            counts["ok" if kept else "empty"] += 1
            print("[market-news-collect] %s kept=%d" % (asset_id, kept), flush=True)
        except Exception as exc:
            counts["failed"] += 1
            print("[market-news-collect] %s error=%s" % (asset_id, type(exc).__name__), flush=True)
    print("[market-news-collect] done counts=%s" % counts, flush=True)
    return counts


def select_naver(asset_id, raw, now, *, limit=NAVER_MAX):
    """Stored articles, newest first, the newest NAVER_MAX (owner 2026-12-05: nothing else)."""
    from backend.us_news_shared import published_at
    rows = []
    for article in raw or []:
        if not isinstance(article, dict):
            continue
        title = str(article.get("title") or "").strip()
        url = str(article.get("url") or "").strip()
        stamp = published_at(article)
        if not title or not url or stamp is None or not title_ok(asset_id, title):
            continue
        rows.append({"title": title, "url": url, "description": str(article.get("description") or ""),
                     "source": "네이버", "_published": stamp})
    # Market-wrap articles first, then the newest (nothing else decides the order).
    is_kr = ASSETS[asset_id].get("market") == "KR" or asset_id == "usdkrw"
    rows.sort(key=lambda r: (bool(WRAP_TITLE.search(r["title"]) or (is_kr and re.search("마감|종가", r["title"]))),
                             r["_published"]), reverse=True)
    return rows[:limit], None


def collect_naver(asset_id, now, *, fetch=None, reader=None, limit=NAVER_MAX):
    """Stored articles for the asset (selected like the stock AI), bodies read without link text."""
    raw = (fetch or read_stored_market_news)(asset_id) or []
    rows, _ = select_naver(asset_id, raw, now, limit=limit)
    try:
        if reader is None:
            from backend.services.news_detail import read_selected_article_details as reader
        details = reader([{"title": r["title"], "url": r["url"]} for r in rows], limit=len(rows), with_sources=True, skip_links=True)
        for row, detail in zip(rows, details or []):
            text = str((detail or {}).get("text") or "").strip() if isinstance(detail, dict) else ""
            if len(text) >= 300:
                row["body"] = text[:BODY_CHARS]
    except Exception as exc:
        print("[market-ai] body_error=" + type(exc).__name__, flush=True)
    return rows, {"fetched": len(raw), "kept": len(rows), "bodies": sum(1 for r in rows if r.get("body")),
                  }


# ------------------------------------------------------------------- model --

SYSTEM_PROMPT = """당신은 미국 시장 뉴스를 한국 개인투자자에게 쉽게 설명하는 분석가입니다.
주어진 뉴스 기사만 근거로 오늘 이 대상(지수, 금, 유가, 비트코인 등)이 왜 상승 또는 하락 했는지 분석해서 규칙에 따라 한국어 뉴스 기사체로 답변하세요

규칙
1. 반드시 지정된 JSON 형식으로만 답하세요. 다른 말은 쓰지 마세요.
2. keywords는 분석 본문의 직접 원인과 상승·하락 방향을 함께 담은 완성된 문구 하나만 작성하세요. 키워드는 3~6어절로 작성하세요. 원인이 하나면 하나를, 두 개 이상이면 본문에 나온 직접 원인을 모두 한 문구에 포함하세요. 시장명은 제외하고, 기사와 본문에 없는 원인은 추가하지 마세요. 마지막 어절에는 분석 대상의 실제 관측 방향(상승·하락·보합·혼조)을 명시하고, 원인에 등장하는 다른 자산의 등락 방향과 혼동하지 마세요. 본문에서 설명한 직접 원인과 키워드의 인과관계를 대조하고, 단순 일정·과거 배경 또는 이유 없는 결과만 적지 마세요. 직접 원인과 관측 방향을 '원인에/로/으로 상승'처럼 자연스럽게 연결하세요. 본문이 A에도 불구하고 B로 상승했다고 설명하면 B가 원인이며 A를 상승 원인으로 바꾸면 안 됩니다. 여러 직접 원인이 명시되면 핵심 원인을 모두 살려 한 문구로 쓰고, 길이 때문에 원인이나 방향을 빼지 마세요. 단순 배경이나 직접 원인의 하위 설명은 나열하지 마세요. 예: "반도체주 반등으로 상승", "긴장 완화·유가 급락으로 하락".
3. lines는 정확히 2개, 각 1문장, 뉴스 기사체로 쓰세요. 원인은 한 단계만 쓰세요.
   - lines[0]: 대상 이름으로 시작해서, 가격이 움직인 직접 원인
   - lines[1]: lines[0]을 반복하지 말고, 그 원인이 대상에 어떻게 영향을 주었는지 한 가지만
4. 기사에 나온 기간이 긴 등락(한 달, 일주일, 연초 이후)은 오늘 움직인 이유로 쓰지 않는다.
5. 기사에서 이 대상이 상승 또는 하락한 이유를 찾지 못하면 keywords, lines, source_ids를 모두 빈 목록으로 쓰세요."""

# Preserve the approved market prompt, keywords and no-reason rules; replace
# the entire old two-sentence structure rather than only the sentence count.
_TWO_LINE_RULE = """3. lines는 정확히 2개, 각 1문장, 뉴스 기사체로 쓰세요. 원인은 한 단계만 쓰세요.
   - lines[0]: 대상 이름으로 시작해서, 가격이 움직인 직접 원인
   - lines[1]: lines[0]을 반복하지 말고, 그 원인이 대상에 어떻게 영향을 주었는지 한 가지만"""
_FREE_MARKET_RULE = """3. lines는 문장 수 제한 없이 주어진 기사 내용에 맞는 충분한 분량의 자연스러운 한국어 뉴스 기사체로 작성하세요. 대상 이름으로 시작하고 실제 움직임의 직접 원인뿐 아니라 그 원인과 관련된 구체적인 사실, 배경과 시장 영향을 기사에서 확인되는 만큼 빠짐없이 설명하세요. 각 배열 항목은 완결된 기사 문장으로 쓰고, 같은 내용을 반복하거나 기사에 없는 일반론과 추측을 덧붙이지 마세요. 별도로 제공된 실제 시세 관측값이 현재 변동 방향·가격·변동 폭의 기준입니다. 기사 속 과거 또는 다른 시각의 수치로 실제 시세를 대체하지 마세요. 실제 시세 숫자는 참고용이며 본문과 키워드에는 분석 대상 자체의 가격·지수 수준·환율 수준·금리 수준·등락률·변동 폭 수치를 적지 말고 실제 움직임의 방향과 원인을 설명하세요. 대상 외의 재고·물가·정책금리 등 원문에서 확인되는 중요한 원인 수치는 그대로 사용할 수 있습니다. 기사 속 장중·전일·주간 수치나 변동 폭을 현재 가격 또는 오늘 등락률로 해석하지 마세요. 장기 누적 움직임만 설명하는 기사에서 오늘의 직접 원인을 추정하지 말고, 같은 거래일에 실제 움직임과 연결되는 원문 근거가 없으면 기존 규칙 5에 따라 빈 배열로 응답하세요. 예를 들어 환율이 225원 하락했다는 것은 변동 폭이지 225원대 환율이라는 뜻이 아닙니다. 10년물 국채 수익률과 채권 가격은 반대로 움직이며 안전자산 국채 매수 수요 증가 자체를 금리 상승의 직접 원인이라고 쓰지 마세요."""
assert _TWO_LINE_RULE in SYSTEM_PROMPT
US_FREE_PROMPT = SYSTEM_PROMPT.replace(_TWO_LINE_RULE, _FREE_MARKET_RULE, 1)

RESPONSE_SCHEMA = {
    "name": "market_move_analysis", "strict": True,
    "schema": {
        "type": "object", "additionalProperties": False,
        "required": ["keywords", "lines", "source_ids", "related_sectors", "related_themes"],
        "properties": {
            "keywords": {"type": "array", "items": {"type": "string"}},
            "lines": {"type": "array", "items": {"type": "string"}},
            "source_ids": {"type": "array", "items": {"type": "integer"}},
            "related_sectors": {"type":"array","items":{"type":"string"}},
            "related_themes": {"type":"array","items":{"type":"string"}},
        },
    },
}


def direction(asset_id, quote):
    value = quote["change"] if ASSETS[asset_id].get("unit") == "%p" else quote["change_pct"]
    return "상승" if value > 0 else "하락" if value < 0 else "보합"


def quote_timestamp(quote):
    try:
        stamp = float(quote.get("at"))
        if stamp > 10_000_000_000:
            stamp /= 1000
        return dt.datetime.fromtimestamp(stamp, KST).strftime("%Y-%m-%d %H:%M KST")
    except (AttributeError, TypeError, ValueError, OSError, OverflowError):
        return ""


def quote_context(asset_id, quote):
    """Label observed quote fields and units separately from article data."""
    unit = "%" if asset_id == "us10y" else "원" if asset_id == "usdkrw" else "달러" if asset_id in {"wti","gold","btc"} else "포인트"
    delta_unit = "%p" if asset_id == "us10y" else unit
    def value(key, suffix):
        raw = quote.get(key)
        return f"{raw}{suffix}" if type(raw) in (int,float) and math.isfinite(raw) else "미확인"
    if asset_id == "usdkrw" and quote.get("session") == "seoul_1530_close":
        return (f"실제 시세(서울 15:30 주간 종가 기준): 종가 {value('price',unit)}, "
                f"전 거래일 주간 종가 대비 등락률 {value('change_pct','%')}, 변동 폭 {value('change',delta_unit)}")
    return (f"실제 시세(기준): 현재가/수준 {value('price',unit)}, "
            f"전일 대비 등락률 {value('change_pct','%')}, 변동 폭 {value('change',delta_unit)}")


def build_user_message(asset_id, quotes, headlines):
    """Same shape as the stock AI message: subject, direction, articles."""
    asset = ASSETS[asset_id]
    lines = [f"대상: {asset['name']} ({asset['symbol']})",
             f"오늘 움직임: {direction(asset_id, quotes[asset_id])}",
             quote_context(asset_id, quotes[asset_id])]
    stamp = quote_timestamp(quotes[asset_id])
    lines.append(f"시세 기준 시각: {stamp or '미확인'} (기사 발행 시각과 구분)")
    lines.extend(["", "기사:"])
    budget = TOTAL_CHARS
    for index, row in enumerate(headlines, 1):
        stamp = row["_published"].astimezone(KST).strftime("%m-%d %H:%M")
        content = str(row.get("body") or row.get("description") or "")[:max(0, min(BODY_CHARS, budget))]
        budget -= len(content)
        lines.append(f"[{index}] ({row.get('source') or ''}, {stamp}) {row['title']} / {content}")
    return "\n".join(lines)


def call_groq(user_message, *, api_key=None, opener=urllib.request.urlopen, system_prompt=None):
    api_key = api_key or os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("groq_key_missing")
    payload = {
        "model": MODEL, "temperature": 0.2, "max_completion_tokens": 1500, "reasoning_effort": "low",
        "response_format": {"type": "json_schema", "json_schema": RESPONSE_SCHEMA},
        "messages": [{"role": "system", "content": (system_prompt or SYSTEM_PROMPT)+_wire_taxonomy_instruction(_load_wire_taxonomy(),[{"body":user_message}])},
                     {"role": "user", "content": user_message}],
    }
    request = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + api_key, "Content-Type": "application/json",
                 "User-Agent": "gaemiGTP-market-ai/1.0"}, method="POST")
    # No automatic repeat of a paid request, like the stock AI.
    try:
        with opener(request, timeout=60) as response:
            body = json.load(response)
    except urllib.error.HTTPError as exc:
        raise RuntimeError("groq_http_" + str(exc.code)) from None
    choice = body["choices"][0]
    if choice.get("finish_reason") == "length":
        raise RuntimeError("groq_truncated")
    usage = body.get("usage") or {}
    result = json.loads(choice["message"]["content"])
    return result, usage.get("total_tokens")


# A keyword is "issue + what it means for the market" ("물가 부담", "고용 견조"), like the 지표 tags.
KEYWORD_MEANING = re.compile("(호조|부진|둔화|견조|증가|감소|부담|개선|악화|축소|확대|인상|인하|동결|상승|하락|우려|기대|압박|충격|쇼크|강세|약세|반등|급락|급등|위험|불안|훈풍|호재|악재|리스크|위협|공포)$")


def meaningful_keywords(words):
    out = []
    for word in words or []:
        word = str(word or "").strip().lstrip("#").strip()
        if len(word.split()) >= 2 and KEYWORD_MEANING.search(word) and word not in out:
            out.append(word)
    return out[:3]


def polite(result):
    """Both lines are 뉴스 기사체: every sentence ends with 다 ("~했다."); 해요체 ("~했어요.") and 반말 ("~했어.") fail."""
    lines = result.get("lines") if isinstance(result, dict) else None
    if not isinstance(lines, list) or not lines:
        return True   # nothing to check (an empty answer or a bad shape is handled elsewhere)
    return all(isinstance(l, str) and re.search("다[.!?]?\\s*$", l.strip()) for l in lines)


# Only an explicitly named target's own move can be compared against its
# quote. A percentage elsewhere in the article may be a rate, volume, another
# stock, or historical context; it must not be treated as the target's move.
_MOVE_SUBJECT = {
    "kospi": r"(?:코스피|KOSPI)(?!\s*200)(?:\s*지수)?",
    "kosdaq": r"(?:코스닥|KOSDAQ)(?!\s*150)(?:\s*지수)?",
    "nasdaq": r"(?:나스닥|NASDAQ)(?!\s*100)(?:\s*종합)?(?:\s*지수)?|IXIC",
    "sp500": r"(?:S\s*&\s*P\s*500|SPX|에스앤피\s*500)(?:\s*지수)?",
    "dow": r"(?:다우(?:존스)?(?:\s*30)?(?:\s*산업평균)?(?:\s*지수)?|DJI)",
    "sox": r"(?:필라델피아\s*반도체(?:\s*지수)?|SOX)",
    "btc": r"(?:비트코인(?:\s*가격)?|BTC(?:USD)?)",
    "us10y": r"(?:(?:미국|미|美)\s*)?10년(?:\s*만기|물)\s*(?:국채|채권)\s*(?:금리|수익률)|US10Y",
    "dxy": r"(?:달러\s*(?:인덱스|지수)|DXY)",
    "gold": r"(?:국제\s*)?(?:금값|금\s*가격|금\s*선물|금\s*현물|금)|GOLD",
    "wti": r"(?:WTI(?:\s*(?:유가|선물))?|서부텍사스산\s*원유|USOIL)",
    "usdkrw": r"(?:원\s*[·/\-]?\s*달러\s*환율|달러\s*환율|USDKRW)",
}
_MOVE_NUMBER = r"\d+(?:,\d{3})*(?:\.\d+)?"
_MOVE_PREFIX = (
    r"\s*(?:은|는|이|가|의|도)?\s*"
    r"(?:(?:오늘|금일|전일\s*대비|전\s*거래일\s*(?:대비|보다)|전장\s*(?:대비|보다)|"
    r"전날\s*(?:대비|보다)|마감\s*(?:등락률|수익률)?|등락률|상승률|하락률)\s*)*"
    rf"(?:{_MOVE_NUMBER}\s*(?:포인트|p|원|달러)\s*\(?\s*)?"
)
_MOVE_VERB = r"(?:상승|하락|급등|급락|폭등|폭락|반등|내렸|올랐|떨어|오르|내려|밀렸|뛰었|보합)"


def percent_off(asset_id, quote, result):
    """Apply the existing tolerance only to an unambiguous target move.

    The risk-free yield level (e.g. 5.10%) is not a change in percentage
    points. Do not alter the article to make unrelated numbers pass.
    """
    is_rate = ASSETS[asset_id].get("unit") == "%p"
    ref = quote["change"] if is_rate else quote["change_pct"]
    limit = max(2.0, 3 * abs(ref))
    unit = r"%\s*[pP]|퍼센트\s*포인트|[bB][pP]|베이시스\s*포인트" if is_rate else r"%(?!\s*[pP])|퍼센트(?!\s*포인트)|프로(?!\s*포인트)"
    # Deliberately match only a directly attributed number; never search
    # arbitrary text between a subject and a percentage.
    pattern = re.compile(
        rf"(?<![\w])(?:{_MOVE_SUBJECT[asset_id]}){_MOVE_PREFIX}"
        rf"[+\-−]?\s*({_MOVE_NUMBER})\s*({unit})\s*\)?\s*(?:가량\s*|정도\s*)?{_MOVE_VERB}",
        re.I,
    )
    for text in [*(result.get("keywords") or []), *(result.get("lines") or [])]:
        if not isinstance(text, str):
            continue
        for number, units in pattern.findall(text):
            value = float(number.replace(",", ""))
            if is_rate and (units.lower() == "bp" or "베이시스" in units):
                value /= 100
            if value > limit:
                return True
    return False


# A separately displayed current quote is authoritative. Never copy the
# article's own market-price numbers into today's AI narrative. Remove a
# clearly attached amount only when its removal leaves the causal sentence
# intact; otherwise reject that output (without guessing a replacement).
_PRICE_NUMBER = rf"{_MOVE_NUMBER}(?:\s*[만억천백](?:\s*{_MOVE_NUMBER})?)*"
_PRICE_UNITS = {
    "usdkrw": r"원(?:대|선)?", "btc": r"(?:달러|원)(?:대|선)?",
    "gold": r"(?:달러|원)(?:대|선)?", "wti": r"(?:달러|원)(?:대|선)?",
    "us10y": r"(?:%\s*[pP]?|퍼센트(?:\s*포인트)?|[bB][pP]|베이시스\s*포인트)(?:대|선)?",
}
_PERCENT_UNITS = r"(?:%\s*[pP]?|퍼센트(?:\s*포인트)?|프로(?:\s*포인트)?|[bB][pP]|베이시스\s*포인트)"
_DIRECT_SUBJECT = dict(_MOVE_SUBJECT, usdkrw=r"(?:원\s*[·/\-]?\s*달러\s*환율|달러\s*환율|환율|USDKRW)",
                       wti=r"(?:WTI(?:\s*(?:유가|선물))?|서부텍사스산\s*원유|국제\s*유가|원유\s*가격|USOIL)")
# Exact economic contradiction: a direct increase in demand for safe-haven
# bonds cannot itself cause their yield to rise. Other simultaneous drivers
# (inflation, supply, monetary policy) must not be silently replaced.
_SAFE_DEMAND = re.compile(r"(?:안전\s*자산(?:인)?\s*(?:미국\s*)?(?:국채|채권)?|(?:미국\s*)?(?:국채|채권))\s*"
                          r"(?:(?:수요|선호|매수세|매수)\s*)?(?:이|가|는|은|의)?\s*(?:증가|확대|강화|강해|높아|늘어|몰리)"
                          r"[^.!?。！？]{0,22}(?:로 인해|때문에|영향으로|로|해|면서|따라|돼|되어|[,，])[^.!?。！？]{0,42}"
                          r"(?:금리|수익률)(?:이|가|은|는|를|을)?\s*(?:상승|올랐|급등|끌어올)", re.I)
_REVERSED_SAFE_CAUSE = re.compile(r"(?:금리|수익률)(?:이|가|은|는)?\s*(?:상승|올랐|급등)[^.!?。！？]{0,16}"
                                  r"(?:원인|이유|배경)(?:은|는|이|가)?\s*[^.!?。！？]{0,15}"
                                  r"(?:안전\s*자산|국채|채권)\s*(?:수요|선호|매수세|매수)\s*(?:증가|확대|강화)", re.I)


# WTI is the oil price itself. A movement in the same oil price is a
# result, not an additional independent cause. Only repair a clearly
# redundant alias; never substitute an unverified cause or change direction.
_WTI_SELF_KEYWORD = re.compile(
    r"(?:\s*[·,]\s*)(?:국제\s*유가|원유\s*가격|WTI(?:\s*가격)?)\s*"
    r"(?:급등|급락|상승|하락)(?:으로|로|에)\s*(상승|하락)$", re.I)
_WTI_SELF_ONLY = re.compile(
    r"^(?:국제\s*유가|원유\s*가격|WTI(?:\s*가격)?)\s*"
    r"(?:급등|급락|상승|하락)(?:으로|로|에)\s*(상승|하락)$", re.I)
_WTI_REDUNDANT_CLAUSE = re.compile(
    r"(?P<move>상승|하락|급등|급락)했으며,\s*이는\s*WTI\s*(?:가격\s*)?"
    r"(?:상승|하락|급등|급락)의\s*직접적인\s*원인으로\s*작용했다[.]?$", re.I)
_WTI_QUOTE_ONLY = re.compile(
    r"^\s*WTI\s*(?:선물|가격)?(?:은|는|이|가)?\s*(?:오늘|금일|장중)?\s*"
    r"(?:상승한|하락한|급등한|급락한)\s*\d+(?:,\d{3})*(?:\.\d+)?\s*"
    r"달러\s*수준을\s*기록하며\s*(?:급등세|급락세|상승세|하락세)를\s*이어갔다[.]?$", re.I)


def repair_wti_redundancy(result):
    if not isinstance(result, dict):
        return result
    out = dict(result)
    labels = result.get("keywords")
    lines = result.get("lines")
    if not isinstance(labels, list) or not isinstance(lines, list):
        return result
    label = labels[0] if len(labels) == 1 else ""
    if not isinstance(label, str):
        return result
    if _WTI_SELF_ONLY.fullmatch(label.strip()):
        return None
    match = _WTI_SELF_KEYWORD.search(label)
    if match:
        # The preceding explicit cause stays exactly as the model wrote it.
        cause = label[:match.start()].strip()
        if not cause:
            return None
        label = f"{cause} 영향으로 {match.group(1)}"
    corrected = [
        _WTI_REDUNDANT_CLAUSE.sub(lambda m: m.group("move") + "했다.", line)
        for line in lines if isinstance(line, str) and not _WTI_QUOTE_ONLY.fullmatch(line)
    ]
    if not corrected:
        return None
    out["keywords"] = [label] if len(labels) == 1 else labels
    out["lines"] = corrected
    return out


def sanitize_primary_figures(asset_id, result, quote=None):
    """Keep valid cause facts; remove only safely identifiable quote figures.

    Direct target statements with complicated ranges or price-level phrasing
    are not rewritten: interpretation would require guessing.
    """
    if not isinstance(result, dict):
        return result
    units = rf"(?:{_PERCENT_UNITS}|{_PRICE_UNITS.get(asset_id, r'포인트|p')})"
    subject = _DIRECT_SUBJECT[asset_id]
    # Only the plain movement-amount form can be removed independently.
    amount = rf"[+\-−]?\s*{_PRICE_NUMBER}\s*{units}"
    plain = re.compile(rf"(?<![\w])(?P<subject>{subject})(?P<prefix>{_MOVE_PREFIX})"
                       rf"(?P<amount>{amount})[\s]*(?:가량\s*|정도\s*)?(?={_MOVE_VERB})", re.I)
    # Find direct subject + number where the phrase is a market quote or level,
    # rather than a surrounding cause (CPI 3%, inventory 20만배럴, etc.).
    direct = re.compile(rf"(?<![\w])(?:{subject})\s*(?:은|는|이|가|의|도)?\s*"
                        rf"(?:(?:오늘|금일|장중|한때|마감|전일\s*대비|전날보다|전장보다|전\s*거래일\s*대비|가격|수준|달러당|등락률|변동\s*폭|종가|약)\s*)*"
                        rf"[,：:]?\s*{amount}(?:\s*(?:에서|까지|에서부터|부근|수준|선|대|를|을|에|로|가량|정도|보다|\(|\)))?", re.I)
    causal_amount = re.compile(rf"(?P<lead>(?<![\w])(?:{subject})[^.!?。！？]{{0,140}}?"
                               rf"(?:영향으로|여파로|기대감에|우려로|소식에|부담에|힘입어|때문에|따라|속에|가운데에도|가운데|에|로)"
                               rf"\s+(?:(?:전날보다|전일\s*대비|전장보다|전\s*거래일\s*대비)\s*)?){amount}\s*(?:가량\s*|정도\s*)?(?={_MOVE_VERB})", re.I)
    # Quote direction must agree for an explicitly current direct move.
    # Historical observations may differ; do not compare their directions.
    current_move = re.compile(rf"(?<![\w])(?:{subject}){_MOVE_PREFIX}"
                              r"(?P<move>상승|급등|폭등|반등|올랐|오르|하락|급락|폭락|내렸|떨어|내려|밀렸|보합)", re.I)
    # A target-only quote sentence provides no analytical reason; if another
    # sentence independently explains the reason it can be omitted. This is
    # intentionally a strict whole-sentence grammar, not a blanket filter.
    quote_only = re.compile(rf"^\s*(?:{subject})(?:은|는|이|가)?\s*"
                            rf"(?:\d{{1,2}}월\s*\d{{1,2}}일\s*)?(?:배럴당\s*|온스당\s*|달러당\s*)?"
                            rf"{amount}\s*(?:로|에|에서|를|을)?\s*(?:전일\s*대비|전날보다|전장보다|전\s*거래일\s*대비)?\s*"
                            rf"(?:{amount}\s*)?(?:{_MOVE_VERB})(?:하며|해|했다|했고|했으며|하며\s*하락|하며\s*상승|했다가)?\s*"
                            r"(?:하락|상승)?\s*(?:마감했다|거래됐다|거래되었다|거래되었습니다|마감하였다|했다|다)?[.!?。！？]?\s*$", re.I)
    # Preserve the independently explained move, while removing a trailing
    # target-price quote (e.g. 상승해 4만8,373.35달러에 거래됐다).
    trailing_level = re.compile(rf"(?P<move>상승|하락|급등|급락|폭등|폭락|반등)해\s*"
                                rf"(?:배럴당\s*|온스당\s*)?{amount}\s*(?:에|로)\s*"
                                r"(?:거래(?:됐다|되었다|되었습니다|를 마쳤다)|마감(?:했다|하였다))[.!?。！？]?\s*$", re.I)
    causal_line = re.compile(r"(?:영향으로|여파로|기대감에|우려로|소식에|부담에|힘입어|때문에|따라|속에|가운데|원인|요인|압박|부추겼|끌어올렸|수요|공급|매도|매수|재고|물가|정책|금리)")
    # Residual price only when directly associated with a quote predicate;
    # context quantities (e.g. inventory, CPI) don't have a quote predicate.
    residual_level = re.compile(rf"{amount}\s*(?:에서|까지|부근|수준|대|선|를|을|에|로)?\s*"
                                r"(?:거래(?:되|됐)|마감|기록|돌파|넘어|찍었|유지)", re.I)
    orphan = re.compile(rf"^\s*(?:오늘|금일|장중|한때|마감)?\s*{amount}\s*(?:가량\s*|정도\s*)?(?={_MOVE_VERB})", re.I)
    # An isolated number before a price predicate is ambiguous. Fail closed
    # rather than deleting unrelated economic statistics within a statement.
    orphan_level = re.compile(rf"^\s*(?:오늘|금일|장중|한때|마감)?\s*{amount}\s*(?:에서|까지|수준|부근|대|선|를|을|에|로)", re.I)
    def direction_of(verb):
        return "보합" if verb == "보합" else "상승" if verb in {"상승","급등","폭등","반등","올랐","오르","뛰었"} else "하락"
    def wrong_current_amount(text):
        if quote is None:
            return False
        for pattern in (plain, causal_amount, orphan):
            for match in pattern.finditer(text):
                verb = re.match(_MOVE_VERB, text[match.end():], re.I)
                if verb and direction_of(verb.group()) != direction(asset_id, quote):
                    return True
        return False
    clean_result = dict(result)
    omitted_quote = False
    for field in ("keywords", "lines"):
        values = result.get(field)
        if not isinstance(values, list):
            continue
        clean_values = []
        for value in values:
            if not isinstance(value,str):
                clean_values.append(value)
                continue
            if asset_id == "us10y" and (_SAFE_DEMAND.search(value) or _REVERSED_SAFE_CAUSE.search(value)):
                return None
            if wrong_current_amount(value):
                return None
            before = value
            if field == "lines" and quote_only.fullmatch(value):
                omitted_quote = True
                continue
            # Preserve the cause token and movement verb; remove the quoted
            # amount without substituting a fresh number or fabricated cause.
            value = plain.sub(lambda m: (m.group("subject") + m.group("prefix")).rstrip() + " ", value)
            value = causal_amount.sub(lambda m: m.group("lead"), value)
            value = orphan.sub("", value)
            if re.search(rf"(?<![\w])(?:{subject})", value, re.I):
                value = trailing_level.sub(lambda m: m.group("move")+"했다.", value)
            if quote is not None:
                expected = direction(asset_id, quote)
                for found in current_move.finditer(value):
                    verb = found.group("move")
                    observed = direction_of(verb)
                    if observed != expected:
                        return None
            if field == "keywords" and before != value and len(value.split()) < 2:
                return None
            if direct.search(value) or orphan_level.search(value):
                return None
            if re.search(rf"(?<![\w])(?:{subject})", value, re.I) and residual_level.search(value):
                return None
            clean_values.append(value)
        clean_result[field] = clean_values
    if omitted_quote and (not clean_result.get("lines") or not any(causal_line.search(line) for line in clean_result["lines"])):
        return None
    return clean_result


_LONG_HORIZON = re.compile(r"상반기|하반기|연초\s*이후|연초\s*대비|올해\s*들어|지난해|연간|월간|분기\s*누적|누적|"
                           r"(?:지난|최근|올해)\s*\d+\s*(?:개월|달|주|년)(?!\s*물)")
_CURRENT_MARKER = re.compile(r"오늘|금일|이날|장중|마감|전일\s*대비|전장\s*(?:대비|보다)|전날\s*(?:대비|보다)|"
                             r"전\s*거래일\s*(?:대비|보다)|현재|\d{1,2}일\s*(?:오전|오후|장중|장\s*마감)")
def historical_only_sources(asset_id, result, headlines):
    """Guard explicit long-period-only evidence, not ordinary recent reporting.

    Only refuse if all cited articles unequivocally contain long-horizon
    descriptions of the target and no same-session target evidence. Source
    timestamps alone cannot establish whether the event is today's event.
    """
    subjects = re.compile(_DIRECT_SUBJECT[asset_id], re.I)
    selected = [headlines[i-1] for i in result["source_ids"]]
    if not selected:
        return False
    for article in selected:
        text = " ".join(str(article.get(k) or "") for k in ("title","description","body"))
        target_contexts = [text[max(0, match.start()-100):match.end()+100] for match in subjects.finditer(text)]
        if any(_CURRENT_MARKER.search(context) for context in target_contexts):
            return False
        if not any(_LONG_HORIZON.search(context) for context in target_contexts):
            return False
    return True


def keywords_in_titles(keywords, headlines, source_ids):
    """Keep only keywords whose words (2+ letters) all appear in the titles of the cited articles
    (all given articles when none is cited). Drops the AI's own interpretations (owner 2026-12-07)."""
    ids = [i for i in (source_ids or []) if type(i) is int and 1 <= i <= len(headlines)]
    titles = " ".join(headlines[i - 1]["title"] for i in ids) if ids else " ".join(h["title"] for h in headlines)
    titles = titles.replace(" ", "").lower()
    kept = []
    for keyword in keywords:
        words = [w for w in re.split(r"[\s·,/]+", keyword) if len(w) >= 2]
        if words and all(w.lower() in titles for w in words):
            kept.append(keyword)
    return kept


def validate(result, headline_count, *, free_lines=False):
    """2 lines and valid source ids. An empty keyword list means no reason found."""
    problems = []
    if not isinstance(result, dict):
        return ["not_object"]
    tags = result.get("keywords")
    if not isinstance(tags, list) or len(tags) > 1 or not all(isinstance(t, str) and t.strip() for t in tags):
        problems.append("keywords")
    lines = result.get("lines")
    if not isinstance(lines, list) or (not lines if free_lines else len(lines) != 2) or not all(isinstance(l, str) and l.strip() for l in lines):
        problems.append("lines")
    ids = result.get("source_ids") or []
    if (free_lines and tags and not ids) or any(type(i) is not int or not 1 <= i <= headline_count for i in ids):
        problems.append("source_ids")
    return problems


# --------------------------------------------------------------------- run --

def analyze(asset_id, *, now, quotes, groq=call_groq, fetch=None, reader=None):
    quote = quotes.get(asset_id)
    out = {"asset": asset_id, "name": ASSETS[asset_id]["name"], "quote": quote}
    if not quote:
        return {**out, "status": "no_quote"}
    free_lines = True
    headlines, stats = collect_naver(asset_id, now, fetch=fetch, reader=reader, limit=3)
    out["diagnostics"] = stats
    out["headlines"] = [{"title": h["title"], "url": h["url"], "source": h["source"], "body": bool(h.get("body")),
                         "published_at": h["_published"].isoformat()} for h in headlines]
    if not headlines:
        return {**out, "status": "no_news"}
    message = build_user_message(asset_id, quotes, headlines)
    out["user_message"] = message
    # One request; a wrong tone (not 뉴스 기사체) is asked once more, and still wrong -> not published (owner 2026-12-05).
    call = (lambda msg: call_groq(msg, system_prompt=US_FREE_PROMPT)) if free_lines and groq is call_groq else groq
    result, tokens = call(message)
    if not polite(result):
        result, more = call(message)
        tokens = (tokens or 0) + (more or 0)
        if not polite(result):
            return {**out, "status": "bad_tone", "tokens": tokens}
    raw = result.get("keywords") if isinstance(result, dict) else None
    if raw == []:
        return {**out, "status": "no_reason", "tokens": tokens}
    problems = validate(result, len(headlines), free_lines=free_lines)
    if problems:
        return {**out, "status": "invalid", "tokens": tokens, "problems": problems}
    if historical_only_sources(asset_id, result, headlines):
        return {**out, "status": "no_reason", "tokens": tokens}
    if asset_id == "wti":
        result = repair_wti_redundancy(result)
    result = sanitize_primary_figures(asset_id, result, quote)
    if result is None or percent_off(asset_id, quote, result):
        return {**out, "status": "wrong_number", "tokens": tokens}
    return {**out, **article_related_fields(result), "status": "ok", "tokens": tokens,
            "keywords": [result["keywords"][0].strip()], "lines": [l.strip() for l in result["lines"]],
            "source_ids": result.get("source_ids")}


# One close article per session; do not duplicate it for the three indexes.
US_CLOSE_PROMPT = US_FREE_PROMPT

def close_session(quote):
    try:
        stamp = float(quote.get("at"))
        if stamp > 10_000_000_000:
            stamp /= 1000
        return dt.datetime.fromtimestamp(stamp, ZoneInfo("America/New_York")).date()
    except (AttributeError, TypeError, ValueError, OSError, OverflowError):
        return None

def usclose_sources(now, fetch=read_stored_market_news, reader=None):
    rows, _ = select_naver("nasdaq", fetch("nasdaq"), now)
    # Avoid individual stock stories, outlooks, and articles not covering the broad market close.
    broad = re.compile(r"뉴욕\s?증시|미국\s?증시|미\s?증시|월가|3대\s?지수", re.I)
    skip = re.compile(r"목표주가|고점\s*대비|전망|내년|다음\s*주|주간|연간")
    rows = [r for r in rows if now - dt.timedelta(days=1) <= r["_published"] <= now + dt.timedelta(minutes=5)
            and broad.search(r["title"]) and not skip.search(r["title"])][:3]
    if reader is None:
        from backend.services.news_detail import read_selected_article_details as reader
    try:
        details = reader([{"title": r["title"], "url": r["url"]} for r in rows], limit=len(rows), with_sources=True, skip_links=True)
        for row, detail in zip(rows, details or []):
            body = str((detail or {}).get("text") or "").strip() if isinstance(detail, dict) else ""
            if len(body) >= 300: row["body"] = body[:BODY_CHARS]
    except Exception as exc:
        print("[market-ai] usclose_body_error=" + type(exc).__name__, flush=True)
    return rows

def analyze_usclose(*, now, quotes, groq=None, fetch=read_stored_market_news, reader=None):
    out = {"asset": US_CLOSE_ASSET, "name": US_CLOSE_NAME, "quote": {}}
    if any(not quotes.get(a) for a in US_CLOSE_INDEXES):
        return {**out, "status": "no_quote"}
    days = {close_session(quotes[a]) for a in US_CLOSE_INDEXES}
    if None in days or len(days) != 1:
        return {**out, "status": "different_sessions"}
    day = next(iter(days))
    if not dt.timedelta() <= now.astimezone(ZoneInfo("America/New_York")).date() - day <= dt.timedelta(days=3):
        return {**out, "status": "stale_quote"}
    dirs = [direction(a, quotes[a]) for a in US_CLOSE_INDEXES]
    names = ["나스닥", "S&P500", "다우"]
    movement = dirs[0] if len(set(dirs))==1 else "혼조"
    heads = usclose_sources(now, fetch, reader)
    out["headlines"] = [{"title":r["title"], "url":r["url"], "source":r["source"], "body":bool(r.get("body")), "published_at":r["_published"].isoformat()} for r in heads]
    if not heads:
        return {**out, "status": "no_news"}
    if not any(len(r.get("body") or r.get("description") or "") >= 80 for r in heads):
        return {**out, "status": "no_body"}
    msg = f"대상: 뉴욕증시 마감\n실제 거래일: {day.isoformat()} (미국 현지)\n" + "\n".join(f"{n}: {d}" for n,d in zip(names,dirs)) + f"\n전체: {movement}\n"
    msg += "\n".join(f"{name} {quote_context(a, quotes[a])}; 시세 기준 시각: {quote_timestamp(quotes[a]) or '미확인'}" for name,a in zip(names,US_CLOSE_INDEXES)) + "\n기사:\n"
    msg += "\n".join(f"[{i}] ({r['_published'].astimezone(KST).strftime('%m-%d %H:%M')}) {r['title']} / {(r.get('body') or r.get('description') or '')[:BODY_CHARS]}" for i,r in enumerate(heads,1))
    call = groq or (lambda message: call_groq(message,system_prompt=US_CLOSE_PROMPT))
    result,tokens = call(msg)
    if not polite(result):
        result,more = call(msg)
        tokens=(tokens or 0)+(more or 0)
        if not polite(result):
            return {**out,"status":"bad_tone","tokens":tokens}
    if isinstance(result,dict) and result.get("keywords")==[]:
        return {**out,"status":"no_reason","tokens":tokens}
    problems=validate(result,len(heads),free_lines=True)
    if problems:
        return {**out,"status":"invalid","tokens":tokens,"problems":problems}
    # Each index has its own quote; contextual figures are not index returns.
    for a in US_CLOSE_INDEXES:
        result = sanitize_primary_figures(a, result, quotes[a])
        if result is None or percent_off(a, quotes[a], result):
            return {**out,"status":"wrong_number","tokens":tokens}
    return {**out,**article_related_fields(result),"status":"ok","tokens":tokens,"keywords":[result["keywords"][0].strip()],
            "lines":[l.strip() for l in result["lines"]],"source_ids":result["source_ids"],
            "session_date":day.isoformat(),"related_assets":list(US_CLOSE_INDEXES),
            **({"market_direction":{"상승":"up","하락":"down"}[movement]} if movement in {"상승","하락"} else {})}


MARKET_KEY = "news/ai/us/MARKET.json"


def site_item(result, generated_at):
    """An 'ok' result in the shape the site reads (news/ai/us/MARKET.json)."""
    quote = result.get("quote") or {}
    heads = result.get("headlines") or []
    sources = [heads[i - 1] for i in result.get("source_ids") or [] if 1 <= i <= len(heads)]
    label = result["keywords"][0]
    return {**{k:result[k] for k in ("related_sectors","related_themes","related_sector_ids","related_theme_ids","taxonomy_version","article_related_labels") if k in result},"asset": result["asset"], "name": result["name"], "status": "ok",
            "change_pct": quote.get("change_pct"), "change": quote.get("change"),
            "unit": ASSETS.get(result["asset"], {}).get("unit") or "%",
            "article_format": "market_free_summary",
            **({"related_assets":result["related_assets"],"session_date":result["session_date"]} if result["asset"]==US_CLOSE_ASSET else {}),
            **({"market_direction":result["market_direction"]} if result["asset"]==US_CLOSE_ASSET and result.get("market_direction") in {"up","down"} else {}),
            "keywords": [label] if label else [],
            "lines": result["lines"],
            **({"headline": label} if label else {}),
            "sources": [{"title": h["title"], "url": h["url"], "published_at": h["published_at"]} for h in sources],
            "generated_at": generated_at}


def run(asset_ids, *, now=None, output=DRY_OUTPUT, sleeper=time.sleep, publish=False, upload=None,
        clock=lambda: dt.datetime.now(dt.timezone.utc)):
    now = now or dt.datetime.now(dt.timezone.utc)
    if publish:
        asset_ids = [asset for asset in asset_ids if asset not in EXCLUDED_CLOSE_ASSETS]
    quotes = fetch_quotes(asset_ids)
    results = []
    if publish and upload is None:
        from backend.us_news_shared import upload_json as upload
    items = []
    for index, asset_id in enumerate(asset_ids):
        if index:
            sleeper(PACE_SECONDS)
        try:
            result = analyze(asset_id, now=now, quotes=quotes)
        except Exception as exc:
            result = {"asset": asset_id, "status": "error", "error": type(exc).__name__ + ": " + str(exc)[:200]}
        print("[market-ai] %s status=%s" % (asset_id, result.get("status")), flush=True)
        results.append(result)
        if publish and result.get("status") == "ok":
            # Each finished asset goes to the site right away (the whole run takes ~30 minutes).
            # Each item carries its OWN finish time (not the run start), so the site shows when it was made.
            done_at = clock().isoformat()
            items.append(site_item(result, done_at))
            try:
                upload({"ok": True, "generated_at": done_at, "items": list(items)}, MARKET_KEY)
            except Exception as exc:
                print("[market-ai] %s publish_failed=%s" % (asset_id, type(exc).__name__), flush=True)
    payload = {"dry_run": not publish, "generated_at": now.isoformat(), "model": MODEL,
               "quotes": quotes,
               "results": results}
    if not publish:
        # --dry only: a local file for checking. --publish keeps nothing on the server.
        output = Path(output)
        fd, tmp = tempfile.mkstemp(dir=str(output.parent), prefix=".market-ai-", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=1)
        os.chmod(tmp, 0o644)
        os.replace(tmp, output)
    else:
        print("[market-ai] published items=%d" % len(items), flush=True)
    return payload


def dry_run(asset_ids, **kwargs):
    return run(asset_ids, publish=False, **kwargs)


def main():
    app_root = str(Path(__file__).resolve().parents[1])
    if app_root not in sys.path:
        sys.path.insert(0, app_root)
    args = sys.argv[1:]
    asset_ids = [a for a in args if a in DEFAULT_ASSETS] or list(DEFAULT_ASSETS)
    if "--collect" in args:
        collect(asset_ids)
        return 0
    if "--dry" not in args and "--publish" not in args:
        print("[market-ai] use --collect, --dry (local file only) or --publish (site; --force also on a closed day)", flush=True)
        return 2
    if "--publish" in args and "--force" not in args:
        # No analysis when the US market is closed (weekend, holiday): owner 2026-12-06.
        from backend.us_news_shared import us_trading_day
        if us_trading_day() is None:
            print("[market-ai] skipped: US market closed today (New York date)", flush=True)
            return 0
    try:
        run(asset_ids, publish="--publish" in args)
    except Exception as exc:
        print("[market-ai] failed=" + type(exc).__name__ + ": " + str(exc)[:200], flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

