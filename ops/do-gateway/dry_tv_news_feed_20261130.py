"""Dry run (2 list requests + 1 translation of 10 titles, no upload): what the news widget would show."""
import sys, json, collections, datetime as dt
sys.path.insert(0, "/opt/gaemigtp-news/app")
import os, re, subprocess, glob
for unit in ("gaemigtp-us-macro-news.service", "gaemigtp-us-econ-calendar.service"):
    out = subprocess.run(["systemctl", "show", unit, "-p", "EnvironmentFiles", "-p", "Environment"], capture_output=True, text=True).stdout
    files = re.findall(r"(/[^ ]+) \(ignore", out)
    names = []
    for f in files:
        try:
            names += [l.split("=",1)[0] for l in open(f) if "=" in l and not l.startswith("#")]
        except OSError as e:
            names.append("unreadable:" + f)
    print("UNIT", unit, "files=", files, "keys=", sorted(set(n for n in names if "KEY" in n or "TOKEN" in n)))
    for f in files:
        try:
            for l in open(f):
                m = re.match(r"^(DEEPL_API_KEY|GOOGLE_TRANSLATE_API_KEY)=(.*)$", l.strip())
                if m and not os.environ.get(m.group(1)):
                    os.environ[m.group(1)] = m.group(2).strip()
        except OSError:
            pass
FEED_SRC = r'''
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

OBJECT_KEY = "news/stocks/us/TVNEWS.json"
PUBLISH = 300
DAILY_CHARS = 12000                      # translation budget for these titles
TRANSLATE_WINDOW = dt.timedelta(hours=6)  # never translate an old backlog

# TradingView category -> widget 분류 when no finer rule fits. 코인 news goes under ETF.
PRIORITY = ("crypto", "etf", "stock", "bond", "futures", "index", "economic", "forex")
DEFAULT = {"crypto": "ETF", "etf": "ETF", "stock": "종목", "bond": "채권", "futures": "원자재",
           "index": "지수", "economic": "시장", "forex": "시장"}
STOCK_SUBS = {"실적", "투자의견", "계약", "재무", "인수합병", "법률", "수급"}
MARKET_SUBS = {"지수", "지표", "연준", "정책", "국제", "채권", "원자재"}

KO_STOCK = [("실적", r"실적|매출|영업이익|순이익|EPS|가이던스"), ("투자의견", r"목표주가|투자의견|목표가"),
            ("인수합병", r"인수|합병|M&A|CEO|대표이사|사임|감원|구조조정"),
            ("재무", r"자사주|배당|유상증자|증자|회사채|주식\s*분할"),
            ("법률", r"소송|제소|조사|벌금|과징금|반독점|리콜|해킹"), ("수급", r"지분|내부자|대량\s*매|공매도"),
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
    if base == "종목":
        if en:
            sub = next((n for n, p in news_rules.STOCK_RULES if n in STOCK_SUBS and p.search(en)), None)
            if sub:
                return sub
        return _first(KO_STOCK, ko) or "종목"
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
'''
import types
feed = types.ModuleType("tv_news_feed"); exec(FEED_SRC, feed.__dict__)
COLLECT_SRC = r'''
"""Collect every TradingView news headline (no filtering) for review.

Every hour (called from the econ-calendar job, which runs every 5 minutes) read the news
list of each TradingView category in Korean and English: 8 categories x 2 languages = 16
requests. Headlines are merged by article id (the same Reuters story comes in both languages)
and kept for 7 days in /var/lib/gaemigtp-news/tv-news-raw.json. Nothing is filtered; the news
widget feed (titles, translated when English only) is built by backend/tv_news_feed.py.

Row: {id, provider, title_ko, title_en, published, symbols, categories, urgency, first_seen}
"""
from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.tradingviewapi.com/api/news/"
CATEGORIES = ("stock", "etf", "crypto", "economic", "bond", "futures", "forex", "index")
LANGS = ("ko", "en")
EVERY = dt.timedelta(minutes=60)
KEEP = dt.timedelta(days=7)
STATE_PATH = Path("/var/lib/gaemigtp-news/tv-news-raw.json")
KEY_PATH = Path("/var/lib/gaemigtp-news/tradingview.env")


def api_key():
    # The key file is the one the owner re-issues; it wins over an older value in the environment.
    if KEY_PATH.exists():
        for line in KEY_PATH.read_text().splitlines():
            if line.strip().startswith("TRADINGVIEW_API_KEY="):
                return line.split("=", 1)[1].strip()
    return os.environ.get("TRADINGVIEW_API_KEY", "").strip()


def fetch(category, lang, *, key=None, opener=urllib.request.urlopen):
    key = key or api_key()
    if not key:
        raise RuntimeError("tradingview_key_missing")
    url = API + category + "?" + urllib.parse.urlencode({"lang": lang})
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + key, "User-Agent": "gaemiGTP-news/1.0"})
    with opener(request, timeout=30) as response:
        data = json.load(response)
    items = (data.get("data") or {}).get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise RuntimeError("tradingview_bad_response")
    return items


def read_state(path=STATE_PATH):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_state(state, path=STATE_PATH):
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tv-news-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(state, handle, ensure_ascii=False)
    os.replace(tmp, path)


def merge(rows, items, category, lang, now):
    """Add one category list to rows (dict by id). Returns how many ids were new."""
    new = 0
    for item in items:
        nid = str(item.get("id") or "")
        title = " ".join(str(item.get("title") or "").split())
        published = item.get("published")
        if not nid or not title or not isinstance(published, (int, float)):
            continue
        row = rows.get(nid)
        if row is None:
            new += 1
            row = rows[nid] = {"id": nid, "provider": (item.get("provider") or {}).get("name") or "",
                               "title_ko": "", "title_en": "", "categories": [], "symbols": [],
                               "published": dt.datetime.fromtimestamp(published, dt.timezone.utc).isoformat(),
                               "urgency": item.get("urgency"), "first_seen": now.isoformat(),
                               "story_path": str(item.get("storyPath") or "")[:300]}
        row["title_" + lang] = row["title_" + lang] or title
        if not row.get("story_path") and item.get("storyPath"):
            row["story_path"] = str(item["storyPath"])[:300]
        if category not in row["categories"]:
            row["categories"].append(category)
        for s in item.get("relatedSymbols") or []:
            symbol = s.get("symbol") if isinstance(s, dict) else None
            if symbol and symbol not in row["symbols"]:
                row["symbols"].append(symbol)
    return new


def run(now=None, *, fetcher=fetch, state_path=STATE_PATH, force=False, publisher=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    state = read_state(state_path)
    last = state.get("fetched_at")
    if not force and last and now - dt.datetime.fromisoformat(last) < EVERY:
        return {"status": "not_due"}
    rows = {r["id"]: r for r in state.get("items", []) if isinstance(r, dict) and r.get("id")}
    day = now.date().isoformat()
    if state.get("requests_day") != day:
        state["requests_day"], state["requests"] = day, 0
    new, errors = 0, []
    for category in CATEGORIES:
        for lang in LANGS:
            state["requests"] += 1
            try:
                new += merge(rows, fetcher(category, lang), category, lang, now)
            except Exception as exc:
                errors.append("%s/%s:%s" % (category, lang, str(exc) or type(exc).__name__))
    cutoff = now - KEEP
    kept = [r for r in rows.values() if dt.datetime.fromisoformat(r["published"]) >= cutoff]
    kept.sort(key=lambda r: r["published"], reverse=True)
    state.update(items=kept, fetched_at=now.isoformat())
    # News widget: Korean / translated titles with labels (backend/tv_news_feed.py).
    try:
        if publisher is None:
            from backend.tv_news_feed import publish as publisher
        publisher(kept, state, now)
    except Exception as exc:
        print("[tv-news-collect] publish_error=%s" % (str(exc) or type(exc).__name__), flush=True)
    write_state(state, state_path)
    print("[tv-news-collect] new=%d total=%d requests_today=%d errors=%s" % (
        new, len(kept), state["requests"], ",".join(errors) or "-"), flush=True)
    return {"status": "collected", "new": new, "total": len(kept), "errors": errors}
'''
col = types.ModuleType("tv_news_collect"); exec(COLLECT_SRC, col.__dict__)
state = col.read_state()
rows = state["items"]
paths = {}
for lang in ("ko", "en"):
    for it in col.fetch("stock", lang):
        paths[str(it.get("id"))] = it.get("storyPath")
print("STORYPATH sample", list(paths.items())[:2])
have = sum(1 for r in rows if paths.get(r["id"]))
for r in rows:
    r["story_path"] = paths.get(r["id"]) or "/news/" + r["id"] + "/"
en = sorted([r for r in rows if r["title_en"] and not r["title_ko"]], key=lambda r: r["published"], reverse=True)[:10]
from backend.us_macro_news import translate
ko, prov = translate([r["title_en"] for r in en])
for r, t in zip(en, ko):
    r["title_tr"] = t
print("TRANSLATED via", prov, sum(len(r["title_en"]) for r in en), "chars")
items = [i for i in (feed.item_of(r) for r in rows) if i]
print("ITEMS", len(items), "by_category", dict(collections.Counter(i["category"] for i in items)))
for r in en:
    i = feed.item_of(r)
    print("TR | %s | %s | %s || %s | 종목=%s 이슈=%s 시장=%s" % (i["category"], i["source"], i["title"], r["title_en"][:80], i["tickers"], i["issues"], i["markets"]))
seen = collections.Counter()
for i in sorted(items, key=lambda x: x["published_at"], reverse=True):
    if seen[i["category"]] >= 3: continue
    seen[i["category"]] += 1
    print("KO | %s | %s | %s | 종목=%s 이슈=%s 시장=%s" % (i["category"], i["source"], i["title"][:70], i["tickers"], i["issues"], i["markets"]))
