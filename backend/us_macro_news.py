"""US macro headlines from primary sources, translated to Korean (no AI).

Every few minutes (gaemigtp-us-macro-news.timer):

  Fed / White House / economic-data RSS -> keep market-related items by fixed rules
  -> the first paragraphs of the official page (the numbers: "Real GDP increased at an
     annual rate of 4.3 percent ...") -> headline + summary translated -> R2
     news/stocks/us/MACROFEED.json

Headline and summary are shown as they are, only translated, with the original English
title and a link to the official page. Sources are US government publications.
Fed speeches keep the headline only (their first paragraph is usually a greeting).
Only new headlines are translated, so the free tiers are far more than enough.
DeepL (DEEPL_API_KEY, 500,000 characters a month free) is tried first; when it
fails or its monthly limit is used up, Google Translation (GOOGLE_TRANSLATE_API_KEY)
takes over. Without a working translator nothing is published and new items wait.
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

from backend.haeyo import haeyo
from backend import news_rules

STATE_PATH = Path("/var/lib/gaemigtp-news/us-macro-news-state.json")
OBJECT_KEY = "news/stocks/us/MACROFEED.json"
KEEP_ITEMS = 200
SUMMARY_CHARS = 600
SUMMARY_TRIES = 3
MAX_AGE = dt.timedelta(days=3)
# Wire headlines (FinancialJuice) are only worth showing while they are fresh.
WIRE_MAX_AGE = dt.timedelta(hours=6)
REPEAT_WINDOW = dt.timedelta(hours=6)
# Translation budget: the translator's monthly free limit spread over 31 days.
BUDGET_DAYS = 31
DEFAULT_MONTHLY_LIMIT = 500000
KST = dt.timezone(dt.timedelta(hours=9))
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

# (source label, widget category, feed url, rule, add a summary from the page)
# rule "rules": backend/news_rules.py decides whether to keep a headline and its 소분류.
FEEDS = [
    ("연준", "연준", "https://www.federalreserve.gov/feeds/press_monetary.xml", "all", True),
    ("연준", "연준", "https://www.federalreserve.gov/feeds/speeches.xml", "all", False),
    ("연준", "연준", "https://www.federalreserve.gov/feeds/testimony.xml", "all", False),
    ("백악관", "정책", "https://www.whitehouse.gov/presidential-actions/feed/", "skip", True),
    ("백악관", "정책", "https://www.whitehouse.gov/news/feed/", "market", True),
    ("백악관", "정책", "https://www.whitehouse.gov/briefings-statements/feed/", "market", True),
    ("美 경제분석국", "지표", "https://apps.bea.gov/rss/rss.xml", "all", True),
    ("FinancialJuice", None, "https://www.financialjuice.com/feed.ashx?xy=rss", "rules", False),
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
        if rule == "rules":
            labels = news_rules.classify(title)
            if labels is None:
                continue
            # FinancialJuice is the market-wire feed: keep broad market headlines only.
            # Company-specific headlines (earnings, analyst actions, products, contracts,
            # etc.) are useful in stock news, but do not belong in this breaking-news feed.
            # Apply this before translation so excluded stories consume no translation budget.
            if labels.get("tickers"):
                continue
            key = news_rules.repeat_key(title)
            title = news_rules.strip_title(title)
            if not link.startswith("https://"):
                link = "https://www.financialjuice.com/home"
            row_id = hashlib.sha1((source + ":" + title + published.isoformat()).encode()).hexdigest()[:16]
            rows.append({"id": row_id, "source": source, "category": labels["category"],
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
    """DeepL first; Google when DeepL fails (e.g. monthly limit, HTTP 456). Returns (texts, provider)."""
    errors = []
    for name, provider in providers:
        try:
            return provider(texts), name
        except Exception as exc:
            errors.append(str(exc) or type(exc).__name__)
    raise RuntimeError("all_translators_failed:" + ",".join(errors))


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


def deepl_usage(*, api_key=None, opener=urllib.request.urlopen):
    """DeepL's own counter for this billing period: (characters used, monthly limit)."""
    api_key = (api_key or os.environ.get("DEEPL_API_KEY", "")).strip()
    if not api_key:
        raise RuntimeError("deepl_key_missing")
    host = "api-free.deepl.com" if api_key.endswith(":fx") else "api.deepl.com"
    request = urllib.request.Request("https://%s/v2/usage" % host, headers={
        "Authorization": "DeepL-Auth-Key " + api_key, "User-Agent": "gaemiGTP-news/1.0"})
    with opener(request, timeout=20) as response:
        data = json.load(response)
    return int(data["character_count"]), int(data["character_limit"])


def translation_allowance(state, now, usage=deepl_usage):
    """Characters we may still translate today: monthly limit / 31 per KST day, and never past
    what is left of the month. Updates state["translate_budget"] for the new day."""
    day = now.astimezone(KST).date().isoformat()
    budget = state.get("translate_budget") if isinstance(state.get("translate_budget"), dict) else {}
    if budget.get("day") != day:
        budget = {"day": day, "chars": 0, "limit": budget.get("limit") or DEFAULT_MONTHLY_LIMIT}
    month_left = None
    try:
        used, limit = usage()
        if limit > 0:
            budget["limit"] = limit
            month_left = max(0, limit - used)
    except Exception as exc:
        print("[us-macro-news] usage_unavailable=%s" % (str(exc) or type(exc).__name__), flush=True)
    state["translate_budget"] = budget
    allowance = max(0, budget["limit"] // BUDGET_DAYS - budget["chars"])
    return min(allowance, month_left) if month_left is not None else allowance


def run(now=None, *, collector=collect, translator=translate, upload=upload_json, state_path=STATE_PATH,
        page_fetcher=fetch, usage=deepl_usage):
    now = now or dt.datetime.now(dt.timezone.utc)
    state = read_state(state_path)
    items = [row for row in state.get("items") or [] if isinstance(row, dict) and row.get("id")]
    known = {row["id"] for row in items}
    fresh, seen = [], set()
    # A burst of near-identical wire alerts: keep the first one in REPEAT_WINDOW.
    recent_keys = {row.get("repeat_key") for row in items if row.get("repeat_key")
                   and now - dt.datetime.fromisoformat(row["published_at"]) <= REPEAT_WINDOW}
    for row in sorted(collector(now), key=lambda r: r["published_at"]):
        key = row.get("repeat_key")
        if row["id"] in known or row["id"] in seen or (key and key in recent_keys):
            continue
        seen.add(row["id"])
        if key:
            recent_keys.add(key)
        fresh.append(row)
    # Published items still waiting for their summary (e.g. pages that failed, or older runs).
    pending = [row for row in items if row.get("want_summary", row.get("source") != "연준")
               and "summary_en" not in row and row.get("summary_tries", 0) < SUMMARY_TRIES
               and now - dt.datetime.fromisoformat(row["published_at"]) <= MAX_AGE]
    add_summaries([row for row in fresh if row.get("want_summary")] + pending, page_fetcher)
    todo = [row for row in fresh + pending if row.get("summary_en") and not row.get("summary")]
    # Summaries published before 해요체 endings: convert once, no new translation needed.
    restyled = False
    for row in items:
        if not row.get("haeyo"):
            row["haeyo"], restyled = True, True
            if row.get("summary"):
                row["summary"] = haeyo(row["summary"])
    for row in fresh:
        row["haeyo"] = True
    if restyled and not fresh and not todo:
        upload({"ok": True, "generated_at": now.isoformat(), "items": items}, OBJECT_KEY)
        write_state(dict(state, items=items), state_path)
        print("[us-macro-news] restyled=%d" % len(items), flush=True)
        return {"status": "restyled", "new": 0}
    if not fresh and not todo:
        if any(row.get("summary_tries") for row in pending):
            write_state(dict(state, items=items), state_path)
        print("[us-macro-news] no_new_items", flush=True)
        return {"status": "unchanged", "new": 0}
    # Daily translation budget: official sources first, then wire headlines newest first.
    allowance = translation_allowance(state, now, usage)
    fresh = [r for r in fresh if r.get("source") != "FinancialJuice"] + sorted(
        [r for r in fresh if r.get("source") == "FinancialJuice"], key=lambda r: r["published_at"], reverse=True)
    chosen_fresh, chosen_todo, spend = [], [], 0
    for row in todo:
        if spend + len(row["summary_en"]) <= allowance:
            chosen_todo.append(row)
            spend += len(row["summary_en"])
        else:
            row.pop("summary_en", None)
    for row in fresh:
        if spend + len(row["title_en"]) <= allowance:
            chosen_fresh.append(row)
            spend += len(row["title_en"])
    skipped = len(fresh) - len(chosen_fresh)
    fresh, todo = chosen_fresh, chosen_todo
    if not fresh and not todo:
        write_state(dict(state, items=items), state_path)
        print("[us-macro-news] daily_budget_used skipped=%d allowance=%d" % (skipped, allowance), flush=True)
        return {"status": "budget", "new": 0}
    texts = [row["title_en"] for row in fresh] + [row["summary_en"] for row in todo]
    try:
        korean, provider = translator(texts)
    except Exception as exc:
        # Untranslated items are not published; they are retried next run.
        for row in todo:
            row.pop("summary_en", None)
        print("[us-macro-news] translate_error=" + str(exc), flush=True)
        return {"status": "translate_failed", "new": len(fresh)}
    for row, text in zip(fresh, korean[:len(fresh)]):
        row["title"] = text[:200]          # headlines stay as translated; only summaries get 해요체
    for row, text in zip(todo, korean[len(fresh):]):
        row["summary"] = haeyo(text)[:900]
    items = sorted(items + fresh, key=lambda r: r["published_at"], reverse=True)[:KEEP_ITEMS]
    upload({"ok": True, "generated_at": now.isoformat(), "items": items}, OBJECT_KEY)
    state["items"] = items
    state["translate_budget"]["chars"] += sum(len(t) for t in texts)
    write_state(state, state_path)
    print("[us-macro-news] published new=%d summaries=%d total=%d chars=%d today=%d/%d skipped=%d translator=%s" % (
        len(fresh), len(todo), len(items), sum(len(t) for t in texts), state["translate_budget"]["chars"],
        state["translate_budget"]["limit"] // BUDGET_DAYS, skipped, provider), flush=True)
    return {"status": "published", "new": len(fresh)}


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
