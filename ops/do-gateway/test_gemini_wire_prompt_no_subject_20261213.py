#!/usr/bin/env python3
"""One isolated live Gemini test for the FinancialJuice prompt without subject rules.

Uses the production Gemini model and the current production title/keyword wording,
but deliberately omits every subject instruction and the subject output field.
No production code, R2 object, database, or persistent quota state is modified.
"""
import json
import os
import sys
from pathlib import Path

APP_ROOT = Path("/opt/gaemigtp-news/app")
if not (APP_ROOT / "backend").is_dir():
    APP_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(APP_ROOT))

import backend.us_macro_news as job


ROWS = [
    {
        "id": "fed_cook",
        "category": "연준 인사 발언",
        "title_en": "Fed's Cook: At least two or three more hikes are in order.",
    },
    {
        "id": "white_house_ai",
        "category": "정부·정책 발표",
        "title_en": "White House issues memo on AI, bolstering US cybersecurity.",
    },
    {
        "id": "microsoft_patches",
        "category": "기업 제품·사업 업데이트",
        "title_en": "Microsoft released patches for two critical vulnerabilities.",
    },
    {
        "id": "senate_funding",
        "category": "법안 승인·입법",
        "title_en": "US Senate approves bill to finance government through March 19, avoiding shutdown, sends to Trump to sign into law",
    },
    {
        "id": "saudi_drones",
        "category": "지정학·사고 속보",
        "title_en": "Saudi-led coalition: intercepted and destroyed two drones launched by Yemen's Houthis towards Riyadh, western regions",
    },
]


def build_prompt(rows):
    # Exact current production title and keyword instructions.
    # The subject field and all subject-specific instructions are intentionally absent.
    title_instruction = (
        "영어 제목의 사실, 고유명사, 숫자를 유지해 자연스러운 한국어 기사체 title로 번역하세요. "
        "기업명과 사람 이름은 반드시 통용되는 한글 명칭 또는 한글 음역으로 표기하고 영문 철자를 남기지 마세요. "
        "기관명도 통용되는 한국어 명칭을 사용하세요. "
    )
    return title_instruction + (
        "headline_keyword는 헤드라인에 쓸 수 있도록 해당 제목의 핵심 사실을 짧은 한국어 문구 하나로 요약하세요. "
        "검토, 전망, 발언, 확정 등 제목의 표현을 유지하고 새로운 정보나 해석을 추가하지 마세요. "
        "요약할 구체적인 사실이 없으면 headline_keyword는 빈 문자열로 반환하세요. "
        "각 항목의 id를 유지하고 title과 headline_keyword를 포함해 최상위 items 배열로 된 JSON만 반환하세요. "
        "입력=" + json.dumps(
            {"items": [{"id": row["id"], "title": row["title_en"]} for row in rows]},
            ensure_ascii=False,
            separators=(",", ":"),
        )
    )


def main():
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("GEMINI_API_KEY_MISSING")

    prompt = build_prompt(ROWS)
    # One real Gemini API request. Do not call production ingestion or write any state.
    output, input_tokens, total_tokens = job._gemini_generate(prompt, api_key=api_key)
    parsed = json.loads(output)
    translated = parsed.get("items") if isinstance(parsed, dict) else None
    if not isinstance(translated, list):
        raise RuntimeError("Gemini returned no items array")

    by_id = {
        str(row.get("id")): row
        for row in translated
        if isinstance(row, dict) and row.get("id")
    }
    missing = [row["id"] for row in ROWS if row["id"] not in by_id]
    if missing:
        raise RuntimeError("Gemini response missing ids: " + ",".join(missing))

    report = {
        "status": "ok",
        "model": job.GEMINI_MODEL,
        "api_calls": 1,
        "input_tokens": input_tokens,
        "total_tokens": total_tokens,
        "prompt_chars": len(prompt),
        "subject_instructions_included": False,
        "subject_output_requested": False,
        "production_code_changed": False,
        "r2_database_or_live_news_written": False,
        "persistent_quota_state_written": False,
        "results": [
            {
                "category": source["category"],
                "original_title": source["title_en"],
                "translated_title": str(by_id[source["id"]].get("title") or "").strip(),
                "headline_keyword": str(by_id[source["id"]].get("headline_keyword") or "").strip(),
            }
            for source in ROWS
        ],
    }
    if any(not item["translated_title"] for item in report["results"]):
        raise RuntimeError("Gemini returned an empty translated title")
    print("GEMINI_WIRE_PROMPT_NO_SUBJECT_TEST=" + json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
