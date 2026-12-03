#!/usr/bin/env python3
"""Publish the exact existing ANT test result, preserving other published stocks."""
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
SYMBOL = "ANT"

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
    if not isinstance(data, dict) or not isinstance(data.get("items"), (list, dict)):
        raise RuntimeError("r2_top20_invalid_shape")
    return response.content, data

def hmac_sha256(key, message):
    import hmac
    return hmac.new(key, message.encode("utf-8"), hashlib.sha256).hexdigest()

RESULT = json.loads('{\n  "test_run": true,\n  "published": false,\n  "symbol": "ANT",\n  "status": "ok",\n  "stories": [\n    {\n      "type": "reason",\n      "tag": "#앤트로픽 클라우드 온프레미스 서비스 출시",\n      "lines": [\n        "앤트로픽이 AWS와 협력해 기업 자체 서버에서 AI 모델 ‘클로드’를 사용할 수 있게 되었습니다.",\n        "기업은 민감한 데이터를 외부 클라우드로 보내지 않고도 고성능 모델을 활용할 수 있어 보안과 데이터 주권을 강화할 수 있습니다.",\n        "특히 공공·국방·항공 등 규제가 엄격한 대규모 조직에 접근성이 높아져 매출 확대 기대감이 주가 상승으로 이어졌습니다."\n      ],\n      "hashtags": [\n        "#AI",\n        "#클라우드",\n        "#보안"\n      ],\n      "source_ids": [\n        1\n      ]\n    },\n    {\n      "type": "issue",\n      "tag": "#양자내성암호 전환 촉구 공동성명",\n      "lines": [\n        "앤트로픽을 포함한 8개 글로벌 AI·IT 기업이 양자내성암호(PQC) 전환을 앞당길 것을 미국 정부에 촉구했습니다.",\n        "AI 기술이 발전하면서 기존 암호 체계가 양자컴퓨터에 취약해질 위험이 커지고 있어, 산업 전반의 보안 강화가 필요합니다.",\n        "이번 공동성명은 AI 기업들의 사이버보안 책임 확대와 향후 암호 기술 시장에서의 경쟁 구도를 형성할 전망입니다."\n      ],\n      "hashtags": [\n        "#보안",\n        "#양자컴퓨터",\n        "#산업동향"\n      ],\n      "source_ids": [\n        3\n      ]\n    }\n  ],\n  "company_profile": "앤트로픽은 인공지능 챗봇 및 모델을 개발하는 미국 AI 기업이에요.",\n  "sources": [\n    {\n      "title": "기업 자체 서버서 앤트로픽 클로드 이용 가능해져",\n      "url": "https://www.thelec.kr/news/articleView.html?idxno=66338"\n    },\n    {\n      "title": "\\"AI 안전 명분으로 개발 경쟁 가속\\"...앤트로픽에 잇따르는 비판",\n      "url": "https://www.aitimes.com/news/articleView.html?idxno=218078"\n    },\n    {\n      "title": "오픈AI·앤트로픽 등 8개사 \\"양자내성암호 전환 서둘러야\\"",\n      "url": "https://www.itdaily.kr/news/articleView.html?idxno=243450"\n    },\n    {\n      "title": "\\"AI발 암호체계 위협에 양자내성암호 전환 가속 촉구\\"...구글·앤트로픽...",\n      "url": "https://www.aitimes.kr/news/articleView.html?idxno=43024"\n    }\n  ],\n  "tokens": 4071,\n  "diagnostics": {\n    "fetched": 50,\n    "articles": 4,\n    "bodies": 4,\n    "attempts": 1\n  }\n}\n')

def upload_bytes(raw, key, uploader):
    path = None
    try:
        with tempfile.NamedTemporaryFile('wb', suffix='.json', delete=False) as handle:
            path = Path(handle.name)
            handle.write(raw)
        if not uploader.upload_file(path, object_key=key):
            raise RuntimeError('upload_failed_' + key)
    finally:
        if path is not None:
            path.unlink(missing_ok=True)


def encoded(data):
    return json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def main():
    import copy
    import sys
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(APP))
    load_r2_environment()
    from backend import us_news_ai_daily as job
    from backend.services import r2_news_uploader as uploader
    profiles_key = 'news/ai/us/PROFILES.json'
    old_bytes, old_top = read_r2_json(TOP20_KEY, uploader)
    profile_bytes, old_profiles = read_r2_json(profiles_key, uploader)
    if not isinstance(old_top['items'], list) or not isinstance(old_profiles['items'], dict):
        raise RuntimeError('existing_snapshot_shape_invalid')
    stock = next((row for row in job.read_top20() if row['symbol'] == SYMBOL), None)
    if stock is None:
        raise RuntimeError('test_stock_missing_from_current_top20')
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    payload = {**stock, 'ok': True, 'status': 'ok', 'market': 'US',
               'exchange_day': '2026-12-03', 'generated_at': '2026-12-03T09:16:49Z',
               'model': 'openai/gpt-oss-120b', 'test_run': True,
               'stories': [], 'tokens': RESULT['tokens'], 'diagnostics': RESULT['diagnostics']}
    for raw in RESULT['stories']:
        story = {key: copy.deepcopy(raw[key]) for key in ('type', 'tag', 'lines', 'hashtags')}
        story['sources'] = [RESULT['sources'][i - 1] for i in raw['source_ids']]
        payload['stories'].append(story)
    next_top = copy.deepcopy(old_top)
    next_top['items'] = [item for item in old_top['items'] if item.get('symbol') != SYMBOL] + [payload]
    next_top.update(generated_at=now, test_run=True, test_symbol=SYMBOL)
    next_top['counts'] = {}
    for item in next_top['items']:
        status = item.get('status', 'unknown')
        next_top['counts'][status] = next_top['counts'].get(status, 0) + 1
    next_profiles = copy.deepcopy(old_profiles)
    next_profiles['items'][SYMBOL] = {'intro': RESULT['company_profile'], 'source': 'ai'}
    next_profiles['generated_at'] = now
    for old in (old_bytes, profile_bytes):
        key = 'news/archive/20261203/' + hashlib.sha256(old).hexdigest() + '.json'
        upload_bytes(old, key, uploader)
        print('BACKUP_KEY=' + key, flush=True)
    # Only R2 presentation objects change. No model call, runtime install, state
    # edit, service restart, or automatic-job activation happens in this test.
    profiles_written = False
    top_written = False
    try:
        upload_bytes(encoded(next_profiles), profiles_key, uploader)
        profiles_written = True
        upload_bytes(encoded(next_top), TOP20_KEY, uploader)
        top_written = True
        _, verified = read_r2_json(TOP20_KEY, uploader)
        _, verified_profiles = read_r2_json(profiles_key, uploader)
        published = next(item for item in verified['items'] if item.get('symbol') == SYMBOL)
        if published != payload:
            raise RuntimeError('published_test_not_exact')
        if ([item for item in verified['items'] if item.get('symbol') != SYMBOL]
                != [item for item in old_top['items'] if item.get('symbol') != SYMBOL]):
            raise RuntimeError('other_published_stocks_changed')
        if verified_profiles != next_profiles:
            raise RuntimeError('profile_verification_failed')
    except Exception:
        if top_written:
            upload_bytes(old_bytes, TOP20_KEY, uploader)
        if profiles_written:
            upload_bytes(profile_bytes, profiles_key, uploader)
        raise
    print('RAW_STORIES_AND_PROFILE=EXACT', flush=True)
    print('OTHER_STOCKS=PRESERVED', flush=True)
    print('STORY_COUNT=' + str(len(payload['stories'])), flush=True)
    print('PUBLISHED=true', flush=True)
    print('AUTOMATIC_SERVICE=UNCHANGED', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
