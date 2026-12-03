#!/usr/bin/env python3
"""One real, non-publishing AI test using pinned candidate code and server env."""
import hashlib
import json
import os
from pathlib import Path
import sys
import types
import urllib.request

APP = Path('/opt/gaemigtp-news/app')
COMMIT = '6aa03b1df9ff510676bcb9afac0695f9785f28c6'
EXPECTED = '977e78153b8ffc3126c134553969ab2a83a38d29928a93ca8b2e5c194fd86631'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def main():
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(APP))
    if not os.environ.get('GROQ_API_KEY', '').strip():
        raise RuntimeError('server_groq_key_missing')
    print('SERVER_GROQ_KEY=SET', flush=True)
    url = f'https://raw.githubusercontent.com/endtalk08-stack/gaemi-gtp/{COMMIT}/backend/us_news_ai_daily.py'
    with urllib.request.urlopen(url, timeout=30) as response:
        source = response.read(200000)
    if hashlib.sha256(source).hexdigest() != EXPECTED:
        raise RuntimeError('candidate_source_hash_mismatch')
    job = types.ModuleType('us_news_ai_test_candidate')
    job.__file__ = str(APP / 'backend/us_news_ai_daily.py')
    exec(compile(source, job.__file__, 'exec'), job.__dict__)
    print('CANDIDATE_SHA256=' + EXPECTED, flush=True)
    stocks = job.read_top20()
    stock = next((row for row in stocks if row['symbol'] == 'AAPL'), None)
    if stock is None:
        stock = next((row for row in stocks if row['symbol'] != 'NVDA'), None)
    if stock is None:
        raise RuntimeError('non_nvda_stock_unavailable')
    print('TEST_SYMBOL=' + stock['symbol'], flush=True)
    tracked = [job.STATE_PATH, job.MANUAL_INTROS_PATH, APP / 'backend/us_news_ai_daily.py']
    before = [digest(path) for path in tracked]

    def forbid_write(*args, **kwargs):
        raise RuntimeError('test_must_not_write_or_publish')
    job.write_state = forbid_write
    job.upload_json = forbid_write
    job.publish_profiles = forbid_write
    outcome = job.test_single_stock(stock['symbol'], top20=lambda: stocks)
    if [digest(path) for path in tracked] != before:
        raise RuntimeError('tracked_file_changed_during_test')
    print('RESULT_JSON_BEGIN', flush=True)
    print(json.dumps(outcome, ensure_ascii=False, indent=2), flush=True)
    print('RESULT_JSON_END', flush=True)
    print('STATE_PROFILES_RUNTIME=UNCHANGED', flush=True)
    print('PUBLISHED=false', flush=True)
    return 0 if outcome['status'] in ('ok', 'no_news') else 1


if __name__ == '__main__':
    raise SystemExit(main())
