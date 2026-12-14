#!/usr/bin/env python3
"""Isolated A/B test: same Gemini wire prompt, removing only the word '짧은' from the keyword instruction. No production writes."""
import json
import os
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
    {"id": "tankan_capex", "category": "일본은행 단칸·설비투자 감소 전망",
     "title_en": "BOJ Tankan: Japanese small firms expect capital spending to fall 3.6% in FY2026/27"},
    {"id": "tankan_sentiment", "category": "일본은행 단칸·업황판단",
     "title_en": "BOJ Tankan: Japan's all-industry business sentiment index remains at +11 in December"},
    {"id": "tankan_fx", "category": "일본은행 단칸·환율 전망",
     "title_en": "BOJ Tankan: Japanese large firms forecast the dollar-yen exchange rate at 155.75 for FY2026/27"},
    {"id": "oil_drop", "category": "원자재·유가",
     "title_en": "Oil prices fall as traders assess demand outlook and rising inventories"},
    {"id": "us_inflation", "category": "미국 경제지표·물가",
     "title_en": "US inflation cools more than expected, strengthening bets on rate cuts"},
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

if BASE.count("짧은 ") != 1:
    raise RuntimeError("control_prompt_does_not_contain_exactly_one_short_word")

CANDIDATE = BASE.replace("짧은 ", "", 1)
if CANDIDATE == BASE or CANDIDATE.replace("한국어 문구 하나로", "짧은 한국어 문구 하나로", 1) != BASE:
    raise RuntimeError("candidate_prompt_is_not_a_one_word_removal")

VARIANTS = {
    "control_with_short": BASE,
    "candidate_without_short": CANDIDATE,
}


def build_prompt(instruction):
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
    for name, instruction in VARIANTS.items():
        prompt = build_prompt(instruction)
        output, input_tokens, total_tokens = job._gemini_generate(prompt, api_key=api_key)
        parsed = json.loads(output)
        entries = parsed.get("items") if isinstance(parsed, dict) else None
        if not isinstance(entries, list):
            raise RuntimeError(name + ": Gemini returned no items array")
        by_id = {
            str(item.get("id")): item
            for item in entries if isinstance(item, dict) and item.get("id") is not None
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
                    "id": row["id"],
                    "category": row["category"],
                    "translated_title": str(by_id[row["id"]].get("title") or "").strip(),
                    "ends_with_da": ends_with_da(by_id[row["id"]].get("title")),
                    "headline_keyword": str(by_id[row["id"]].get("headline_keyword") or "").strip(),
                }
                for row in ROWS
            ],
        }

    control = {item["id"]: item["headline_keyword"] for item in results["control_with_short"]["titles"]}
    candidate = {item["id"]: item["headline_keyword"] for item in results["candidate_without_short"]["titles"]}
    comparison = [
        {"id": row["id"], "category": row["category"],
         "control": control[row["id"]], "candidate": candidate[row["id"]],
         "changed": control[row["id"]] != candidate[row["id"]]}
        for row in ROWS
    ]

    report = {
        "status": "ok",
        "model": job.GEMINI_MODEL,
        "api_calls": len(VARIANTS),
        "same_input_titles_for_all_variants": True,
        "prompt_diff_only_removes_the_word_short": CANDIDATE == BASE.replace("짧은 ", "", 1),
        "production_code_changed": False,
        "production_news_or_database_written": False,
        "persistent_quota_state_written": False,
        "keyword_comparison": comparison,
        "variants": results,
    }
    print("GEMINI_WIRE_KEYWORD_LENGTH_AB_TEST=" + json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
