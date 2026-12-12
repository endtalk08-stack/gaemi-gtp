#!/usr/bin/env python3
"""Compare live Gemini translation and summary using only a one-word prompt change."""
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

APP_ROOT = Path("/opt/gaemigtp-news/app")
if not (APP_ROOT / "backend").is_dir():
    APP_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(APP_ROOT))

import backend.us_macro_news as job


ROWS = [
    {"id": "fed_cook", "category": "연준 인사 발언",
     "title_en": "Fed's Cook: At least two or three more hikes are in order."},
    {"id": "white_house_ai", "category": "정부·정책 발표",
     "title_en": "White House issues memo on AI, bolstering US cybersecurity."},
    {"id": "microsoft_patches", "category": "기업 제품·사업 업데이트",
     "title_en": "Microsoft released patches for two critical vulnerabilities."},
    {"id": "senate_funding", "category": "법안 승인·입법",
     "title_en": "US Senate approves bill to finance government through March 19, avoiding shutdown, sends to Trump to sign into law"},
    {"id": "saudi_drones", "category": "지정학·사고 속보",
     "title_en": "Saudi-led coalition: intercepted and destroyed two drones launched by Yemen's Houthis towards Riyadh, western regions"},
] + [
    {
        "id": "db01def3c84e39e0",
        "category": "사우디아라비아·사우디 중복 사례",
        "title_en": "no immediate Saudi confirmation of Houthi claim"
    },
    {
        "id": "e26cae15ef62ecb2",
        "category": "도널드 트럼프·트럼프 중복 사례",
        "title_en": "Trump accuses Zelenskyy of blocking peace talks in tense call - FT"
    }
]

BASE = (
            "영어 제목의 사실, 고유명사, 숫자를 유지해 자연스러운 한국어 title로 번역해. "
            "기업명과 사람 이름은 반드시 통용되는 한글 명칭 또는 한글 음역으로 표기하고 영문 철자를 남기지 마. "
            "기관명도 통용되는 한국어 명칭을 사용해. 원문의 핵심 사실을 빠짐없이 포함해. "
            "모든 제목은 주어에 '은/는/이/가'를 붙인 자연스러운 완결형 한국어 기사체로 작성해. "
            "headline_keyword는 헤드라인에 쓸 수 있도록 핵심 주체와 핵심 사실을 포함한 짧은 한국어 문구 하나로 요약해. "
            "검토, 전망, 발언, 확정 등 제목의 표현을 유지하고 새로운 정보나 해석을 추가하지 마. "
            "요약할 구체적인 사실이 없으면 headline_keyword는 빈 문자열로 반환해. "
            "각 항목의 id를 유지하고 title과 headline_keyword를 포함해 최상위 items 배열로 된 JSON만 반환해. "
)

VARIANTS = {
    "translation": (BASE, ["id", "title", "headline_keyword"]),
    "summary": (BASE.replace("한국어 title로 번역해.", "한국어 title로 요약해.", 1), ["id", "title", "headline_keyword"]),
}

def build_prompt(instruction, fields):
    payload = {
        "items": [
            {"id": row["id"], "title": row["title_en"]}
            for row in ROWS
        ]
    }
    return instruction + "입력=" + json.dumps(
        payload, ensure_ascii=False, separators=(",", ":")
    )


def ends_with_da(title):
    normalized = str(title or "").strip()
    while normalized and (normalized[-1].isspace() or unicodedata.category(normalized[-1]).startswith("P")):
        normalized = normalized[:-1]
    return normalized.endswith("다")


def main():
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("GEMINI_API_KEY_MISSING")

    results = {}
    for name, (instruction, fields) in VARIANTS.items():
        prompt = build_prompt(instruction, fields)
        output, input_tokens, total_tokens = job._gemini_generate(prompt, api_key=api_key)
        parsed = json.loads(output)
        entries = parsed.get("items") if isinstance(parsed, dict) else None
        if not isinstance(entries, list):
            raise RuntimeError(name + ": Gemini returned no items array")
        by_id = {
            str(item.get("id")): item
            for item in entries if isinstance(item, dict) and item.get("id")
        }
        missing = [row["id"] for row in ROWS if row["id"] not in by_id]
        if missing:
            raise RuntimeError(name + ": missing ids " + ",".join(missing))
        results[name] = {
            "prompt_chars": len(prompt),
            "input_tokens": input_tokens,
            "total_tokens": total_tokens,
            "titles": [
                {
                    "category": row["category"],
                    "translated_title": str(by_id[row["id"]].get("title") or "").strip(),
                    "ends_with_da": ends_with_da(by_id[row["id"]].get("title")),
                    "headline_keyword": str(by_id[row["id"]].get("headline_keyword") or "").strip(),
                    **({"subject": str(by_id[row["id"]].get("subject") or "").strip()} if "subject" in fields else {}),
                }
                for row in ROWS
            ],
        }

    report = {
        "status": "ok",
        "model": job.GEMINI_MODEL,
        "api_calls": len(VARIANTS),
        "same_seven_input_titles_for_all_variants": True,
        "production_code_changed": False,
        "production_news_or_database_written": False,
        "persistent_quota_state_written": False,
        "variants": results,
    }
    print("GEMINI_WIRE_PROMPT_CONTROLLED_TEST=" + json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
