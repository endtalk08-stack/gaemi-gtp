#!/usr/bin/env python3
"""Run one US AI-news analysis for NVDA and publish a clearly marked one-stock test."""
from __future__ import annotations
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import urllib.parse

APP = Path("/opt/gaemigtp-news/app")
R2_ENV = Path("/var/lib/gaemigtp-news/r2.env")
TOP20_KEY = "news/ai/us/TOP20.json"
SYMBOL = "NVDA"

def load_r2_environment():
    if R2_ENV.is_symlink() or not R2_ENV.is_file():
        raise RuntimeError("r2_environment_file_missing")
    for raw in R2_ENV.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key in ("R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY") and value:
            os.environ[key] = value
    if not os.environ.get("R2_ACCESS_KEY_ID") or not os.environ.get("R2_SECRET_ACCESS_KEY"):
        raise RuntimeError("r2_credentials_missing")

def read_r2_json(object_key, uploader):
    import requests
    now = dt.datetime.now(dt.timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    day = now.strftime("%Y%m%d")
    empty_hash = hashlib.sha256(b"").hexdigest()
    host = f"{uploader.ACCOUNT_ID}.r2.cloudflarestorage.com"
    encoded = "/".join(urllib.parse.quote(part, safe="-_.~") for part in object_key.split("/"))
    uri = f"/{uploader.BUCKET}/{encoded}"
    canonical_headers = f"host:{host}\nx-amz-content-sha256:{empty_hash}\nx-amz-date:{amz_date}\n"
    signed_headers = "host;x-amz-content-sha256;x-amz-date"
    canonical = "\n".join(("GET", uri, "", canonical_headers, signed_headers, empty_hash))
    scope = f"{day}/auto/s3/aws4_request"
    to_sign = "\n".join(("AWS4-HMAC-SHA256", amz_date, scope,
                          hashlib.sha256(canonical.encode("utf-8")).hexdigest()))
    key = uploader._sign(("AWS4" + os.environ["R2_SECRET_ACCESS_KEY"]).encode("utf-8"), day)
    key = uploader._sign(key, "auto")
    key = uploader._sign(key, "s3")
    key = uploader._sign(key, "aws4_request")
    signature = hmac_sha256(key, to_sign)
    auth = (f"AWS4-HMAC-SHA256 Credential={os.environ['R2_ACCESS_KEY_ID']}/{scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}")
    response = requests.get(uploader.ENDPOINT + uri, headers={
        "Authorization": auth, "Host": host, "x-amz-content-sha256": empty_hash,
        "x-amz-date": amz_date,
    }, timeout=20)
    if response.status_code != 200:
        raise RuntimeError("r2_top20_read_http_" + str(response.status_code))
    if len(response.content) > 2_000_000:
        raise RuntimeError("r2_top20_too_large")
    data = response.json()
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise RuntimeError("r2_top20_invalid_shape")
    return response.content, data

def hmac_sha256(key, message):
    import hmac
    return hmac.new(key, message.encode("utf-8"), hashlib.sha256).hexdigest()

def main():
    os.chdir(APP)
    import sys
    sys.path.insert(0, str(APP))
    load_r2_environment()
    from backend import us_news_ai_daily as job
    from backend.services import r2_news_uploader as uploader

    now = dt.datetime.now(dt.timezone.utc)
    day = job.us_trading_day(now)
    if day is None:
        raise RuntimeError("not_us_trading_day")
    stocks = job.read_top20()
    stock = next((row for row in stocks if row.get("symbol") == SYMBOL), None)
    if not stock:
        raise RuntimeError("nvda_missing_from_current_top20")

    # Read and validate the current list before making any paid AI call.
    old_bytes, old_top = read_r2_json(TOP20_KEY, uploader)
    state = job.read_state()
    manual = job.read_manual_intros()
    profiles = job.intro_map(state.get("profiles") or {}, manual)
    status, result, articles, tokens, diagnostics = job.analyze_stock(stock, profiles, now=now)
    print("TEST_SYMBOL=" + SYMBOL)
    print("TEST_STATUS=" + status)
    print("ARTICLE_COUNT=" + str(len(articles)))
    print("ARTICLE_BODY_COUNT=" + str(sum(1 for item in articles if item.get("body"))))
    print("GROQ_TOKENS=" + str(tokens if tokens is not None else "none"))
    print("DIAGNOSTICS=" + json.dumps(diagnostics or {}, ensure_ascii=False))
    if status != "ok" or not result or not result.get("stories"):
        print("PUBLISHED=false reason=no_valid_stories")
        return 0

    payload = job.stock_payload(stock, day, now, status="ok", result=result,
                                articles=articles, tokens=tokens, diagnostics=diagnostics)
    # Preserve the original TOP20 object before publishing a one-stock test view.
    old_hash = hashlib.sha256(old_bytes).hexdigest()
    archive_key = f"news/archive/20261203/{old_hash}.json"
    with tempfile.NamedTemporaryFile("wb", suffix=".json", delete=False) as handle:
        archive_path = Path(handle.name)
        handle.write(old_bytes)
    try:
        if not uploader.upload_file(archive_path, object_key=archive_key):
            raise RuntimeError("top20_backup_failed")
    finally:
        archive_path.unlink(missing_ok=True)

    stock_key = f"news/ai/us/{SYMBOL}.json"
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json", delete=False) as handle:
        stock_path = Path(handle.name)
        json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
    try:
        if not uploader.upload_file(stock_path, object_key=stock_key):
            raise RuntimeError("stock_object_upload_failed")
    finally:
        stock_path.unlink(missing_ok=True)

    # Save a new model-written intro only when no saved/manual intro exists.
    new_intro = SYMBOL not in (state.get("profiles") or {}) and SYMBOL not in manual
    if new_intro and isinstance(result.get("company_profile"), str) and result["company_profile"].strip():
        state.setdefault("profiles", {})[SYMBOL] = result["company_profile"].strip()
        job.write_state(state)
        job.publish_profiles(state["profiles"], manual, now)

    test_top = {
        "ok": True, "market": "US", "exchange_day": day.isoformat(),
        "generated_at": now.isoformat(), "complete": False,
        "test_run": True, "test_symbol": SYMBOL,
        "counts": {"ok": 1}, "items": [payload],
        "previous_top20_archive": archive_key,
    }
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json", delete=False) as handle:
        list_path = Path(handle.name)
        json.dump(test_top, handle, ensure_ascii=False, separators=(",", ":"))
    try:
        if not uploader.upload_file(list_path, object_key=TOP20_KEY):
            raise RuntimeError("top20_test_publish_failed")
    finally:
        list_path.unlink(missing_ok=True)

    # Verify the exact object written back to R2.
    _, verified = read_r2_json(TOP20_KEY, uploader)
    if len(verified["items"]) != 1 or verified["items"][0].get("symbol") != SYMBOL:
        raise RuntimeError("top20_post_write_verification_failed")
    if not verified["items"][0].get("stories"):
        raise RuntimeError("top20_post_write_story_missing")
    print("PUBLISHED=true")
    print("R2_STOCK_KEY=" + stock_key)
    print("R2_TOP20_KEY=" + TOP20_KEY)
    print("R2_BACKUP_KEY=" + archive_key)
    print("STORY_COUNT=" + str(len(payload["stories"])))
    for story in payload["stories"]:
        print("STORY_TYPE=" + story["type"] + " TAG=" + story["tag"])
        for line in story["lines"]:
            print("STORY_LINE=" + line)
    print("R2_POST_WRITE_VERIFY=PASS")
    print("AUTOMATIC_SERVICE=UNCHANGED_INACTIVE")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
