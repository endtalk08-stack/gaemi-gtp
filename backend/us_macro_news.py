"""US macro and wire RSS ingestion.

FinancialJuice headlines are processed all day only when published within 15 minutes.
Gemini translates the full title and creates a separate concise headline keyword;
Google Cloud Translation is the fallback when Gemini is unavailable or capped.
Existing feed filters, deduplication, Fed RSS, and the separate Fed AI worker are preserved.
White House and BEA RSS remain paused.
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
GEMINI_RESET_TZ = ZoneInfo("America/Los_Angeles")
GEMINI_MODEL = "gemini-3.1-flash-lite"
GEMINI_DAILY_REQUEST_LIMIT = 500
# Local safety cap requested by the operator; Google has separate RPM/TPM/RPD quotas.
GEMINI_DAILY_TOKEN_LIMIT = 150_000
GEMINI_RPM_LIMIT = 15
GEMINI_TPM_LIMIT = 250_000
GEMINI_BATCH_SIZE = 10
GEMINI_MAX_OUTPUT_TOKENS = 2048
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
# Fed entries are unchanged; FinancialJuice uses Gemini with Google translation fallback.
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
    """Google Cloud Translation fallback for FinancialJuice; never call DeepL here."""
    return translate_google(texts), "google"


class GeminiAPIError(RuntimeError):
    def __init__(self, status, detail=""):
        self.status = int(status)
        self.detail = str(detail or "")
        super().__init__("gemini_http_%d" % self.status)


def gemini_quota_day(now):
    """Google quota day: midnight America/Los_Angeles (17:00 KST winter, 16:00 summer)."""
    if now.tzinfo is None:
        now = now.replace(tzinfo=dt.timezone.utc)
    return now.astimezone(GEMINI_RESET_TZ).date().isoformat()


def _gemini_quota(state, now):
    day = gemini_quota_day(now)
    quota = state.get("gemini_quota")
    if not isinstance(quota, dict) or quota.get("day") != day:
        quota = {
            "day": day, "requests": 0, "tokens": 0,
            "request_times": [], "token_events": [],
            "disabled": False, "disabled_reason": "",
        }
    quota["requests"] = max(0, int(quota.get("requests") or 0))
    quota["tokens"] = max(0, int(quota.get("tokens") or 0))
    quota["request_times"] = list(quota.get("request_times") or [])
    quota["token_events"] = list(quota.get("token_events") or [])
    state["gemini_quota"] = quota
    return quota


def _estimate_gemini_tokens(text):
    # Conservative multilingual preflight estimate, including the short shared prompt.
    return max(1, (len(str(text)) * 3 + 1) // 2)


def _reserve_gemini_request(state, now, prompt, state_path):
    quota = _gemini_quota(state, now)
    if quota.get("disabled"):
        return None, quota.get("disabled_reason") or "daily_paused"
    if quota["requests"] >= GEMINI_DAILY_REQUEST_LIMIT:
        quota["disabled"] = True
        quota["disabled_reason"] = "daily_requests"
        write_state(state, state_path)
        return None, "daily_requests"

    now_ts = now.timestamp()
    quota["request_times"] = [
        float(value) for value in quota["request_times"]
        if 0 <= now_ts - float(value) < 60
    ]
    quota["token_events"] = [
        event for event in quota["token_events"]
        if isinstance(event, dict) and 0 <= now_ts - float(event.get("at") or 0) < 60
    ]
    estimated_input = _estimate_gemini_tokens(prompt)
    estimated_total = estimated_input + GEMINI_MAX_OUTPUT_TOKENS
    if quota["tokens"] + estimated_total > GEMINI_DAILY_TOKEN_LIMIT:
        quota["disabled"] = True
        quota["disabled_reason"] = "daily_tokens"
        write_state(state, state_path)
        return None, "daily_tokens"
    if len(quota["request_times"]) >= GEMINI_RPM_LIMIT:
        return None, "rpm"
    used_input = sum(max(0, int(event.get("input_tokens") or 0)) for event in quota["token_events"])
    if used_input + estimated_input > GEMINI_TPM_LIMIT:
        return None, "tpm"

    # Count attempts before dispatch; a timeout must not allow unlimited retries.
    quota["requests"] += 1
    quota["tokens"] += estimated_total
    quota["request_times"].append(now_ts)
    quota["token_events"].append({
        "at": now_ts, "input_tokens": estimated_input, "total_tokens": estimated_total,
    })
    write_state(state, state_path)
    return (now_ts, estimated_input, estimated_total), ""


def _record_gemini_usage(state, request_time, actual_input, actual_total, state_path):
    quota = state.get("gemini_quota") or {}
    event = next((item for item in reversed(quota.get("token_events") or [])
                  if float(item.get("at") or 0) == float(request_time)), None)
    if event is not None:
        reserved_total = max(0, int(event.get("total_tokens") or 0))
        quota["tokens"] = max(0, int(quota.get("tokens") or 0) + int(actual_total) - reserved_total)
        event["input_tokens"] = max(0, int(actual_input))
        event["total_tokens"] = max(0, int(actual_total))
    else:
        quota["tokens"] = max(0, int(quota.get("tokens") or 0) + int(actual_total))
    if quota["tokens"] >= GEMINI_DAILY_TOKEN_LIMIT:
        quota["disabled"] = True
        quota["disabled_reason"] = "daily_tokens"
    write_state(state, state_path)


def _pause_gemini_for_day(state, now, reason, state_path):
    quota = _gemini_quota(state, now)
    quota["disabled"] = True
    quota["disabled_reason"] = str(reason or "api_unavailable")
    write_state(state, state_path)


def _gemini_generate(prompt, *, api_key, opener=urllib.request.urlopen):
    url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % GEMINI_MODEL
    body = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0,
            "maxOutputTokens": GEMINI_MAX_OUTPUT_TOKENS,
            "responseMimeType": "application/json",
        },
    }, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url, data=body, method="POST",
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json",
                 "User-Agent": "gaemiGTP-news/1.0"},
    )
    try:
        with opener(request, timeout=30) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read(1200).decode("utf-8", "replace")
        except Exception:
            pass
        raise GeminiAPIError(exc.code, detail) from None
    candidates = data.get("candidates") or []
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
    output = "\n".join(str(part.get("text") or "") for part in parts if part.get("text"))
    if not output.strip():
        raise RuntimeError("gemini_empty_response")
    usage = data.get("usageMetadata") or {}
    prompt_tokens = int(usage.get("promptTokenCount") or 0)
    total_tokens = int(usage.get("totalTokenCount") or (
        prompt_tokens + int(usage.get("candidatesTokenCount") or 0)
        + int(usage.get("thoughtsTokenCount") or 0)
    ))
    return output.strip(), prompt_tokens, total_tokens


def _parse_gemini_wire_output(output, expected_ids):
    parsed = json.loads(str(output or "").strip())
    entries = parsed.get("items") if isinstance(parsed, dict) else parsed
    if not isinstance(entries, list):
        raise RuntimeError("gemini_json_items_missing")
    result = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        row_id = str(entry.get("id") or "").strip()
        title = clean(entry.get("title") or "")
        keyword = clean(entry.get("headline_keyword") or "").lstrip("#").strip()
        if row_id in expected_ids and title and keyword and row_id not in result:
            result[row_id] = {"title": title[:200], "headline_keyword": keyword[:60]}
    if set(result) != set(expected_ids):
        raise RuntimeError("gemini_incomplete_batch")
    return result


def _google_wire_fallback(rows, fallback_translator):
    texts = [row["title_en"] for row in rows]
    translations, provider = fallback_translator(texts)
    if len(translations) != len(rows) or not all(str(value or "").strip() for value in translations):
        raise RuntimeError("google_fallback_bad_response")
    return {
        row["id"]: {
            "title": str(translation).strip()[:200],
            "headline_keyword": "",
            "provider": provider,
        }
        for row, translation in zip(rows, translations)
    }, provider


def translate_gemini_wire(rows, *, state, now, state_path=STATE_PATH,
                          fallback_translator=translate_google_only, api_key=None,
                          opener=urllib.request.urlopen):
    """Faithfully translate each title and separately create one concise headline-style keyword."""
    api_key = (api_key or os.environ.get("GEMINI_API_KEY", "")).strip()
    if not api_key:
        return _google_wire_fallback(rows, fallback_translator)

    results, providers = {}, []
    for offset in range(0, len(rows), GEMINI_BATCH_SIZE):
        batch = rows[offset:offset + GEMINI_BATCH_SIZE]
        input_items = [{"id": row["id"], "title": row["title_en"]} for row in batch]
        prompt = (
            "각 영어 제목을 한국 경제 뉴스 기사체로 충실히 번역해. 제목은 요약하거나 줄이지 말고 "
            "원문의 사실·발언자·수치·단위를 보존해. 별도 headline_keyword는 핵심 사건을 한눈에 알 수 있는 "
            "짧은 헤드라인형 문구(대략 12~32자) 하나로 만들어. 지표는 지표명과 국가·만기를 살리고, "
            "실제·예상·이전 수치의 의미를 혼동하지 말며 근거 없는 상승·하락이나 원인을 만들지 마. "
            "해시태그·설명은 금지. 아래 id를 유지한 JSON만 반환해: "
            "{\"items\":[{\"id\":\"...\",\"title\":\"번역 제목\",\"headline_keyword\":\"짧은 헤드라인\"}]}. "
            "입력=" + json.dumps({"items": input_items}, ensure_ascii=False, separators=(",", ":"))
        )
        reservation, blocked_reason = _reserve_gemini_request(state, now, prompt, state_path)
        if reservation is None:
            fallback_rows, provider = _google_wire_fallback(batch, fallback_translator)
            results.update(fallback_rows)
            providers.append(provider)
            print("[us-macro-news] gemini_fallback reason=%s" % blocked_reason, flush=True)
            continue

        request_time, estimated_input, estimated_total = reservation
        try:
            output, actual_input, actual_total = _gemini_generate(
                prompt, api_key=api_key, opener=opener
            )
            _record_gemini_usage(
                state, request_time,
                actual_input or estimated_input,
                actual_total or estimated_total,
                state_path,
            )
            parsed = _parse_gemini_wire_output(output, {row["id"] for row in batch})
            for row in batch:
                generated = parsed[row["id"]]
                results[row["id"]] = {
                    "title": generated["title"],
                    "headline_keyword": generated["headline_keyword"],
                    "provider": "gemini",
                }
            providers.append("gemini")
        except GeminiAPIError as exc:
            if exc.status in (401, 403, 404, 429):
                _pause_gemini_for_day(state, now, "http_%d" % exc.status, state_path)
            fallback_rows, provider = _google_wire_fallback(batch, fallback_translator)
            results.update(fallback_rows)
            providers.append(provider)
            print("[us-macro-news] gemini_fallback reason=http_%d" % exc.status, flush=True)
        except Exception as exc:
            fallback_rows, provider = _google_wire_fallback(batch, fallback_translator)
            results.update(fallback_rows)
            providers.append(provider)
            print("[us-macro-news] gemini_fallback reason=%s" % type(exc).__name__, flush=True)

    return results, "+".join(dict.fromkeys(providers)) if providers else "google"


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
    """Allow FinancialJuice headlines at any hour only if published within the last 15 minutes."""
    if row.get("source") != "FinancialJuice":
        return True
    if now.tzinfo is None:
        now = now.replace(tzinfo=dt.timezone.utc)
    now_utc = now.astimezone(dt.timezone.utc)
    try:
        published = dt.datetime.fromisoformat(str(row.get("published_at") or "").replace("Z", "+00:00"))
    except ValueError:
        return False
    if published.tzinfo is None:
        published = published.replace(tzinfo=dt.timezone.utc)
    published_utc = published.astimezone(dt.timezone.utc)
    return published_utc <= now_utc and now_utc - published_utc <= WIRE_MAX_TRANSLATION_LAG


def run(now=None, *, collector=collect, translator=translate, wire_translator=translate_google_only,
        gemini_translator=None, upload=upload_json, state_path=STATE_PATH,
        page_fetcher=fetch, econ_path=ECON_STATE_PATH):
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

    wire_gemini_results = None
    if wire_texts:
        try:
            if gemini_translator is not None:
                wire_gemini_results, wire_provider = gemini_translator(
                    wire_fresh, state=state, now=now, state_path=state_path,
                    fallback_translator=wire_translator
                )
                if not isinstance(wire_gemini_results, dict) or any(
                    row["id"] not in wire_gemini_results
                    or not wire_gemini_results[row["id"]].get("title")
                    for row in wire_fresh
                ):
                    raise RuntimeError("gemini_wire_result_missing")
            else:
                wire_korean, wire_provider = wire_translator(wire_texts)
            wire_ok = True
        except Exception as exc:
            errors.append("wire=" + (str(exc) or type(exc).__name__))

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
        if wire_gemini_results is not None:
            for row in wire_fresh:
                generated = wire_gemini_results[row["id"]]
                row["title"] = str(generated["title"]).strip()[:200]
                headline_keyword = clean(generated.get("headline_keyword") or "")
                if headline_keyword:
                    row["headline_keyword"] = headline_keyword[:60]
                    row["headline_keyword_generated_at"] = now.isoformat()
                else:
                    row.pop("headline_keyword", None)
                    row.pop("headline_keyword_generated_at", None)
                row["translation_provider"] = generated.get("provider") or wire_provider
        else:
            for row, text in zip(wire_fresh, wire_korean):
                row["title"] = text[:200]
                row["translation_provider"] = wire_provider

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
        run(gemini_translator=translate_gemini_wire)
    except Exception as exc:
        print("[us-macro-news] failed=" + type(exc).__name__, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
