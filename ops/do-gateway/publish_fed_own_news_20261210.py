#!/usr/bin/env python3
"""Publish the two already-tested Fed 20B summaries through the existing OWNNEWS path."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request

APP = Path("/opt/gaemigtp-news/app")
sys.path.insert(0, str(APP))

# The existing gateway job environment supplies the worker credentials; R2 signing
# credentials remain in the same protected file used by the existing read-only checks.
R2_ENV = Path("/var/lib/gaemigtp-news/r2.env")
for line in R2_ENV.read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        key, value = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))

from backend import us_econ_calendar as calendar
from backend import us_fed_own_news as fed
from backend import us_news_ai_daily as r2_reader
from backend.us_macro_news import upload_json

NOW = dt.datetime.now(dt.timezone.utc)
BOWMAN_URL = "https://www.federalreserve.gov/newsevents/testimony/bowman20261201a.htm"
FOMC_URL = "https://www.federalreserve.gov/mediacenter/files/FOMCpresconf20261209.pdf"
EXPECTED_BOWMAN_SHA256 = "13dd2a3db9b4e39b3bf28295db65962f1d3d446e2adc6148fba8217db4369871"
EXPECTED_FOMC_SHA256 = "45ac2b44ac11ed62cfd6476919b848de79e1d16bd35ff049e01f043fbe5dc277"

# These are the two actual GPT-OSS 20B results from the successful read-only run.
# The Bowman opening sentence is corrected against the official page's stated
# audience (U.S. House Financial Services Committee), not the model's mistaken
# reference to a report submitted to the Fed Board.
BOWMAN_RESULT = {
    "lines": [
        "미셸 보먼 연준 감독 담당 부의장은 미 하원 금융서비스위원회 증언에서 커뮤니티 은행 지원과 스트레스 테스트 개편, 실리콘밸리은행(SVB) 실패에 대한 독립 검토 결과를 반영한 감독 기능 재편을 설명했다.",
        "또한 CAMELS 등급과 은행 자산 기준, 임원·이사 대출 규정(Regulation O)을 현대화하고, GENIUS Act에 따른 스테이블코인 규제안과 바젤Ⅲ·대형은행 추가자본(GSIB) 규정의 최종화를 추진한다고 밝혔다.",
    ],
    "keyword": "연방준비제도 감독 구조 재편",
    "generated_at": "2026-12-10T03:24:08.141568+00:00",
    "model": "openai/gpt-oss-20b",
}
FOMC_RESULT = {
    "lines": [
        "케빈 워시 연준 의장은 기자회견에서 FOMC가 만장일치로 연방기금금리를 0.25%포인트 인상해 4.00~4.25%로 조정했다고 밝혔다.",
        "연준은 실질 GDP 성장률을 2026년 2.9%, 2027년 2.5%로 전망했고, PCE 물가상승률은 2026년 3.7%에서 2027년 2.4%로 낮아질 것으로 내다봤다.",
    ],
    "keyword": "연방기금금리 인상",
    "generated_at": "2026-12-10T03:24:18.161911+00:00",
    "model": "openai/gpt-oss-20b",
}


def require(condition: bool, message: str):
    if not condition:
        raise RuntimeError(message)


def find_event(events, event_type, day, *, speaker=None, exact_time=None):
    matches = []
    for event in events:
        if event.get("event_type") != event_type:
            continue
        when = fed.parse_datetime(event.get("time"))
        if when is None or when.astimezone(dt.timezone.utc).date().isoformat() != day:
            continue
        if speaker and speaker.casefold() not in str(event.get("speaker") or "").casefold():
            continue
        if exact_time and event.get("time") != exact_time:
            continue
        matches.append(event)
    require(len(matches) == 1, "official_fed_schedule_event_not_unique:" + event_type + ":" + day)
    return matches[0]


def backup_file(source: Path, destination: Path):
    if source.exists() and source.is_file():
        with destination.open("xb") as handle:
            handle.write(source.read_bytes())
        os.chmod(destination, 0o600)


def ensure_pdf_parser(temp_root: Path):
    try:
        import pypdf  # noqa: F401
        return
    except ImportError:
        pass
    target = temp_root / "pdf-deps"
    target.mkdir(mode=0o700)
    completed = subprocess.run(
        [
            sys.executable, "-m", "pip", "install", "--quiet",
            "--disable-pip-version-check", "--target", str(target), "pypdf>=5,<7",
        ],
        capture_output=True, text=True, timeout=90, check=False,
    )
    if completed.returncode:
        raise RuntimeError(
            "temporary_pypdf_install_failed: " + (completed.stderr or "")[-500:]
        )
    sys.path.insert(0, str(target))
    import pypdf  # noqa: F401
    print("PDF_PARSER_TEMPORARY=READY", flush=True)


def verify_public_api(items):
    url = "https://gaemigtp-main.pages.dev/news/macro/us?fed_publish_verify=" + str(int(time.time()))
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "gaemiGTP-fed-publication-verification/1.0",
            "Accept": "application/json",
            "Cache-Control": "no-cache",
        },
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        require(response.status == 200, "macro_news_api_http_" + str(response.status))
        payload = json.load(response)
    api_rows = {row.get("id"): row for row in payload.get("items", []) if isinstance(row, dict)}
    for item in items:
        row = api_rows.get("macro:" + item["id"])
        require(row is not None, "fed_item_missing_from_public_api:" + item["id"])
        require(row.get("category") == "연준", "fed_category_not_visible:" + item["id"])
        require(row.get("body_only") is True, "fed_body_only_format_missing:" + item["id"])
        require(row.get("keyword") == item["keyword"], "fed_keyword_mismatch:" + item["id"])
        require(row.get("body") == item["summary"], "fed_summary_mismatch:" + item["id"])
    print("PAGES_NEWS_API_HTTP=200 FED_ROWS_VISIBLE=2", flush=True)


def verify_retention_logic():
    test_now = dt.datetime(2026, 12, 10, 12, 0, tzinfo=dt.timezone.utc)
    test_state = {"news": [
        {"id": "fed-nine-days", "category": "연준",
         "article_format": "fed_two_sentence_summary",
         "published_at": (test_now - dt.timedelta(days=9)).isoformat()},
        {"id": "old-indicator", "category": "지표",
         "published_at": (test_now - dt.timedelta(days=4)).isoformat()},
        {"id": "recent-indicator", "category": "지표",
         "published_at": (test_now - dt.timedelta(days=1)).isoformat()},
        {"id": "fed-too-old", "category": "연준",
         "article_format": "fed_two_sentence_summary",
         "published_at": (test_now - dt.timedelta(days=15)).isoformat()},
    ]}
    uploads = []
    calendar.add_news(test_state, [], test_now, lambda payload, key: uploads.append(payload))
    ids = {row["id"] for row in test_state["news"]}
    require("fed-nine-days" in ids, "fed_14_day_retention_failed")
    require("old-indicator" not in ids, "other_news_retention_was_extended")
    require("recent-indicator" in ids, "recent_other_news_was_removed")
    require("fed-too-old" not in ids, "fed_retention_exceeded_14_days")
    require(bool(uploads), "retention_self_test_did_not_exercise_upload")
    print("FED_OWN_RETENTION_SELF_TEST=PASS", flush=True)


def main():
    print("TASK=publish_two_fed_own_news", flush=True)
    verify_retention_logic()
    calendar_state = calendar.read_state()
    require(
        isinstance(calendar_state, dict)
        and isinstance(calendar_state.get("items"), list)
        and isinstance(calendar_state.get("earnings"), list),
        "existing_economic_calendar_state_incomplete",
    )
    events = calendar_state.get("fed_events") if isinstance(calendar_state.get("fed_events"), list) else []
    try:
        bowman_event = find_event(
            events, "testimony", "2026-12-01", speaker="보먼",
            exact_time="2026-12-01T15:00:00Z",
        )
        fomc_event = find_event(
            events, "fomc_press_conference", "2026-12-09",
            exact_time="2026-12-09T19:30:00Z",
        )
    except RuntimeError:
        pages = calendar.fetch_fed_calendar(NOW)
        events = calendar.build_fed_events(pages, NOW)
        calendar_state["fed_events"] = events
        bowman_event = find_event(
            events, "testimony", "2026-12-01", speaker="보먼",
            exact_time="2026-12-01T15:00:00Z",
        )
        fomc_event = find_event(
            events, "fomc_press_conference", "2026-12-09",
            exact_time="2026-12-09T19:30:00Z",
        )

    with tempfile.TemporaryDirectory(prefix="gaemi-fed-publish-") as directory:
        ensure_pdf_parser(Path(directory))
        bowman_article = fed.fetch_article(BOWMAN_URL)
        require(bowman_article["url"] == BOWMAN_URL, "bowman_source_url_mismatch")
        bowman_hash = hashlib.sha256(bowman_article["body"].encode("utf-8")).hexdigest()
        require(bowman_hash == EXPECTED_BOWMAN_SHA256, "bowman_source_changed_since_20b_test")
        bowman_article["published_at"] = bowman_event["time"]

        fomc_article = fed.fetch_press_conference_transcript(fomc_event)
        require(fomc_article["url"] == FOMC_URL, "fomc_source_url_mismatch")
        fomc_hash = hashlib.sha256(fomc_article["body"].encode("utf-8")).hexdigest()
        require(fomc_hash == EXPECTED_FOMC_SHA256, "fomc_source_changed_since_20b_test")
        fomc_article["published_at"] = fomc_event["time"]

    bowman_result = fed.normalize(BOWMAN_RESULT)
    fomc_result = fed.normalize(FOMC_RESULT)
    require(len(bowman_result["lines"]) == 2 and bowman_result["keyword"], "bowman_summary_invalid")
    require(len(fomc_result["lines"]) == 2 and fomc_result["keyword"], "fomc_summary_invalid")

    fresh = [
        fed.build_own_news_item(bowman_event, bowman_article, BOWMAN_RESULT, NOW),
        fed.build_own_news_item(fomc_event, fomc_article, FOMC_RESULT, NOW),
    ]
    require(len({item["id"] for item in fresh}) == 2, "duplicate_fed_ids")

    current = r2_reader.read_r2_json(calendar.NEWS_KEY)
    require(current.get("ok") is True and isinstance(current.get("items"), list), "ownnews_r2_payload_invalid")
    existing = current["items"]
    print("OWNNEWS_BEFORE=%d" % len(existing), flush=True)

    backup_dir = Path("/var/lib/gaemigtp-news/backups")
    backup_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    stamp = NOW.strftime("%Y%m%dT%H%M%S%fZ")
    backup_file(
        Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json"),
        backup_dir / ("us-econ-calendar-state-before-fed-" + stamp + ".json"),
    )
    backup_file(
        Path("/var/lib/gaemigtp-news/us-fed-own-news-state.json"),
        backup_dir / ("us-fed-own-news-state-before-publish-" + stamp + ".json"),
    )
    ownnews_backup = backup_dir / ("OWNNEWS-before-fed-publish-" + stamp + ".json")
    with ownnews_backup.open("x", encoding="utf-8") as handle:
        json.dump(current, handle, ensure_ascii=False)
    os.chmod(ownnews_backup, 0o600)
    print("OWNNEWS_BACKUP=" + str(ownnews_backup), flush=True)

    # Use the existing upsert/publish helper and the exact existing R2 object.
    calendar_state["news"] = existing
    calendar.add_news(calendar_state, fresh, NOW, upload_json)
    calendar.write_state(calendar_state)

    # Mark these two schedule records processed so the next timer run will not
    # make another paid AI call for the same official URLs.
    fed_state = fed.read_state()
    if not isinstance(fed_state.get("events"), dict):
        fed_state["events"] = {}
    if not isinstance(fed_state.get("processed_urls"), list):
        fed_state["processed_urls"] = []
    for event, item, result in (
        (bowman_event, fresh[0], BOWMAN_RESULT),
        (fomc_event, fresh[1], FOMC_RESULT),
    ):
        record = fed_state["events"].setdefault(event["id"], {})
        if not isinstance(record, dict):
            record = {}
            fed_state["events"][event["id"]] = record
        record["processed_at"] = NOW.isoformat()
        record["source_url"] = item["source_url"]
        record["last_attempt_at"] = result["generated_at"]
        record["attempts"] = max(1, int(record.get("attempts", 0) or 0))
        fed_state["processed_urls"] = (
            fed_state["processed_urls"] + [item["id"]]
        )[-1000:]
    fed.write_state(fed_state)

    after = r2_reader.read_r2_json(calendar.NEWS_KEY)
    rows = {row.get("id"): row for row in after.get("items", []) if isinstance(row, dict)}
    for item in fresh:
        saved = rows.get(item["id"])
        require(saved is not None, "r2_readback_missing:" + item["id"])
        require(saved.get("summary") == item["summary"], "r2_readback_summary_mismatch:" + item["id"])
        require(saved.get("keyword") == item["keyword"], "r2_readback_keyword_mismatch:" + item["id"])
        require(saved.get("article_format") == "fed_two_sentence_summary", "r2_readback_format_mismatch")
    print("R2_OWNNEWS_PUBLISHED=2", flush=True)
    print("BOWMAN_ID=" + fresh[0]["id"] + " PUBLISHED_AT=" + fresh[0]["published_at"], flush=True)
    print("FOMC_ID=" + fresh[1]["id"] + " PUBLISHED_AT=" + fresh[1]["published_at"], flush=True)
    verify_public_api(fresh)
    print("PRODUCTION_WRITE=OWNNEWS.json_ONLY DB_WRITE=NONE", flush=True)
    print("FED_OWN_NEWS_PUBLICATION_COMPLETE=1", flush=True)


if __name__ == "__main__":
    main()
