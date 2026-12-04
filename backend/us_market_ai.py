"""Toss-style "왜 올랐을까 / 왜 떨어졌을까" AI analysis for market assets (DigitalOcean).

Ten assets are planned (나스닥, S&P500, 다우, 필라델피아 반도체, 비트코인, 금, WTI,
달러인덱스, 달러/원, 미국 10년물). This version is a DRY RUN only: it never publishes,
it writes the inputs and the model answers to a local file so the owner can judge the
quality before anything reaches the site.

What decides the quality is which news goes in. Toss uses a few market-wrap headlines
from wire services (Reuters "Wall Street ...", Benzinga "Stock Market Today", midday
briefings) whose titles already carry the reason, plus market data. So for each asset:

  quote (change %, from our quote sources; never from the model)
  + market data: related assets, US sector moves and movers, today's US economic
    releases, the reasons the stock AI already found for big movers
  + wire headlines (TradingView news API, news for the asset's symbol) that pass a
    provider whitelist, a noise filter and the asset's title words; Korean headlines
    from Naver for 달러/원
  -> one Groq request (same model and key as the stock AI and the US close summary)
  -> validate.

The title is built in code: "{headline_keyword}로 {asset} {pct}% {상승/하락}". The model writes the
keyword (no numbers), free keywords and two lines.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import ssl
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
MODEL = "openai/gpt-oss-120b"   # original US close model (AI lab CLOSE_MODEL; owner 2026-12-05)
BIQUOTE_API = "https://biquote.io/api/latest?"
TV_API = "https://api.tradingviewapi.com/api/"
TV_KEY_PATH = Path("/var/lib/gaemigtp-news/tradingview.env")
INDUSTRY_URL = "https://127.0.0.1/market/us-industries?include_stocks=1&view=heatmap"
ECON_STATE = Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json")
DRY_OUTPUT = Path("/var/lib/gaemigtp-news/us-market-ai-dry.json")
MAX_HEADLINES = 12
NEWS_HOURS = 20            # headlines since roughly the previous US close
PACE_SECONDS = 180         # 3 minutes between assets (Groq 8k tokens/min; owner 2026-12-04)

PROVIDERS = {"reuters", "dow jones newswires", "benzinga", "seeking alpha", "marketwatch",
             "dpa-afx", "cnbc tv18", "stocktwits", "barchart", "tradingview"}
NOISE = re.compile(
    r"price target|downgrade|upgrade|initiates|reiterat|declares|dividend|distribution|delist|"
    r"deficiency|files for|prices offering|announces|to present|conference call|earnings call|"
    r"reports (q\d|fiscal|first|second|third|fourth)|\(\w+\) reports|etf \w+ flows|"
    r"\binsider\b|13f|stake in|holdings in|shares (sold|bought) by|acquires|completes|"
    r"\btarget (at|of|to)\b|\d{4} (s&p|target)|outlook for 20\d\d", re.I)
WRAP = re.compile(r"wall street|stock market today|stocks?\b|midday|markets? (wrap|close|open)|"
                  r"s&p|nasdaq|dow\b|futures|sell-?off|rally|equities", re.I)

# quote: ("tv", symbol) for TradingView single quotes, ("bq", symbol) for biquote.
# news: TradingView symbols whose news is read. words: an English (or Korean) title must
# contain one of these. market: True for US stock-market assets (sectors + stock reasons).
ASSETS = {
    "nasdaq": {"naver_queries": ["뉴욕증시", "뉴욕증시 마감", "나스닥"], "naver_words": re.compile(r"나스닥|뉴욕증시|뉴욕 증시|미 증시|미국 증시|월가|3대 지수", re.I),
               "name": "나스닥", "quote": ("tv", "NASDAQ:IXIC"), "news": ["NASDAQ:IXIC", "SP:SPX"],
               "words": WRAP, "related": ["sp500", "dow", "sox", "us10y", "dxy"], "market": True},
    "sp500": {"naver_queries": ["뉴욕증시", "뉴욕증시 마감", "S&P500"], "naver_words": re.compile(r"s&p|뉴욕증시|뉴욕 증시|미 증시|미국 증시|월가|3대 지수", re.I),
               "name": "S&P 500", "quote": ("tv", "SP:SPX"), "news": ["SP:SPX"],
              "words": WRAP, "related": ["nasdaq", "dow", "us10y", "dxy"], "market": True},
    "dow": {"naver_queries": ["뉴욕증시", "뉴욕증시 마감", "다우지수"], "naver_words": re.compile(r"다우|뉴욕증시|뉴욕 증시|미 증시|미국 증시|월가|3대 지수", re.I),
               "name": "다우존스", "quote": ("tv", "DJ:DJI"), "news": ["DJ:DJI", "SP:SPX"],
            "words": WRAP, "related": ["nasdaq", "sp500", "us10y"], "market": True},
    "sox": {"naver_queries": ["필라델피아 반도체", "뉴욕증시 반도체주", "미국 반도체주", "뉴욕증시 마감"], "naver_words": re.compile(r"반도체|필라델피아|엔비디아|마이크론|브로드컴|amd", re.I),
               "name": "필라델피아 반도체", "quote": ("tv", "NASDAQ:SOX"), "news": ["NASDAQ:SOX", "NASDAQ:NVDA", "SP:SPX"],
            "words": re.compile(r"chip|semiconductor|nvidia|amd\b|broadcom|micron|tsmc|intel|qualcomm|wall street|stock market today", re.I),
            "related": ["nasdaq", "sp500"], "market": True},
    "us10y": {"naver_queries": ["미국 국채 금리", "뉴욕채권", "미 국채 10년물"], "naver_words": re.compile(r"미 국채|미국 국채|美 국채|美국채|뉴욕채권|10년물|국채 금리|국채금리", re.I),
              "exclude": re.compile(r"日 국채|일본 국채|프랑스|영국 국채|국고채", re.I),
               "name": "미국 10년물 국채 금리", "quote": ("tv", "TVC:US10Y"), "news": ["TVC:US10Y", "TVC:US02Y"],
              "words": re.compile(r"treasur|yield|bond|fed\b|federal reserve|rate", re.I),
              "related": ["dxy", "sp500", "gold"], "market": False, "unit": "%p"},
    "gold": {"naver_queries": ["국제 금값", "금 선물", "금값 하락", "금값 상승"],
             "exclude": re.compile(r"금시세|오늘 금값|오늘 금\b|국내 금|한국거래소 금|금 1g|금값.*\d+만원", re.I), "naver_words": re.compile(r"금값|금 가격|국제 금|금 선물|금 현물|귀금속", re.I),
               "name": "금", "quote": ("tv", "TVC:GOLD"), "news": ["TVC:GOLD", "OANDA:XAUUSD"],
             "words": re.compile(r"\bgold\b|bullion|precious", re.I),
             "related": ["dxy", "us10y", "btc"], "market": False},
    "wti": {"naver_queries": ["국제유가", "WTI 유가"], "naver_words": re.compile(r"유가|원유|wti|브렌트|opec", re.I),
               "name": "WTI", "quote": ("tv", "TVC:USOIL"), "news": ["TVC:USOIL", "NYMEX:CL1!"],
            "words": re.compile(r"\boil\b|crude|opec|brent|wti|gasoline|barrel", re.I),
            "related": ["dxy", "sp500"], "market": False},
    "btc": {"naver_queries": ["비트코인", "비트코인 급락", "비트코인 급등", "가상자산 시황"], "naver_words": re.compile(r"비트코인|가상자산|암호화폐|btc", re.I),
               "name": "비트코인", "quote": ("tv", "BITSTAMP:BTCUSD"), "news": ["BITSTAMP:BTCUSD", "CRYPTO:BTCUSD"],
            "words": re.compile(r"bitcoin|crypto|\bbtc\b", re.I),
            "related": ["nasdaq", "gold", "dxy", "us10y"], "market": False},
    "dxy": {"naver_queries": ["달러 인덱스", "뉴욕환시", "달러화 가치"], "naver_words": re.compile(r"달러\s?인덱스|달러\s?지수|달러화|뉴욕환시|강달러|약달러|달러 강세|달러 약세", re.I),
            "exclude": re.compile(r"원·달러|원/달러|원달러|원화|환율 (마감|출발)|\d{4}원", re.I),
               "name": "달러 인덱스", "quote": ("tv", "TVC:DXY"), "news": ["TVC:DXY", "FX:EURUSD"],
            "words": re.compile(r"dollar|\byen\b|\beuro\b|currenc|forex|\bfx\b", re.I),
            "related": ["us10y", "usdkrw", "gold"], "market": False},
    "usdkrw": {"naver_queries": ["원달러 환율", "환율 마감", "원·달러 환율", "서울외환시장"], "naver_words": re.compile(r"환율|원·달러|원/달러|원달러|원화", re.I),
               "name": "달러 환율", "quote": ("tv", "FX_IDC:USDKRW"), "news": ["FX_IDC:USDKRW"],
               "words": re.compile(r"\bwon\b|korea|kospi|환율|원화|원·달러|원/달러|달러", re.I),
               "related": ["dxy", "us10y"], "market": False},
}


# Close-wrap dry run (owner 2026-12-04): every asset.
DEFAULT_ASSETS = ("nasdaq", "sp500", "dow", "sox", "btc", "us10y", "dxy", "gold", "wti", "usdkrw")
LABELS = {"nasdaq": "나스닥 종합지수 (IXIC, 미국 지수)", "sp500": "S&P 500 (SPX, 미국 지수)",
          "dow": "다우존스 (DJI, 미국 지수)", "sox": "미국 반도체 업종 (SOX, 필라델피아 반도체지수)",
          "btc": "비트코인 (BTC, 가상자산)", "us10y": "미국 10년물 국채 금리 (US10Y, 미국 채권)",
          "dxy": "달러 인덱스 (DXY, 미국 달러)", "gold": "국제 금 가격 (GOLD, 원자재)",
          "wti": "WTI 국제 유가 (USOIL, 원자재)", "usdkrw": "원·달러 환율 (USDKRW, 외환)"}
for _id, _label in LABELS.items():
    ASSETS[_id]["label"] = _label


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


def fetch_biquotes(symbols, opener=urllib.request.urlopen):
    url = BIQUOTE_API + "&".join("symbols=" + urllib.parse.quote(s) for s in symbols)
    request = urllib.request.Request(url, headers={"User-Agent": "gaemiGTP-market-ai/1.0"})
    with opener(request, timeout=20) as response:
        data = json.load(response)
    out = {}
    for symbol in symbols:
        tick = data.get(symbol) if isinstance(data, dict) else None
        if isinstance(tick, dict) and type(tick.get("mid")) in (int, float) \
                and type(tick.get("dayDiffPercent")) in (int, float):
            out[symbol] = {"price": tick["mid"], "change_pct": round(float(tick["dayDiffPercent"]), 2),
                           "at": tick.get("timestamp")}
    return out


def fetch_quotes(asset_ids, *, get=tv_get, biquotes=fetch_biquotes):
    """{asset id: quote} for the given assets and everything they relate to."""
    wanted = set(asset_ids)
    for asset_id in asset_ids:
        wanted.update(ASSETS[asset_id]["related"])
    out = {}
    bq = sorted(ASSETS[a]["quote"][1] for a in wanted if ASSETS[a]["quote"][0] == "bq")
    try:
        ticks = biquotes(bq) if bq else {}
    except Exception as exc:
        print("[market-ai] biquote_error=" + type(exc).__name__, flush=True)
        ticks = {}
    for asset_id in sorted(wanted):
        kind, symbol = ASSETS[asset_id]["quote"]
        try:
            quote = ticks.get(symbol) if kind == "bq" else tv_quote(symbol, get=get)
        except Exception as exc:
            print("[market-ai] quote_error=%s %s" % (symbol, type(exc).__name__), flush=True)
            quote = None
        if quote:
            out[asset_id] = quote
    return out


def describe(asset_id, quote):
    if ASSETS[asset_id].get("unit") == "%p":
        return f"{quote['price']:.3f}% ({quote['change']:+.3f}%p)"
    return f"{quote['change_pct']:+.2f}%"


# ------------------------------------------------------------- market data --

def read_sectors(opener=None):
    """US sector moves and the biggest movers per sector, from the local industry service."""
    try:
        opener = opener or urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=ssl._create_unverified_context()))
        request = urllib.request.Request(INDUSTRY_URL, headers={"Origin": "https://gaemigtp-main.pages.dev"})
        with opener.open(request, timeout=30) as response:
            items = json.load(response).get("items") or []
    except Exception as exc:
        print("[market-ai] sectors_unavailable=" + type(exc).__name__, flush=True)
        return []
    rows = []
    for item in items:
        change = item.get("change_pct") if isinstance(item, dict) else None
        if type(change) not in (int, float):
            continue
        stocks = [s for s in item.get("stocks") or [] if type(s.get("change_pct")) in (int, float)]
        stocks.sort(key=lambda s: abs(s["change_pct"]), reverse=True)
        rows.append({"name": item.get("name"), "change_pct": round(change, 2),
                     "date": next((s.get("reference_close_date") for s in stocks if s.get("reference_close_date")), None),
                     "movers": [(s.get("name"), round(s["change_pct"], 2)) for s in stocks[:3]]})
    rows.sort(key=lambda r: abs(r["change_pct"]), reverse=True)
    return rows


def read_econ_releases(now, path=ECON_STATE, hours=24):
    """US economic releases with an actual value in the last `hours` (from the 주요일정 job)."""
    try:
        items = json.loads(Path(path).read_text(encoding="utf-8")).get("items") or []
    except (OSError, ValueError, AttributeError):
        return []
    out = []
    for item in items:
        if not isinstance(item, dict) or item.get("kind") or not item.get("actual"):
            continue
        try:
            when = dt.datetime.fromisoformat(str(item.get("time")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if dt.timedelta(0) <= now - when <= dt.timedelta(hours=hours):
            out.append(f"{item.get('title')}: 발표 {item.get('actual')}, 예상 {item.get('forecast') or '-'}, "
                       f"이전 {item.get('previous') or '-'}")
    return out[:14]


def read_stock_reasons(limit=10):
    """Big movers the stock AI already explained: (name, change, keyword), one per stock."""
    try:
        from backend.us_news_ai_daily import read_previous_items
        items = read_previous_items()
    except Exception:
        return []
    best = {}
    for item in items:
        change = item.get("change_pct")
        keywords = [k for k in item.get("keywords") or [] if isinstance(k, str) and not re.search(r"\d", k)]
        name = item.get("name")
        if item.get("status") != "ok" or type(change) not in (int, float) or not keywords or not name:
            continue
        if name not in best or str(item.get("generated_at")) > best[name][3]:
            best[name] = (name, round(change, 2), keywords[0], str(item.get("generated_at")))
    out = sorted(best.values(), key=lambda r: abs(r[1]), reverse=True)
    return [r[:3] for r in out[:limit]]


# -------------------------------------------------------------------- news --

def _clean(value):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", "", str(value or "")))).strip()


def tv_symbol_news(symbol, *, get=tv_get):
    data = get("news?" + urllib.parse.urlencode({"symbol": symbol, "lang": "en"}))
    items = (data.get("data") or {}).get("items") if isinstance(data, dict) else None
    if items is None and isinstance(data, dict):
        items = data.get("items")
    return items if isinstance(items, list) else []


def keep_headline(asset, provider, title):
    return (provider.lower() in PROVIDERS and not NOISE.search(title)
            and bool(asset["words"].search(title)))


def collect_headlines(asset_id, now, *, symbol_news=tv_symbol_news, search=None):
    """Wire headlines (and Korean ones for 달러/원) for the asset, newest first, one per title."""
    asset = ASSETS[asset_id]
    since = now - dt.timedelta(hours=NEWS_HOURS)
    seen, rows, stats = set(), [], {"fetched": 0, "kept": 0}
    for symbol in asset["news"]:
        try:
            items = symbol_news(symbol)
        except Exception as exc:
            print("[market-ai] news_error=%s %s" % (symbol, type(exc).__name__), flush=True)
            continue
        stats["fetched"] += len(items)
        for item in items:
            title = _clean(item.get("title"))
            provider = _clean((item.get("provider") or {}).get("name") if isinstance(item.get("provider"), dict) else item.get("provider"))
            published = item.get("published")
            if not title or type(published) not in (int, float):
                continue
            stamp = dt.datetime.fromtimestamp(published, dt.timezone.utc)
            key = re.sub(r"[^0-9a-z]", "", title.lower())[:40]
            if key in seen or not since <= stamp <= now + dt.timedelta(minutes=5):
                continue
            if keep_headline(asset, provider, title):
                seen.add(key)
                rows.append({"title": title, "source": provider, "_published": stamp})
    for query in asset.get("naver") or []:
        try:
            if search is None:
                from backend.providers.naver_news import search_news as search
            found = search(query, display=30, raise_on_error=False) or []
        except Exception:
            found = []
        stats["fetched"] += len(found)
        from email.utils import parsedate_to_datetime
        for row in found:
            title = _clean(row.get("title"))
            try:
                stamp = parsedate_to_datetime(str(row.get("pubDate") or ""))
            except Exception:
                continue
            key = re.sub(r"[^0-9a-z가-힣]", "", title.lower())[:30]
            if (not title or key in seen or stamp.tzinfo is None or not since <= stamp <= now
                    or not asset["words"].search(title)):
                continue
            seen.add(key)
            rows.append({"title": title, "source": "네이버", "_published": stamp})
    rows.sort(key=lambda r: r["_published"], reverse=True)
    stats["kept"] = len(rows)
    return rows[:MAX_HEADLINES], stats


NAVER_NOISE = re.compile(r"순금|한\s?돈|18k|14k|금방|골드바|포토|\[사진\]|운세|광고|코스피.*출발|오늘의 환율 전망|환전", re.I)
NAVER_MAX = 6
TV_EXTRA = {"us10y", "gold", "wti", "btc", "dxy"}   # Naver is thin here: add wire titles
TV_EXTRA_MAX = 4
# Wrap / explainer articles (마감시황 etc.) go first: their titles carry the reason.
WRAP_KO = re.compile(r"마감|뉴욕증시|뉴욕 증시|\[뉴욕|월가|잠든 사이|간밤|국제유가|국제 유가|국제금값|국제 금값|"
                     r"시황|브리핑|특징주|종합|이유|왜 |원인|때문|에 (급|상승|하락|강세|약세|반등)|…", re.I)
BODY_CHARS = 1200


def naver_since(now):
    """Like the stock AI: articles since the previous US close."""
    from backend.us_news_ai_daily import previous_close
    return previous_close(now)


def collect_naver(asset_id, now, *, search=None, reader=None):
    """Newest Naver articles since the previous US close whose title names the asset, bodies read."""
    from email.utils import parsedate_to_datetime
    asset = ASSETS[asset_id]
    if search is None:
        from backend.providers.naver_news import search_news as search
    since = naver_since(now)
    seen, rows, fetched = set(), [], 0
    for query in asset["naver_queries"]:
        found = search(query, display=50, raise_on_error=False) or []
        fetched += len(found)
        for row in found:
            title = _clean(row.get("title"))
            url = str(row.get("originallink") or row.get("link") or "").strip()
            try:
                stamp = parsedate_to_datetime(str(row.get("pubDate") or ""))
            except Exception:
                continue
            key = re.sub(r"[^0-9a-z가-힣]", "", title.lower())[:24]
            if (not title or not url.startswith("http") or stamp.tzinfo is None or key in seen
                    or not since <= stamp <= now + dt.timedelta(minutes=5)
                    or not asset["naver_words"].search(title) or NAVER_NOISE.search(title)
                    or (asset.get("exclude") and asset["exclude"].search(title))):
                continue
            seen.add(key)
            rows.append({"title": title, "url": url, "description": _clean(row.get("description")),
                         "source": "네이버", "_published": stamp})
    # Wrap/explainer titles first, then newest (the plain newest-6 picked midday filler).
    rows.sort(key=lambda r: (bool(WRAP_KO.search(r["title"])), r["_published"]), reverse=True)
    rows = rows[:NAVER_MAX]
    rows.sort(key=lambda r: r["_published"], reverse=True)
    try:
        if reader is None:
            from backend.services.news_detail import read_selected_article_details as reader
        details = reader([{"title": r["title"], "url": r["url"]} for r in rows], limit=len(rows), with_sources=True)
        for row, detail in zip(rows, details or []):
            text = str((detail or {}).get("text") or "").strip() if isinstance(detail, dict) else ""
            if len(text) >= 300:
                row["body"] = text[:BODY_CHARS]
    except Exception as exc:
        print("[market-ai] body_error=" + type(exc).__name__, flush=True)
    return rows, {"fetched": fetched, "kept": len(rows), "bodies": sum(1 for r in rows if r.get("body")),
                  "since": since.isoformat()}


# ------------------------------------------------------------------- model --

SYSTEM_PROMPT = """너는 미국 시장 뉴스를 한국 개인투자자에게 쉽게 설명하는 분석가야.
주어진 시세와 뉴스 기사만 근거로 오늘 이 대상(지수·업종·자산)이 왜 움직였는지 정리해.

규칙
1. 반드시 지정된 JSON 형식으로만 답해. 다른 말은 쓰지 마.
2. headline_keyword는 기사에 실제로 나온 사건·재료 중 이 대상이 움직인 가장 직접적인 이유 1개를 명사구로 써.
   예: "AI 보안 위협", "고용지표 호조", "금리 인상 우려", "메모리 수요 둔화", "현물 ETF 자금 유출"
   "상승", "하락", "혼조", "급락", "신고가" 같은 결과 표현이나 가격·퍼센트는 쓰지 마.
3. keywords는 개수 제한 없이, 기사에 나온 핵심 재료·업종·종목을 짧은 명사구로 써.
   첫째는 headline_keyword를 그대로 복사. # 기호는 넣지 마.
4. lines는 정확히 2개, 각 1문장, 해요체, 60자 안팎.
   - lines[0]: 이 대상이 움직인 직접 원인 (어떤 뉴스·사건 때문인지)
   - lines[1]: 그 원인이 관련 업종·종목·자산에 어떻게 이어졌는지
5. 등락 수치는 기사 말고 위에 준 시세 수치를 써.
   기사에 없는 이유를 지어내지 마. 근거가 약하면 confidence를 "low"로 하고
   lines[0]에 "뚜렷한 이유가 담긴 뉴스는 확인되지 않았어요."라고 써.
6. 다른 대상이 주인공인 기사는 이 대상과 직접 연결될 때만 근거로 써.
7. source_ids에는 근거로 쓴 기사 번호만 넣어."""

RESPONSE_SCHEMA = {
    "name": "market_move_analysis", "strict": True,
    "schema": {
        "type": "object", "additionalProperties": False,
        "required": ["headline_keyword", "keywords", "lines", "confidence", "source_ids"],
        "properties": {
            "headline_keyword": {"type": "string"},
            "keywords": {"type": "array", "items": {"type": "string"}},
            "lines": {"type": "array", "items": {"type": "string"}},
            "confidence": {"type": "string", "enum": ["high", "low"]},
            "source_ids": {"type": "array", "items": {"type": "integer"}},
        },
    },
}


def direction(asset_id, quote):
    value = quote["change"] if ASSETS[asset_id].get("unit") == "%p" else quote["change_pct"]
    return "상승" if value > 0 else "하락" if value < 0 else "보합"


def build_user_message(asset_id, quotes, sectors, econ, stock_reasons, headlines, now=None):
    asset, quote = ASSETS[asset_id], quotes[asset_id]
    now = now or dt.datetime.now(dt.timezone.utc)
    stamp_now = now.astimezone(KST).strftime("%m/%d %H:%M KST") + ", 장 마감 후"
    lines = [f"대상: {asset.get('label') or asset['name']}", f"기준: {stamp_now}",
             f"오늘 움직임: {describe(asset_id, quote)} ({direction(asset_id, quote)})", ""]
    related = [r for r in asset["related"] if r in quotes]
    if related:
        lines.append("함께 본 자산:")
        lines += [f"- {ASSETS[r]['name']}: {describe(r, quotes[r])}" for r in related]
        lines.append("")
    if asset["market"] and sectors:
        dates = sorted({r.get("date") for r in sectors if r.get("date")})
        lines.append("미국 업종 등락 (정규장" + (", 기준일 " + dates[-1] if dates else "") + "):")
        for row in sectors[:8]:
            movers = ", ".join(f"{n} {c:+.2f}%" for n, c in row["movers"])
            lines.append(f"- {row['name']} {row['change_pct']:+.2f}%" + (f" (크게 움직인 종목: {movers})" if movers else ""))
        lines.append("")
    if asset["market"] and stock_reasons:
        lines.append("크게 움직인 종목과 이유:")
        lines += [f"- {n} {c:+.2f}%: {k}" for n, c, k in stock_reasons]
        lines.append("")
    if econ:
        lines.append("최근 24시간 미국 경제지표:")
        lines += ["- " + e for e in econ]
        lines.append("")
    lines.append("기사:")
    for index, row in enumerate(headlines, 1):
        stamp = row["_published"].astimezone(KST).strftime("%m-%d %H:%M")
        content = str(row.get("body") or row.get("description") or "")[:BODY_CHARS]
        lines.append(f"[{index}] ({stamp} KST) {row['title']}" + (f" / {content}" if content else ""))
    return "\n".join(lines)


def call_groq(user_message, *, api_key=None, opener=urllib.request.urlopen, sleeper=time.sleep):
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
    for attempt in range(2):
        try:
            with opener(request, timeout=60) as response:
                body = json.load(response)
            break
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt == 0:
                wait = float(exc.headers.get("retry-after") or 30) if exc.headers else 30
                sleeper(min(max(wait, 5), 90))
                continue
            raise RuntimeError("groq_http_" + str(exc.code)) from None
    choice = body["choices"][0]
    if choice.get("finish_reason") == "length":
        raise RuntimeError("groq_truncated")
    usage = body.get("usage") or {}
    return json.loads(choice["message"]["content"]), usage.get("total_tokens")


RESULT_WORD = re.compile(r"(상승|하락|급등|급락|폭등|폭락|반등)$")


def validate(result, headline_count):
    """Loose checks only: 2 lines, a keyword without result words or numbers, valid source ids."""
    problems = []
    if not isinstance(result, dict):
        return ["not_object"]
    head = re.sub(r"(으로|로)$", "", str(result.get("headline_keyword") or "").strip()).strip()
    if not head or re.search(r"\d", head) or RESULT_WORD.search(head):
        problems.append("headline_keyword")
    tags = result.get("keywords")
    if not isinstance(tags, list) or not tags or not all(isinstance(t, str) and t.strip() for t in tags):
        problems.append("keywords")
    lines = result.get("lines")
    if not isinstance(lines, list) or len(lines) != 2 or not all(isinstance(l, str) and l.strip() for l in lines):
        problems.append("lines")
    ids = result.get("source_ids") or []
    if any(type(i) is not int or not 1 <= i <= headline_count for i in ids):
        problems.append("source_ids")
    return problems


def title(asset_id, quote, cause):
    cause = re.sub(r"(으로|로)$", "", cause.strip()).strip()
    last = cause[-1] if cause else ""
    batchim = "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 not in (0, 8)
    move = (f"{abs(quote['change']):.2f}%p" if ASSETS[asset_id].get("unit") == "%p"
            else f"{abs(quote['change_pct']):.1f}%")
    return f"{cause}{'으로' if batchim else '로'} {ASSETS[asset_id]['name']} {move} {direction(asset_id, quote)}"


# --------------------------------------------------------------------- run --

def analyze(asset_id, *, now, quotes, sectors, econ, stock_reasons, groq=call_groq,
            symbol_news=tv_symbol_news, search=None, reader=None, source="naver"):
    quote = quotes.get(asset_id)
    out = {"asset": asset_id, "name": ASSETS[asset_id]["name"], "quote": quote}
    if not quote:
        return {**out, "status": "no_quote"}
    if source == "naver":
        headlines, stats = collect_naver(asset_id, now, search=search, reader=reader)
        if asset_id in TV_EXTRA:
            try:
                extra, extra_stats = collect_headlines(asset_id, now, symbol_news=symbol_news)
            except Exception as exc:
                print("[market-ai] tv_extra_error=" + type(exc).__name__, flush=True)
                extra, extra_stats = [], {"kept": 0}
            headlines = headlines + extra[:TV_EXTRA_MAX]
            stats["tv_titles"] = len(extra[:TV_EXTRA_MAX])
    else:
        headlines, stats = collect_headlines(asset_id, now, symbol_news=symbol_news, search=search)
    out["diagnostics"] = stats
    out["headlines"] = [{"title": h["title"], "source": h["source"], "body": bool(h.get("body")),
                         "published_at": h["_published"].isoformat()} for h in headlines]
    if not headlines:
        return {**out, "status": "no_news"}
    message = build_user_message(asset_id, quotes, sectors, econ, stock_reasons, headlines, now=now)
    out["user_message"] = message
    tokens = 0
    for _attempt in range(2):
        result, used = groq(message)
        tokens += used or 0
        problems = validate(result, len(headlines))
        if not problems:
            return {**out, "status": "ok", "tokens": tokens, "title": title(asset_id, quote, result["headline_keyword"]),
                    "headline_keyword": result["headline_keyword"].strip(),
                    "keywords": [t.strip().lstrip("#") for t in result["keywords"]],
                    "lines": [l.strip() for l in result["lines"]],
                    "confidence": result.get("confidence"), "source_ids": result.get("source_ids")}
        out.setdefault("problems", []).append(problems)
        message += ("\n\n응답 검증 오류: " + ", ".join(problems)
                    + "\n지정된 JSON 형식(headline_keyword 숫자·결과 표현 없음, lines 정확히 2개)에 맞춰 다시 작성해.")
    return {**out, "status": "invalid", "tokens": tokens}


def dry_run(asset_ids, *, now=None, output=DRY_OUTPUT, sleeper=time.sleep):
    now = now or dt.datetime.now(dt.timezone.utc)
    quotes = fetch_quotes(asset_ids)
    # Kept simple like the stock AI: articles + the asset's quote and related quotes only.
    # (Sector data disagreed with SOX on 12/04 and econ lines turned into filler.)
    sectors, econ, stock_reasons = [], [], []
    results = []
    for index, asset_id in enumerate(asset_ids):
        if index:
            sleeper(PACE_SECONDS)
        try:
            result = analyze(asset_id, now=now, quotes=quotes, sectors=sectors, econ=econ,
                             stock_reasons=stock_reasons)
        except Exception as exc:
            result = {"asset": asset_id, "status": "error", "error": type(exc).__name__ + ": " + str(exc)[:200]}
        print("[market-ai] %s status=%s" % (asset_id, result.get("status")), flush=True)
        results.append(result)
    payload = {"dry_run": True, "generated_at": now.isoformat(), "model": MODEL,
               "context": {"quotes": quotes, "sectors": sectors, "econ": econ, "stock_reasons": stock_reasons},
               "results": results}
    output = Path(output)
    fd, tmp = tempfile.mkstemp(dir=str(output.parent), prefix=".market-ai-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)
    os.chmod(tmp, 0o644)
    os.replace(tmp, output)
    return payload


def main():
    app_root = str(Path(__file__).resolve().parents[1])
    if app_root not in sys.path:
        sys.path.insert(0, app_root)
    if "--dry" not in sys.argv[1:]:
        print("[market-ai] only --dry is supported in this version", flush=True)
        return 2
    asset_ids = [a for a in sys.argv[1:] if a in ASSETS] or list(DEFAULT_ASSETS)
    try:
        dry_run(asset_ids)
    except Exception as exc:
        print("[market-ai] failed=" + type(exc).__name__ + ": " + str(exc)[:200], flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
