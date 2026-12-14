#!/usr/bin/env python3
"""One-time keyword-only reanalysis for selected saved FinancialJuice indicator headlines.

Reads the current R2 macro feed and local macro state, regenerates only headline_keyword
for an explicit set of 13 saved wire rows, archives the old R2 object, uses conditional
R2 PUT, verifies the published object, and mirrors only those keyword fields locally.
No title, summary, source, URL, category, date, quote, calendar, or other feed is changed.
"""
from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import tempfile
import sys

APP = Path("/opt/gaemigtp-news/app")
ENV_FILES = (
    Path("/var/lib/gaemigtp-news/r2.env"),
    Path("/var/lib/gaemigtp-news/translate.env"),
)
TARGETS = {
    "8e1c4f052d48d3c5": {"number": "1991", "must": ["최고"], "subject": ["업황", "경기"]},
    "02b868303d5aad30": {"number": "2026", "must": ["최고"], "subject": ["비제조업"]},
    "7e4a9864eba7be08": {"number": "1991", "must": ["최고"], "subject": ["제조업"]},
    "b0522947fd1b0e33": {"number": "27", "also_number": "26", "must": ["상회", "높"], "subject": ["제조업", "단칸"]},
    "7f2416b95a841336": {"number": "36", "also_number": "35", "must": ["상회", "높"], "subject": ["비제조업", "단칸"]},
    "b1a102506e02db02": {"number": "11", "must": ["유지", "동일", "같"], "subject": ["업황", "재무"]},
    "45e929deb9b3595e": {"number": "155.75", "must": ["전망"], "subject": ["환율", "달러"]},
    "8e1495a6020710fe": {"number": "178.38", "must": ["전망"], "subject": ["환율", "유로"]},
    "3140e41e0b2ad3df": {"number": "3.6", "must": ["감소", "하락"], "subject": ["설비투자"]},
    "194792701924db55": {"number": "11.4", "must": ["증가", "상승"], "subject": ["설비투자"]},
    "4dcfdafb6685020d": {"number": "-4", "must": ["하락", "감소"], "subject": ["생산능력"]},
    "e046311fe94ed16c": {"number": "22", "must": ["증가", "상승"], "subject": ["경상이익", "이익"]},
    "523b95f8977fe9cf": {"number": "6.6842", "must": ["전망", "고시"], "subject": ["위안", "환율"]},
}

def load_env_file(path: Path):
    if path.is_symlink() or not path.is_file():
        raise RuntimeError("required_environment_file_missing:" + path.name)
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            os.environ[key] = value

def read_r2(object_key, job):
    with job.retention_request("GET", object_key) as response:
        raw = response.read()
        etag = response.headers.get("ETag")
    if not raw or not etag:
        raise RuntimeError("r2_object_or_etag_missing")
    return raw, etag, json.loads(raw)

def backup_r2(raw, archive_key, uploader, job):
    fd, name = tempfile.mkstemp(prefix="wire-keyword-before-", suffix=".json")
    path = Path(name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
        if not uploader.upload_file(path, object_key=archive_key):
            raise RuntimeError("r2_backup_upload_failed")
    finally:
        path.unlink(missing_ok=True)
    with job.retention_request("GET", archive_key) as response:
        saved = response.read()
    if hashlib.sha256(saved).hexdigest() != hashlib.sha256(raw).hexdigest():
        raise RuntimeError("r2_backup_verification_failed")

def build_prompt(rows):
    instructions = (
        "다음은 이미 번역되어 저장된 금융 속보 제목이다. 기존 title이나 본문을 다시 번역하거나 수정하지 말고 "
        "headline_keyword만 새로 작성해. 영어 원문이 사실의 기준이고 한국어 제목은 용어 확인에 참고해. "
        "각 키워드에는 핵심 주체와 구체적인 지표명 또는 조사 대상을 포함해. "
        "원문에 실제 수치, 비율, 지수값, 비교값, 기준 시점이 있으면 핵심 수치를 보존해. "
        "실제 발표값과 예상치 및 이전치를 구분하고, 예상 상회·하회·부합, 증가·감소, 상승·하락, 유지, 최고치 같은 "
        "원문의 방향과 결과를 정확히 반영해. "
        "'전망'이나 '발표' 같은 일반 단어만으로 끝내지 말고 무엇이 얼마만큼 어떤 방향인지 드러내. "
        "전망 기사에서는 전망을 실제 발표로 바꾸지 마. 원문에 없는 해석이나 숫자는 추가하지 마. "
        "해시태그 기호 #는 붙이지 마. "
        "입력 id를 그대로 유지하고 각 항목에 id와 headline_keyword만 넣어 최상위 items 배열의 JSON으로 반환해. "
        "JSON 이외의 설명은 출력하지 마. 입력="
    )
    payload = {"items": [
        {"id": row["id"], "title_en": row.get("title_en", ""), "title_ko": row.get("title", "")}
        for row in rows
    ]}
    return instructions + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

def parse_keywords(output, expected_ids):
    parsed = json.loads(str(output or "").strip())
    entries = parsed.get("items") if isinstance(parsed, dict) else parsed
    if not isinstance(entries, list):
        raise RuntimeError("gemini_json_items_missing")
    result = {}
    for item in entries:
        if not isinstance(item, dict):
            continue
        row_id = str(item.get("id") or "").strip()
        keyword = " ".join(str(item.get("headline_keyword") or "").lstrip("#").split()).strip()
        if row_id in expected_ids:
            if row_id in result:
                raise RuntimeError("duplicate_generated_id:" + row_id)
            result[row_id] = keyword
    missing = sorted(expected_ids - set(result))
    if missing:
        raise RuntimeError("generated_keywords_missing:" + ",".join(missing))
    return result

def validate_keyword(row_id, keyword):
    rule = TARGETS[row_id]
    if not keyword:
        return "empty"
    if len(keyword) > 60:
        return "over_60_chars"
    if keyword.strip() in ("전망", "발표", "지표", "지수", "업황", "환율"):
        return "generic_only"
    if rule["number"] not in keyword:
        return "missing_core_number_" + rule["number"]
    if rule.get("also_number") and rule["also_number"] not in keyword:
        return "missing_comparison_number_" + rule["also_number"]
    if not any(term in keyword for term in rule["must"]):
        return "missing_direction_or_result"
    if not any(term in keyword for term in rule.get("subject", [])):
        return "missing_subject_or_indicator"
    return ""

def main():
    os.chdir(APP)
    sys.path.insert(0, str(APP))
    for env_path in ENV_FILES:
        load_env_file(env_path)

    if not os.environ.get("GEMINI_API_KEY"):
        raise RuntimeError("gemini_api_key_missing")
    if not os.environ.get("R2_ACCESS_KEY_ID") or not os.environ.get("R2_SECRET_ACCESS_KEY"):
        raise RuntimeError("r2_credentials_missing")

    from backend import us_macro_news as job
    from backend.services import r2_news_uploader as uploader

    old_bytes, old_etag, r2_data = read_r2(job.OBJECT_KEY, job)
    if not isinstance(r2_data, dict) or r2_data.get("ok") is not True or not isinstance(r2_data.get("items"), list):
        raise RuntimeError("r2_macro_feed_shape_invalid")

    r2_items = [row for row in r2_data["items"] if isinstance(row, dict)]
    r2_map = {str(row.get("id")): row for row in r2_items}
    if len(r2_map) != len(r2_items):
        raise RuntimeError("duplicate_ids_in_r2_feed")
    missing = sorted(set(TARGETS) - set(r2_map))
    if missing:
        raise RuntimeError("target_ids_missing_from_r2:" + ",".join(missing))

    state = job.read_state()
    local_items = state.get("items", [])
    if not isinstance(local_items, list):
        raise RuntimeError("local_state_items_invalid")
    local_map = {str(row.get("id")): row for row in local_items if isinstance(row, dict)}
    missing_local = sorted(set(TARGETS) - set(local_map))
    if missing_local:
        raise RuntimeError("target_ids_missing_from_local_state:" + ",".join(missing_local))

    selected = []
    for row_id in TARGETS:
        public_row, local_row = r2_map[row_id], local_map[row_id]
        for row in (public_row, local_row):
            if row.get("source") != "FinancialJuice" or row.get("category") != "속보":
                raise RuntimeError("target_not_financialjuice_flash:" + row_id)
            if not row.get("title_en") or not row.get("title"):
                raise RuntimeError("target_missing_original_or_translated_title:" + row_id)
        for field in ("title_en", "title", "headline_keyword"):
            if public_row.get(field) != local_row.get(field):
                raise RuntimeError("r2_local_mismatch:" + row_id + ":" + field)
        selected.append({
            "id": row_id, "title_en": public_row["title_en"], "title": public_row["title"],
        })

    now = dt.datetime.now(dt.timezone.utc)
    old_local_items = copy.deepcopy(local_items)
    generated = {}
    api_calls = 0
    batches = [selected[offset:offset + job.GEMINI_BATCH_SIZE]
               for offset in range(0, len(selected), job.GEMINI_BATCH_SIZE)]
    quota = job._gemini_quota(state, now)
    if quota.get("disabled"):
        raise RuntimeError("gemini_quota_blocked:" + str(quota.get("disabled_reason") or "daily_paused"))
    if quota["requests"] + len(batches) > job.GEMINI_DAILY_REQUEST_LIMIT:
        raise RuntimeError("gemini_daily_request_capacity_insufficient")
    now_ts = now.timestamp()
    recent_requests = [float(value) for value in quota.get("request_times", [])
                       if 0 <= now_ts - float(value) < 60]
    if len(recent_requests) + len(batches) > job.GEMINI_RPM_LIMIT:
        raise RuntimeError("gemini_rpm_capacity_insufficient")
    estimated = sum(job._estimate_gemini_tokens(build_prompt(batch)) + job.GEMINI_MAX_OUTPUT_TOKENS
                    for batch in batches)
    if quota["tokens"] + estimated > job.GEMINI_DAILY_TOKEN_LIMIT:
        raise RuntimeError("gemini_daily_token_capacity_insufficient")
    recent_events = [event for event in quota.get("token_events", [])
                     if isinstance(event, dict) and 0 <= now_ts - float(event.get("at") or 0) < 60]
    recent_input = sum(max(0, int(event.get("input_tokens") or 0)) for event in recent_events)
    estimated_input = sum(job._estimate_gemini_tokens(build_prompt(batch)) for batch in batches)
    if recent_input + estimated_input > job.GEMINI_TPM_LIMIT:
        raise RuntimeError("gemini_tpm_capacity_insufficient")
    for batch in batches:
        prompt = build_prompt(batch)
        reservation, blocked = job._reserve_gemini_request(state, now, prompt, job.STATE_PATH)
        if reservation is None:
            raise RuntimeError("gemini_quota_blocked:" + str(blocked))
        request_time, estimated_input, estimated_total = reservation
        output, actual_input, actual_total = job._gemini_generate(
            prompt, api_key=os.environ["GEMINI_API_KEY"]
        )
        job._record_gemini_usage(
            state, request_time,
            actual_input or estimated_input,
            actual_total or estimated_total,
            job.STATE_PATH,
        )
        batch_result = parse_keywords(output, {row["id"] for row in batch})
        generated.update(batch_result)
        api_calls += 1

    validation = {row_id: validate_keyword(row_id, generated[row_id]) for row_id in TARGETS}
    failed = {row_id: reason for row_id, reason in validation.items() if reason}
    print("GENERATED_KEYWORDS=" + json.dumps([
        {"id": row_id, "title_ko": r2_map[row_id]["title"], "old": r2_map[row_id].get("headline_keyword", ""),
         "new": generated[row_id], "validation": validation[row_id]}
        for row_id in TARGETS
    ], ensure_ascii=False), flush=True)
    if failed:
        raise RuntimeError("keyword_quality_validation_failed:" + json.dumps(failed, ensure_ascii=False))

    next_data = copy.deepcopy(r2_data)
    next_map = {str(row.get("id")): row for row in next_data["items"] if isinstance(row, dict)}
    stamp = now.isoformat()
    for row_id, keyword in generated.items():
        row = next_map[row_id]
        row["headline_keyword"] = keyword
        row["headline_keyword_generated_at"] = stamp
        row["headline_keyword_includes_subject"] = True
        row.pop("wire_subject", None)

    next_bytes = json.dumps(next_data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    archive_key = "news/archive/20261214/MACROFEED-before-indicator-keyword-reanalysis-" + hashlib.sha256(old_bytes).hexdigest()[:16] + ".json"
    backup_r2(old_bytes, archive_key, uploader, job)

    # Prevent overwriting any newer news update that arrived after the initial read.
    with job.retention_request("PUT", job.OBJECT_KEY, next_bytes, old_etag) as put_response:
        put_etag = put_response.headers.get("ETag")

    try:
        verified_bytes, verified_etag, verified_data = read_r2(job.OBJECT_KEY, job)
        if verified_data != next_data:
            raise RuntimeError("r2_post_write_verification_mismatch")
        for row_id, keyword in generated.items():
            local_map[row_id]["headline_keyword"] = keyword
            local_map[row_id]["headline_keyword_generated_at"] = stamp
            local_map[row_id]["headline_keyword_includes_subject"] = True
            local_map[row_id].pop("wire_subject", None)
        state["items"] = local_items
        job.write_state(state, job.STATE_PATH)
        verify_state = job.read_state()
        verify_map = {str(row.get("id")): row for row in verify_state.get("items", []) if isinstance(row, dict)}
        for row_id, keyword in generated.items():
            if verify_map.get(row_id, {}).get("headline_keyword") != keyword:
                raise RuntimeError("local_state_post_write_verification_mismatch:" + row_id)
    except Exception:
        # Roll back only when a fresh ETag was read after this job's PUT.
        rollback_etag = verified_etag if "verified_etag" in locals() and verified_etag else (put_etag if "put_etag" in locals() else None)
        if rollback_etag:
            try:
                with job.retention_request("PUT", job.OBJECT_KEY, old_bytes, rollback_etag):
                    pass
                print("R2_ROLLBACK=success", flush=True)
            except Exception as rollback_error:
                print("R2_ROLLBACK_ERROR=" + type(rollback_error).__name__, flush=True)
        else:
            print("R2_ROLLBACK=not_attempted_no_etag", flush=True)
        try:
            state["items"] = old_local_items
            job.write_state(state, job.STATE_PATH)
            print("LOCAL_STATE_ROLLBACK=success", flush=True)
        except Exception as state_rollback_error:
            print("LOCAL_STATE_ROLLBACK_ERROR=" + type(state_rollback_error).__name__, flush=True)
        raise

    print("REANALYSIS_STATUS=published")
    print("TARGET_COUNT=" + str(len(generated)))
    print("GEMINI_API_CALLS=" + str(api_calls))
    print("R2_OBJECT=" + job.OBJECT_KEY)
    print("R2_BACKUP=" + archive_key)
    print("TITLES_UNCHANGED=true")
    print("ONLY_HEADLINE_KEYWORDS_CHANGED=true")
    print("LOCAL_AND_R2_VERIFIED=true")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
