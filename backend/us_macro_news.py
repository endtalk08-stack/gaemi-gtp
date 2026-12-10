"""US macro and wire RSS ingestion.

FinancialJuice breaking headlines are translated directly with Google Cloud Translation
only from 18:00 to 08:00 Asia/Seoul. Only fresh headlines published during the
current session are eligible; daytime and older backlog items are never backfilled.
Fed RSS handling remains on its existing path. White House and BEA RSS are temporarily
paused while their future AI-summary workflow is prepared. The dedicated Fed AI worker
is separate and is not changed here.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html as htmllib
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from backend import news_rules

STATE_PATH = Path("/var/lib/gaemigtp-news/us-macro-news-state.json")
OBJECT_KEY = "news/stocks/us/MACROFEED.json"
KEEP_ITEMS = 200
SUMMARY_CHARS = 600
SUMMARY_TRIES = 3
MAX_AGE = dt.timedelta(days=3)
# Wire headlines (FinancialJuice) are only worth showing while they are fresh.
WIRE_MAX_AGE = dt.timedelta(hours=6)
WIRE_MAX_TRANSLATION_LAG = dt.timedelta(minutes=15)
SEOUL_TZ = ZoneInfo("Asia/Seoul")
# Company wire headlines in these 소분류 are skipped: our own news writes them.
OWN_NEWS_CATEGORIES = ("실적", "투자의견")
REPEAT_WINDOW = dt.timedelta(hours=6)
# Our own 지표 news (backend/us_econ_calendar.py) already reports releases on its schedule;
# the wire line for the same release ("US ISM Services PMI Actual ...") is skipped.
ECON_STATE_PATH = Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json")
OWN_RELEASE_WINDOW = dt.timedelta(hours=3)
_EDITION = re.compile(r"\b(final|revised|prel(iminary)?|adv(ance)?|flash|2nd est|3rd est|mom|yoy|qoq|sa|nsa)\b", re.I)
USER_AGENT = "Mozilla/5.0 (compatible; gaemiGTP-news/1.0)"

# Celebrations, ceremonies and people news that never move markets.
SKIP = re.compile(
    r"\b(day|week|month|anniversary|first lady|melania|turkey|pardon|honoring|honors|commemorat|"
    r"memorial|remembrance|heritage|thanksgiving|christmas|holiday|icymi|condolence|birthday|"
    r"medal|ceremony|clemency|capital sentences|killers)\b", re.I)
# White House news and statements: only economic and market topics.
MARKET = re.compile(
    r"\b(tariffs?|trade|china|chinese|export|import|sanction|semiconductor|chips?|energy|oil|gas|"
    r"lng|econom\w*|inflation|prices?|jobs|employment|wages?|tax|deficit|debt|budget|treasury|"
    r"federal reserve|fed|interest rates?|dollar|crypto\w*|bitcoin|stablecoin|stocks?|market|"
    r"invest\w*|manufactur\w*|steel|alumin\w*|auto\w*|pharma\w*|drug pric\w*|artificial intelligence|"
    r"ai|deal|agreement|deregulat\w*|regulat\w*|shutdown|minerals?|rare earth)\b", re.I)

WIRE_CATEGORY = "속보"   # FinancialJuice rows; the rule label is kept as rule_category
PAUSED_RSS_SOURCES = frozenset({"백악관", "美 경제분석국"})

# (source label, widget category, feed url, rule, add a summary from the page)
# White House and BEA feeds are paused until their AI-summary workflow is ready.
# Fed entries are unchanged; FinancialJuice is translated by Google only.
FEEDS = [
    ("연준", "연준", "https://www.federalreserve.gov/feeds/press_monetary.xml", "all", True),
    ("연준", "연준", "https://www.federalreserve.gov/feeds/speeches.xml", "all", False),
    ("연준", "연준", "https://www.federalreserve.gov/feeds/testimony.xml", "all", False),
    # Every FinancialJuice headline goes to 대분류 속보 (no 소분류).
    ("FinancialJuice", WIRE_CATEGORY, "https://www.financialjuice.com/feed.ashx?xy=rss", "rules", False),
]

# Site chrome that is not part of the release text.
BOILERPLATE = re.compile(r"\.gov website|Secure \.gov|Share sensitive information|Arrows\]|seeks the video|"
                         r"cookies|JavaScript|Skip to (main )?content", re.I)
DATE = re.compile(r"(January|February|March|April|May|June|July|August|September|October|November|December)"
                  r" \d{1,2}, \d{4}\s+")


def fetch(url, timeout=20):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def clean(text):
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", text or ""))).strip()


def extract_summary(page):
    """First paragraphs of an official release, up to SUMMARY_CHARS, cut at a sentence end."""
    page = re.sub(r"(?is)<(script|style|nav|header|footer|aside)[^>]*>.*?</\1>", " ", page)
    out, size = [], 0
    for raw in re.findall(r"(?is)<p[^>]*>(.*?)</p>", page):
        text = clean(raw)
        if len(text) < 60 or BOILERPLATE.search(text):
            continue
        # "For release at 2:00 p.m. EST Share --> ... The Board ..." (Fed press releases)
        text = re.sub(r"^For release at [^>]*?(-->\s*)+", "", text).strip()
        text = re.sub(r"^For (immediate )?release[^.]*?\b(EST|EDT|ET)\b\s*", "", text).strip()
        # "Presidential Actions TITLE Proclamations November 25, 2026 As families ..." (White House)
        head = DATE.search(text[:220])
        if head and re.match(r"^(Presidential Actions|Briefings|Fact Sheets?|Articles|News|Remarks)\b", text):
            text = text[head.end():].strip()
        if len(text) < 60:
            continue
        room = SUMMARY_CHARS - size
        if room < 80:
            break
        if len(text) > room:
            cut = max(text.rfind(". ", 0, room), text.rfind("; ", 0, room))
            if cut < 60:
                break
            text = text[:cut + 1]
        out.append(text)
        size += len(text)
        if len(out) == 2:
            break
    return "\n\n".join(out)


def keep(title, rule):
    if rule == "all":
        return True
    if SKIP.search(title):
        return False
    return rule == "skip" or bool(MARKET.search(title))


# Repeated chart/table labels, not reports about actual policy decisions.
STATISTICAL_POST = re.compile(
    r"^(?:.{0,80}\b(?:interest )?rate (?:decision )?probabilit(?:y|ies)"
    r"|(?:30|60|90|120)[ -]day correlation matri(?:x|ces)"
    r"|(?:commodit(?:y|ies)|fx|forex|(?:us|u\.s\.) (?:equity )?index futures|s&?p ?500(?: (?:index )?(?:(?:top|major) )?(?:stocks?|constituents?|components?))?) implied volatilit(?:y|ies)"
    r"|(?:currency\s+strength\s+chart|통화\s*강세\s*차트)(?:\s*[:：]\s*.*)?"
    r"|.{0,60}금리\s*(?:결정\s*)?확률"
    r"|(?:30|60|90|120)일\s*상관(?:관계)?\s*행렬"
    r"|(?:원자재|fx|미국 지수 선물|s&p 500 (?:지수 내 )?주요 종목의)\s*내재\s*변동성)"
    r"[. :–—-]*$", re.I)


# FJ order-imbalance dashboard updates are not breaking news. Keep real
# reporting about trade, supply or demand imbalances.
ORDER_IMBALANCE_POST = re.compile(
    r"^(?:(?:FJ(?:['’]s)?|MOC|MO[O]|NYSE|Nasdaq|market[ -]on[ -](?:close|open)|(?:buy|sell|order))\s*[-:：]?\s*(?:(?:market|order|매수|매도|주문)\s+)?(?:imbalance[s]?|불\s*균\s*형)|(?:매수|매도|주문|장\s*마감|장\s*시작|시장\s*마감)\s*(?:주문\s*)?불\s*균\s*형|imbalance[s]?\s*[:：]|불\s*균\s*형\s*[:：])",
    re.I)


def statistical_post(row):
    if row.get("source") != "FinancialJuice":
        return False
    for key in ("title_en", "title"):
        title = news_rules.strip_title(clean(row.get(key) or ""))
        if re.search(r"\bFJ\s*Elite\b", title, re.I) or STATISTICAL_POST.fullmatch(title) or ORDER_IMBALANCE_POST.match(title):
            return True
    return False



# Exclude confirmed local wire stories before translation. Match the subject of
# the headline so cross-border company and global supply stories can still pass.
LOCAL_WIRE_SUBJECT = re.compile(
    r"^(?:(?:RBI|RBA)\s*(?=:|Governor\b|cash rate\b|repo rate\b)|"
    r"Reserve Bank of (?:India|Australia)\b|"
    r"(?:India(?:'s|n)?|Australia(?:'s|n)?)\s+(?:central bank|(?:cash rate|repo rate|CPI|GDP|PMI|"
    r"retail sales|unemployment(?: rate)?|trade balance)\b)|"
    r"Canada(?:'s)?\s+(?:PM|Prime Minister)\s+Carney\b.*\bdomestic auto industry\b)",
    re.I,
)
CROSS_BORDER_WIRE_EVENT = re.compile(
    r"\b(?:tariffs?|export controls?|sanctions?|supply agreement|contract)\b.*"
    r"\b(?:U\.?S\.?|United States|China|Japan|South Korea|EU|European Union|UK)\b|"
    r"\b(?:U\.?S\.?|United States|China|Japan|South Korea|EU|European Union|UK)\b.*"
    r"\b(?:tariffs?|export controls?|sanctions?|supply agreement|contract)\b",
    re.I,
)


def local_wire_post(row):
    if row.get("source") != "FinancialJuice":
        return False
    title = row.get("title_en") or ""
    title = re.sub(r"^\s*FinancialJuice:\s*", "", title, flags=re.I)
    title = re.sub(r"^[\W_]*(?:BREAKING\s*:\s*)?", "", title, flags=re.I)
    return bool(LOCAL_WIRE_SUBJECT.search(title) and not CROSS_BORDER_WIRE_EVENT.search(title))


def parse_feed(raw, source, category, rule, now, summary=False):
    root = ET.fromstring(raw)
    rows = []
    max_age = WIRE_MAX_AGE if rule == "rules" else MAX_AGE
    for item in root.iter("item"):
        title = clean(item.findtext("title"))
        link = (item.findtext("link") or "").strip()
        try:
            published = parsedate_to_datetime(item.findtext("pubDate") or "").astimezone(dt.timezone.utc)
        except (TypeError, ValueError):
            continue
        if not title or now - published > max_age or published > now + dt.timedelta(hours=1):
            continue
        wire_row = {"source": source, "title_en": title}
        if statistical_post(wire_row) or local_wire_post(wire_row):
            continue
        if rule == "rules":
            # The rule labels stay on the row
            # (rule_category, tickers, issues, markets, keyword) for the own news built later.
            labels = news_rules.classify(title) or {"category": "", "tickers": [], "issues": [], "markets": [], "keyword": ""}
            key = news_rules.repeat_key(title)
            title = news_rules.strip_title(title)
            if not link.startswith("https://"):
                link = "https://www.financialjuice.com/home"
            row_id = hashlib.sha1((source + ":" + title + published.isoformat()).encode()).hexdigest()[:16]
            rows.append({"id": row_id, "source": source, "category": category, "rule_category": labels["category"],
                         "title_en": title[:300], "url": link, "published_at": published.isoformat(),
                         "want_summary": False, "repeat_key": key, "tickers": labels["tickers"],
                         "issues": labels["issues"], "markets": labels["markets"], "keyword": labels["keyword"]})
            continue
        if not link.startswith("https://") or not keep(title, rule):
            continue
        rows.append({"id": hashlib.sha1(link.encode()).hexdigest()[:16], "source": source,
                     "category": category, "title_en": title[:300], "url": link,
                     "published_at": published.isoformat(), "want_summary": bool(summary),
                     "tickers": news_rules.tickers_in(title), "issues": news_rules.issues_in(title),
                     "markets": news_rules.markets_for(category, title),
                     "keyword": news_rules.keyword_for(title, category)})
    return rows


def collect(now, *, fetcher=fetch, feeds=FEEDS):
    found = []
    for source, category, url, rule, summary in feeds:
        try:
            found += parse_feed(fetcher(url), source, category, rule, now, summary)
        except Exception as exc:
            print("[us-macro-news] feed_error %s %s" % (url, type(exc).__name__), flush=True)
    return found


def translate_deepl(texts, *, api_key=None, opener=urllib.request.urlopen):
    """DeepL, English -> Korean. Returns translations in the same order."""
    api_key = (api_key or os.environ.get("DEEPL_API_KEY", "")).strip()
    if not api_key:
        raise RuntimeError("deepl_key_missing")
    host = "api-free.deepl.com" if api_key.endswith(":fx") else "api.deepl.com"
    body = urllib.parse.urlencode([("text", t) for t in texts] +
                                  [("source_lang", "EN"), ("target_lang", "KO")]).encode()
    request = urllib.request.Request(
        "https://%s/v2/translate" % host, data=body, method="POST",
        headers={"Authorization": "DeepL-Auth-Key " + api_key, "User-Agent": "gaemiGTP-news/1.0",
                 "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with opener(request, timeout=30) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        raise RuntimeError("deepl_http_%d" % exc.code) from None
    out = [str(row.get("text") or "").strip() for row in data.get("translations") or []]
    if len(out) != len(texts) or not all(out):
        raise RuntimeError("deepl_bad_response")
    return out


def translate_google(texts, *, api_key=None, opener=urllib.request.urlopen):
    """Google Cloud Translation (basic v2), English -> Korean, plain text."""
    api_key = (api_key or os.environ.get("GOOGLE_TRANSLATE_API_KEY", "")).strip()
    if not api_key:
        raise RuntimeError("google_key_missing")
    body = json.dumps({"q": list(texts), "source": "en", "target": "ko", "format": "text"}).encode()
    request = urllib.request.Request(
        "https://translation.googleapis.com/language/translate/v2", data=body, method="POST",
        headers={"X-Goog-Api-Key": api_key, "User-Agent": "gaemiGTP-news/1.0",
                 "Content-Type": "application/json"})
    try:
        with opener(request, timeout=30) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        raise RuntimeError("google_http_%d" % exc.code) from None
    out = [str(row.get("translatedText") or "").strip()
           for row in (data.get("data") or {}).get("translations") or []]
    if len(out) != len(texts) or not all(out):
        raise RuntimeError("google_bad_response")
    return out


def translate(texts, *, providers=(("deepl", translate_deepl), ("google", translate_google))):
    """Existing DeepL-first translator retained for non-wire callers (including TradingView)."""
    errors = []
    for name, provider in providers:
        try:
            return provider(texts), name
        except Exception as exc:
            errors.append(str(exc) or type(exc).__name__)
    raise RuntimeError("all_translators_failed:" + ",".join(errors))


def translate_google_only(texts):
    """FinancialJuice headlines use Google directly; never call the exhausted DeepL key."""
    return translate_google(texts), "google"


def read_state(path=STATE_PATH):
    try:
        state = json.loads(Path(path).read_text(encoding="utf-8"))
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def write_state(state, path=STATE_PATH):
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".macro-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(state, handle, ensure_ascii=False)
    os.replace(tmp, path)


def upload_json(payload, object_key, uploader=None):
    if uploader is None:
        from backend.services.r2_news_uploader import upload_file as uploader
    fd, tmp = tempfile.mkstemp(prefix="us-macro-news-", suffix=".json")
    path = Path(tmp)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False)
        if not uploader(path, object_key=object_key):
            raise RuntimeError("r2_upload_failed")
    finally:
        path.unlink(missing_ok=True)


def add_summaries(rows, fetcher=fetch):
    """Fill summary_en from the official page; a failed page is retried on later runs."""
    for row in rows:
        try:
            page = fetcher(row["url"])
            row["summary_en"] = extract_summary(page.decode("utf-8", "replace") if isinstance(page, bytes) else page)
        except Exception as exc:
            row["summary_tries"] = row.get("summary_tries", 0) + 1
            print("[us-macro-news] page_error %s %s" % (row["url"], type(exc).__name__), flush=True)


# Wire name -> calendar name, where the two sources spell an indicator differently.
_ALIASES = {"core durable goods": "durable goods orders ex transp", "durable goods": "durable goods orders",
            "continued jobless claims": "continuing jobless claims", "cpi": "inflation rate",
            "core cpi": "core inflation rate", "nonfarm payrolls": "non farm payrolls",
            "core pce price index": "core pce price index", "ppi": "ppi", "core ppi": "core ppi"}


def _release_name(text):
    name = " ".join(_EDITION.sub(" ", re.sub(r"[^A-Za-z0-9 ]", " ", text or "")).lower().split())
    return _ALIASES.get(name, name)


def own_releases(path=ECON_STATE_PATH):
    """[(normalized indicator name, release time)] from the economic calendar."""
    try:
        items = json.loads(Path(path).read_text(encoding="utf-8")).get("items") or []
    except (OSError, ValueError, AttributeError):
        return []
    out = []
    for item in items:
        if not isinstance(item, dict) or item.get("kind") or not item.get("en"):
            continue
        try:
            when = dt.datetime.fromisoformat(str(item.get("time")).replace("Z", "+00:00"))
        except ValueError:
            continue
        out.append((_release_name(item["en"]), when))
    return out


def duplicate_of_own(row, releases):
    """True for a wire 지표 release line our own 지표 news also reports."""
    if row.get("source") != "FinancialJuice" or (row.get("rule_category") or row.get("category")) != "지표":
        return False
    match = news_rules.RELEASE.search(row.get("title_en") or "")
    if not match:
        return False
    name = _release_name(match.group("name"))
    try:
        published = dt.datetime.fromisoformat(row["published_at"])
    except (KeyError, ValueError):
        return False
    return any(name == own and abs(published - when) <= OWN_RELEASE_WINDOW for own, when in releases)


def wire_translation_allowed(row, now):
    """Allow only fresh FinancialJuice headlines published inside the current 18:00-08:00 KST session."""
    if row.get("source") != "FinancialJuice":
        return True
    if now.tzinfo is None:
        now = now.replace(tzinfo=dt.timezone.utc)
    now_utc = now.astimezone(dt.timezone.utc)
    local_now = now_utc.astimezone(SEOUL_TZ)
    if not (local_now.hour >= 18 or local_now.hour < 8):
        return False
    try:
        published = dt.datetime.fromisoformat(str(row.get("published_at") or "").replace("Z", "+00:00"))
    except ValueError:
        return False
    if published.tzinfo is None:
        published = published.replace(tzinfo=dt.timezone.utc)
    published_utc = published.astimezone(dt.timezone.utc)
    session_date = local_now.date() if local_now.hour >= 18 else local_now.date() - dt.timedelta(days=1)
    session_start = dt.datetime.combine(
        session_date, dt.time(18, 0), tzinfo=SEOUL_TZ
    ).astimezone(dt.timezone.utc)
    return (session_start <= published_utc <= now_utc
            and now_utc - published_utc <= WIRE_MAX_TRANSLATION_LAG)


def run(now=None, *, collector=collect, translator=translate, wire_translator=translate_google_only,
        upload=upload_json, state_path=STATE_PATH, page_fetcher=fetch, econ_path=ECON_STATE_PATH):
    now = now or dt.datetime.now(dt.timezone.utc)
    state = read_state(state_path)
    # Legacy local budgets could block Google before its Cloud quota was checked.
    state.pop("translate_budget", None)
    items = [row for row in state.get("items") or [] if isinstance(row, dict) and row.get("id")]
    before_filter = len(items)
    items = [row for row in items if not statistical_post(row) and not local_wire_post(row)]
    removed_wire_posts = before_filter != len(items)
    known = {row["id"] for row in items}
    # An old FinancialJuice row moves to 속보 (its old 소분류 is kept as rule_category).
    for row in items:
        if row.get("source") == "FinancialJuice" and row.get("category") != WIRE_CATEGORY:
            row["rule_category"] = row.get("rule_category") or row.get("category") or ""
            row["category"] = WIRE_CATEGORY
    releases = own_releases(econ_path)
    items = [row for row in items if not duplicate_of_own(row, releases)]
    fresh, seen = [], set()
    # A burst of near-identical wire alerts: keep the first one in REPEAT_WINDOW.
    recent_keys = {row.get("repeat_key") for row in items if row.get("repeat_key")
                   and now - dt.datetime.fromisoformat(row["published_at"]) <= REPEAT_WINDOW}
    for row in sorted(collector(now), key=lambda r: r["published_at"]):
        if row.get("source") in PAUSED_RSS_SOURCES:
            continue
        if not wire_translation_allowed(row, now):
            continue
        if statistical_post(row) or local_wire_post(row):
            continue
        key = row.get("repeat_key")
        if row["id"] in known or row["id"] in seen or (key and key in recent_keys) or duplicate_of_own(row, releases):
            continue
        seen.add(row["id"])
        if key:
            recent_keys.add(key)
        fresh.append(row)
    # Published items still waiting for their summary (e.g. pages that failed, or older runs).
    pending = [row for row in items if row.get("source") not in PAUSED_RSS_SOURCES
               and row.get("want_summary", row.get("source") != "연준")
               and wire_translation_allowed(row, now)
               and "summary_en" not in row and row.get("summary_tries", 0) < SUMMARY_TRIES
               and now - dt.datetime.fromisoformat(row["published_at"]) <= MAX_AGE]
    add_summaries([row for row in fresh if row.get("want_summary")] + pending, page_fetcher)
    todo = [row for row in fresh + pending if row.get("summary_en") and not row.get("summary")]
    if not fresh and not todo and not removed_wire_posts:
        if any(row.get("summary_tries") for row in pending):
            write_state(dict(state, items=items), state_path)
        print("[us-macro-news] no_new_items", flush=True)
        return {"status": "unchanged", "new": 0}
    # FinancialJuice wire headlines are Google-only. Keep the existing translator
    # unchanged for Fed and any other non-wire callers.
    fresh = [r for r in fresh if r.get("source") != "FinancialJuice"] + sorted(
        [r for r in fresh if r.get("source") == "FinancialJuice"], key=lambda r: r["published_at"], reverse=True)
    wire_fresh = [row for row in fresh if row.get("source") == "FinancialJuice"]
    other_fresh = [row for row in fresh if row.get("source") != "FinancialJuice"]
    wire_texts = [row["title_en"] for row in wire_fresh]
    other_texts = [row["title_en"] for row in other_fresh] + [row["summary_en"] for row in todo]
    wire_korean, other_korean = [], []
    wire_provider = provider = "none"
    wire_ok = not wire_texts
    other_ok = not other_texts
    errors = []

    if other_texts:
        try:
            other_korean, provider = translator(other_texts)
            other_ok = True
        except Exception as exc:
            errors.append("other=" + (str(exc) or type(exc).__name__))
            # Existing pending summaries will be fetched again on the next run.
            for row in todo:
                row.pop("summary_en", None)

    if wire_texts:
        try:
            wire_korean, wire_provider = wire_translator(wire_texts)
            wire_ok = True
        except Exception as exc:
            errors.append("google=" + (str(exc) or type(exc).__name__))

    if errors:
        print("[us-macro-news] translate_partial_error=" + ";".join(errors), flush=True)
    has_successful_translation = (other_ok and bool(other_texts)) or (wire_ok and bool(wire_texts))
    if not has_successful_translation and not removed_wire_posts:
        if any(row.get("summary_tries") for row in pending):
            write_state(dict(state, items=items), state_path)
        return {"status": "translate_failed", "new": 0}

    if other_ok:
        for row, text in zip(other_fresh, other_korean[:len(other_fresh)]):
            row["title"] = text[:200]
        for row, text in zip(todo, other_korean[len(other_fresh):]):
            # Official release summaries keep the translation as it is (no 해요체).
            row["summary"] = text[:900]
    if wire_ok:
        for row, text in zip(wire_fresh, wire_korean):
            row["title"] = text[:200]

    published_fresh = (other_fresh if other_ok else []) + (wire_fresh if wire_ok else [])
    items = sorted(items + published_fresh, key=lambda r: r["published_at"], reverse=True)[:KEEP_ITEMS]
    upload({"ok": True, "generated_at": now.isoformat(), "items": items}, OBJECT_KEY)
    state["items"] = items
    write_state(state, state_path)
    translated_texts = (other_texts if other_ok else []) + (wire_texts if wire_ok else [])
    print("[us-macro-news] published new=%d summaries=%d total=%d chars=%d translator=%s wire_translator=%s" % (
        len(published_fresh), len(todo) if other_ok else 0, len(items),
        sum(len(t) for t in translated_texts), provider, wire_provider), flush=True)
    return {"status": "published", "new": len(published_fresh)}


def main():
    app_root = str(Path(__file__).resolve().parents[1])
    if app_root not in sys.path:
        sys.path.insert(0, app_root)
    try:
        run()
    except Exception as exc:
        print("[us-macro-news] failed=" + type(exc).__name__, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
