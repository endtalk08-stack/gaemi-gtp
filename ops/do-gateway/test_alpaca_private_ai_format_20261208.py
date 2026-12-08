#!/usr/bin/env python3
"""One-off, output-only test of the existing Alpaca private-news AI format.

Uses the live Alpaca News API and the production Alpaca prompt/model/input shape.
It writes no news rows, company profiles, R2 objects, or public articles. The only
persistent write is the normal shared AI usage reservation/accounting row, so the
production worker's existing rate and token budget remains authoritative.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

APP = Path("/opt/gaemigtp-news/app")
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

from backend import us_alpaca_private as alpaca  # noqa: E402
from backend.us_alpaca_public_export import cached_profiles, shared_profiles, valid_profile  # noqa: E402

MAX_PAGES = 6
PAGE_SIZE = 50
BATCH_SIZE = 3
GENERIC_KEYWORDS = {"호재", "악재", "ai악재", "ai호재", "이슈", "시장불안"}


def utc_iso(timestamp: float) -> str:
    return dt.datetime.fromtimestamp(timestamp, dt.timezone.utc).isoformat()


def fetch_articles(key: str, secret: str, now: float, opener=urllib.request.urlopen):
    """Use the same Alpaca REST endpoint, window, content flag and page cap as catchup()."""
    query = {
        "start": utc_iso(now - alpaca.DAY),
        "end": utc_iso(now),
        "limit": PAGE_SIZE,
        "include_content": "true",
        "sort": "desc",
    }
    articles = []
    for _ in range(MAX_PAGES):
        request = urllib.request.Request(
            "https://data.alpaca.markets/v1beta1/news?" + urllib.parse.urlencode(query),
            headers={
                "APCA-API-KEY-ID": key,
                "APCA-API-SECRET-KEY": secret,
                "Accept": "application/json",
            },
        )
        with opener(request, timeout=15) as response:
            data = json.load(response)
        if not isinstance(data, dict) or not isinstance(data.get("news"), list):
            raise RuntimeError("alpaca_invalid_news_response")
        articles.extend(row for row in data["news"] if isinstance(row, dict))
        token = data.get("next_page_token")
        if not token:
            break
        query["page_token"] = token
    return articles


def existing_article_keys(db):
    """Mirror the production UNIQUE id/fingerprint/source_url checks without writing."""
    ids, fingerprints, urls = set(), set(), set()
    for ident, fingerprint, url in db.execute(
        "SELECT id, fingerprint, source_url FROM news"
    ):
        ids.add(str(ident))
        if fingerprint:
            fingerprints.add(str(fingerprint))
        if url:
            urls.add(str(url))
    return ids, fingerprints, urls


def build_memory_queue(articles, names, now, existing_keys=None):
    """Run the production accept() filter against an in-memory SQLite database only."""
    existing_keys = existing_keys or (set(), set(), set())
    existing_ids, existing_fingerprints, existing_urls = existing_keys
    stats = Counter()
    memory = alpaca.connect_db(":memory:")
    for article in articles:
        stats["rest_received"] += 1
        title = alpaca.clean(article.get("headline"))
        ident = str(article.get("id") or "")
        fingerprint = alpaca.digest(alpaca.norm(title)) if title else ""
        url = str(article.get("url") or "")
        if (
            ident in existing_ids
            or fingerprint in existing_fingerprints
            or (url and url in existing_urls)
        ):
            stats["already_in_pilot"] += 1
            continue
        alpaca.accept(memory, article, names, now, stats)

    rows = memory.execute(
        "SELECT id, created, ticker, input, source_url FROM news "
        "WHERE status='queued' ORDER BY created ASC LIMIT ?",
        (BATCH_SIZE,),
    ).fetchall()
    memory.close()
    return rows, stats


def make_production_inputs(rows, names, profiles):
    """Reproduce the input enrichment in backend.us_alpaca_private.process()."""
    inputs = [dict(json.loads(row[3]), id=index + 1) for index, row in enumerate(rows)]
    for item in inputs:
        symbols = item.get("tickers") or [item["ticker"]]
        item["company_profiles"] = {symbol: profiles[symbol] for symbol in symbols if symbol in profiles}
        item["missing_profiles"] = [symbol for symbol in symbols if symbol not in profiles]
        item["company_names"] = {
            symbol: names.get(symbol, item["name"] if symbol == item["ticker"] else symbol)
            for symbol in symbols
        }
    return inputs


def build_payload(inputs):
    """Use the exact model, prompt and request settings from the production processor."""
    return {
        "model": alpaca.MODEL,
        "messages": [
            {"role": "system", "content": alpaca.PROMPT},
            {"role": "user", "content": json.dumps(inputs, ensure_ascii=False)},
        ],
        "max_completion_tokens": alpaca.MAX_OUTPUT,
        "temperature": 0.2,
        "reasoning_effort": "none",
        "response_format": {"type": "json_object"},
        "stream": False,
    }


def validate_result(result, inputs):
    items = result.get("items") if isinstance(result, dict) else None
    if not isinstance(items, list) or len(items) != len(inputs):
        raise RuntimeError("invalid_result_item_count")
    expected = list(range(1, len(inputs) + 1))
    if not all(isinstance(item, dict) and type(item.get("id")) is int for item in items):
        raise RuntimeError("invalid_result_ids")
    actual = sorted(item["id"] for item in items)
    if actual != expected:
        raise RuntimeError("invalid_result_ids")
    for item in items:
        if not isinstance(item.get("publish"), bool):
            raise RuntimeError("invalid_publish_flag")
        if item["publish"] is not True:
            continue
        title = alpaca.clean(item.get("title"))
        lines = item.get("lines")
        keyword = alpaca.clean(item.get("keyword"))
        category = item.get("category")
        if not title:
            raise RuntimeError("missing_title")
        if not isinstance(lines, list) or len(lines) != 2:
            raise RuntimeError("invalid_two_sentence_body")
        if not all(isinstance(line, str) and alpaca.clean(line) for line in lines):
            raise RuntimeError("empty_body_sentence")
        if category not in alpaca.CATEGORIES:
            raise RuntimeError("invalid_category")
        if (
            not keyword
            or len(keyword) > 100
            or not 2 <= len(keyword.split()) <= 4
            or alpaca.norm(keyword) in GENERIC_KEYWORDS
        ):
            raise RuntimeError("invalid_keyword")
        if not isinstance(item.get("company_profiles", {}), dict):
            raise RuntimeError("invalid_company_profiles")
    return items


def would_be_status(item, source, db, existing_own, now):
    """Apply the production acceptance/duplicate checks without saving the result."""
    title = alpaca.clean(item.get("title"))
    lines = item.get("lines")
    lines = [alpaca.clean(line) for line in lines] if isinstance(lines, list) and len(lines) == 2 else []
    summary = "\n\n".join(lines) if len(lines) == 2 and all(lines) else ""
    keyword = alpaca.clean(item.get("keyword"))
    category = item.get("category")
    state = "rejected"
    if (
        item.get("publish") is True
        and title
        and summary
        and keyword
        and category in alpaca.CATEGORIES
        and len(keyword) <= 100
        and alpaca.norm(keyword) not in GENERIC_KEYWORDS
    ):
        event = alpaca.digest(source["ticker"] + "|" + str(category) + "|" + alpaca.norm(keyword))
        prior = db.execute(
            "SELECT 1 FROM news WHERE event=? AND status='private_ready' AND created>?",
            (event, now - alpaca.DAY),
        ).fetchone()
        state = "review_duplicate" if prior else "private_ready"
        if alpaca.cross_match(
            existing_own,
            source.get("tickers") or [source["ticker"]],
            title,
            keyword,
            category,
        ):
            state = "review_existing_news"
    return state, summary


def make_public_feed_preview(item, source_row, source_input, profiles):
    """Build the exact public Alpaca exporter item in memory; never upload it."""
    lines = item.get("lines")
    lines = [alpaca.clean(line) for line in lines] if isinstance(lines, list) and len(lines) == 2 else []
    if not all(lines):
        return None
    summary = "\n\n".join(lines)
    effective_profiles = dict(profiles)
    generated = item.get("company_profiles")
    if isinstance(generated, dict):
        for symbol in source_input.get("missing_profiles", []):
            if symbol not in effective_profiles and valid_profile(generated.get(symbol)):
                effective_profiles[symbol] = generated[symbol].strip()
    raw_tickers = source_input.get("tickers") or [source_input["ticker"]]
    tickers = list(dict.fromkeys(
        symbol for symbol in raw_tickers if isinstance(symbol, str) and symbol
    ))[:5]
    return {
        "id": alpaca.digest(("alpaca:" + str(source_row[0])).encode().hex())[:16],
        "source": "개미지티피",
        "category": item.get("category"),
        "title": alpaca.clean(item.get("title")),
        "summary": summary,
        "body": summary,
        "article_format": "ai_body",
        "company_profiles": {
            symbol: effective_profiles[symbol] for symbol in tickers if symbol in effective_profiles
        },
        "keyword": alpaca.clean(item.get("keyword"))[:60],
        "issues": [alpaca.clean(item.get("keyword"))[:40]],
        "tickers": tickers,
        "url": "",
        "markets": [],
        "published_at": utc_iso(source_row[1]),
    }


def main():
    if alpaca.MODEL != "qwen/qwen3.8-27b":
        raise RuntimeError("unexpected_alpaca_model:" + str(alpaca.MODEL))

    key = alpaca.first(
        "APCA_API_KEY_ID", "ALPACA_API_KEY_ID", "ALPACA_API_KEY", "ALPACA_KEY_ID", "ALPACA_KEY"
    )
    secret = alpaca.first(
        "APCA_API_SECRET_KEY", "ALPACA_API_SECRET_KEY", "ALPACA_API_SECRET", "ALPACA_SECRET_KEY", "ALPACA_SECRET"
    )
    groq = alpaca.first("GROQ_API_KEY")
    if not all((key, secret, groq)):
        raise RuntimeError("credentials_missing")

    path = alpaca.ROOT / "pilot.sqlite3"
    if not path.is_file():
        raise RuntimeError("alpaca_pilot_db_missing")

    now = time.time()
    names = alpaca.ranking()
    articles = fetch_articles(key, secret, now)
    db = alpaca.connect_db(path)
    try:
        queued = db.execute(
            "SELECT count(*) FROM news WHERE status='queued' AND created>?",
            (now - alpaca.DAY,),
        ).fetchone()[0]
        if queued:
            print("ALPACA_AI_TEST_SKIPPED=production_queue_not_empty", flush=True)
            print("QUEUED_ARTICLES=" + str(queued), flush=True)
            return

        existing_keys = existing_article_keys(db)
        rows, stats = build_memory_queue(articles, names, now, existing_keys)
        print("TEST=Alpaca_private_news_AI_format", flush=True)
        print("MODEL=" + alpaca.MODEL, flush=True)
        print("ALPACA_REST_ARTICLES=" + str(len(articles)), flush=True)
        print("FILTER_STATS=" + json.dumps(dict(stats), ensure_ascii=False), flush=True)
        print("SELECTED_BATCH=" + str(len(rows)), flush=True)
        if not rows:
            print("RESULT=NO_NEW_ELIGIBLE_TOP100_ARTICLES; MODEL_NOT_CALLED", flush=True)
            return

        profiles = {**cached_profiles(db), **shared_profiles(path)}
        inputs = make_production_inputs(rows, names, profiles)
        payload = build_payload(inputs)
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        amount = len(raw) + alpaca.MAX_OUTPUT + 256
        if amount > alpaca.MINUTE_TOKENS:
            raise RuntimeError("request_too_large")

        # Reserve through the production limiter. This records usage only and prevents
        # the live worker from making a competing Groq request in the same 60-second slot.
        usage_id = alpaca.reserve(db, amount, time.time())
        if usage_id is None:
            print("ALPACA_AI_TEST_SKIPPED=production_token_or_rate_limit", flush=True)
            return

        request = urllib.request.Request(
            "https://api.groq.com/openai/v1/chat/completions",
            data=raw,
            headers={
                "Authorization": "Bearer " + groq.strip(),
                "Content-Type": "application/json",
                "User-Agent": alpaca.UA,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                reply = json.load(response)
                remaining = response.headers.get("x-ratelimit-remaining-tokens")
                requests_left = response.headers.get("x-ratelimit-remaining-requests")
            actual = (reply.get("usage") or {}).get("total_tokens")
            db.execute("UPDATE usage SET actual=? WHERE id=?", (actual, usage_id))
            if (
                (remaining is not None and int(remaining) < 2000)
                or (requests_left is not None and int(requests_left) < 50)
            ):
                db.execute("INSERT OR REPLACE INTO control VALUES('pause',?)", (time.time() + 3600,))
            db.commit()

            choice = reply["choices"][0]
            if choice.get("finish_reason") == "length":
                raise RuntimeError("groq_truncated")
            result = json.loads(choice["message"]["content"])
            items = validate_result(result, inputs)
            existing_own = alpaca.own_news(Counter())
            reported = []
            public_preview = []
            for item in items:
                source_index = item["id"] - 1
                source = inputs[source_index]
                source_row = rows[source_index]
                state, summary = would_be_status(item, source, db, existing_own, now)
                reported.append({
                    "id": item["id"],
                    "publish": item["publish"],
                    "would_be_status": state,
                    "category": item.get("category"),
                    "title": item.get("title"),
                    "lines": item.get("lines"),
                    "summary": summary,
                    "keyword": item.get("keyword"),
                    "company_profiles": item.get("company_profiles", {}),
                })
                if state == "private_ready":
                    preview = make_public_feed_preview(item, source_row, source, profiles)
                    if preview:
                        public_preview.append(preview)

            print("ARTICLE_INPUTS=" + json.dumps([
                {
                    "id": index + 1,
                    "ticker": row[2],
                    "tickers": json.loads(row[3]).get("tickers"),
                    "company": json.loads(row[3]).get("name"),
                    "headline": json.loads(row[3]).get("headline"),
                    "published_at": utc_iso(row[1]),
                    "url": row[4],
                    "summary_chars": len(json.loads(row[3]).get("summary") or ""),
                    "body_chars": len(json.loads(row[3]).get("body") or ""),
                }
                for index, row in enumerate(rows)
            ], ensure_ascii=False), flush=True)
            print("MODEL_TOKENS=" + str(actual), flush=True)
            print("AI_RESULT_BEGIN", flush=True)
            print(json.dumps({"items": reported}, ensure_ascii=False, indent=2), flush=True)
            print("AI_RESULT_END", flush=True)
            print("PUBLIC_FEED_PREVIEW_BEGIN", flush=True)
            print(json.dumps({"items": public_preview}, ensure_ascii=False, indent=2), flush=True)
            print("PUBLIC_FEED_PREVIEW_END", flush=True)
            print(
                "WRITE_SCOPE=usage_accounting_only;NEWS_ROWS=0;PROFILE_ROWS=0;R2=0;PUBLICATION=0;SERVICE_CHANGES=0",
                flush=True,
            )
        except urllib.error.HTTPError as exc:
            db.execute(
                "INSERT OR REPLACE INTO control VALUES('pause',?)",
                (time.time() + (3600 if exc.code == 429 else alpaca.DAY),),
            )
            db.commit()
            print("ALPACA_AI_TEST_HTTP_ERROR=" + str(exc.code), flush=True)
            raise
        except Exception:
            db.execute("INSERT OR REPLACE INTO control VALUES('pause',?)", (time.time() + 3600,))
            db.commit()
            raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
