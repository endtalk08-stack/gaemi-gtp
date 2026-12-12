#!/usr/bin/env python3
"""One-off live Gemini title/keyword test for three India wire headlines.

Runs the existing production Gemini function with the existing prompt.
Uses the installed news-worker GEMINI_API_KEY, but copies the current quota
state into a temporary file so this diagnostic does not change live news,
R2, database, or persistent quota state.
"""
import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

# Use the deployed app root on the worker, or the repository root on the isolated Actions runner.
APP_ROOT = Path("/opt/gaemigtp-news/app")
if not (APP_ROOT / "backend").is_dir():
    APP_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(APP_ROOT))

import backend.us_macro_news as job

ROWS = [
    {
        "id": "india-wire-01",
        "title_en": "RBI: sets cut-off rate at 6.01% in 14-day VRR auction",
    },
    {
        "id": "india-wire-02",
        "title_en": "India central bank allocates bids at repo auction",
    },
    {
        "id": "india-wire-03",
        "title_en": "RBI chief: FY27 real GDP expansion projected at 7.5% (prior 7.1%)",
    },
]


def main():
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("GEMINI_API_KEY_MISSING")

    now = dt.datetime.now(dt.timezone.utc)
    live_state = job.read_state()
    before_quota = dict(job._gemini_quota(live_state, now))

    with tempfile.TemporaryDirectory(prefix="gaemi-gemini-india-test-") as tmp:
        temp_state_path = Path(tmp) / "gemini-test-state.json"
        results, provider = job.generate_gemini_wire_keywords(
            ROWS,
            state=live_state,
            now=now,
            state_path=temp_state_path,
            api_key=api_key,
            translate_titles=True,
        )
        recorded_state = (
            json.loads(temp_state_path.read_text(encoding="utf-8"))
            if temp_state_path.exists()
            else live_state
        )
        after_quota = recorded_state.get("gemini_quota") or {}
        report = {
            "status": "ok" if provider == "gemini" and len(results) == len(ROWS) else "incomplete",
            "model": job.GEMINI_MODEL,
            "provider": provider,
            "prompt_mode": "existing Gemini title translation + headline_keyword + subject",
            "inputs": ROWS,
            "ai_results": [
                {
                    "id": row["id"],
                    "title": (results.get(row["id"]) or {}).get("title"),
                    "headline_keyword": (results.get(row["id"]) or {}).get("headline_keyword"),
                    "subject": (results.get(row["id"]) or {}).get("subject", ""),
                    "translated_at": (results.get(row["id"]) or {}).get("translated_at"),
                }
                for row in ROWS
            ],
            "quota_preflight": {
                "day": before_quota.get("day"),
                "requests_before": before_quota.get("requests", 0),
                "tokens_before": before_quota.get("tokens", 0),
                "requests_after_test": after_quota.get("requests", 0),
                "tokens_after_test": after_quota.get("tokens", 0),
                "test_token_delta": max(
                    0,
                    int(after_quota.get("tokens", 0)) - int(before_quota.get("tokens", 0)),
                ),
                "persistent_quota_state_changed": False,
            },
        }
        print("GEMINI_INDIA_HEADLINE_TEST=" + json.dumps(report, ensure_ascii=False), flush=True)
        if report["status"] != "ok":
            raise SystemExit("GEMINI_TEST_INCOMPLETE")


if __name__ == "__main__":
    main()
