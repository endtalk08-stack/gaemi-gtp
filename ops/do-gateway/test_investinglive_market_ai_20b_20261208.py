#!/usr/bin/env python3
"""One-off, read-only InvestingLive market-news test using the production market AI.

Collects one recent full-body article for each of six markets, then calls the
existing GPT-OSS 20B client with the production market prompt/schema. It never
publishes, uploads, writes to R2/DB, changes timers, or changes production code.
"""
from __future__ import annotations

import datetime as dt
import email.utils
import html
import json
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

APP = Path("/opt/gaemigtp-news/app")
if not APP.is_dir():
    APP = Path(__file__).resolve().parents[2]
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))


def load_env(path: Path) -> None:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


load_env(Path("/etc/gaemigtp/news-worker.env"))
load_env(Path("/var/lib/gaemigtp-news/r2.env"))

from backend import us_market_ai as market_ai  # noqa: E402

RSS_URL = "https://investinglive.com/feed"
MAX_AGE = dt.timedelta(hours=24)
MAX_FUTURE = dt.timedelta(minutes=10)
MAX_PER_MARKET = 1
MIN_BODY_CHARS = 300
BODY_LIMIT = 1200
TEST_PACE_SECONDS = 45

# These are market-widget assets, not individual company stocks.
# "미국 증시" is represented by the existing Nasdaq market asset.
MARKETS = {
    "nasdaq": {
        "label": "미국 증시",
        "asset_id": "nasdaq",
        "pattern": re.compile(
            r"\b(?:u\.?s\.? futures|wall street|u\.?s\.? stocks|american stocks|"
            r"nasdaq|s\s*&\s*p(?:\s?500)?|dow jones|stock market|equities)\b",
            re.I,
        ),
    },
    "wti": {
        "label": "국제유가",
        "asset_id": "wti",
        "pattern": re.compile(
            r"\b(?:wti|crude(?: oil)?|brent|oil prices?|oil supply|opec|"
            r"tanker|strait of hormuz|oil terminal)\b",
            re.I,
        ),
    },
    "gold": {
        "label": "금",
        "asset_id": "gold",
        "pattern": re.compile(r"\b(?:gold|bullion|precious metals?)\b", re.I),
    },
    "us10y": {
        "label": "미국 국채",
        "asset_id": "us10y",
        "pattern": re.compile(
            r"\b(?:u\.?s\.? treasur(?:y|ies)|treasury notes?|treasury auction|"
            r"u\.?s\.? bonds?|bond yields?|10[- ]year|2[- ]year|3[- ]year|yield curve)\b",
            re.I,
        ),
    },
    "dxy": {
        "label": "외환",
        "asset_id": "dxy",
        "pattern": re.compile(
            r"\b(?:forex|fx|eur/usd|usd/jpy|gbp/usd|dxy|dollar index|"
            r"dollar|euro|yen|sterling|currency|currencies)\b",
            re.I,
        ),
    },
    "btc": {
        "label": "비트코인",
        "asset_id": "btc",
        "pattern": re.compile(r"\b(?:bitcoin|btc|cryptocurrenc(?:y|ies)|crypto)\b", re.I),
    },
}
TECHNICAL_ONLY = re.compile(
    r"\b(?:technical analysis|chart pattern|support level|resistance level|"
    r"moving average|fibonacci|trade setup|buy signal|sell signal|rsi|macd)\b",
    re.I,
)


def clean(value: str) -> str:
    value = re.sub(r"<[^>]*>", " ", str(value or ""))
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def local_name(tag: str) -> str:
    return str(tag).rsplit("}", 1)[-1].lower()


def child_text(item, wanted: str) -> str:
    for child in list(item):
        if local_name(child.tag) == wanted:
            return clean(child.text or "")
    return ""


def parse_date(value: str):
    try:
        parsed = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        try:
            parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except (TypeError, ValueError, OverflowError):
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def classify_market(title: str, description: str = ""):
    """Classify by title first; use the description only as weaker supporting evidence."""
    title = clean(title)
    description = clean(description)
    if not title or TECHNICAL_ONLY.search(title):
        return None

    scored = []
    for market_id, rule in MARKETS.items():
        title_hits = len(rule["pattern"].findall(title))
        description_hits = len(rule["pattern"].findall(description))
        score = title_hits * 4 + description_hits
        if score:
            scored.append((score, title_hits, market_id))
    if not scored:
        return None
    scored.sort(reverse=True)
    return scored[0][2]


def parse_feed(raw: bytes, now: dt.datetime):
    candidates = []
    seen = set()
    recent_count = 0
    matched_count = 0

    root = ET.fromstring(raw)
    for item in root.iter():
        if local_name(item.tag) not in {"item", "entry"}:
            continue

        title = child_text(item, "title")
        link = child_text(item, "link")
        if not link:
            for child in list(item):
                if local_name(child.tag) == "link":
                    link = str(child.attrib.get("href") or "").strip()
                    if link:
                        break

        description = (
            child_text(item, "description")
            or child_text(item, "summary")
            or child_text(item, "encoded")
            or child_text(item, "content")
        )
        published_raw = (
            child_text(item, "pubdate")
            or child_text(item, "published")
            or child_text(item, "updated")
        )
        published = parse_date(published_raw)

        if not title or not link.startswith("https://") or published is None:
            continue
        age = now - published
        if age < -MAX_FUTURE or age > MAX_AGE:
            continue

        recent_count += 1
        market_id = classify_market(title, description)
        if not market_id:
            continue
        matched_count += 1
        if link in seen:
            continue
        seen.add(link)

        candidates.append({
            "market_id": market_id,
            "market": MARKETS[market_id]["label"],
            "asset_id": MARKETS[market_id]["asset_id"],
            "title": title[:300],
            "url": link[:1000],
            "description": description[:1800],
            "published_at": published.isoformat(),
            "_published": published,
        })

    candidates.sort(key=lambda row: row["published_at"], reverse=True)
    selected = []
    counts = {market_id: 0 for market_id in MARKETS}
    for row in candidates:
        market_id = row["market_id"]
        if counts[market_id] >= MAX_PER_MARKET:
            continue
        counts[market_id] += 1
        selected.append(row)

    return selected, recent_count, matched_count


def fetch_candidates(now: dt.datetime, *, opener=urllib.request.urlopen):
    request = urllib.request.Request(
        RSS_URL,
        headers={
            "User-Agent": "gaemiGTP-investinglive-market-ai-test/1.0",
            "Accept": "application/rss+xml, application/xml, text/xml, */*",
        },
    )
    with opener(request, timeout=25) as response:
        raw = response.read(2_000_000)
    return parse_feed(raw, now)


def read_full_bodies(candidates, *, reader=None):
    if not candidates:
        return []
    if reader is None:
        from backend.services.news_detail import read_selected_article_details
        reader = read_selected_article_details

    details = reader(
        [{"title": row["title"], "url": row["url"]} for row in candidates],
        limit=len(candidates),
        with_sources=True,
        skip_links=True,
    )
    ready = []
    for row, detail in zip(candidates, details or []):
        body = clean((detail or {}).get("text") or "") if isinstance(detail, dict) else ""
        source = (detail or {}).get("source", "unknown") if isinstance(detail, dict) else "unknown"
        if len(body) < MIN_BODY_CHARS:
            continue
        ready.append({
            **row,
            "body": body[:BODY_LIMIT],
            "body_source": str(source),
            "body_chars": len(body),
            "source": "InvestingLive",
        })
    return ready


class PacedGroq:
    """Space every paid request, including a bad-tone retry, to protect the existing model limit."""
    def __init__(self, *, interval=TEST_PACE_SECONDS, call=None, clock=time.monotonic, sleeper=time.sleep):
        self.interval = interval
        self.call = call or market_ai.call_groq
        self.clock = clock
        self.sleeper = sleeper
        self.last_call_at = None
        self.calls = 0
        self.total_tokens = 0

    def __call__(self, user_message):
        if self.last_call_at is not None:
            wait = self.interval - (self.clock() - self.last_call_at)
            if wait > 0:
                self.sleeper(wait)
        self.calls += 1
        try:
            result, tokens = self.call(user_message)
            if isinstance(tokens, (int, float)):
                self.total_tokens += int(tokens)
            return result, tokens
        finally:
            self.last_call_at = self.clock()


def analyze_market(row, quotes, groq):
    asset_id = row["asset_id"]
    quote = quotes.get(asset_id)
    if not quote:
        return {
            "market": row["market"],
            "asset": asset_id,
            "status": "no_quote",
            "article": row["title"],
            "url": row["url"],
        }

    headlines = [{
        "title": row["title"],
        "url": row["url"],
        "source": "InvestingLive",
        "body": row["body"],
        "_published": row["_published"],
    }]
    message = market_ai.build_user_message(asset_id, quotes, headlines)
    result, tokens = groq(message)

    if not market_ai.polite(result):
        result, more_tokens = groq(message)
        tokens = (tokens or 0) + (more_tokens or 0)
        if not market_ai.polite(result):
            return {
                "market": row["market"],
                "asset": asset_id,
                "status": "bad_tone",
                "article": row["title"],
                "url": row["url"],
                "raw_result": result,
                "tokens": tokens,
            }

    raw_keywords = result.get("keywords") if isinstance(result, dict) else None
    keywords = (
        market_ai.meaningful_keywords([word for word in raw_keywords if isinstance(word, str)])
        if isinstance(raw_keywords, list)
        else None
    )
    if keywords:
        keywords = market_ai.keywords_in_titles(keywords, headlines, result.get("source_ids"))
    if keywords == []:
        return {
            "market": row["market"],
            "asset": asset_id,
            "status": "no_reason",
            "article": row["title"],
            "url": row["url"],
            "raw_result": result,
            "tokens": tokens,
        }

    if isinstance(result, dict) and market_ai.percent_off(asset_id, quote, result):
        return {
            "market": row["market"],
            "asset": asset_id,
            "status": "wrong_number",
            "article": row["title"],
            "url": row["url"],
            "raw_result": result,
            "tokens": tokens,
        }

    problems = market_ai.validate(result, len(headlines))
    if problems:
        return {
            "market": row["market"],
            "asset": asset_id,
            "status": "invalid",
            "problems": problems,
            "article": row["title"],
            "url": row["url"],
            "raw_result": result,
            "tokens": tokens,
        }

    return {
        "market": row["market"],
        "asset": asset_id,
        "status": "ok",
        "article": row["title"],
        "url": row["url"],
        "published_at": row["published_at"],
        "body_source": row["body_source"],
        "body_chars": row["body_chars"],
        "direction": market_ai.direction(asset_id, quote),
        "keyword": keywords[0] if keywords else "",
        "lines": [line.strip() for line in result["lines"]],
        "source_ids": result.get("source_ids"),
        "tokens": tokens,
    }


def main():
    if market_ai.MODEL != "openai/gpt-oss-20b":
        raise RuntimeError("unexpected_market_model:" + str(market_ai.MODEL))
    if not os.environ.get("GROQ_API_KEY", "").strip():
        raise RuntimeError("groq_key_missing")

    now = dt.datetime.now(dt.timezone.utc)
    candidates, recent_count, matched_count = fetch_candidates(now)
    with_bodies = read_full_bodies(candidates)

    print("TEST=InvestingLive_six_market_GPT_OSS_20B", flush=True)
    print("MODEL=" + market_ai.MODEL, flush=True)
    print("RSS_URL=" + RSS_URL, flush=True)
    print("RSS_RECENT_24H=" + str(recent_count), flush=True)
    print("MARKET_MATCHES=" + str(matched_count), flush=True)
    print("FULL_BODY_ARTICLES=" + str(len(with_bodies)), flush=True)
    print("ARTICLE_INPUTS=" + json.dumps([{
        "market": row["market"],
        "asset": row["asset_id"],
        "title": row["title"],
        "url": row["url"],
        "published_at": row["published_at"],
        "body_source": row["body_source"],
        "body_chars": row["body_chars"],
    } for row in with_bodies], ensure_ascii=False), flush=True)

    if not with_bodies:
        print("RESULT=NO_FULL_BODY_MARKET_ARTICLES; MODEL_NOT_CALLED", flush=True)
        return 0

    asset_ids = list(dict.fromkeys(row["asset_id"] for row in with_bodies))
    quotes = market_ai.fetch_quotes(asset_ids)
    results = []
    groq = PacedGroq()
    for row in with_bodies:
        try:
            result = analyze_market(row, quotes, groq)
        except Exception as exc:
            result = {
                "market": row["market"],
                "asset": row["asset_id"],
                "status": "error",
                "error": type(exc).__name__ + ": " + str(exc)[:200],
                "article": row["title"],
                "url": row["url"],
            }
        results.append(result)
        print("AI_RESULT=" + json.dumps(result, ensure_ascii=False), flush=True)

    print("AI_CALLS=" + str(groq.calls), flush=True)
    print("AI_TOTAL_TOKENS=" + str(groq.total_tokens), flush=True)
    print("PUBLISHED_FORMAT_VALID=" + str(all(
        row.get("status") != "ok" or (len(row.get("lines", [])) == 2 and bool(row.get("keyword")))
        for row in results
    )).lower(), flush=True)
    print("OK_COUNT=" + str(sum(1 for row in results if row.get("status") == "ok")), flush=True)
    print("PRODUCTION_WRITE=NONE R2_WRITE=NONE DB_WRITE=NONE SITE_PUBLISH=NONE TIMER_CHANGE=NONE", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
