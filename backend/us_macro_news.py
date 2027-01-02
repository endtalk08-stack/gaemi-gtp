"""US macro and wire RSS ingestion.

FinancialJuice headlines are processed all day only when published within 15 minutes.
Gemini translates up to ten available wire titles per request and generates their
headline keywords. Google Cloud Translation handles titles missing a Gemini result.
Legacy Fed and BEA translated RSS are retired; the independent Fed AI workflow is unchanged.
White House RSS remains paused until its AI-summary workflow is ready.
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
import unicodedata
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
# Operator-retracted FinancialJuice mistranslations (exact article IDs only).
RETRACTED_WIRE_IDS = frozenset({"a6761042e74abc09", "1d1c9d5464588e20"})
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
RETIRED_RSS_SOURCES = frozenset({"연준", "美 경제분석국"})
PAUSED_RSS_SOURCES = RETIRED_RSS_SOURCES | {"백악관"}

# (source label, widget category, feed url, rule, add a summary from the page)
# Only the FinancialJuice translated wire remains active here.
# The independent Fed AI engine owns Fed official news.
FEEDS = [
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
    r"|.*\b(?:top|major)\s+stocks?\s+implied volatilit(?:y|ies)\b.*"
    r"|.*\boptions?\s+expir\w*\b.*|.*옵션\s*만기.*"
    r"|CFTC\s+(?:weekly\s+)?positions\b.*"
    r"|CFTC\s+position(?:ing)?\s+report\b.*"
    r"|CFTC\s+(?:commitments? of traders|traders in financial futures|COT report)\b.*"
    r"|(?:CFTC\s+)?commitments? of traders\b.*|(?:CFTC\s+)?COT report\b.*"
    r"|CFTC\s+(?:주간\s*)?(?:투기적\s*)?포지션(?:\s*(?:보고|현황|데이터|리포트))?.*"
    r"|(?:currency\s+strength\s+chart|통화\s*강세\s*차트)(?:\s*[:：]\s*.*)?"
    r"|.{0,60}금리\s*(?:결정\s*)?확률"
    r"|(?:30|60|90|120)일\s*상관(?:관계)?\s*행렬"
    r"|(?:원자재|fx|미국 지수 선물|s&p 500 (?:지수 내 )?주요 종목의)\s*내재\s*변동성"
    r"|.*(?:s&p ?500\s*)?(?:주요|대표)\s*종목(?:들)?(?:의)?\s*내재\s*변동성.*)"
    r"[. :–—-]*$", re.I)


# FJ order-imbalance dashboard updates are not breaking news. Keep real
# reporting about trade, supply or demand imbalances.
ORDER_IMBALANCE_POST = re.compile(
    r"^(?:(?:FJ(?:['’]s)?|MOC|MO[O]|NYSE|Nasdaq|market[ -]on[ -](?:close|open)|(?:buy|sell|order))\s*[-:：]?\s*(?:(?:market|order|매수|매도|주문)\s+)?(?:imbalance[s]?|불\s*균\s*형)|(?:매수|매도|주문|장\s*마감|장\s*시작|시장\s*마감)\s*(?:주문\s*)?불\s*균\s*형|imbalance[s]?\s*[:：]|불\s*균\s*형\s*[:：])",
    re.I)


# Structured economic-data releases are noise in the translated breaking-news feed.
# Apply across every country; preserve commentary, policy statements and market reaction stories.
WIRE_INDICATOR_TERMS = re.compile(
    r"\b(?:consumer price(?:s)?(?: index)?|cpi|hicp|producer price(?:s)?(?: index)?|ppi|pce|gdp|pmi|ism|"
    r"inflation|retail sales|trade balance|balance of trade|exports?|imports?|industrial production|industrial output|"
    r"manufacturing production|factory orders|durable goods|jobless claims|unemployment(?: rate)?|payrolls?|"
    r"employment (?:change|rate)|wage growth|average earnings|hourly earnings|average weekly earnings|"
    r"labor force|labour force|job openings|vacancies|adp|jolts|challenger layoffs|"
    r"consumer confidence|consumer sentiment|business confidence|economic sentiment|"
    r"housing starts|building permits|home sales|house prices?|house price index|current account|"
    r"budget balance|fiscal balance|budget deficit|government borrowing|public sector net borrowing|"
    r"interest rates?|policy rates?|cash rates?|repo rates?|bank rates?|refinancing rates?|deposit rates?|lending rates?|"
    r"bid[- ]to[- ]cover|bond yields?|gilt yields?|treasury yields?|auction yields?|government bond yields?|"
    r"retail price index|rpi|industrial orders|capacity utilization|capacity utilisation|"
    r"business inventories|wholesale inventories|vehicle sales|auto sales|car sales|"
    r"construction output|construction pmi|services pmi|manufacturing pmi|purchasing managers(?:'|’) index|"
    r"zew|ifo|gfk|sentix|empire state|philadelphia fed|philly fed|chicago pmi|"
    r"effective fed funds rate|secured overnight financing rate|sofr|sonia|euribor|tonar|wasde|usda|crop production|crop yield|crop progress|grain stocks|cotton stocks|cotton exports?|soybean stocks|corn stocks|wheat stocks|export sales|cattle on feed|livestock inventories|milk production|coffee stocks|sugar stocks|palm oil stocks|crude oil inventories|crude oil stocks|oil inventories|oil stockpiles|gasoline inventories|distillate inventories|refinery utilization|refinery utilisation|natural gas storage|natural gas inventories|eia petroleum status|api crude oil|money supply|credit growth|bank lending|loan growth|mortgage approvals|new loans|total social financing|foreign exchange reserves|foreign reserves|fx reserves|official reserves|bond issuance|bond auction|gilt auction|treasury auction|debt auction|auction result|average yield)\b|"
    r"소비자물가(?:지수)?|생산자물가(?:지수)?|국내총생산|경제성장률|구매관리자지수|실업수당|실업률|비농업고용|고용지표|고용변화|"
    r"평균임금|시간당임금|임금상승률|소매판매|무역수지|수출|수입|산업생산|공장주문|내구재|소비자신뢰|소비자심리|"
    r"기업신뢰|경기심리|주택착공|건축허가|주택판매|경상수지|재정수지|재정적자|기준금리|정책금리|현금금리|레포금리|"
    r"국채입찰|국채수익률|국채금리|낙찰금리|입찰수요|채권수익률|산업주문|설비가동률|자동차판매|건설생산|농작물 생산|작물 생산|작황|곡물 재고|면화 재고|대두 재고|옥수수 재고|밀 재고|수출 판매|가축 사육|우유 생산|커피 재고|설탕 재고|팜유 재고|원유 재고|휘발유 재고|정제 가동률|천연가스 저장|천연가스 재고|통화량|신규 대출|외환보유액|채권 발행|국채 입찰|평균 낙찰 금리|낙찰 수익률",
    re.I,
)
WIRE_RELEASE_NUMBER = re.compile(r"[-+]?\d[\d,]*(?:\.\d+)?\s*(?:%|[kmb]|bn|mn|billion|million|thousand)?", re.I)
WIRE_RELEASE_ACTUAL = re.compile(r"\bactual(?:\s+(?:value|result))?\b|실제(?:치)?|발표치|확정치", re.I)
WIRE_RELEASE_COMPARISON = re.compile(
    r"\b(?:vs|versus)\.?\s*.{0,100}\b(?:forecast|previous|prior|expected|consensus)\b|"
    r"\b(?:forecast|previous|prior|expected|consensus)\b.{0,100}\b(?:vs|versus)\.?\s*|"
    r"\b(?:vs|versus)\.?\s*.{0,50}[-+]?\d|(?:예상치|이전치|직전치|예상|이전)\s*[:：]?\s*[-+]?\d",
    re.I,
)
WIRE_RELEASE_PERIOD = re.compile(
    r"\b(?:yoy|mom|qoq|y/y|m/m|q/q|year[- ]on[- ]year|month[- ]on[- ]month|quarter[- ]on[- ]quarter)\b|"
    r"전년비|전월비|전분기비|전년동기|전월대비|전분기대비", re.I,
)
WIRE_RELEASE_EDITION = re.compile(
    r"\b(?:final|flash|preliminary|prelim|advance|seasonally adjusted)\b|최종|잠정|예비|속보치", re.I,
)
WIRE_AUCTION_RELEASE = re.compile(
    r"\b(?:bond|gilt|treasury|debt)\b.{0,40}\b(?:auction|issuance)\b|"
    r"\b(?:issue|issues|issued)\b.{0,40}\b(?:bond|gilt|treasury|debt)\b|"
    r"\b(?:average yield|auction result|bid[- ]to[- ]cover)\b|(?:채권|국채).{0,30}(?:입찰|발행|낙찰)|(?:평균 낙찰 금리|낙찰 수익률)",
    re.I,
)
WIRE_DAILY_FIXING = re.compile(
    r"\b(?:effective fed funds rate|secured overnight financing rate|sofr|sonia|euribor|tonar)\b.*\bvs\.?\s+.*\d",
    re.I,
)


# FinancialJuice's own release format, "<name> Actual 4.435% (Forecast -, Previous 4.390%)":
# any wire line in this shape is a data release, whatever the indicator is called. Releases
# come from our own calendar news only (owner, 2026-12-14), so these never enter the wire feed.
WIRE_RELEASE_FORMAT = re.compile(
    r"\bActual\s+[-+]?[$€£¥]?\d[\d,]*(?:\.\d+)?\s*[%A-Za-z]*\s*\((?:Forecast|Previous)\b", re.I)


def economic_indicator_release(row):
    """True only for structured economic-data releases in the FinancialJuice wire feed."""
    if row.get("source") != "FinancialJuice":
        return False
    title_en = re.sub(r"^\s*FinancialJuice:\s*", "", clean(row.get("title_en") or ""), flags=re.I)
    if WIRE_RELEASE_FORMAT.search(title_en):
        return True
    for key in ("title_en", "title"):
        title = clean(row.get(key) or "")
        title = re.sub(r"^\s*FinancialJuice:\s*", "", title, flags=re.I)
        if not title or not WIRE_INDICATOR_TERMS.search(title) or not WIRE_RELEASE_NUMBER.search(title):
            continue
        if (WIRE_DAILY_FIXING.search(title) or WIRE_RELEASE_ACTUAL.search(title)
                or WIRE_RELEASE_COMPARISON.search(title) or WIRE_RELEASE_PERIOD.search(title)
                or WIRE_RELEASE_EDITION.search(title) or WIRE_AUCTION_RELEASE.search(title)):
            return True
    return False


# Exclude routine corporate results from the translated wire only.
WIRE_EARNINGS_CONTEXT = re.compile(r"^(?:(?:the\s+)?(?:fed(?:eral reserve)?|ecb|boj|boe|us|u\.s\.|uk|china|japan|white house|opec|iea|s&p\s*500|nasdaq|dow|wall street|corporate|global|aggregate|sector|industry|market)\b|(?:미국|연준|백악관|유럽중앙은행|일본은행|중국|일본|영국|시장|업종|전체|기업\s*전체)(?:\s|[:：]))|\b(?:shares?|stocks?)\s+(?:rise[sn]?|rose|fall[s]?|fell|jump[s]?|jumped|drop[s]?|dropped|gain[s]?|gained|slide[s]?|slid|rall(?:y|ies|ied)|plunge[sd]?)\b|\b(?:after|following|ahead of|on the back of)\s+(?:(?:its|the)\s+)?(?:Q[1-4]|quarterly|full[- ]year)\s+(?:earnings|results)\b", re.I)
WIRE_EARNINGS_POST = re.compile(
    r"^.{1,80}?\s+(?:(?:FY\s*\d{2,4}\s+)?Q[1-4]|[1-4](?:st|nd|rd|th)\s+quarter|quarterly|full[- ]year|annual|FY\s*\d{2,4})\s+(?:adjusted\s+|reported\s+|diluted\s+|net\s+)?(?:earnings|results|EPS|revenue|sales|profit)(?:\s*[.!]?$|\s*[:：]|\s+(?:of\b|at\b|was\b|is\b|actual\b|[$€£]|\d|beat[sn]?\b|miss(?:es|ed)?\b|rose\b|fell\b|up\b|down\b|vs\b|report(?:ed|s)?\b|release[sd]?\b|announcement\b))"
    r"|^.{1,80}?\s+(?:reports?|reported|posts?|posted|announces?|announced|releases?|released|publishes?|published|to report|to release|to announce)\s+(?:(?:its|the)\s+)?(?:(?:fiscal\s+)?(?:Q[1-4]|[1-4](?:st|nd|rd|th)\s+quarter|quarterly|full[- ]year|annual|FY\s*\d{2,4})\s+)?(?:quarterly\s+)?(?:earnings|results|EPS|revenue|sales|net profit|net income)\b"
    r"|^.{1,80}?\s+(?:adjusted\s+|diluted\s+|reported\s+)?(?:EPS|earnings per share|revenue|net income|net profit)\s*(?:[:：]\s*|\s+)(?:[$€£]|\d|actual\b|of\s+[$€£]|\bbeat[sn]?\b|\bmiss(?:es|ed)?\b)"
    r"|^.{1,80}?\s*(?:[1-4]\s*분기|분기|연간|회계연도\s*\d{2,4}년?)\s*(?:조정\s*)?(?:실적|EPS|주당순이익|매출(?:액)?|순이익|영업이익)(?:\s*[.!]?$|\s*[:：]|\s*(?:발표|공개|공시|예정|실제|[0-9₩$]|상회|하회|증가|감소))"
    r"|^.{1,80}?\s+(?:실적\s*발표|실적\s*공시)(?:\s*[.!]?$|\s*[:：]|\s*예정)", re.I,
)


def corporate_earnings_post(row):
    if row.get("source") != "FinancialJuice":
        return False
    # The original wire title is authoritative when available; use Korean for legacy rows.
    title = news_rules.strip_title(clean(row.get("title_en") or row.get("title") or ""))
    return bool(title and not WIRE_EARNINGS_CONTEXT.search(title) and WIRE_EARNINGS_POST.search(title))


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
        if statistical_post(wire_row) or local_wire_post(wire_row) or economic_indicator_release(wire_row) or corporate_earnings_post(wire_row):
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
    """Google Cloud Translation for exactly one FinancialJuice headline."""
    if len(texts) != 1:
        raise RuntimeError("google_wire_requires_one_item")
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


# Classification is optional metadata, never a translation/publication requirement.
WIRE_TAXONOMY_PATH = Path(__file__).resolve().parent / "data" / "industry_taxonomy_v1.json"


def _load_wire_taxonomy():
    try:
        data = json.loads(WIRE_TAXONOMY_PATH.read_text(encoding="utf-8"))
        if (not isinstance(data["sectors"], list) or not isinstance(data["themes"], list)
                or not all(isinstance(row, dict) and isinstance(row.get("id"), str)
                           and isinstance(row.get("label"), str)
                           for row in data["sectors"] + data["themes"])):
            return {}
        return data
    except (OSError, ValueError, TypeError, KeyError):
        return {}


def _taxonomy_key(value):
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", value).casefold())


def _resolve_wire_labels(values, entries, *, use_aliases=False):
    # Only exact registered names/IDs or unambiguous registered aliases; no fuzzy guesses.
    if not isinstance(values, list):
        return []
    index = {}
    for entry in entries:
        if not isinstance(entry, dict) or not entry.get("id") or not entry.get("label"):
            continue
        keys = [entry["id"], entry["label"]]
        if use_aliases:
            keys += [alias for alias in entry.get("aliases", [])
                     if isinstance(alias, str) and len(_taxonomy_key(alias)) >= 2
                     and not re.fullmatch(r"[a-z]{1,2}", _taxonomy_key(alias))]
            if entry["id"] == "tariffs":
                keys += ["관세 철폐", "관세 인하", "무관세", "관세 완화", "무역 협정"]
        for key in keys:
            index.setdefault(_taxonomy_key(key), {})[entry["id"]] = entry
    resolved = {}
    for value in values:
        hits = index.get(_taxonomy_key(value), {})
        if len(hits) == 1:
            resolved.update(hits)
    return list(resolved.values())


def _wire_classification(entry, title_en, taxonomy):
    if not taxonomy:
        return {}
    # Data-only money-market quotes are not a news impact on financial companies.
    if re.match(r"^[\w .'-]{0,60}\b(?:overnight|interbank)\s+(?:interbank\s+)?"
                r"(?:interest\s+)?rate\s+(?:starts?\s+at|opens?\s+at|"
                r"unchanged\s+at|at)\s+\d", title_en, re.I):
        return {}
    sectors = _resolve_wire_labels(entry.get("related_sectors"), taxonomy["sectors"])
    candidates = taxonomy["themes"]
    if taxonomy.get("classification") == "registered_sector_industry":
        chosen={s["id"] for s in sectors}
        resolved={}
        for value in entry.get("related_themes") if isinstance(entry.get("related_themes"),list) else []:
            hit=_resolve_wire_labels([value],candidates,use_aliases=True)
            if not hit and chosen:
                hit=_resolve_wire_labels([value],[i for i in candidates if i.get("primary_sector_id") in chosen],use_aliases=True)
            for item in hit:resolved[item["id"]]=item
        themes=list(resolved.values())
        parents={i.get("primary_sector_id") for i in themes}
        sectors=list({s["id"]:s for s in [*sectors,*[s for s in taxonomy["sectors"] if s["id"] in parents]]}.values())
    else:
        themes = _resolve_wire_labels(entry.get("related_themes"), candidates, use_aliases=True)
    # Do not turn a possibly related sector into a confirmed one automatically.
    sector_ids = {sector["id"] for sector in sectors}
    themes = [theme for theme in themes if not sector_ids or not theme.get("primary_sector_id")
              or sector_ids.intersection([theme["primary_sector_id"], *theme.get("possible_related_sector_ids", [])])]
    result = {}
    if sectors:
        result["related_sectors"] = [sector["label"] for sector in sectors]
        result["related_sector_ids"] = [sector["id"] for sector in sectors]
    if themes:
        result["related_themes"] = [theme["label"] for theme in themes]
        result["related_theme_ids"] = [theme["id"] for theme in themes]
    if result:
        result["taxonomy_version"] = taxonomy.get("version", "")
    return result


def _wire_taxonomy_instruction(taxonomy, evidence_rows=()):
    if not taxonomy or taxonomy.get("classification") != "registered_sector_industry":
        return ""
    # Pass only directly mentioned registered candidates, not the full 129-item
    # catalog on every request. No extra model call; non-matching labels remain
    # unregistered rather than auto-classifying a company's entire profile.
    evidence = " ".join(
        str(row.get(field) or "")[:6000]
        for row in evidence_rows if isinstance(row, dict)
        for field in ("title", "title_en", "headline", "summary", "body")
    ).casefold()
    matches = []
    for item in taxonomy["themes"]:
        for name in [item["label"], *item.get("aliases", [])]:
            term = name.casefold().strip()
            if len(term) < 2:
                continue
            hit = (term in evidence if re.search(r"[가-힣]", term) else
                   re.search(r"(?<![a-z0-9])"+re.escape(term)+r"(?![a-z0-9])", evidence))
            if hit:
                matches.append(item["label"])
                break
    matches = list(dict.fromkeys(matches))[:12]
    sectors = ",".join(s["label"] for s in taxonomy["sectors"])
    return (" 기사 내용에 직접 관련된 섹터(related_sectors)와 구체적인 업종(related_themes)을 배열로 반환해. "
            "단순 종목 소속이 아니라 기사 자체의 내용 기준이며 관계가 없으면 []. "
            "등록 섹터="+sectors+". "
            + ("관련 업종명 참고="+",".join(matches)+". " if matches else ""))


def article_related_fields(entry, title=""):
    """Persist only optional AI article labels from the canonical catalog."""
    if not isinstance(entry, dict) or not any(key in entry for key in ("related_sectors","related_themes")):
        return {}
    tags = _wire_classification(entry, title, _load_wire_taxonomy())
    return {**tags, "article_related_labels":[*tags.get("related_sectors",[]),*tags.get("related_themes",[])]}


def _parse_gemini_wire_output(output, expected_ids, *, taxonomy=None, titles=None):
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
        if row_id in expected_ids and title and row_id not in result:
            result[row_id] = {"title": title[:200], "headline_keyword": keyword[:60]}
            try:
                result[row_id].update(_wire_classification(entry, (titles or {}).get(row_id, ""), taxonomy))
            except (TypeError, ValueError, KeyError, AttributeError):
                # Classification errors must not invalidate an otherwise valid translation.
                pass
    return result


def generate_gemini_wire_keywords(rows, *, state, now, state_path=STATE_PATH,
                                   api_key=None, opener=urllib.request.urlopen, translate_titles=False):
    """Generate headline keywords and optionally translate titles in the same request."""
    api_key = (api_key or os.environ.get("GEMINI_API_KEY", "")).strip()
    if not api_key:
        return {}, "none"

    taxonomy = _load_wire_taxonomy()
    results, providers = {}, []
    for offset in range(0, len(rows), GEMINI_BATCH_SIZE):
        batch = rows[offset:offset + GEMINI_BATCH_SIZE]
        input_items = [{"id": row["id"], "title": row["title_en"]} for row in batch]
        title_instruction = (
            "영어 제목의 사실, 고유명사, 숫자를 유지해 자연스러운 한국어 title로 번역해. "
            "기업명과 사람 이름은 반드시 통용되는 한글 명칭 또는 한글 음역으로 표기하고 영문 철자를 남기지 마. "
            "기관명도 통용되는 한국어 명칭을 사용해. 원문의 핵심 사실을 빠짐없이 포함해. "
            "모든 제목은 주어에 '은/는/이/가'를 붙인 자연스러운 완결형 한국어 기사체로 작성해. "
            if translate_titles else
            "영어 제목을 번역하지 마세요. title 필드에는 입력의 영어 title을 글자 그대로 복사하세요. "
        )
        prompt = title_instruction + (
            "headline_keyword는 제목의 핵심 주체와 핵심 사실을 3~6어절 한국어 문구 하나로 요약해. 긴 제목은 부수 설명을 덜어내고 사건·행위·상태를 유지해. 조사를 억지로 생략하거나 글자를 자르지 말고 자연스러운 완결된 문구로 써. 주체와 행위 방향이 원문과 일치하는지 확인해.  이미 포함된 의미를 반복하지 말고 원문의 중요한 사건 상태와 주체를 보존한 채 3~6어절로 다시 읽고 다듬어. "
            "검토, 전망, 발언, 확정 등 제목의 표현을 유지하고 새로운 정보나 해석을 추가하지 마. "
            "title과 headline_keyword에 원문에 없는 인물의 이름을 추정하거나 임의로 추가하지 마. "
            "한국 대통령을 가리키는 Lee(South Korea's Lee, South Korean President Lee, President Lee 등)는 이재명 대통령으로 표기해. "
            "요약할 구체적인 사실이 없으면 headline_keyword는 빈 문자열로 반환해. "
            "각 항목의 id를 유지하고 title과 headline_keyword를 포함해 최상위 items 배열로 된 JSON만 반환해. "
            + _wire_taxonomy_instruction(taxonomy, input_items)
            + "입력=" + json.dumps({"items": input_items}, ensure_ascii=False, separators=(",", ":"))
        )
        reservation, blocked_reason = _reserve_gemini_request(state, now, prompt, state_path)
        if reservation is None:
            print("[us-macro-news] gemini_keyword_skipped reason=%s" % blocked_reason, flush=True)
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
            parsed = _parse_gemini_wire_output(
                output, {row["id"] for row in batch}, taxonomy=taxonomy,
                titles={row["id"]: row["title_en"] for row in batch},
            )
            completed_at = dt.datetime.now(dt.timezone.utc).isoformat()
            for row in batch:
                generated = parsed.get(row["id"])
                if not generated or (translate_titles and generated["title"] == row["title_en"]):
                    continue
                results[row["id"]] = {
                    "title": generated["title"] if translate_titles else row["title_en"],
                    "headline_keyword": generated["headline_keyword"],
                    "provider": "gemini",
                }
                for field in ("related_sectors", "related_sector_ids", "related_themes",
                              "related_theme_ids", "taxonomy_version"):
                    if field in generated:
                        results[row["id"]][field] = generated[field]
                if translate_titles:
                    results[row["id"]]["translated_at"] = completed_at
            providers.append("gemini")
        except GeminiAPIError as exc:
            if exc.status in (401, 403, 404, 429):
                _pause_gemini_for_day(state, now, "http_%d" % exc.status, state_path)
                break
            print("[us-macro-news] gemini_keyword_error=http_%d" % exc.status, flush=True)
        except Exception as exc:
            print("[us-macro-news] gemini_keyword_error=%s" % type(exc).__name__, flush=True)

    return results, "+".join(dict.fromkeys(providers)) if providers else "none"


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


_WIRE_TITLE_TRAILING_PUNCTUATION = re.compile(r"""[\s"'“”‘’「」『』【】)\]}.,!?…:;。！？]+$""")


def wire_title_ends_with_da(title):
    """True when a translated wire headline ends as a complete Korean sentence."""
    normalized = _WIRE_TITLE_TRAILING_PUNCTUATION.sub("", clean(title or ""))
    return normalized.endswith("다")


def grounded_wire_keyword(title_en, title, keyword):
    """Do not turn deletion of tariff wording into withdrawal of the tariff."""
    if (
        re.search(r"remov(?:e|es|ed|ing) (?:the )?reference to 35% tariffs", title_en, re.I)
        and re.search(r"Canadian passenger vehicles", title_en, re.I)
        and re.search(r"캐나다산 자동차", title)
        and re.search(r"35%.*관세.*(?:언급|문구).*삭제", title)
        and re.search(r"캐나다산.*관세.*삭제", keyword)
        and not re.search(r"문구|언급|표현", keyword)
    ):
        return "캐나다산 자동차 35% 관세 문구 삭제"
    return keyword


def run(now=None, *, collector=collect, translator=translate, wire_translator=translate_google_only,
        keyword_translator=None, wire_batch_translator=None, upload=upload_json, state_path=STATE_PATH,
        page_fetcher=fetch, econ_path=ECON_STATE_PATH):
    now = now or dt.datetime.now(dt.timezone.utc)
    state = read_state(state_path)
    # Legacy local budgets could block Google before its Cloud quota was checked.
    state.pop("translate_budget", None)
    items = [row for row in state.get("items") or [] if isinstance(row, dict) and row.get("id")]
    before_filter = len(items)
    items = [row for row in items if row.get("source") not in RETIRED_RSS_SOURCES and not statistical_post(row) and not local_wire_post(row) and not economic_indicator_release(row) and not corporate_earnings_post(row)]
    items = [row for row in items if not (row.get("source") == "FinancialJuice" and row["id"] in RETRACTED_WIRE_IDS)]
    removed_wire_posts = before_filter != len(items)
    before_age = len(items)
    items = [row for row in items if within_news_retention(row, now)]
    removed_wire_posts = removed_wire_posts or len(items) != before_age
    known = {row["id"] for row in items}
    # An old FinancialJuice row moves to 속보 (its old 소분류 is kept as rule_category).
    for row in items:
        if row.get("source") == "FinancialJuice" and row.get("category") != WIRE_CATEGORY:
            row["rule_category"] = row.get("rule_category") or row.get("category") or ""
            row["category"] = WIRE_CATEGORY
    # Recheck only legacy wire rows carrying the old broad flow label. Preserve the article, time and keyword.
    for row in items:
        if row.get("source") != "FinancialJuice" or row.get("rule_category") not in {"수급","수급·내부자"}:
            continue
        heading = row.get("title_en") or ""
        if heading and not news_rules.financial_flow(heading):
            revised = (news_rules.classify(heading) or {}).get("category") or ""
            row["rule_category"] = revised if revised not in {"수급","제품"} else ""
            removed_wire_posts = True
    # Repair only previously saved, positively identified misleading keywords.
    for row in items:
        if row.get("source") != "FinancialJuice" or not row.get("headline_keyword"):
            continue
        previous = row["headline_keyword"]
        corrected = grounded_wire_keyword(row.get("title_en") or "", row.get("title") or "", previous)
        if corrected != previous:
            row["headline_keyword"] = corrected
            removed_wire_posts = True  # ensure corrected snapshot is uploaded even with no new rows
    releases = own_releases(econ_path)
    items = [row for row in items if not duplicate_of_own(row, releases)]
    fresh, seen = [], set()
    # A burst of near-identical wire alerts: keep the first one in REPEAT_WINDOW.
    recent_keys = {row.get("repeat_key") for row in items if row.get("repeat_key")
                   and now - dt.datetime.fromisoformat(row["published_at"]) <= REPEAT_WINDOW}
    for row in sorted(collector(now), key=lambda r: r["published_at"]):
        if row.get("source") == "FinancialJuice" and row["id"] in RETRACTED_WIRE_IDS:
            continue
        if not within_news_retention(row, now) or row.get("source") in PAUSED_RSS_SOURCES:
            continue
        if not wire_translation_allowed(row, now):
            continue
        if statistical_post(row) or local_wire_post(row) or economic_indicator_release(row) or corporate_earnings_post(row):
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
    other_korean = []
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

    wire_results, wire_keywords = {}, {}
    keyword_provider = "none"
    gemini_title_retry_count = 0
    rejected_wire_title_count = 0
    if wire_texts:
        wire_providers, wire_errors = [], []
        if wire_batch_translator is not None:
            try:
                wire_results, keyword_provider = wire_batch_translator(
                    wire_fresh, state=state, now=now, state_path=state_path,
                    translate_titles=True,
                )
                wire_keywords = dict(wire_results)
                if wire_results:
                    wire_providers.append(keyword_provider)
            except Exception as exc:
                errors.append("wire_batch=" + type(exc).__name__)
        # A Gemini translation without the requested Korean sentence ending is retried
        # through the existing Google fallback instead of being published as-is.
        for row in wire_fresh:
            generated = wire_results.get(row["id"])
            if generated and not wire_title_ends_with_da(generated.get("title")):
                wire_results.pop(row["id"], None)
                # Keep Gemini's keyword if the Google title fallback succeeds.
                gemini_title_retry_count += 1
        # Google continues processing titles with no valid Gemini result.
        for row in wire_fresh:
            if row["id"] in wire_results:
                continue
            try:
                translated, item_provider = wire_translator([row["title_en"]])
                if len(translated) != 1 or not str(translated[0] or "").strip():
                    raise RuntimeError("google_wire_bad_response")
                wire_results[row["id"]] = {
                    "title": str(translated[0]).strip()[:200],
                    "provider": str(item_provider or "google"),
                    "translated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                }
                wire_providers.append(str(item_provider or "google"))
            except Exception as exc:
                wire_errors.append(str(exc) or type(exc).__name__)
        # Final publication gate applies equally to Gemini and Google translations.
        for row in wire_fresh:
            translated = wire_results.get(row["id"])
            if translated and not wire_title_ends_with_da(translated.get("title")):
                wire_results.pop(row["id"], None)
                wire_keywords.pop(row["id"], None)
                rejected_wire_title_count += 1
        if gemini_title_retry_count or rejected_wire_title_count:
            print("[us-macro-news] wire_title_ending_filter gemini_retry=%d rejected=%d" % (
                gemini_title_retry_count, rejected_wire_title_count), flush=True)
        wire_provider = "+".join(dict.fromkeys(wire_providers)) if wire_providers else "none"
        wire_ok = bool(wire_results)
        if wire_errors:
            errors.append("wire=" + ",".join(wire_errors))

    translated_wire_rows = [row for row in wire_fresh
                            if row["id"] in wire_results and row["id"] not in wire_keywords]
    if translated_wire_rows and keyword_translator is not None:
        try:
            generated_keywords, keyword_provider = keyword_translator(
                translated_wire_rows, state=state, now=now, state_path=state_path
            )
            if isinstance(generated_keywords, dict):
                wire_keywords.update(generated_keywords)
        except Exception as exc:
            errors.append("wire_keyword=" + (str(exc) or type(exc).__name__))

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
        for row in wire_fresh:
            translated = wire_results.get(row["id"])
            if not translated:
                continue
            row["title"] = translated["title"]
            row["translation_provider"] = translated["provider"]
            row["translated_at"] = translated["translated_at"]
            generated = wire_keywords.get(row["id"], {})
            for field in ("related_sectors", "related_sector_ids", "related_themes",
                          "related_theme_ids", "taxonomy_version"):
                if field in generated:
                    row[field] = generated[field]
            generated_keyword = generated.get("headline_keyword")
            if generated_keyword:
                row["headline_keyword"] = grounded_wire_keyword(row["title_en"], row["title"], clean(generated_keyword))[:60]
                row["headline_keyword_generated_at"] = now.isoformat()
                # The new Gemini keyword already includes its core subject.
                row["headline_keyword_includes_subject"] = True
                row.pop("wire_subject", None)

    published_wire = [row for row in wire_fresh if row["id"] in wire_results]
    published_fresh = (other_fresh if other_ok else []) + published_wire
    items = sorted(items + published_fresh, key=lambda r: r["published_at"], reverse=True)[:KEEP_ITEMS]
    upload({"ok": True, "generated_at": now.isoformat(), "items": items}, OBJECT_KEY)
    state["items"] = items
    write_state(state, state_path)
    translated_wire_texts = [row["title_en"] for row in wire_fresh if row["id"] in wire_results]
    translated_texts = (other_texts if other_ok else []) + translated_wire_texts
    print("[us-macro-news] published new=%d summaries=%d total=%d chars=%d translator=%s wire_translator=%s wire_keyword_provider=%s" % (
        len(published_fresh), len(todo) if other_ok else 0, len(items),
        sum(len(t) for t in translated_texts), provider, wire_provider, keyword_provider), flush=True)
    return {"status": "published", "new": len(published_fresh)}


# Public article snapshots only; never touch quotes, calendars, profiles or dedup state.
RETENTION_KEYS = {
    "news/stocks/us/MACROFEED.json": "published_at",
    "news/stocks/us/OWNNEWS.json": "published_at",
    "news/stocks/us/ALPACAOWN.json": "published_at",
    "news/stocks/us/BITCOINOWN.json": "published_at",
    "news/stocks/us/REUTERSOWN.json": "published_at",
    "news/ai/us/MARKET.json": "generated_at",
    "news/ai/us/TOP20.json": "generated_at",
}


def within_news_retention(row, now, field="published_at"):
    try:
        stamp = dt.datetime.fromisoformat(str(row.get(field, "")).replace("Z", "+00:00"))
        return stamp.tzinfo is not None and stamp >= now - dt.timedelta(hours=24)
    except (AttributeError, TypeError, ValueError):
        return False


def retention_request(method, object_key, body=None, etag=None):
    """Signed R2 request, using the same credentials as the existing publisher."""
    import hmac
    from backend.services import r2_news_uploader as uploader
    now = dt.datetime.now(dt.timezone.utc)
    amz_date, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    digest = hashlib.sha256(body or b"").hexdigest()
    host = f"{uploader.ACCOUNT_ID}.r2.cloudflarestorage.com"
    uri = f"/{uploader.BUCKET}/{object_key}"
    headers = {"host": host, "x-amz-content-sha256": digest, "x-amz-date": amz_date}
    if etag is not None:
        headers["if-match"] = etag
        headers["content-type"] = "application/json"
    signed = ";".join(sorted(headers))
    canonical_headers = "".join(f"{k}:{headers[k]}\n" for k in sorted(headers))
    canonical = "\n".join((method, uri, "", canonical_headers, signed, digest))
    scope = f"{day}/auto/s3/aws4_request"
    to_sign = "\n".join(("AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canonical.encode()).hexdigest()))
    key = uploader._sign(("AWS4" + os.environ["R2_SECRET_ACCESS_KEY"]).encode(), day)
    for part in ("auto", "s3", "aws4_request"):
        key = uploader._sign(key, part)
    sig = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
    headers["Authorization"] = (f"AWS4-HMAC-SHA256 Credential={os.environ['R2_ACCESS_KEY_ID']}/{scope}, "
                                f"SignedHeaders={signed}, Signature={sig}")
    request = urllib.request.Request(uploader.ENDPOINT + uri, data=body, headers=headers, method=method)
    return urllib.request.urlopen(request, timeout=20)


def prune_public_news(now=None, request=retention_request):
    """Every existing macro timer run: conditionally remove expired public articles."""
    now = now or dt.datetime.now(dt.timezone.utc)
    for key, field in RETENTION_KEYS.items():
        try:
            with request("GET", key) as response:
                etag = response.headers.get("ETag")
                data = json.loads(response.read())
            if not etag or not isinstance(data, dict) or data.get("ok") is not True or not isinstance(data.get("items"), list):
                continue
            items = data["items"]
            retained = [row for row in items if within_news_retention(row, now, field)]
            if len(retained) == len(items):
                continue
            data["items"] = retained
            with request("PUT", key, json.dumps(data, ensure_ascii=False).encode(), etag):
                pass
            print("[news-retention] %s removed=%d remaining=%d" % (key, len(items)-len(retained), len(retained)), flush=True)
        except urllib.error.HTTPError as exc:
            if exc.code not in (404, 412):
                print("[news-retention] %s error=%s" % (key, exc.code), flush=True)
        except Exception as exc:
            print("[news-retention] %s error=%s" % (key, type(exc).__name__), flush=True)


def main():
    app_root = str(Path(__file__).resolve().parents[1])
    if app_root not in sys.path:
        sys.path.insert(0, app_root)
    try:
        prune_public_news()
        run(wire_batch_translator=generate_gemini_wire_keywords)
    except Exception as exc:
        print("[us-macro-news] failed=" + type(exc).__name__, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
