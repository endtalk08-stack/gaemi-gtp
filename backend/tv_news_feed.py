"""TradingView headlines for the news widget: Korean title, 분류, 관련 종목/이슈/시장, source link.

Built from the rows tv_news_collect.py keeps. Korean headlines are used as they are; English-only
headlines are translated (DeepL, then Google) newest first within a daily character budget, and
an English row is published only once it has a Korean title. Titles only (no summary), so they
show as 속보. The source name is kept for the detail view; the list shows time and title only.
Output: R2 news/stocks/us/TVNEWS.json, read by functions/news/macro/us.js with the other feeds.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re

from backend import news_rules
from backend.us_alpaca_public_export import FLOW_EVENT, OWNERSHIP_DISCLOSURE, financial_flow

OBJECT_KEY = "news/stocks/us/TVNEWS.json"
PUBLISH = 300
DAILY_CHARS = 15000                      # translation budget for these titles
TRANSLATE_WINDOW = dt.timedelta(hours=6)  # never translate an old backlog

# TradingView category -> widget 분류 when no finer rule fits. 코인 news goes under ETF.
PRIORITY = ("crypto", "etf", "futures", "bond", "index", "stock", "economic", "forex")
DEFAULT = {"crypto": "ETF", "etf": "ETF", "stock": "종목", "bond": "채권", "futures": "원자재",
           "index": "지수", "economic": "시장", "forex": "시장"}
STOCK_SUBS = {"실적", "투자의견", "계약", "재무", "인수합병", "법률", "수급", "경영"}
MARKET_SUBS = {"지수", "지표", "연준", "정책", "국제", "채권", "원자재"}

KO_STOCK = [("실적", r"실적|매출|영업이익|순이익|EPS|가이던스"), ("투자의견", r"목표주가|투자의견|목표가"),
            ("인수합병", r"인수|합병|M&A|선임|사임|사퇴|감원|구조조정"),
            ("재무", r"자사주|배당|유상증자|증자|회사채|주식\s*분할"),
            ("법률", r"소송|제소|조사|벌금|과징금|반독점|리콜|해킹"), ("수급", FLOW_EVENT.pattern), ("경영", OWNERSHIP_DISCLOSURE.pattern),
            ("계약", r"계약|수주|제휴|협력|공급")]
KO_MARKET = [("연준", r"연준|FOMC|파월|기준금리|금리\s*(인하|인상|동결)"),
             ("지표", r"물가|CPI|PCE|고용|실업|GDP|성장률|소매판매|PMI|무역\s*(수지|적자)"),
             ("정책", r"관세|트럼프|백악관|제재|수출\s*통제|의회|셧다운"),
             ("국제", r"이란|이스라엘|러시아|우크라이나|중동|후티|호르무즈|북한|대만|가자")]
KO_ISSUES = [(r"관세", "#관세"), (r"수출\s*통제", "#수출통제"), (r"제재", "#제재"), (r"이란", "#이란"),
             (r"이스라엘", "#이스라엘"), (r"러시아|푸틴", "#러시아"), (r"우크라이나", "#우크라이나"), (r"중국", "#중국"),
             (r"유가|원유|OPEC", "#유가"), (r"금리|연준|FOMC", "#금리"), (r"물가|인플레", "#물가"), (r"고용|실업", "#고용"),
             (r"AI|인공지능", "#AI"), (r"반도체|칩", "#반도체"), (r"비트코인|가상자산|암호화폐|코인|이더리움", "#가상자산"),
             (r"실적", "#실적"), (r"\bETF\b", "#ETF")]
KO_MARKETS = [(r"유가|원유|WTI|브렌트", "WTI 유가"), (r"금값|금\s*가격|금\s*선물", "금"), (r"천연가스", "천연가스"),
              (r"비트코인|가상자산|암호화폐", "비트코인"), (r"국채|채권\s*금리|국채\s*금리", "미 국채"),
              (r"달러\s*(강세|약세|가치|인덱스|지수)|달러화|환율|원[/·]달러", "달러"), (r"반도체", "필라델피아 반도체"), (r"나스닥", "나스닥100"), (r"S&P", "S&P500")]
SYMBOL_MARKETS = {"TVC:US10Y": "미 국채", "TVC:US02Y": "미 국채", "TVC:US30Y": "미 국채", "CBOT:ZB1!": "미 국채",
                  "CBOT:ZN1!": "미 국채", "NYMEX:CL1!": "WTI 유가", "ICEEUR:BRN1!": "WTI 유가", "TVC:USOIL": "WTI 유가",
                  "TVC:UKOIL": "WTI 유가", "COMEX:GC1!": "금", "TVC:GOLD": "금", "OANDA:XAUUSD": "금",
                  "NYMEX:NG1!": "천연가스", "TVC:IXIC": "나스닥100", "NASDAQ:NDX": "나스닥100", "NASDAQ:QQQ": "나스닥100",
                  "SP:SPX": "S&P500", "AMEX:SPY": "S&P500", "TVC:DXY": "달러", "NASDAQ:SOX": "필라델피아 반도체"}
US_EXCHANGES = ("NYSE", "NASDAQ", "AMEX")


def _first(rules, text):
    return next((name for name, pattern in rules if re.search(pattern, text, re.I)), None)


def category_of(row):
    cats = [c for c in PRIORITY if c in row.get("categories", [])]
    base = DEFAULT[cats[0]] if cats else "시장"
    en, ko = row.get("title_en", ""), row.get("title_ko", "")
    if financial_flow(en or ko):
        return "수급"
    if base == "종목":
        if en:
            sub = next((n for n, p in news_rules.STOCK_RULES if n in STOCK_SUBS and p.search(en) and (n != "수급" or financial_flow(en))), None)
            if sub:
                return sub
        return next((name for name, pattern in KO_STOCK if re.search(pattern,ko,re.I) and (name != "수급" or financial_flow(ko))),"종목")
    if base == "시장":
        if en:
            sub = next((n for n, p in news_rules.MARKET_RULES if n in MARKET_SUBS and p.search(en)), None)
            if sub:
                return sub
        return _first(KO_MARKET, ko) or "시장"
    return base


def tickers_of(row):
    out = []
    for symbol in row.get("symbols", []):
        exchange, _, ticker = symbol.partition(":")
        if exchange in US_EXCHANGES and ticker and ticker not in out:
            out.append(ticker)
    return out[:3]


def markets_of(row, category, title_ko):
    out = []
    for symbol in row.get("symbols", []):
        name = SYMBOL_MARKETS.get(symbol) or ("비트코인" if "BTC" in symbol.split(":")[-1] else None)
        if name and name not in out:
            out.append(name)
    if row.get("title_en"):
        for name in news_rules.markets_for(category, row["title_en"]):
            if name not in out:
                out.append(name)
    for pattern, name in KO_MARKETS:
        if name not in out and re.search(pattern, title_ko):
            out.append(name)
    return out[:3]


def issues_of(row, title_ko):
    out = news_rules.issues_in(row["title_en"]) if row.get("title_en") else []
    for pattern, tag in KO_ISSUES:
        if tag not in out and re.search(pattern, title_ko):
            out.append(tag)
    return out[:3]


def link_of(row):
    path = row.get("story_path") or ""
    if not path.startswith("/"):
        return ""
    host = "https://kr.tradingview.com" if row.get("title_ko") and not row.get("title_en") else "https://www.tradingview.com"
    return host + path


def item_of(row):
    title = row.get("title_ko") or row.get("title_tr") or ""
    url = link_of(row)
    if not title or not url:
        return None
    category = category_of(row)
    return {"id": hashlib.sha1(("tv:" + row["id"]).encode()).hexdigest()[:16], "source": row.get("provider") or "TradingView",
            "category": category, "title": title[:200], "title_en": (row.get("title_en") or "")[:300], "summary": "",
            "url": url, "published_at": row["published"], "tickers": tickers_of(row),
            "issues": issues_of(row, title), "markets": markets_of(row, category, title), "keyword": ""}


def translate_new(rows, state, now, translator):
    """Give English-only rows a Korean title, newest first, within today's budget."""
    day = now.date().isoformat()
    if state.get("tr_day") != day:
        state["tr_day"], state["tr_chars"] = day, 0
    todo = [r for r in rows if r.get("title_en") and not r.get("title_ko") and not r.get("title_tr")
            and not r.get("tr_skip") and now - dt.datetime.fromisoformat(r["published"]) <= TRANSLATE_WINDOW]
    todo.sort(key=lambda r: r["published"], reverse=True)
    chosen, spend = [], 0
    for row in todo:
        if state["tr_chars"] + spend + len(row["title_en"]) > DAILY_CHARS:
            break
        chosen.append(row)
        spend += len(row["title_en"])
    if not chosen:
        return 0
    korean, _provider = translator([r["title_en"] for r in chosen])
    for row, text in zip(chosen, korean):
        row["title_tr"] = " ".join(str(text).split())
    state["tr_chars"] += spend
    return len(chosen)


def publish(rows, state, now, *, translator=None, upload=None):
    if translator is None:
        from backend.us_macro_news import translate as translator
    if upload is None:
        from backend.us_macro_news import upload_json as upload
    done = 0
    try:
        done = translate_new(rows, state, now, translator)
    except Exception as exc:
        print("[tv-news-feed] translate_error=%s" % (str(exc) or type(exc).__name__), flush=True)
    items = [i for i in (item_of(r) for r in rows) if i]
    items.sort(key=lambda i: i["published_at"], reverse=True)
    upload({"ok": True, "generated_at": now.isoformat(), "items": items[:PUBLISH]}, OBJECT_KEY)
    print("[tv-news-feed] translated=%d published=%d chars_today=%d" % (done, min(len(items), PUBLISH), state.get("tr_chars", 0)), flush=True)
