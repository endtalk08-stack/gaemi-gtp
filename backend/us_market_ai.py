"""Market AI analysis (나스닥, S&P500, 다우, 반도체, 비트코인, 금, WTI, 달러인덱스,
달러/원, 미국 10년물), made the same way as the stock AI (backend/us_news_ai_daily.py):

  --collect (its own unit and timer, same times as the stock news): Naver search per asset, 24 hours
  kept in R2 news/stocks/us/MKT-{ASSET}.json
  analysis: the newest 10 stored articles, bodies read without link text
  -> "대상: 이름 (기호)", "오늘 움직임: 상승/하락" and the articles, nothing else
  -> one Groq request, never asked again -> validate.

--dry writes the results to a local file only; --publish also uploads the 'ok' ones to
R2 news/ai/us/MARKET.json for the site (functions/news/ai/us/market.js).
"""
from __future__ import annotations

import datetime as dt
import html
import json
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
MODEL = "openai/gpt-oss-20b"   # separate Groq limit from the stock AI (owner 2026-12-04)
TV_API = "https://api.tradingviewapi.com/api/"
TV_KEY_PATH = Path("/var/lib/gaemigtp-news/tradingview.env")
INDUSTRY_URL = "https://127.0.0.1/market/us-industries?include_stocks=1&view=heatmap"
DRY_OUTPUT = Path("/var/lib/gaemigtp-news/us-market-ai-dry.json")
PACE_SECONDS = 180         # 3 minutes between assets (Groq 8k tokens/min; owner 2026-12-04)

# name and symbol are what the AI is told ("대상: 이름 (기호)"), like "종목: 이름 (심볼)".
# naver_words: an article title must contain one of these (like the stock name check).
ASSETS = {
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

DEFAULT_ASSETS = ("nasdaq", "sp500", "dow", "sox", "btc", "us10y", "dxy", "gold", "usdkrw")   # owner 2026-12-06: all market-widget assets except oil (wti) for now


INDEX_ASSETS = frozenset(("nasdaq", "sp500", "dow", "sox"))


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
    """{asset id: quote}; only the direction (상승/하락) goes to the AI."""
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
# Like the stock news (us_news_ai_daily --collect): every collection run searches Naver
# for each asset and keeps 24 hours of articles in R2 news/stocks/us/MKT-{ASSET}.json.
# The analysis reads only what is stored.

COLLECT_PACE_SECONDS = 10


def market_news_key(asset_id):
    return f"news/stocks/us/MKT-{asset_id.upper()}.json"  # the server uploader only accepts news/stocks|ai/us/<UPPERCASE>.json


def read_stored_market_news(asset_id, reader=None):
    from backend.us_news_ai_daily import read_r2_json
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
NEEDS_MOVE = {"nasdaq", "sp500", "dow", "sox", "btc"}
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
    from backend.us_news_ai_daily import merge_news, news_item, upload_json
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
    (upload or upload_json)({"ok": True, "source": "naver", "market": "US", "asset": asset_id,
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


def select_naver(asset_id, raw, now):
    """Stored articles, newest first, the newest NAVER_MAX (owner 2026-12-05: nothing else)."""
    from backend.us_news_ai_daily import published_at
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
    rows.sort(key=lambda r: (bool(WRAP_TITLE.search(r["title"])), r["_published"]), reverse=True)
    return rows[:NAVER_MAX], None


def collect_naver(asset_id, now, *, fetch=None, reader=None):
    """Stored articles for the asset (selected like the stock AI), bodies read without link text."""
    raw = (fetch or read_stored_market_news)(asset_id) or []
    rows, _ = select_naver(asset_id, raw, now)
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
2. 키워드는 기사에 실제로 나온 사건·재료 중 가격 움직임의 직접적인 이유를 1개~3개까지 짧은 명사구(10자 안팎)로 쓰세요. 기사에 없는 해석은 쓰지 마세요.
3. lines는 정확히 2개, 각 1문장, 뉴스 기사체로 쓰세요. 짧게 쓰고 원인은 한 단계만 쓰세요.
   - lines[0]: 대상 이름으로 시작해서, 가격이 움직인 직접 원인
   - lines[1]: lines[0]을 반복하지 말고, 그 원인이 대상에 어떻게 영향을 주었는지 한 가지만
4. 기사에 나온 기간이 긴 등락(한 달, 일주일, 연초 이후)은 오늘 움직인 이유로 쓰지 않는다.
5. 기사에서 이 대상이 상승 또는 하락한 이유를 찾지 못하면 keywords, lines, source_ids를 모두 빈 목록으로 쓰세요."""

RESPONSE_SCHEMA = {
    "name": "market_move_analysis", "strict": True,
    "schema": {
        "type": "object", "additionalProperties": False,
        "required": ["keywords", "lines", "source_ids"],
        "properties": {
            "keywords": {"type": "array", "items": {"type": "string"}},
            "lines": {"type": "array", "items": {"type": "string"}},
            "source_ids": {"type": "array", "items": {"type": "integer"}},
        },
    },
}


def direction(asset_id, quote):
    value = quote["change"] if ASSETS[asset_id].get("unit") == "%p" else quote["change_pct"]
    return "상승" if value > 0 else "하락" if value < 0 else "보합"


def build_user_message(asset_id, quotes, headlines):
    """Same shape as the stock AI message: subject, direction, articles."""
    asset = ASSETS[asset_id]
    lines = [f"대상: {asset['name']} ({asset['symbol']})",
             f"오늘 움직임: {direction(asset_id, quotes[asset_id])}", "", "기사:"]
    budget = TOTAL_CHARS
    for index, row in enumerate(headlines, 1):
        stamp = row["_published"].astimezone(KST).strftime("%m-%d %H:%M")
        content = str(row.get("body") or row.get("description") or "")[:max(0, min(BODY_CHARS, budget))]
        budget -= len(content)
        lines.append(f"[{index}] ({row.get('source') or ''}, {stamp}) {row['title']} / {content}")
    return "\n".join(lines)


def call_groq(user_message, *, api_key=None, opener=urllib.request.urlopen):
    api_key = api_key or os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("groq_key_missing")
    payload = {
        "model": MODEL, "temperature": 0.2, "max_completion_tokens": 1500, "reasoning_effort": "low",
        "response_format": {"type": "json_schema", "json_schema": RESPONSE_SCHEMA},
        "messages": [{"role": "system", "content": SYSTEM_PROMPT},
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
    return json.loads(choice["message"]["content"]), usage.get("total_tokens")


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


def percent_off(asset_id, quote, result):
    """True when a % figure in keywords/lines is far bigger than today's move (e.g. a one-month 19% fall
    written as today's move). Limit: the larger of 2 and 3x today's move (owner 2026-12-06)."""
    ref = quote["change"] if ASSETS[asset_id].get("unit") == "%p" else quote["change_pct"]
    limit = max(2.0, 3 * abs(ref))
    texts = [t for t in (result.get("keywords") or []) if isinstance(t, str)]
    texts += [t for t in (result.get("lines") or []) if isinstance(t, str)]
    for text in texts:
        for number in re.findall(r"(\d+(?:\.\d+)?)\s*(?:%|퍼센트|프로)", text):
            if float(number) > limit:
                return True
    return False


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


def index_keywords_in_sources(keywords, headlines, source_ids):
    """Keep a distinct cause when its words occur together in one cited article."""
    sources = []
    budget = TOTAL_CHARS
    for index, row in enumerate(headlines, 1):
        content = str(row.get("body") or row.get("description") or "")[:max(0, min(BODY_CHARS, budget))]
        budget -= len(content)
        if index in source_ids:
            sources.append(re.sub(r"\s+", "", row["title"] + " " + content).casefold())
    kept = {}
    for keyword in keywords:
        keyword = " ".join(keyword.strip().lstrip("#").split())
        words = [part.casefold() for part in re.findall(r"[\w]+", keyword) if len(part) >= 2]
        if len(words) >= 2 and any(all(word in source for word in words) for source in sources):
            kept.setdefault("".join(words), keyword)
    return list(kept.values())[:3]


def market_body_label(asset_id, lines):
    """Use the existing first analysis sentence verbatim, shortened for the issue label."""
    if not lines:
        return ""
    subjects = {
        "nasdaq": r"나스닥(?:\s*(?:100|종합))?(?:\s*지수)?",
        "sp500": r"(?:S\s*&\s*P\s*500|S&P500|스탠더드앤드푸어스\s*500)(?:\s*지수)?",
        "dow": r"다우(?:\s*존스)?(?:\s*산업평균)?(?:\s*지수)?",
        "sox": r"(?:필라델피아\s*반도체(?:\s*지수)?|SOX)",
        "dxy": r"(?:미국\s*)?(?:달러\s*(?:인덱스|지수)|달러화(?:\s*가치)?|달러|DXY)",
        "us10y": r"(?:(?:미국|미|美)\s*)?(?:(?:10년(?:물|\s*만기)?\s*)?국채(?:\s*10년물)?\s*(?:금리|수익률)|10년물\s*(?:금리|수익률)|금리|US10Y)",
        "btc": r"(?:비트코인|BTC(?:/USD|/KRW)?)(?:\s*(?:가격|시세))?",
        "gold": r"(?:국제\s*)?(?:금(?:값|\s*(?:가격|선물|현물))?|GOLD)",
        "wti": r"(?:국제\s*)?(?:WTI(?:\s*(?:유가|원유|가격|선물))?|유가|원유(?:\s*가격)?)",
        "usdkrw": r"(?:원[·/\-]?달러|달러[·/\-]?원|달러|USDKRW)(?:\s*환율)?",

    }
    first = str(lines[0]).strip()
    label = re.sub(r"^" + subjects[asset_id] + r"\s*(?:\([^)]*\)\s*)?(?:은|는|이|가|[,，])\s*", "", first, flags=re.I)
    label = re.sub(r"(상승|하락|반등|급등|급락|강세|약세|보합)(?:했(?:다|어요)|하였다|였다|이다|세를 보였다)[.!?。]?\s*$", r"\1", label)
    label = re.sub(r"(?:올랐다|올랐어요)[.!?。]?\s*$", "상승", label)
    label = re.sub(r"(?:내렸다|내렸어요|떨어졌다|떨어졌어요)[.!?。]?\s*$", "하락", label)
    label = label.rstrip(".!?。 ")
    if label in {"상승", "하락", "반등", "급등", "급락", "강세", "약세", "보합"}:
        return ""
    return label


def validate(result, headline_count):
    """2 lines and valid source ids. An empty keyword list means no reason found."""
    problems = []
    if not isinstance(result, dict):
        return ["not_object"]
    tags = result.get("keywords")
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        problems.append("keywords")
    lines = result.get("lines")
    if not isinstance(lines, list) or len(lines) != 2 or not all(isinstance(l, str) and l.strip() for l in lines):
        problems.append("lines")
    ids = result.get("source_ids") or []
    if any(type(i) is not int or not 1 <= i <= headline_count for i in ids):
        problems.append("source_ids")
    return problems


# --------------------------------------------------------------------- run --

def analyze(asset_id, *, now, quotes, groq=call_groq, fetch=None, reader=None):
    quote = quotes.get(asset_id)
    out = {"asset": asset_id, "name": ASSETS[asset_id]["name"], "quote": quote}
    if not quote:
        return {**out, "status": "no_quote"}
    headlines, stats = collect_naver(asset_id, now, fetch=fetch, reader=reader)
    out["diagnostics"] = stats
    out["headlines"] = [{"title": h["title"], "url": h["url"], "source": h["source"], "body": bool(h.get("body")),
                         "published_at": h["_published"].isoformat()} for h in headlines]
    if not headlines:
        return {**out, "status": "no_news"}
    message = build_user_message(asset_id, quotes, headlines)
    out["user_message"] = message
    # One request; a wrong tone (not 뉴스 기사체) is asked once more, and still wrong -> not published (owner 2026-12-05).
    result, tokens = groq(message)
    if not polite(result):
        result, more = groq(message)
        tokens = (tokens or 0) + (more or 0)
        if not polite(result):
            return {**out, "status": "bad_tone", "tokens": tokens}
    raw = result.get("keywords") if isinstance(result, dict) else None
    keywords = meaningful_keywords([k for k in raw if isinstance(k, str)]) if isinstance(raw, list) else None
    if asset_id in INDEX_ASSETS and isinstance(raw, list):
        ids = result.get("source_ids")
        keywords = index_keywords_in_sources([k for k in raw if isinstance(k, str)], headlines,
                                             ids if isinstance(ids, list) else [])
    elif keywords:
        keywords = keywords_in_titles(keywords, out["headlines"], result.get("source_ids"))
    if keywords == []:
        # No reason in the articles (empty answer, or no keyword found in the cited titles): nothing is published.
        return {**out, "status": "no_reason", "tokens": tokens}
    if isinstance(result, dict) and percent_off(asset_id, quote, result):
        return {**out, "status": "wrong_number", "tokens": tokens}
    problems = validate(result, len(headlines))
    if problems:
        return {**out, "status": "invalid", "tokens": tokens, "problems": problems}
    return {**out, "status": "ok", "tokens": tokens,
            "keywords": keywords, "lines": [l.strip() for l in result["lines"]],
            "source_ids": result.get("source_ids")}


MARKET_KEY = "news/ai/us/MARKET.json"


def site_item(result, generated_at):
    """An 'ok' result in the shape the site reads (news/ai/us/MARKET.json)."""
    quote = result.get("quote") or {}
    heads = result.get("headlines") or []
    sources = [heads[i - 1] for i in result.get("source_ids") or [] if 1 <= i <= len(heads)]
    label = market_body_label(result["asset"], result["lines"])
    return {"asset": result["asset"], "name": result["name"], "status": "ok",
            "change_pct": quote.get("change_pct"), "change": quote.get("change"),
            "unit": ASSETS[result["asset"]].get("unit") or "%",
            "keywords": [label] if label else [],
            "lines": result["lines"],
            **({"headline": label} if label else {}),
            "sources": [{"title": h["title"], "url": h["url"], "published_at": h["published_at"]} for h in sources],
            "generated_at": generated_at}


def run(asset_ids, *, now=None, output=DRY_OUTPUT, sleeper=time.sleep, publish=False, upload=None,
        clock=lambda: dt.datetime.now(dt.timezone.utc)):
    now = now or dt.datetime.now(dt.timezone.utc)
    quotes = fetch_quotes(asset_ids)
    results = []
    if publish and upload is None:
        from backend.us_news_ai_daily import upload_json as upload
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
    asset_ids = [a for a in args if a in ASSETS] or list(DEFAULT_ASSETS)
    if "--collect" in args:
        collect(asset_ids)
        return 0
    if "--dry" not in args and "--publish" not in args:
        print("[market-ai] use --collect, --dry (local file only) or --publish (site; --force also on a closed day)", flush=True)
        return 2
    if "--publish" in args and "--force" not in args:
        # No analysis when the US market is closed (weekend, holiday): owner 2026-12-06.
        from backend.us_news_ai_daily import us_trading_day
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
