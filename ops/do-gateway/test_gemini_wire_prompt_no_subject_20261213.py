#!/usr/bin/env python3
"""Controlled live Gemini A/B tests for removed FinancialJuice prompt instructions.

A: exact concise prompt supplied by the user.
B: A + the five subject instructions previously identified.
C: A + the removed complete-sentence Korean news style instruction.
D: A + the removed full-fact-preservation instruction.

All variants use the same five source titles, same Gemini model, temperature and JSON mode.
This script makes four real Gemini API requests and does not write production news, R2,
database, quota state, or production code.
"""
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
]

BASE = (
    "영어 제목의 사실, 고유명사, 숫자를 유지해 자연스러운 한국어 뉴스 기사체 title로 번역하세요.\n\n"
    "기관명도 통용되는 한국어 명칭을 사용하세요.\n\n"
    "headline_keyword는 헤드라인에 쓸 수 있도록 해당 제목의 핵심 사실을 짧은 한국어 문구 하나로 요약하세요.\n\n"
    "요약할 구체적인 사실이 없으면 headline_keyword는 빈 문자열로 반환하세요.\n\n"
    "각 항목의 id를 유지하고 title과 headline_keyword를 포함해 최상위 items 배열로 된 JSON만 반환하세요.\n\n"
)

SUBJECT_FIVE = (
    "각 항목에 subject 필드도 추가하세요.\n"
    "원문 제목에서 핵심 행동을 한 사람, 기관, 회사 또는 국가가 명시되면 짧은 한국어 이름을 넣으세요.\n"
    "발언 기사에서는 실제 발언자를, 발표·개최 기사에서는 발표하거나 개최한 주체를 넣으세요.\n"
    "기사에 언급됐다는 이유만으로 주체로 정하지 마세요.\n"
    "행위 주체가 원문에서 확인되지 않으면 subject는 빈 문자열로 반환하세요.\n\n"
)

VARIANTS = {
    "A_user_exact_prompt": (BASE, ["id", "title", "headline_keyword"]),
    "B_add_five_subject_rules": (BASE + SUBJECT_FIVE, ["id", "title", "headline_keyword", "subject"]),
    "C_add_removed_complete_sentence_rule": (
        BASE + "모든 제목은 주어에 '은/는/이/가'를 붙인 자연스러운 완결형 한국어 기사체로 작성하세요.\n\n",
        ["id", "title", "headline_keyword"],
    ),
    "D_add_removed_full_fact_rule": (
        BASE + "원문의 핵심 사실을 빠짐없이 포함하세요.\n\n",
        ["id", "title", "headline_keyword"],
    ),
}


def build_prompt(instruction, fields):
    payload = {
        "items": [
            {"id": row["id"], "title": row["title_en"]}
            for row in ROWS
        ]
    }
    schema_line = "각 항목에 " + ", ".join(fields) + " 필드를 포함하세요.\n"
    if "subject" not in fields:
        schema_line = ""
    return instruction + schema_line + "입력=" + json.dumps(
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
        "same_five_input_titles_for_all_variants": True,
        "production_code_changed": False,
        "production_news_or_database_written": False,
        "persistent_quota_state_written": False,
        "variants": results,
    }
    print("GEMINI_WIRE_PROMPT_CONTROLLED_TEST=" + json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
