#!/usr/bin/env python3
"""Read-only live GPT-OSS 20B test for Fed testimony and FOMC press conference.

Runs through the existing DigitalOcean project gateway. It fetches the PR's
isolated Fed engine source, downloads only official Fed originals, makes two
real Groq calls, and never publishes or writes R2/DB/application state.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request

MODULE_URL = (
    "https://raw.githubusercontent.com/endtalk08-stack/gaemi-gtp/"
    "main/backend/us_fed_own_news.py"
)
TESTIMONY_URL = (
    "https://www.federalreserve.gov/newsevents/testimony/bowman20261201a.htm"
)
PRESS_CONFERENCE_EVENT = {"time": "2026-12-09T19:30:00Z"}  # 2:30 p.m. EST


def load_fed_engine(temp_root: Path):
    request = urllib.request.Request(
        MODULE_URL, headers={"User-Agent": "gaemiGTP-fed-20b-live-test/1.0"}
    )
    with urllib.request.urlopen(request, timeout=25) as response:
        source = response.read(300_001)
    if len(source) > 300_000:
        raise RuntimeError("fed_engine_source_too_large")
    module_path = temp_root / "us_fed_own_news.py"
    module_path.write_bytes(source)
    spec = importlib.util.spec_from_file_location("fed_own_news_live_test", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("fed_engine_import_failed")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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


def test_one(fed, category, article):
    body = article.get("body") or ""
    if len(body) < 100:
        raise RuntimeError(category + "_official_body_too_short")
    print(category + "_OFFICIAL_SOURCE=" + article["url"], flush=True)
    print(category + "_OFFICIAL_PAGE_TITLE=" + article.get("title", ""), flush=True)
    print(category + "_BODY_CHARS=" + str(len(body)), flush=True)
    print(category + "_BODY_SHA256=" + hashlib.sha256(body.encode("utf-8")).hexdigest(), flush=True)
    result = fed.summarize(article)
    if result.get("model") != "openai/gpt-oss-20b":
        raise RuntimeError(category + "_unexpected_model:" + str(result.get("model")))
    if len(result.get("lines") or []) != 2:
        raise RuntimeError(category + "_summary_format_invalid")
    if any(("시리콘밸리은행" in value or "시리콘밸리 은행" in value) for value in result.get("lines", [])):
        raise RuntimeError(category + "_known_proper_noun_misspelling_not_corrected")
    if "시리콘밸리은행" in str(result.get("keyword") or "") or "시리콘밸리 은행" in str(result.get("keyword") or ""):
        raise RuntimeError(category + "_known_keyword_misspelling_not_corrected")
    if "title" in result:
        raise RuntimeError(category + "_unexpected_generated_title")
    output = {
        "category": category,
        "model": result.get("model"),
        "lines": result.get("lines"),
        "keyword": result.get("keyword", ""),
        "usage": result.get("usage"),
        "generated_at": result.get("generated_at"),
    }
    print("AI_RESULT=" + json.dumps(output, ensure_ascii=False), flush=True)
    return output


def main():
    if not os.environ.get("GROQ_API_KEY", "").strip():
        raise RuntimeError("server_groq_key_missing")
    print("TEST=FED_NON_SPEECH_GPT_OSS_20B", flush=True)
    with tempfile.TemporaryDirectory(prefix="gaemi-fed-20b-test-") as directory:
        temp_root = Path(directory)
        fed = load_fed_engine(temp_root)
        if fed.MODEL != "openai/gpt-oss-20b":
            raise RuntimeError("unexpected_fed_model:" + str(fed.MODEL))

        ensure_pdf_parser(temp_root)
        tests = [
            ("TESTIMONY", lambda: fed.fetch_article(TESTIMONY_URL)),
            ("FOMC_PRESS_CONFERENCE", lambda: fed.fetch_press_conference_transcript(
                PRESS_CONFERENCE_EVENT
            )),
        ]
        results = []
        errors = []
        for index, (category, fetch_article) in enumerate(tests):
            if index:
                # Separate the two paid calls to avoid consuming the same minute window.
                time.sleep(8)
            try:
                article = fetch_article()
                results.append(test_one(fed, category, article))
            except Exception as exc:
                message = str(exc).replace("\\n", " ")[:1800]
                errors.append(category + ": " + message)
                print(category + "_ERROR=" + message, flush=True)

    print("AI_CALLS_ATTEMPTED=2", flush=True)
    print("AI_CALLS_SUCCEEDED=" + str(len(results)), flush=True)
    print("TOTAL_TOKENS=" + str(sum(
        int((item.get("usage") or {}).get("total_tokens") or 0)
        for item in results
    )), flush=True)
    if errors:
        raise RuntimeError("Fed live test failures: " + " | ".join(errors))
    print(
        "PRODUCTION_WRITE=NONE R2_WRITE=NONE DB_WRITE=NONE "
        "SITE_PUBLISH=NONE TIMER_CHANGE=NONE SERVER_APP_FILE_CHANGE=NONE",
        flush=True,
    )


if __name__ == "__main__":
    main()
