"""US trading-value TOP50 news collection and daily AI move analysis (DigitalOcean).

gaemigtp-us-news-ai.timer collects the TOP50 news at 01,04,07,10,13,16,19,22 Korea
time and keeps 24 hours of it in R2. A separate analysis timer starts at 00:30 Korea
time, once per US trading day (not on holidays), and analyses one stock every three
minutes in trading-value order (ranks 21-50 come from the local TOP100 file):

  stored news -> articles of the last 24 hours, latest 10 (the original analysis)
  -> article bodies (else the Naver summary) -> one Groq request (JSON schema) -> R2.

R2 objects (allowed by the existing uploader):
  news/ai/us/{SYMBOL}.json   one stock
  news/ai/us/TOP20.json      the whole list in ranking order, for the widget
  news/ai/us/PROFILES.json   one-sentence company intros, shown under 관련 종목

Company intros are written by the model once, the first time a stock is analysed,
and reused verbatim afterwards. A sentence in backend/data/us/company_intros.json
(edited by hand) always wins and is never overwritten.

Numbers (price, change) always come from the Kiwoom quote service, never from
the model. One run per US day is reserved in a local state file BEFORE any paid
request, so a crash or manual restart never repeats the day's AI calls.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import ssl
import sys
import tempfile
import time
import urllib.error
import urllib.request
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")
KST = ZoneInfo("Asia/Seoul")
MODEL = "openai/gpt-oss-120b"    # stock AI 120b, market AI 20b: separate Groq limits (owner 2026-12-08)
STATE_PATH = Path("/var/lib/gaemigtp-news/us-news-ai-state.json")
RANKING_URL = "https://127.0.0.1/market/trading-value?market=us"
RANKING_FILE = Path("/var/lib/gaemigtp-news/kiwoom-us-top20-news.json")
TOP100_FILE = Path("/var/lib/gaemigtp-news/kiwoom-us-top100-news.json")
ANALYSIS_LIMIT = 50          # trading-value TOP50 (owner decision 2026-12-04)
# Share classes of one company: analyse only the first (saves the daily token limit).
SAME_COMPANY = {"GOOG": "GOOGL", "GOOGL": "GOOG"}
SYMBOL = re.compile(r"[A-Z][A-Z0-9.-]{0,14}\Z")
MAX_ARTICLES = 5             # restored: the good NVDA run (owner 2026-12-05)
BODY_CHARS = 1200            # restored: the good NVDA run (owner 2026-12-05)
TOTAL_CHARS = 9000           # ... and 9,000 in total
ARTICLE_HOURS = 24           # the original analysis: articles of the last 24 hours
PACE_SECONDS = 180           # one article every 3 minutes (Groq free tier: 8,000 tokens a minute)
PROFILES_KEY = "news/ai/us/PROFILES.json"
MANUAL_INTROS_PATH = Path(__file__).resolve().parent / "data" / "us" / "company_intros.json"
NO_NEWS_LINE = "뚜렷한 이유가 담긴 뉴스는 확인되지 않았다."

# The owner-approved prompt (2026-12-03): one keyword + three lines + confidence.
APPROVED_PROMPT_PATH = Path(__file__).resolve().parent / "data" / "us" / "stock_move_analysis_prompt.json"
_APPROVED = json.loads(APPROVED_PROMPT_PATH.read_text(encoding="utf-8"))
SYSTEM_PROMPT = _APPROVED["system_prompt"]
RESPONSE_SCHEMA = _APPROVED["response_schema"]


# ---------------------------------------------------------------- schedule --

def ai_due(now=None):
    """Only the 00:30 KST start minute; never catch up a missed analysis."""
    now = now or dt.datetime.now(dt.timezone.utc)
    local = now.astimezone(KST)
    return (local.hour, local.minute) == (0, 30) and us_trading_day(now) is not None


def us_trading_day(now=None):
    """The New York trading date if a regular session is open today, else None."""
    now = now or dt.datetime.now(dt.timezone.utc)
    day = now.astimezone(NEW_YORK).date()
    if day.weekday() >= 5:
        return None
    try:
        from backend.kiwoom_us_top20_api import _is_us_market_holiday
        if _is_us_market_holiday(day):
            return None
    except Exception:
        pass
    return day


def _is_market_holiday(day):
    try:
        from backend.kiwoom_us_top20_api import _is_us_market_holiday
        return _is_us_market_holiday(day)
    except Exception:
        return False


def previous_close(now=None):
    """16:00 New York on the last trading day before today's New York date.

    Only articles published after it can explain today's move; older ones
    (for example last quarter's earnings reaction) are left out.
    """
    now = now or dt.datetime.now(dt.timezone.utc)
    day = now.astimezone(NEW_YORK).date() - dt.timedelta(days=1)
    while day.weekday() >= 5 or _is_market_holiday(day):
        day -= dt.timedelta(days=1)
    return dt.datetime.combine(day, dt.time(16), tzinfo=NEW_YORK)


def read_state(path=STATE_PATH):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_state(state, path=STATE_PATH):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(path)


# ------------------------------------------------------------------ inputs --

def read_top20(opener=None):
    """Ranking with Kiwoom-verified change rates; fall back to the local file."""
    try:
        request = urllib.request.Request(RANKING_URL, headers={"Origin": "https://gaemigtp-main.pages.dev"})
        opener = opener or urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=ssl._create_unverified_context()))
        with opener.open(request, timeout=30) as response:
            items = json.load(response).get("items") or []
    except Exception:
        data = json.loads(RANKING_FILE.read_text(encoding="utf-8"))
        items = data.get("items") or []
    industries = {}
    try:
        for row in json.loads(RANKING_FILE.read_text(encoding="utf-8")).get("items") or []:
            if isinstance(row, dict) and isinstance(row.get("industry"), str) and row["industry"].strip():
                industries[str(row.get("symbol") or "").upper()] = row["industry"].strip()
    except (OSError, ValueError):
        pass
    rows = []
    for index, item in enumerate(items[:20]):
        symbol = str(item.get("symbol") or "").strip().upper()
        name = str(item.get("name") or "").strip()
        if not SYMBOL.fullmatch(symbol) or not name:
            continue
        change = item.get("change_pct")
        rows.append({
            "rank": item.get("rank") or index + 1, "symbol": symbol, "name": name,
            "price": item.get("price") if type(item.get("price")) in (int, float) else None,
            "change_pct": change if type(change) in (int, float) else None,
            "reference_close_date": item.get("reference_close_date"),
            "industry": (item.get("industry") if isinstance(item.get("industry"), str) else "")
                        or industries.get(symbol, ""),
        })
    return extend_to_top50(rows)


def extend_to_top50(rows, path=TOP100_FILE, limit=ANALYSIS_LIMIT):
    """Add ranks 21-50 from the local TOP100 file (rank/symbol/name only, no prices).

    Change rates for these rows are unknown (None); the model is told so.
    If the file is missing or invalid, the TOP20 rows are used as they are.
    """
    try:
        extra = json.loads(path.read_text(encoding="utf-8")).get("items") or []
    except (OSError, ValueError, AttributeError):
        extra = []
    candidates = list(rows)
    for item in sorted((i for i in extra if isinstance(i, dict) and isinstance(i.get("rank"), int)),
                       key=lambda i: i["rank"]):
        symbol = str(item.get("symbol") or "").strip().upper()
        name = str(item.get("name") or "").strip()
        if SYMBOL.fullmatch(symbol) and name:
            candidates.append({"rank": item["rank"], "symbol": symbol, "name": name, "price": None,
                               "change_pct": None, "reference_close_date": None, "industry": ""})
    out, seen = [], set()
    for row in candidates:
        if len(out) >= limit:
            break
        if row["symbol"] in seen or SAME_COMPANY.get(row["symbol"]) in seen:
            continue
        seen.add(row["symbol"])
        out.append(row)
    return out


def published_at(article):
    raw = str(article.get("published_at") or article.get("pubDate") or "")
    try:
        stamp = dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        try:
            stamp = parsedate_to_datetime(raw)
        except Exception:
            return None
    return stamp if stamp.tzinfo else None


def title_terms(stock):
    terms = {stock["name"], stock["symbol"]}
    try:
        from backend.services.news_identity_registry import resolve_us_news_identity
        terms.update(resolve_us_news_identity(stock["name"]).get("search_terms") or [])
    except Exception:
        pass
    return {str(t).strip().lower() for t in terms if isinstance(t, str) and len(str(t).strip()) >= 2}


def title_names(title, term):
    """Long names match anywhere; short names (3 chars or less) only as a whole word."""
    lowered = title.lower()
    if len(term) > 3:
        return term in lowered
    pattern = r"(?<![0-9a-z가-힣])" + re.escape(term) + r"(?![0-9a-z가-힣])"
    # Korean particles may follow a short name: 메타가, 릴리의 ...
    particle = r"(?<![0-9a-z가-힣])" + re.escape(term) + r"(?:은|는|이|가|을|를|의|도|와|과|에|로|,|·)"
    return bool(re.search(pattern, lowered) or re.search(particle, lowered))


def select_articles(stock, raw, now=None):
    """Restored (owner 2026-12-05, the good NVDA run): articles since the previous close
    whose title names this company, newest first."""
    now = now or dt.datetime.now(dt.timezone.utc)
    since = previous_close(now)
    seen, picked = set(), []
    for article in raw or []:
        if not isinstance(article, dict):
            continue
        title = str(article.get("title") or "").strip()
        url = str(article.get("url") or article.get("originallink") or article.get("link") or "").strip()
        stamp = published_at(article)
        if (not title or not url.startswith(("https://", "http://")) or stamp is None
                or not since <= stamp <= now + dt.timedelta(minutes=5)
                or (url or title) in seen):
            continue
        seen.add(url or title)
        picked.append({**article, "title": title, "url": url, "_published": stamp})
    picked.sort(key=lambda a: a["_published"], reverse=True)
    return picked[:MAX_ARTICLES]


def attach_bodies(articles, reader=None):
    if not articles:
        return articles
    try:
        if reader is None:
            from backend.services.news_detail import read_selected_article_details as reader
        details = reader([{"title": a["title"], "url": a["url"]} for a in articles],
                         limit=len(articles), with_sources=True, skip_links=True)
        for article, detail in zip(articles, details or []):
            text = str((detail or {}).get("text") or "").strip() if isinstance(detail, dict) else ""
            if len(text) >= 300:
                article["body"] = text[:BODY_CHARS]
    except Exception as exc:
        print("[us-news-ai] body_error=" + type(exc).__name__, flush=True)
    return articles


# -------------------------------------------------------------------- model --

def build_user_message(stock, articles, company_profile=None):
    change = stock.get("change_pct")
    direction = ("확인 안 됨" if change is None else
                 "상승" if change > 0 else "하락" if change < 0 else "보합")
    lines = [f"종목: {stock['name']} ({stock['symbol']})", f"오늘 움직임: {direction}"]
    if company_profile:
        lines.append("company_profile: " + company_profile)
    lines += ["", "기사:"]
    budget = TOTAL_CHARS
    for index, article in enumerate(articles, 1):
        stamp = article["_published"].astimezone(KST).strftime("%m-%d %H:%M")
        content = str(article.get("body") or article.get("description") or "")[:max(0, min(BODY_CHARS, budget))]
        budget -= len(content)
        lines.append(f"[{index}] ({article.get('source') or ''}, {stamp}) {article['title']} / {content}")
    return "\n".join(lines)


RESULT_WORDS = re.compile(r"(?:주가\s*)?(?:상승|하락|급등|급락|폭등|폭락|반등)$")


# Only a headline that reports the price move itself is rejected ("…에 상승", "주가 급등");
# a cause such as "UBS 상승 가능성" or "반등 기대" is fine.
MOVE_WORDS = re.compile(r"주가\s*(?:상승|하락|급등|급락|폭등|폭락)|(?:에|로|으로)\s*(?:상승|하락|급등|급락|폭등|폭락)\s*$")


# Detect market-number repetition without banning business figures (revenue,
# production growth, margins, investment, etc.). These are conservative language
# checks, not a replacement for the model's article-grounding instructions.
PERCENT_NUMBER = re.compile(r"[+−-]?\d+(?:\.\d+)?\s*(?:%|퍼센트)")
BUSINESS_METRIC = re.compile(r"매출|이익|수익률|영업|마진|생산|출하|판매|수요|공급|점유율|성장률|가동률|투자|비용|관세|금리")
MARKET_SUBJECT = re.compile(r"주가|주식|종가|시세|거래가|거래되|거래됐|거래되고|전일\s*대비|전장\s*대비|등락률")
DIRECTION_NUMBER = re.compile(r"(?:상승|하락|급등|급락|폭등|폭락|올랐|내렸|오른|내린|오르|떨어|뛰었|밀렸)")
CURRENT_PRICE = re.compile(
    r"(?:현재\s*(?:주가|가격)|주가(?:는|가|를|도)?|주당)\s*(?:약\s*)?"
    r"(?:\$\s*\d[\d,.]*|\d[\d,.]*\s*달러)"
    r"|(?:\$\s*\d[\d,.]*|\d[\d,.]*\s*달러)\s*(?:에|선에서)\s*거래")


def repeats_market_numbers(text):
    # Split clauses so a business metric in another clause cannot mask a move.
    for clause in re.split(r"(?<!\d),(?!\d)|[，;\n]|(?<=[요다])\.\s*", text):
        if CURRENT_PRICE.search(clause) and not re.search(r"목표\s*주가|목표가|공모가|행사가", clause):
            return True
        for number in PERCENT_NUMBER.finditer(clause):
            before = clause[:number.start()]
            after = clause[number.end():]
            subjects = list(re.finditer(
                MARKET_SUBJECT.pattern + "|" + BUSINESS_METRIC.pattern, before))
            subject = subjects[-1].group() if subjects else ""
            if (MARKET_SUBJECT.fullmatch(subject)
                    or (not BUSINESS_METRIC.fullmatch(subject)
                        and DIRECTION_NUMBER.search(after))):
                return True
    return False


def from_approved(result, company_profile=None):
    """The approved one-keyword answer -> the stories shape the site already reads.

    {"headline_keyword", "keywords": [one], "lines": [cause, effect, company], "source_ids"}
    becomes one 'reason' story tagged with the keyword (two lines) plus the company line.
    """
    if not isinstance(result, dict) or "stories" in result:
        return result
    keywords = result.get("keywords")
    lines = result.get("lines")
    keyword = ""
    # The owner prompt (2026-12-05) does not fix the number of keywords: more than one is
    # accepted (not dropped) and all of them are kept in "keywords".
    words = []
    for word in keywords if isinstance(keywords, list) else []:
        word = str(word).replace("#", "").strip() if isinstance(word, str) else ""
        if word and word not in words:
            words.append(word)
    words = words[:1]   # owner 2026-12-07: one keyword only
    keyword = words[0] if words else ""
    out = {"approved": {"headline_keyword": keyword, "keywords": words,
                        "lines": lines},
           "stories": [], "company_profile": ""}
    shaped = isinstance(lines, list) and len(lines) == 3 and all(isinstance(line, str) for line in lines)
    if shaped:
        out["company_profile"] = company_profile or lines[2].strip()
    if shaped:
        out["stories"] = [{"type": "reason", "tag": keyword, "lines": lines[:2],
                           "hashtags": [],
                           "source_ids": result.get("source_ids")}]
    problems = []
    if not keyword:
        problems.append("keyword")
    if not shaped:
        problems.append("lines")
    out["approved"]["problems"] = problems
    return out


def validate(result, article_count, company_terms=()):
    problems = []
    if not isinstance(result, dict):
        return ["not_object"]
    approved = result.get("approved")
    if isinstance(approved, dict):
        problems.extend(approved.get("problems") or [])
    raw_stories = result.get("stories")
    if not isinstance(raw_stories, list):
        return ["stories"]

    # Some Groq responses exceed the requested two-item cap even with a strict
    # schema. Keep only the first evidence-backed story of each allowed type.
    stories = []
    seen_types = set()
    for story in raw_stories:
        if not isinstance(story, dict):
            continue
        kind = story.get("type")
        if kind in ("reason", "issue") and kind not in seen_types:
            stories.append(story)
            seen_types.add(kind)
        if len(stories) == 2:
            break
    if raw_stories and not stories:
        return ["stories"]
    result["stories"] = stories

    for index, story in enumerate(stories):
        prefix = "story_%d_" % index
        kind = story.get("type")
        tag = story.get("tag")
        if not isinstance(tag, str) or not tag.strip():
            problems.append(prefix + "tag")
        else:
            # Preserve natural Korean word spacing in the representative issue label.
            tag = re.sub(r"\s+", " ", tag.strip())
            tag = "#" + tag.lstrip("#").replace("#", "")
            tag = re.sub(r"[^#0-9A-Za-z가-힣_.\- ]", "", tag)
            tag = re.sub(r"\s+", " ", tag).strip()[:40]
            if len(tag) < 2:
                problems.append(prefix + "tag")
            else:
                story["tag"] = tag
        lines = story.get("lines")
        if (not isinstance(lines, list) or len(lines) not in (2, 3)
                or any(not isinstance(line, str) or not 5 <= len(line.strip()) <= 220 for line in lines)):
            problems.append(prefix + "lines")
        elif not isinstance(approved, dict) and any(repeats_market_numbers(line) for line in lines):
            problems.append(prefix + "market_numbers")
        hashtags = story.get("hashtags")
        if (not isinstance(hashtags, list)
                or any(not isinstance(tag, str) or not 2 <= len(tag.strip()) <= 40 for tag in hashtags)):
            problems.append(prefix + "hashtags")
        ids = story.get("source_ids")
        if (not isinstance(ids, list) or not ids
                or any(type(item_id) is not int or not 1 <= item_id <= article_count for item_id in ids)):
            problems.append(prefix + "source_ids")
    profile = result.get("company_profile")
    if not isinstance(profile, str) or (profile.strip() and not 5 <= len(profile.strip()) <= 160):
        problems.append("company_profile")
    return problems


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
                 "User-Agent": "gaemiGTP-us-news-ai/1.0"}, method="POST")
    # No automatic repeat of a paid request, like the original analysis.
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


# ----------------------------------------------------------------- results --

def stock_payload(stock, day, now, *, status, result=None, articles=(), tokens=None, diagnostics=None):
    payload = {
        "ok": status == "ok", "status": status, "market": "US", "exchange_day": day.isoformat(),
        "generated_at": now.isoformat(), "rank": stock["rank"], "symbol": stock["symbol"],
        "name": stock["name"], "price": stock.get("price"), "change_pct": stock.get("change_pct"),
        "reference_close_date": stock.get("reference_close_date"), "model": MODEL,
    }
    if stock.get("industry"):
        payload["industry"] = stock["industry"]
    if result:
        stories = []
        for story in result.get("stories") or []:
            used = set(story.get("source_ids") or [])
            stories.append({
                "type": story["type"], "tag": story["tag"].strip(),
                "lines": [line.strip() for line in story["lines"]],
                "hashtags": [tag.strip() for tag in story.get("hashtags") or [] if tag.strip()],
                "sources": [{
                    "title": article["title"], "url": article["url"],
                    "source": str(article.get("source") or "")[:80],
                    "published_at": article["_published"].isoformat(),
                } for i, article in enumerate(articles, 1) if i in used],
            })
        payload["stories"] = stories
        approved = result.get("approved")
        if isinstance(approved, dict) and approved.get("keywords"):
            lines = approved.get("lines") if isinstance(approved.get("lines"), list) else []
            payload.update(headline_keyword=approved["headline_keyword"], keywords=list(approved["keywords"]),
                           lines=[line.strip() for line in lines[:2]] + [result.get("company_profile") or ""])
    if tokens is not None:
        payload["tokens"] = tokens
    if diagnostics:
        payload["diagnostics"] = diagnostics
    return payload


KEEP_HOURS = 24   # earlier analyses stay on the list this long (the site rotates a stock's keywords)


def read_r2_json(object_key, uploader=None):
    """One JSON object from R2 (signed GET). Raises when it cannot be read."""
    import hashlib, hmac
    if uploader is None:
        from backend.services import r2_news_uploader as uploader
    now = dt.datetime.now(dt.timezone.utc)
    amz_date, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    empty = hashlib.sha256(b"").hexdigest()
    host = f"{uploader.ACCOUNT_ID}.r2.cloudflarestorage.com"
    uri = f"/{uploader.BUCKET}/{object_key}"
    headers = f"host:{host}\nx-amz-content-sha256:{empty}\nx-amz-date:{amz_date}\n"
    signed = "host;x-amz-content-sha256;x-amz-date"
    canonical = "\n".join(("GET", uri, "", headers, signed, empty))
    scope = f"{day}/auto/s3/aws4_request"
    to_sign = "\n".join(("AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canonical.encode()).hexdigest()))
    key = uploader._sign(("AWS4" + os.environ["R2_SECRET_ACCESS_KEY"]).encode(), day)
    for part in ("auto", "s3", "aws4_request"):
        key = uploader._sign(key, part)
    signature = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
    request = urllib.request.Request(uploader.ENDPOINT + uri, headers={
        "Authorization": f"AWS4-HMAC-SHA256 Credential={os.environ['R2_ACCESS_KEY_ID']}/{scope}, "
                         f"SignedHeaders={signed}, Signature={signature}",
        "x-amz-content-sha256": empty, "x-amz-date": amz_date})
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read(3_000_000))


def read_previous_items(uploader=None):
    """The AI list now on R2 (news/ai/us/TOP20.json), or [] when it cannot be read."""
    try:
        data = read_r2_json("news/ai/us/TOP20.json", uploader=uploader)
        items = data.get("items") if isinstance(data, dict) else None
        return items if isinstance(items, list) else []
    except Exception as exc:
        print("[us-news-ai] previous_list_unavailable=" + type(exc).__name__, flush=True)
        return []


def recent_items(items, now, hours=KEEP_HOURS):
    """Earlier 'ok' analyses generated within the last `hours` (kept next to the new ones)."""
    out = []
    for item in items or []:
        try:
            when = dt.datetime.fromisoformat(str(item.get("generated_at")).replace("Z", "+00:00"))
        except (AttributeError, ValueError):
            continue
        if item.get("status") == "ok" and dt.timedelta(0) <= now - when <= dt.timedelta(hours=hours):
            out.append(item)
    return out


def upload_json(payload, object_key, uploader=None):
    if uploader is None:
        from backend.services.r2_news_uploader import upload_file as uploader
    path = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json", delete=False) as handle:
            path = Path(handle.name)
            json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
        if not uploader(path, object_key=object_key):
            raise RuntimeError("r2_upload_failed")
    finally:
        if path is not None:
            path.unlink(missing_ok=True)


# -------------------------------------------------------------- collection --
# Owner decision 2026-12-05: collect the trading-value TOP50 news eight times a day
# at 01,04,07,10,13,16,19,22 Korea time (the timer), and keep 24 hours of it in
# R2 news/stocks/us/{SYMBOL}.json (the original worker's object and item shape).

NEWS_KEEP_HOURS = 24
COLLECT_PACE_SECONDS = 10    # the original worker's pause between stocks


def news_item(article, now):
    """The original worker's stored article shape, plus when it was first collected."""
    if not isinstance(article, dict):
        return None
    url = str(article.get("url") or article.get("originallink") or article.get("link") or "").strip()
    title = str(article.get("title") or "").strip()
    if not title or not url.startswith(("https://", "http://")):
        return None
    return {
        "title": title,
        "description": str(article.get("description") or ""),
        "url": url,
        "published_at": str(article.get("published_at") or article.get("pubDate") or ""),
        "source": str(article.get("source") or ""),
        "collected_at": now.isoformat(),
    }


def merge_news(previous, fresh, now, hours=NEWS_KEEP_HOURS):
    """New articles plus stored ones from the last `hours`; one copy per link, newest first."""
    merged, seen = [], set()
    first_seen = {}
    for item in previous or []:
        if isinstance(item, dict) and item.get("url") and item.get("collected_at"):
            first_seen.setdefault(item["url"], item["collected_at"])
    for item in list(fresh) + list(previous or []):
        if not isinstance(item, dict) or not item.get("url") or item["url"] in seen:
            continue
        item = {**item, "collected_at": first_seen.get(item["url"], item.get("collected_at") or now.isoformat())}
        stamp = published_at(item)
        if stamp is None:
            try:
                stamp = dt.datetime.fromisoformat(str(item["collected_at"]).replace("Z", "+00:00"))
            except ValueError:
                continue
        if not now - dt.timedelta(hours=hours) <= stamp <= now + dt.timedelta(minutes=5):
            continue
        seen.add(item["url"])
        merged.append((stamp, item))
    merged.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in merged]


def read_stored_news(symbol, reader=read_r2_json):
    try:
        data = reader(f"news/stocks/us/{symbol}.json")
    except Exception as exc:
        print("[us-news-collect] %s previous_unavailable=%s" % (symbol, type(exc).__name__), flush=True)
        return []
    items = data.get("items") if isinstance(data, dict) else None
    return items if isinstance(items, list) else []


def collect_stock(stock, *, fetch=None, read_stored=read_stored_news, upload=upload_json, now=None):
    """Fetch one stock's news, add it to the stored 24 hours and upload. Returns the count."""
    if fetch is None:
        from backend.services.news_feed import fetch_stock_news as fetch
    now = now or dt.datetime.now(dt.timezone.utc)
    raw = fetch(stock["name"], market="미국", limit=50, raise_on_error=True) or []
    fresh = [item for item in (news_item(a, now) for a in raw) if item]
    items = merge_news(read_stored(stock["symbol"]), fresh, now)
    if not items:
        return 0
    upload({"ok": True, "source": "existing_us_stock_news", "market": "US",
            "stock_name": stock["name"], "symbol": stock["symbol"],
            "generated_at": now.isoformat(), "count": len(items), "items": items},
           f"news/stocks/us/{stock['symbol']}.json")
    return len(items)


def collect(*, top20=read_top20, collect_one=collect_stock, sleeper=time.sleep, clock=None):
    stocks = top20()
    if not stocks:
        raise RuntimeError("top20_unavailable")
    counts = {"ok": 0, "empty": 0, "failed": 0}
    for index, stock in enumerate(stocks):
        if index:
            sleeper(COLLECT_PACE_SECONDS)
        try:
            kept = collect_one(stock, now=clock() if clock else None)
            counts["ok" if kept else "empty"] += 1
            print("[us-news-collect] %s kept=%d" % (stock["symbol"], kept), flush=True)
        except Exception as exc:
            counts["failed"] += 1
            print("[us-news-collect] %s error=%s" % (stock["symbol"], type(exc).__name__), flush=True)
    print("[us-news-collect] done stocks=%d counts=%s" % (len(stocks), counts), flush=True)
    return counts


# ---------------------------------------------------------------- intros --

def read_manual_intros(path=MANUAL_INTROS_PATH):
    """Hand-edited intros {SYMBOL: sentence}; missing or broken file means none."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {symbol: text.strip() for symbol, text in data.items()
            if isinstance(symbol, str) and SYMBOL.fullmatch(symbol)
            and isinstance(text, str) and 5 <= len(text.strip()) <= 160}


def intro_map(ai_profiles, manual):
    """Hand-edited sentences win over model-written ones."""
    merged = {symbol: text for symbol, text in (ai_profiles or {}).items()
              if isinstance(text, str) and text.strip()}
    merged.update(manual)
    return merged


def publish_profiles(ai_profiles, manual, now, upload=None):
    upload = upload or upload_json
    items = {}
    for symbol, text in sorted(intro_map(ai_profiles, manual).items()):
        items[symbol] = {"intro": text, "source": "manual" if symbol in manual else "ai"}
    upload({"ok": True, "generated_at": now.isoformat(), "items": items}, PROFILES_KEY)
    return len(items)


BAD_KEYWORD = re.compile(r"주가|상승|하락|급등|급락|폭등|폭락|반등|순매수|순매도|평균|거래량|이동평균")


def keyword_in_titles(keyword, articles, source_ids):
    """The keyword is a plain event: no price/flow/chart words, and all its words (2+ letters) are in the
    titles of the cited articles (all given articles when none is cited). Owner 2026-12-07."""
    if not keyword or BAD_KEYWORD.search(keyword):
        return False
    ids = [i for i in (source_ids or []) if type(i) is int and 1 <= i <= len(articles)]
    titles = " ".join(articles[i - 1]["title"] for i in ids) if ids else " ".join(a["title"] for a in articles)
    titles = titles.replace(" ", "").lower()
    words = [w for w in re.split(r"[\s·,/]+", keyword) if len(w) >= 2]
    return bool(words) and all(w.lower() in titles for w in words)


def percent_off(change_pct, lines):
    """A % figure far bigger than today's move (e.g. a month-long fall written as today's), business
    figures (sales, profit...) excepted. Limit: the larger of 2 and 3x today's move."""
    limit = max(2.0, 3 * abs(change_pct or 0))
    for line in lines:
        for clause in re.split(r"(?<!\d),(?!\d)|[，;\n]", line):
            if BUSINESS_METRIC.search(clause):
                continue
            for number in re.findall(r"(\d+(?:\.\d+)?)\s*(?:%|퍼센트|프로)", clause):
                if float(number) > limit:
                    return True
    return False


def ask_ai(groq, message, sleeper=time.sleep):
    """One request; a failed request (RuntimeError, e.g. groq_http_429) is asked once more after a pause."""
    try:
        return groq(message)
    except RuntimeError as exc:
        print("[us-news-ai] ai_request_failed=%s retry" % exc, flush=True)
        sleeper(30)
        return groq(message)


def news_style(result, has_profile=False):
    """뉴스 기사체: the cause and effect lines (and the company line the AI wrote itself) end with "다."

    해요체 ("~했어요.") and 반말 ("~했어.") fail. The stored company profile is not checked.
    """
    lines = result.get("lines") if isinstance(result, dict) else None
    if not isinstance(lines, list) or not lines:
        return True   # nothing to check (an empty answer or a bad shape is handled elsewhere)
    checked = lines[:2] if has_profile else lines[:3]
    return all(isinstance(l, str) and re.search("다[.!?]?\\s*$", l.strip()) for l in checked)


def analyze_stock(stock, profiles, *, fetch=None, reader=None, groq=call_groq, now=None):
    """Returns (status, result, articles, tokens, diagnostics).

    Reads the news collected and kept for 24 hours (news/stocks/us/{SYMBOL}.json).
    One request; only a wrong tone (not 뉴스 기사체) is asked once more, and still wrong -> not published.
    """
    if fetch is None:
        fetch = lambda stock: read_stored_news(stock["symbol"])
    raw = fetch(stock) or []
    articles = attach_bodies(select_articles(stock, raw, now=now), reader=reader)
    diagnostics = {"fetched": len(raw), "articles": len(articles),
                   "bodies": sum(1 for a in articles if a.get("body")), "attempts": 0}
    if not articles:
        return "no_news", None, [], None, diagnostics
    message = build_user_message(stock, articles, profiles.get(stock["symbol"]))
    diagnostics["attempts"] = 1
    result, tokens = ask_ai(groq, message)
    has_profile = bool(profiles.get(stock["symbol"]))
    if not news_style(result, has_profile):
        diagnostics["attempts"] = 2
        result, more = ask_ai(groq, message)
        tokens = (tokens or 0) + (more or 0)
        if not news_style(result, has_profile):
            diagnostics["problems"] = ["tone"]
            print("[us-news-ai] %s invalid=['tone']" % stock["symbol"], flush=True)
            return "invalid", None, articles, tokens, diagnostics
    if (isinstance(result, dict) and "stories" not in result
            and not result.get("keywords") and not result.get("lines")):
        # The prompt's "no reason in the articles" answer (empty lists): nothing is published.
        return "no_news", None, articles, tokens, diagnostics
    if isinstance(result, dict) and "stories" not in result:
        first = [k for k in (result.get("keywords") or []) if isinstance(k, str)]
        lines = [l for l in (result.get("lines") or []) if isinstance(l, str)]
        if (first and not keyword_in_titles(first[0].replace("#", "").strip(), articles, result.get("source_ids"))) \
                or percent_off(stock.get("change_pct"), lines[:2]):
            diagnostics["dropped"] = "keyword_or_number"
            return "no_news", None, articles, tokens, diagnostics
    result = from_approved(result, profiles.get(stock["symbol"]))
    if isinstance(result, dict) and profiles.get(stock["symbol"]):
        result["company_profile"] = profiles[stock["symbol"]]
    problems = validate(result, len(articles))
    if problems:
        diagnostics["problems"] = problems
        print("[us-news-ai] %s invalid=%s" % (stock["symbol"], problems), flush=True)
        return "invalid", None, articles, tokens, diagnostics
    if not result["stories"]:
        return "no_news", None, articles, tokens, diagnostics
    return "ok", result, articles, tokens, diagnostics


def run(now=None, *, top20=read_top20, analyze=analyze_stock, upload=upload_json,
        state_path=STATE_PATH, sleeper=time.sleep, force=False, clock=None,
        read_manual=read_manual_intros, manual_path=MANUAL_INTROS_PATH, previous=read_previous_items,
        monotonic=time.monotonic):
    if force:
        print("[us-news-ai] force_disabled", flush=True)
        return {"status": "force_disabled"}
    now = now or dt.datetime.now(dt.timezone.utc)
    day = us_trading_day(now)
    if day is None:
        print("[us-news-ai] not_a_trading_day", flush=True)
        return {"status": "not_trading_day"}
    if not ai_due(now):
        print("[us-news-ai] outside_0030_kst_slot", flush=True)
        return {"status": "not_due"}
    state = read_state(state_path)
    if state.get("last_day") == day.isoformat():
        print("[us-news-ai] already_ran day=" + day.isoformat(), flush=True)
        return {"status": "already_ran"}
    stocks = top20()
    if not stocks:
        raise RuntimeError("top20_unavailable")
    # Reserve the day before any paid request; a crash never repeats it.
    state["last_day"] = day.isoformat()
    state.setdefault("profiles", {})
    write_state(state, state_path)
    manual = read_manual(manual_path)
    items, counts = [], {}
    # Earlier analyses of the last 24 hours stay on the list after the new ones,
    # so a new run never wipes them (the site rotates a stock's keywords).
    kept = recent_items(previous(), now)

    def publish_intros():
        try:
            publish_profiles(state["profiles"], manual, clock() if clock else now, upload=upload)
        except Exception as exc:
            print("[us-news-ai] profiles_upload_error=" + type(exc).__name__, flush=True)

    # Hand edits reach the site on the next run even if no new stock appears.
    publish_intros()

    def publish_list(done):
        upload({"ok": True, "market": "US", "exchange_day": day.isoformat(),
                "generated_at": now.isoformat(), "complete": done, "counts": dict(counts),
                "items": items + [k for k in kept if (k.get("symbol"), k.get("generated_at"))
                                  not in {(i.get("symbol"), i.get("generated_at")) for i in items}]},
               "news/ai/us/TOP20.json")

    last_start = None
    for stock in stocks:
        if last_start is not None:
            remaining = PACE_SECONDS - (monotonic() - last_start)
            if remaining > 0:
                sleeper(remaining)
        last_start = monotonic()
        stock_time = clock() if clock else now
        try:
            status, result, articles, tokens, diagnostics = analyze(stock, intro_map(state["profiles"], manual))
        except Exception as exc:
            print("[us-news-ai] %s error=%s %s" % (stock["symbol"], type(exc).__name__, str(exc)[:80]), flush=True)
            status, result, articles, tokens, diagnostics = "failed", None, [], None, None
        payload = stock_payload(stock, day, stock_time, status=status, result=result, articles=articles,
                                tokens=tokens, diagnostics=diagnostics)
        if status == "ok":
            new_intro = (stock["symbol"] not in state["profiles"]
                         and stock["symbol"] not in manual
                         and isinstance(result.get("company_profile"), str)
                         and result["company_profile"].strip())
            if new_intro:
                state["profiles"][stock["symbol"]] = result["company_profile"].strip()
                write_state(state, state_path)
            if new_intro:
                publish_intros()
            try:
                upload(payload, f"news/ai/us/{stock['symbol']}.json")
            except Exception as exc:
                print("[us-news-ai] %s upload_error=%s" % (stock["symbol"], type(exc).__name__), flush=True)
        counts[status] = counts.get(status, 0) + 1
        items.append(payload)
        print("[us-news-ai] %s %s tokens=%s" % (stock["symbol"], status, tokens), flush=True)
        # Publish after every stock so a new article appears every three minutes.
        if status == "ok":
            try:
                publish_list(False)
            except Exception as exc:
                print("[us-news-ai] list_upload_error=" + type(exc).__name__, flush=True)
    publish_list(True)
    print("[us-news-ai] done day=%s counts=%s" % (day.isoformat(), counts), flush=True)
    return {"status": "done", "counts": counts}



def test_single_stock(symbol, *, now=None, top20=read_top20, analyze=analyze_stock):
    """Analyse exactly one stock; never publish or change saved profiles/state."""
    symbol = symbol.strip().upper()
    if not SYMBOL.fullmatch(symbol):
        raise ValueError("invalid_test_symbol")
    stock = next((row for row in top20() if row.get("symbol") == symbol), None)
    if stock is None:
        raise ValueError("test_symbol_missing_from_current_top20")
    now = now or dt.datetime.now(dt.timezone.utc)
    profiles = intro_map(read_state().get("profiles") or {}, read_manual_intros())
    status, result, articles, tokens, diagnostics = analyze(stock, profiles, now=now)
    return {"test_run": True, "published": False, "symbol": symbol, "status": status,
            "stories": (result or {}).get("stories", []),
            "company_profile": (result or {}).get("company_profile", profiles.get(symbol, "")),
            "sources": [{"title": a["title"], "url": a["url"]} for a in articles],
            "tokens": tokens, "diagnostics": diagnostics}


def main():
    app_root = str(Path(__file__).resolve().parents[1])
    if app_root not in sys.path:
        sys.path.insert(0, app_root)
    try:
        if "--force" in sys.argv[1:]:
            print("[us-news-ai] force_disabled", flush=True)
            return 2
        if "--test-symbol" in sys.argv[1:]:
            import argparse
            parser = argparse.ArgumentParser(description="One-stock AI news test without publishing")
            parser.add_argument("--test-symbol", required=True)
            args = parser.parse_args()
            outcome = test_single_stock(args.test_symbol)
            print(json.dumps(outcome, ensure_ascii=False, indent=2))
            return 0 if outcome["status"] in ("ok", "no_news") else 1
        if sys.argv[1:] == ["--collect"]:
            # Collection never invokes AI, even during the analysis start minute.
            collect(clock=lambda: dt.datetime.now(dt.timezone.utc))
            return 0
        if sys.argv[1:] == ["--scheduled"]:
            run(clock=lambda: dt.datetime.now(dt.timezone.utc))
            return 0
        if "--publish-profiles" in sys.argv[1:]:
            # No AI call: republish the saved intros (after a hand edit).
            count = publish_profiles(read_state(STATE_PATH).get("profiles") or {},
                                     read_manual_intros(), dt.datetime.now(dt.timezone.utc))
            print("[us-news-ai] profiles_published=%d" % count, flush=True)
            return 0
        print("[us-news-ai] use --collect or --scheduled; manual analysis disabled", flush=True)
        return 2
    except Exception as exc:
        print("[us-news-ai] failed=" + type(exc).__name__, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
