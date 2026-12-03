#!/usr/bin/env python3
"""Test the user-approved original prompt with exactly one keyword; no publish."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import sys

APP = Path('/opt/gaemigtp-news/app')
PROMPT = '''너는 미국 주식 뉴스를 한국 개인투자자에게 쉽게 설명하는 분석가야.
주어진 뉴스 기사만 근거로 오늘 이 종목이 왜 움직였는지 정리해.

규칙
1. 반드시 지정된 JSON 형식으로만 답해. 다른 말은 쓰지 마.
2. keywords는 정확히 1개. 4~12자 명사구로, 기사에 실제로 나온 사건·재료 중 주가 움직임의 가장 직접적인 이유를 골라.
   예: "차세대 GPU 기대", "목표가 상향", "AI 서버 투자"
   "주가 상승", "주가 폭등", "급등", "하락" 같은 결과 표현은 키워드로 쓰지 마.
   # 기호나 추가 해시태그는 넣지 마.
3. headline_keyword는 keywords의 유일한 항목을 그대로 복사.
4. lines는 정확히 3개, 각 1문장, 해요체, 60자 안팎.
   - lines[0]: 주가가 움직인 직접 원인 (어떤 뉴스·사건 때문인지)
   - lines[1]: 그 원인이 시장·업종·수급에 어떻게 이어졌는지
   - lines[2]: 회사 소개 (company_profile이 있으면 그대로, 없으면 무슨 회사인지 1문장)
5. 숫자(주가, 등락률, 퍼센트)는 쓰지 마.
6. confidence는 이 종목이 주인공인 기사에서 원인을 찾았을 때만 "high".
   기사에 없는 이유를 지어내지 마. 근거가 약하면 confidence를 "low"로 하고
   lines[0]에 "뚜렷한 이유가 담긴 뉴스는 확인되지 않았어요."라고 써.
7. 다른 종목이 주인공인 기사는 근거로 쓰지 마.
8. source_ids에는 근거로 쓴 기사 번호만 넣어.'''
SCHEMA = {
    'name': 'stock_move_analysis', 'strict': True,
    'schema': {'type': 'object', 'additionalProperties': False,
               'required': ['headline_keyword', 'keywords', 'lines', 'confidence', 'source_ids'],
               'properties': {
                   'headline_keyword': {'type': 'string'},
                   'keywords': {'type': 'array', 'items': {'type': 'string'}},
                   'lines': {'type': 'array', 'items': {'type': 'string'}},
                   'confidence': {'type': 'string', 'enum': ['high', 'low']},
                   'source_ids': {'type': 'array', 'items': {'type': 'integer'}}}}
}


def validate_result(result, article_count, profile=None):
    problems = []
    if not isinstance(result, dict):
        return ['not_object']
    if set(result) != set(SCHEMA['schema']['required']):
        problems.append('fields')
    keywords = result.get('keywords')
    if (not isinstance(keywords, list) or len(keywords) != 1
            or not isinstance(keywords[0], str) or not 4 <= len(keywords[0]) <= 12):
        problems.append('one_keyword_4_to_12_characters')
    elif result.get('headline_keyword') != keywords[0]:
        problems.append('headline_keyword_mismatch')
    lines = result.get('lines')
    if not isinstance(lines, list) or len(lines) != 3 or any(not isinstance(x, str) or not x.strip() for x in lines):
        problems.append('three_lines')
    else:
        if any(not re.search(r'요[.!?。]?\s*$', x) for x in lines):
            problems.append('haeyo_style')
        if any(re.search(r'\d|%|퍼센트|#', x) for x in lines):
            problems.append('numbers_or_hashtags')
        if profile and lines[2] != profile:
            problems.append('saved_profile_changed')
        if result.get('confidence') == 'low' and lines[0] != '뚜렷한 이유가 담긴 뉴스는 확인되지 않았어요.':
            problems.append('low_confidence_line')
    if isinstance(keywords, list) and any('#' in str(x) for x in keywords):
        problems.append('hashtag_keyword')
    if result.get('confidence') not in ('high', 'low'):
        problems.append('confidence')
    ids = result.get('source_ids')
    if not isinstance(ids, list) or any(type(i) is not int or not 1 <= i <= article_count for i in ids):
        problems.append('source_ids')
    elif result.get('confidence') == 'high' and not ids:
        problems.append('high_without_source')
    return problems


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def main():
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(APP))
    from backend import us_news_ai_daily as job
    from backend.services.news_feed import fetch_stock_news
    if not os.environ.get('GROQ_API_KEY', '').strip():
        raise RuntimeError('server_groq_key_missing')
    now = dt.datetime.now(dt.timezone.utc)
    stocks = job.read_top20()
    # Prefer a familiar stock different from both prior NVDA and ANT tests.
    stock = next((row for symbol in ('MU', 'AAPL', 'TSLA', 'AMD', 'AVGO')
                  for row in stocks if row['symbol'] == symbol), None)
    if stock is None:
        stock = next((row for row in stocks if row['symbol'] not in ('NVDA', 'ANT')), None)
    if stock is None:
        raise RuntimeError('different_stock_not_available')
    tracked = [job.STATE_PATH, job.MANUAL_INTROS_PATH, APP / 'backend/us_news_ai_daily.py']
    before = [digest(path) for path in tracked]
    profiles = job.intro_map(job.read_state().get('profiles') or {}, job.read_manual_intros())
    profile = profiles.get(stock['symbol'])
    raw = fetch_stock_news(stock['name'], market='미국', limit=50, raise_on_error=True) or []
    articles = job.attach_bodies(job.select_articles(stock, raw, now=now))
    print('SERVER_GROQ_KEY=SET', flush=True)
    print('TEST_SYMBOL=' + stock['symbol'], flush=True)
    print('TEST_NAME=' + stock['name'], flush=True)
    print('ARTICLE_COUNT=' + str(len(articles)), flush=True)
    print('ARTICLE_BODY_COUNT=' + str(sum(bool(a.get('body')) for a in articles)), flush=True)
    if not articles:
        print('MODEL_CALLED=false reason=no_matching_articles', flush=True)
        return 1
    job.SYSTEM_PROMPT = PROMPT
    job.RESPONSE_SCHEMA = SCHEMA
    message = job.build_user_message(stock, articles, profile)
    message = message.replace('\n오늘 움직임: 보합', '')
    result, tokens = job.call_groq(message)
    problems = validate_result(result, len(articles), profile)
    print('RESULT_JSON_BEGIN', flush=True)
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    print('RESULT_JSON_END', flush=True)
    print('VALIDATION=' + json.dumps(problems, ensure_ascii=False), flush=True)
    print('GROQ_TOKENS=' + str(tokens), flush=True)
    print('INPUT_MESSAGE_BEGIN', flush=True)
    print(message, flush=True)
    print('INPUT_MESSAGE_END', flush=True)
    for index, article in enumerate(articles, 1):
        print('SOURCE=' + json.dumps({'id': index, 'title': article['title'], 'url': article['url']}, ensure_ascii=False), flush=True)
    if [digest(path) for path in tracked] != before:
        raise RuntimeError('state_or_runtime_changed')
    print('STATE_PROFILES_RUNTIME=UNCHANGED', flush=True)
    print('PUBLISHED=false', flush=True)
    # Preserve the original response even on failure; do not rewrite it locally.
    return 0 if not problems else 1


if __name__ == '__main__':
    raise SystemExit(main())
