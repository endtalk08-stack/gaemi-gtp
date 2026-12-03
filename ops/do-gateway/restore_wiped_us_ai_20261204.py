"""Owner request: put back the AI articles wiped today (approved ANT + the pre-wipe list), next to the
current run's results. Runs only when the AI service is not running. Keeps a backup of the list it replaces."""
import copy, datetime as dt, hashlib, json, os, subprocess, sys, tempfile, time, urllib.parse
from pathlib import Path
sys.dont_write_bytecode = True
APP = Path("/opt/gaemigtp-news/app")
R2_ENV = Path("/var/lib/gaemigtp-news/r2.env")
TOP20_KEY = "news/ai/us/TOP20.json"
SYMBOL = "ANT"
PRE_WIPE_KEY = "news/archive/20261203/9468d36a875b718b98d4a8623ec829a74d0ccd9a73cafb8109d58f4479b1b7c2.json"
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

RESULT = json.loads('{\n  "confidence": "high",\n  "headline_keyword": "나스닥100 편입 전망",\n  "keywords": [\n    "나스닥100 편입 전망"\n  ],\n  "lines": [\n    "폴리마켓에서 앤트로픽의 기업가치가 1조 7,500억 달러를 넘길 확률이 55%로 상승했어요.",\n    "이 기대감이 나스닥100 편입 가능성을 높여 펀드 매수 예상으로 주가 상승으로 이어졌어요.",\n    "앤트로픽은 AI 챗봇 및 모델을 개발하는 미국 AI 기업이에요."\n  ],\n  "source_ids": [\n    1\n  ]\n}\n')
APPROVED_CONFIG = {'system_prompt': '너는 미국 주식 뉴스를 한국 개인투자자에게 쉽게 설명하는 분석가야.\n주어진 뉴스 기사만 근거로 오늘 이 종목이 왜 움직였는지 정리해.\n\n규칙\n1. 반드시 지정된 JSON 형식으로만 답해. 다른 말은 쓰지 마.\n2. keywords는 정확히 1개. 글자 수 제한 없이, 기사에 실제로 나온 사건·재료 중 주가 움직임의 가장 직접적인 이유를 명사구로 작성해.\n   예: "차세대 GPU 기대", "목표가 상향", "AI 서버 투자"\n   "주가 상승", "주가 폭등", "급등", "하락" 같은 결과 표현은 키워드로 쓰지 마.\n   # 기호나 추가 해시태그는 넣지 마.\n3. headline_keyword는 keywords의 유일한 항목을 그대로 복사.\n4. lines는 정확히 3개, 각 1문장, 해요체, 60자 안팎.\n   - lines[0]: 주가가 움직인 직접 원인 (어떤 뉴스·사건 때문인지)\n   - lines[1]: 그 원인이 시장·업종·수급에 어떻게 이어졌는지\n   - lines[2]: 회사 소개 (company_profile이 있으면 그대로, 없으면 무슨 회사인지 1문장)\n5. confidence는 이 종목이 주인공인 기사에서 원인을 찾았을 때만 "high".\n   기사에 없는 이유를 지어내지 마. 근거가 약하면 confidence를 "low"로 하고\n   lines[0]에 "뚜렷한 이유가 담긴 뉴스는 확인되지 않았어요."라고 써.\n6. 다른 종목이 주인공인 기사는 근거로 쓰지 마.\n7. source_ids에는 근거로 쓴 기사 번호만 넣어.', 'response_schema': {'name': 'stock_move_analysis', 'strict': True, 'schema': {'type': 'object', 'additionalProperties': False, 'required': ['headline_keyword', 'keywords', 'lines', 'confidence', 'source_ids'], 'properties': {'headline_keyword': {'type': 'string'}, 'keywords': {'type': 'array', 'items': {'type': 'string'}}, 'lines': {'type': 'array', 'items': {'type': 'string'}}, 'confidence': {'type': 'string', 'enum': ['high', 'low']}, 'source_ids': {'type': 'array', 'items': {'type': 'integer'}}}}}}
def encoded(data):
    return json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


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


def atomic_bytes(path, raw):
    tmp = None
    try:
        with tempfile.NamedTemporaryFile('wb', dir=path.parent, prefix='.approved-prompt-', delete=False) as handle:
            tmp = Path(handle.name)
            handle.write(raw)
        os.chmod(tmp, 0o600)
        tmp.replace(path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def build_payload(stock, saved_profile):
    keyword = RESULT['headline_keyword']
    if RESULT['keywords'] != [keyword] or not keyword.strip():
        raise RuntimeError('expected_exactly_one_keyword')
    if len(RESULT['lines']) != 3:
        raise RuntimeError('expected_three_lines')
    return {
        **stock, 'ok': True, 'status': 'ok', 'market': 'US',
        'exchange_day': '2026-12-03', 'generated_at': '2026-12-03T10:30:31Z',
        'model': 'openai/gpt-oss-120b', 'confidence': RESULT['confidence'],
        'headline_keyword': keyword, 'keywords': [keyword],
        'lines': RESULT['lines'][:2] + [saved_profile],
        'stories': [{
            'type': 'reason', 'tag': '#' + keyword,
            'lines': RESULT['lines'][:2], 'hashtags': [],
            'sources': [{'title': '[AI 예측] 앤트로픽 1.75조 달러 확률 55%…하루 21%p 급등',
                         'url': 'http://coinreaders.com/275510'}]
        }]
    }
def main():
    sys.path.insert(0, str(APP))
    for _ in range(80):
        state = subprocess.run(["systemctl", "show", "gaemigtp-us-news-ai.service", "-p", "ActiveState"], capture_output=True, text=True).stdout.strip()
        if state == "ActiveState=inactive":
            break
        time.sleep(10)
    print("SERVICE", state, flush=True)
    if state != "ActiveState=inactive":
        raise SystemExit("ai_run_still_active")
    load_r2_environment()
    from backend import us_news_ai_daily as job
    from backend.services import r2_news_uploader as uploader
    now_raw, now_top = read_r2_json(TOP20_KEY, uploader)
    _, pre = read_r2_json(PRE_WIPE_KEY, uploader)
    _, profiles = read_r2_json("news/ai/us/PROFILES.json", uploader)
    profile = (profiles["items"].get(SYMBOL) or {}).get("intro")
    stock = next((row for row in job.read_top20() if row["symbol"] == SYMBOL), None) or {"rank": None, "symbol": SYMBOL, "name": "앤트로픽"}
    ant = build_payload(stock, profile)
    now = dt.datetime.now(dt.timezone.utc)
    current = now_top.get("items") or []
    restored = [ant] + job.recent_items(pre.get("items") or [], now)
    seen = {(i.get("symbol"), i.get("generated_at")) for i in current}
    added = [i for i in restored if (i.get("symbol"), i.get("generated_at")) not in seen]
    next_top = copy.deepcopy(now_top)
    next_top["items"] = current + added
    backup_key = "news/archive/20261204/" + hashlib.sha256(now_raw).hexdigest() + ".json"
    upload_bytes(now_raw, backup_key, uploader)
    upload_bytes(encoded(next_top), TOP20_KEY, uploader)
    _, check = read_r2_json(TOP20_KEY, uploader)
    if check != next_top:
        upload_bytes(now_raw, TOP20_KEY, uploader)
        raise SystemExit("restore_mismatch_rolled_back")
    print("BACKUP_KEY=" + backup_key, flush=True)
    print("CURRENT", len(current), "RESTORED_ADDED", len(added), flush=True)
    for i in added:
        print("  ADDED", i.get("symbol"), str(i.get("generated_at"))[:16], [s.get("tag") for s in i.get("stories") or []], flush=True)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
