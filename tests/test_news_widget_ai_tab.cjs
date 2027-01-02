// The news widget shows 개미지티피 articles (own news, Alpaca, market AI) in the
// same list and detail views as every other news item.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { JSDOM } = require('jsdom');

const read = file => fs.readFileSync(path.join(__dirname, '..', file), 'utf8');
const ALL_MIDDLE = ['일정','투자의견','실적','어닝콜','기술적','왜 올랐어?','왜 하락했어?','움직임','수급','계약','제품','재무','인수합병','경영','법률','지수','가상자산','지표','금리','정책','국제','원자재','경제','ETF'];
const snapshot = { ok: true, items: [] };   // market AI: none unless a test passes its own
const intros = { ok: true, items: { MU: '마이크론은 메모리 반도체를 만드는 회사예요.',
  NVDA: '엔비디아는 AI 서버용 GPU를 만드는 회사예요.' } };

const macro = { ok: true, items: [
  { id: 'macro:0123456789abcdef', category: '연준·금리', source: '연준', title: '연준, FOMC 성명 발표',
    tickers: ['QQQ'], issues: ['#금리'], markets: ['나스닥100', '미 국채', '달러'],
    title_en: 'Federal Reserve issues FOMC statement', url: 'https://www.federalreserve.gov/x',
    published_at: '2026-11-27T19:00:00Z' },
  { id: 'macro:1123456789abcdef', category: '경제지표', source: '美 경제분석국',
    title: '2026년 3분기 국내총생산(GDP, 2차 추정치)', title_en: 'GDP (Second Estimate), 3rd Quarter 2026',
    summary: '실질 GDP는 3분기에 연율 4.3% 증가했어요.\n\n투자와 소비 증가가 성장을 이끌었어요.',
    url: 'https://www.bea.gov/gdp', published_at: '2026-11-25T13:30:00Z' },
] };

async function widget(t, marketSnapshot = snapshot, pageMode, registerReader, unifiedSector=false) {
  const dom = new JSDOM('<div data-central-widget-id="news-feed"><section data-gnw-root></section></div>',
    { url: 'https://example.test', runScripts: 'outside-only' });
  const w = dom.window;
  if (pageMode) w.GaemiGTPPageMode = pageMode;
  if (registerReader) w.GaemiGTPNewsData = { registerReader };
  const requested = [];
  w.fetch = async (url) => { requested.push(url);
    return { ok: true, json: async () => (url === '/news/ai/us/profiles' ? intros
      : url === '/news/macro/us' ? macro : url === '/news/ai/us/market?include=kr' ? marketSnapshot : { ok: false }) }; };
  if(unifiedSector)w.eval(read('frontend/js/industry-display-labels.js'));
  w.eval(read('frontend/widgets/news/us-news-ai.js'));
  w.eval(read('frontend/widgets/news/us-macro-news.js'));
  w.eval(read('frontend/widgets/news/news-widget.js'));
  w.GaemiGTPNewsWidget.mount();
  t.after(() => w.close());   // stop the widget's refresh timer
  const root = w.document.querySelector('[data-gnw-root]');
  root.querySelector('[data-gnw-cat="종목"]').click();
  root.querySelector('[data-gnw-sub="움직임"]').click();
  await new Promise(resolve => setTimeout(resolve, 20));
  return { w, requested, root };
}


// 재방송 reads the last 24 hours of news (owner 2026-12-19). Fixtures carry fixed dates, so the clock
// is set just after the oldest fixture article; every fixture is then inside the 24 hours.
function keepNewsWithinRepeatWindow(w) {
  const rows = [...(w.GaemiGTPUsMacroNews?.newsItems?.() || []), ...(w.GaemiGTPUsNewsAi?.newsItems?.() || [])];
  const times = rows.map(item => Date.parse(item.published_at)).filter(Number.isFinite);
  if (!times.length) return;
  const oldest = Math.min(...times);
  if (w.Date.now() - oldest >= 24 * 3600 * 1000) w.Date.now = () => oldest + 60000;
}

test('tabs and 소분류 order, and the loader asks for market AI, intros and macro news only', async (t) => {
  const { requested, root } = await widget(t);
  const tabs = [...root.querySelectorAll('[data-gnw-cat]')].map(b => b.textContent);
  assert.deepEqual(tabs, ['전체', '외신', '시장', '섹터', '업종', '종목']);
  const subs = [...root.querySelectorAll('[data-gnw-sub]')].map(b => b.textContent);
  assert.equal(subs[0], '일정');                        // no 전체 chip; 종목 소분류 in time order
  assert.deepEqual(subs.slice(0, 15), ['일정', '투자의견', '실적', '어닝콜', '기술적', '왜 올랐어?', '왜 하락했어?', '움직임', '수급', '계약', '제품', '재무', '인수합병', '경영', '법률']);
  // The 120b TOP20 stock analysis (/news/ai/us/top20) was removed on 2026-12-15.
  assert.deepEqual([...new Set(requested)].sort(),
    ['/news/ai/us/market?include=kr', '/news/ai/us/profiles', '/news/macro/us']);
});

test('GOOG and GOOGL share one keyword stream, company intro and related-stock row', async (t) => {
  const now = Date.now();
  const { root, w } = await widget(t);
  const ai = w.GaemiGTPUsNewsAi;
  assert.equal(ai.introFor('GOOG'), ai.introFor('GOOGL'));
  w.GaemiGTPNewsWidget.setItems([{ id: 'alphabet', title: '알파벳 뉴스', category: '종목',
    published_at: new Date(now).toISOString(), tickers: ['$GOOG', '$GOOGL'] }]);
  root.querySelector('[data-gnw-open="alphabet"]').click();
  assert.equal(root.querySelectorAll('.gnw-stock-entry').length, 1);
  assert.equal(root.querySelector('.gnw-stock-name').textContent, '알파벳');
  assert.equal(root.querySelector('.gnw-stock-ticker').textContent, 'GOOGL');
  w.GaemiGTPUsMacroNews = { rows: () => [{
    source: '개미지티피', category: '움직임', tickers: ['$GOOG.O'],
    published_at: new Date(now - 2000).toISOString(), keyword: '알파벳 C 자체뉴스 키워드'
  }] };
  const companyKeywords = Array.from(ai.keywordsFor('GOOGL'));
  assert.ok(companyKeywords.includes('알파벳 C 자체뉴스 키워드'),
    'an own stock-news keyword tagged GOOG/Class C must join the same Alphabet keyword stream');
  assert.deepEqual(Array.from(ai.keywordsFor('GOOG')), companyKeywords);
  assert.deepEqual(Array.from(ai.keywordsFor('US:GOOG.O')), companyKeywords,
    'US-prefixed and exchange-suffixed Class C tickers resolve to the same company');
});

test('news ticker marks collapse Alphabet share classes to the canonical GOOGL label', (t) => {
  const dom = new JSDOM('', { runScripts: 'outside-only' });
  t.after(() => dom.window.close());
  dom.window.eval(read('frontend/js/ticker-marks.js'));
  const marks = dom.window.GaemiGTPTickerMarks.forNewsList({
    main_category: '종목', tickers: ['$GOOG', '$GOOGL']
  });
  assert.deepEqual(Array.from(marks, mark => mark.label), ['GOOGL']);
});

test('Alpaca AI news displays only the AI completion time, not the source article time', async (t) => {
  const { root, w } = await widget(t);
  const loader = w.GaemiGTPUsMacroNews;
  const previous = loader.newsItems.bind(loader);
  loader.newsItems = () => [...previous(),
    { id: 'macro:alpaca-time', category: '움직임', source: '개미지티피', title: '알파카 AI 분석 뉴스',
      summary: 'AI 분석 본문 첫 문장입니다.', body: 'AI 분석 본문 첫 문장입니다.',
      ai: { alpaca: true }, ai_analyzed_at: '2026-12-08T20:39:00Z',
      published_at: '2026-12-08T16:01:00Z', tickers: ['$TSLA'], issues: ['AI 이슈'] },
    { id: 'macro:alpaca-legacy', category: '움직임', source: '개미지티피', title: '분석 시간 없는 이전 알파카 뉴스',
      summary: '이전 뉴스 본문입니다.', body: '이전 뉴스 본문입니다.', ai: { alpaca: true },
      ai_analyzed_at: '', published_at: '2026-12-08T16:02:00Z', tickers: ['$AAPL'], issues: ['이전 이슈'] }
  ];
  w.GaemiGTPNewsWidget.setItems([]);
  const row = root.querySelector('[data-gnw-open="macro:alpaca-time"]');
  assert.ok(row, 'the Alpaca AI item is visible in the stock movement list');
  assert.equal(row.querySelector('.gnw-list-time').textContent, '05:39');
  const legacy = root.querySelector('[data-gnw-open="macro:alpaca-legacy"]');
  assert.ok(legacy);
  assert.equal(legacy.querySelector('.gnw-list-time'), null,
    'legacy Alpaca rows without a stored analysis time must not fall back to source publication time');
  row.click();
  const detailTime = root.querySelector('.gnw-time').textContent;
  assert.equal(detailTime, '05:39');
  assert.ok(!detailTime.includes('01:01'), 'the source article time is never shown for Alpaca AI news');
  root.querySelector('[data-gnw-back]').click();
  root.querySelector('[data-gnw-open="macro:alpaca-legacy"]').click();
  assert.equal(root.querySelector('.gnw-time'), null);
  assert.equal(root.querySelector('.gnw-detail-title').textContent, '이전 뉴스 본문입니다.');
});

test('FinancialJuice news displays RSS publication time', async (t) => {
  const { root, w } = await widget(t);
  const loader = w.GaemiGTPUsMacroNews;
  const previous = loader.newsItems.bind(loader);
  loader.newsItems = () => [...previous(), {
    id: 'macro:2123456789abcdef', category: '속보', source: 'FinancialJuice',
    title: '영국 3년물 국채 수익률 상승', title_en: 'UK three-year gilt yield rises',
    url: 'https://www.financialjuice.com/News/1',
    published_at: '2026-12-09T16:01:00Z', translated_at: '2026-12-09T20:39:00Z'
  }];
  w.GaemiGTPNewsWidget.setItems([]);
  root.querySelector('[data-gnw-cat="속보"]').click();
  const row = root.querySelector('[data-gnw-open="macro:2123456789abcdef"]');
  assert.ok(row, 'the FinancialJuice headline is visible in 속보');
  const listTime = row.querySelector('.gnw-list-time').textContent;
  assert.equal(listTime, '01:01');
  row.click();
  const detailTime = root.querySelector('.gnw-time').textContent;
  assert.ok(!detailTime.includes('번역'));
  assert.ok(detailTime.includes('01:01'));
  assert.ok(!detailTime.includes('05:39'));
});

test('외신 rows stay in 외신 and also join the tab and 소분류 of their rule label', async (t) => {
  const { root, w } = await widget(t);
  const loader = w.GaemiGTPUsMacroNews;
  const previous = loader.newsItems.bind(loader);
  const wire = (id, title, rule_category, markets = []) => ({ id, category: '속보', source: 'FinancialJuice',
    rule_category, title, url: 'https://www.financialjuice.com/News/1', markets,
    published_at: '2026-12-14T06:0' + id.slice(-1) + ':00Z' });
  loader.newsItems = () => [...previous(),
    wire('wire:1', '미국 소매판매 예상치 상회', '지표'),
    wire('wire:2', '엔비디아 중국 파트너 재정 지원 축소', '제품'),
    wire('wire:3', '바킨 연은 총재 발언', '연준'),
    wire('wire:4', '비트코인 급등', 'ETF', ['비트코인']),
    wire('wire:5', '일본 단칸 지수 최고치', ''),
    wire('wire:6', '외신 실적 기사', '실적')];
  w.GaemiGTPNewsWidget.setItems([]);
  const ids = () => [...root.querySelectorAll('[data-gnw-open^="wire:"]')].map(n => n.dataset.gnwOpen).sort();
  root.querySelector('[data-gnw-cat="속보"]').click();
  assert.deepEqual(ids(), ['wire:1', 'wire:2', 'wire:3', 'wire:4', 'wire:5', 'wire:6']);
  root.querySelector('[data-gnw-sub="지표"]').click();
  assert.deepEqual(ids(), ['wire:1']);
  root.querySelector('[data-gnw-cat="시장"]').click();              // a tab change clears the 소분류
  assert.deepEqual(ids(), ['wire:1', 'wire:3', 'wire:4']);
  root.querySelector('[data-gnw-sub="금리"]').click();
  assert.deepEqual(ids(), ['wire:3']);
  root.querySelector('[data-gnw-sub="가상자산"]').click();
  assert.deepEqual(ids(), ['wire:4']);
  root.querySelector('[data-gnw-cat="종목"]').click();
  assert.deepEqual(ids(), ['wire:2']);                               // no rule label / 실적: 외신 only
  root.querySelector('[data-gnw-sub="제품"]').click();
  assert.deepEqual(ids(), ['wire:2']);
  root.querySelector('[data-gnw-cat="전체"]').click();
  assert.equal(root.querySelectorAll('[data-gnw-sub]').length,0);
  assert.deepEqual(ids(),['wire:1','wire:2','wire:3','wire:4','wire:5','wire:6']);
  root.querySelector('[data-gnw-cat="업종"]').click();
  assert.deepEqual(ids(), []);
});

test('mixed news is ordered by analysis and RSS publication time', async (t) => {
  const { root, w } = await widget(t);
  const loader = w.GaemiGTPUsMacroNews;
  loader.newsItems = () => [
    { id: 'sort:wire', title: '외신 기사', source: 'FinancialJuice', category: '속보',
      published_at: '2026-12-09T18:00:00Z', translated_at: '2026-12-09T19:12:00Z' },
    { id: 'sort:own', title: '일반 기사', source: '개미지티피', category: '움직임',
      published_at: '2026-12-09T19:07:00Z' },
    { id: 'sort:alpaca', title: '분석 기사', source: '개미지티피', category: '움직임',
      ai: { alpaca: true }, ai_analyzed_at: '2026-12-09T19:14:00Z',
      published_at: '2026-12-09T17:00:00Z' }
  ];
  root.querySelector('[data-gnw-cat="전체"]').click();
  w.GaemiGTPNewsWidget.setItems([]);
  const times = [...root.querySelectorAll('[data-gnw-open^="sort:"] .gnw-list-time')]
    .map(time => time.textContent);
  assert.deepEqual(times, ['04:14', '04:07', '03:00']);
});

test('종목-실적 자체뉴스 displays one consolidated related-issue keyword', async (t) => {
  const { root, w } = await widget(t);
  const loader = w.GaemiGTPUsMacroNews;
  const previous = loader.newsItems.bind(loader);
  loader.newsItems = () => [...previous(), {
    id: 'macro:earnings-single', category: '실적', source: '개미지티피',
    title: '시놉시스 실적 발표', summary: '', body: '',
    published_at: '2026-12-09T13:30:00Z', url: '', tickers: ['SNPS'],
    issues: ['EPS 예상치 7.3% 상회'], markets: [], industries: []
  }];
  w.GaemiGTPNewsWidget.setItems([]);
  root.querySelector('[data-gnw-cat="종목"]').click();
  root.querySelector('[data-gnw-sub="실적"]').click();
  const row = root.querySelector('[data-gnw-open="macro:earnings-single"]');
  assert.ok(row, 'the generated earnings item remains in 종목 > 실적');
  row.click();
  const issueSection = [...root.querySelectorAll('.gnw-detail-section')]
    .find(section => section.querySelector('h4')?.textContent === '관련 이슈');
  assert.deepEqual([...issueSection.querySelectorAll('.gnw-chip')].map(chip => chip.textContent), ['EPS 예상치 7.3% 상회']);
});

test('news widget reads only newly arriving news while live mode is on', async (t) => {
  const { root, w } = await widget(t);
  const calls = [];
  const targetSpaces = [];
  let fakeNow = Date.parse('2026-12-07T00:00:00Z');
  w.Date.now = () => fakeNow;
  const originalFetch = w.fetch;
  w.fetch = async (url, options = {}) => {
    if (url === 'http://127.0.0.1:7788/v1/health') {
      targetSpaces.push(options.targetAddressSpace);
      return { ok: true, json: async () => ({ status: 'ok' }) };
    }
    if (url === 'http://127.0.0.1:7788/v1/tts') {
      assert.ok([...root.querySelectorAll('[data-gnw-open]')].some(row => row.dataset.gnwOpen === 'ai:newer:reason:0'),
        'the newly arrived article is visible in the news widget before voice generation starts');
      calls.push(JSON.parse(options.body));
      targetSpaces.push(options.targetAddressSpace);
      return { ok: true, blob: async () => new w.Blob(['RIFF'], { type: 'audio/wav' }) };
    }
    return originalFetch(url, options);
  };
  w.URL.createObjectURL = () => 'blob:supertonic-test';
  w.URL.revokeObjectURL = () => {};
  w.Audio = class {
    constructor(src) { this.src = src; this.listeners = {}; }
    addEventListener(name, callback) { this.listeners[name] = callback; }
    play() { queueMicrotask(() => this.listeners.ended?.()); return Promise.resolve(); }
    pause() {}
  };

  const loader = w.GaemiGTPUsNewsAi;
  const previousNews = loader.newsItems.bind(loader);
  const button = root.querySelector('[data-gnw-broadcast]');
  assert.ok(button, 'live news button is rendered inside the settings menu');
  assert.ok(root.querySelector('[data-gnw-settings-toggle]'), 'only the three-dot settings trigger is shown in the header');
  assert.equal(root.querySelector('[data-gnw-settings-menu]').hidden, true, 'broadcast controls are hidden until the menu is opened');
  assert.equal(button.getAttribute('aria-pressed'), 'false');
  assert.equal(root.querySelector('[data-gnw-broadcast-status]').hidden, true);
  const beforeStart = { id: 'ai:before-start', category: '움직임', title: '재생 전 뉴스',
    summary: '재생 전 뉴스', body: '재생 전 뉴스', source: '개미지티피',
    published_at: '2026-12-06T05:20:00+09:00', ai: { story: {} } };
  loader.newsItems = () => [...previousNews(), beforeStart];
  w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai', { detail: null }));
  await new Promise(resolve => setTimeout(resolve, 30));
  assert.equal(calls.length, 0, 'new arrivals are silent until play is clicked');
  root.querySelector('[data-gnw-cat="전체"]').click();   // ▶ reads the chosen tab
  await new Promise(resolve => setTimeout(resolve, 20));
  root.querySelector('[data-gnw-settings-toggle]').click();
  root.querySelector('[data-gnw-broadcast]').click();
  await new Promise(resolve => setTimeout(resolve, 30));
  assert.equal(calls.length, 0, 'existing news is marked as seen and is not read on start');
  assert.equal(root.querySelector('[data-gnw-broadcast-status]').hidden, true);
  assert.equal(root.querySelector('[data-gnw-broadcast]').getAttribute('aria-pressed'), 'true');

  const incoming = [
    { id: 'ai:newer:issue:0', category: '움직임', title: '두 번째 신규 뉴스',
      summary: '두 번째 신규 뉴스 내용입니다.', body: '두 번째 신규 뉴스 내용입니다.',
      source: '개미지티피', published_at: '2026-12-06T05:22:00+09:00', ai: { story: {} } },
    { id: 'ai:newer:reason:0', category: '움직임', title: '첫 번째 신규 뉴스',
      summary: '첫 번째 신규 뉴스 내용입니다.', body: '첫 번째 신규 뉴스 내용입니다. 나스닥100은 +2.35%, 반도체는 −0.47%, 예상치는 0.25%p입니다. HBM4E, S&P500, 2026년, 120달러. 전일본공수(ANA)가 2028년부터 보잉 787-8, 787-9, 787-10 기체에 서비스를 설치할 계획이다. 2027년 1분기, 2026-12-27, $123.45, 28억 달러, 920만 명. $NVDA, 005930, A320, 3M.',
      source: '개미지티피', published_at: '2026-12-06T05:21:00+09:00', ai: { story: {} } }
  ];
  loader.newsItems = () => [...previousNews(), beforeStart, ...incoming];
  w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai', { detail: null }));
  await new Promise(resolve => setTimeout(resolve, 100));

  assert.equal(calls.length, 2, 'both newly arriving articles are queued and spoken');
  assert.ok(calls.every(call => call.voice === 'F1' && call.lang === 'ko' && call.response_format === 'wav'), 'own generated stock news uses the default stock anchor F1');
  assert.ok(calls[0].text.startsWith('종목 뉴스입니다.'), 'the first news item starts with its category announcement');
  assert.match(calls[0].text, /첫 번째 신규 뉴스 내용입니다/);
  assert.match(calls[0].text, /나스닥100은 플러스 이 점 삼 오 퍼센트, 반도체는 마이너스 영 점 사 칠 퍼센트, 예상치는 영 점 이 오 퍼센트 포인트입니다/);
  assert.match(calls[0].text, /HBM4E, S&P500, 이천이십육 년, 백이십 달러/);
  assert.match(calls[0].text, /전일본공수\(ANA\)가 이천이십팔 년부터 보잉 칠팔칠 다시 팔, 칠팔칠 다시 구, 칠팔칠 다시 십 기체에/);
  assert.match(calls[0].text, /이천이십칠 년 일 분기, 이천이십육 년 십이 월 이십칠 일, 백이십삼 점 사 오 달러, 이십팔억 달러, 구백이십만 명/);
  assert.ok(calls[0].text.includes('$NVDA, 005930, A320, 3M'));
  assert.ok(incoming[1].body.includes('2028년부터 보잉 787-8, 787-9, 787-10'), 'original article keeps year and aircraft model names');
  assert.ok(incoming[1].body.includes('+2.35%'), 'original article retains its numeric text');
  assert.ok(calls[1].text.startsWith('종목 뉴스입니다.'), 'live repeats the category announcement for each article');
  assert.match(calls[1].text, /두 번째 신규 뉴스 내용입니다/);
  assert.ok(targetSpaces.every(space => space === 'loopback'));

  fakeNow += 29999;
  const beforeGap = { id: 'ai:before-thirty-second-gap', category: '움직임', title: '30초 이전 신규 뉴스',
    summary: '30초 이전 신규 뉴스 내용입니다.', body: '30초 이전 신규 뉴스 내용입니다.',
    source: '개미지티피', published_at: '2026-12-06T05:23:00+09:00', ai: { story: {} } };
  loader.newsItems = () => [...previousNews(), beforeStart, ...incoming, beforeGap];
  w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai', { detail: null }));
  await new Promise(resolve => setTimeout(resolve, 100));
  assert.equal(calls.length, 3, 'article before 30 quiet seconds is spoken');
  assert.ok(calls[2].text.startsWith('종목 뉴스입니다.'), 'live announces each same-category article even without a quiet gap');
  fakeNow += 30000;
  const afterGap = { id: 'ai:after-thirty-second-gap', category: '움직임', title: '30초 공백 후 신규 뉴스',
    summary: '30초 공백 후 신규 뉴스 내용입니다.', body: '30초 공백 후 신규 뉴스 내용입니다.',
    source: '개미지티피', published_at: '2026-12-06T05:24:00+09:00', ai: { story: {} } };
  loader.newsItems = () => [...previousNews(), beforeStart, ...incoming, beforeGap, afterGap];
  w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai', { detail: null }));
  await new Promise(resolve => setTimeout(resolve, 100));
  assert.equal(calls.length, 4, 'the new article after a quiet gap is spoken');
  assert.ok(calls[3].text.startsWith('종목 뉴스입니다.'), 'live also announces articles after a quiet gap');
  assert.match(calls[3].text, /30초 공백 후 신규 뉴스 내용입니다/);
  assert.ok(calls.every(call => !call.text.startsWith('속보입니다.')), 'live news does not use breaking announcement');
  assert.equal(root.querySelector('[data-gnw-broadcast-status]').hidden, true);
  assert.equal(root.querySelector('[data-gnw-broadcast]').getAttribute('aria-pressed'), 'true');

  w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai', { detail: null }));
  await new Promise(resolve => setTimeout(resolve, 30));
  assert.equal(calls.length, 4, 'repeated refresh does not replay the same articles');
  root.querySelector('[data-gnw-broadcast]').click();
  assert.equal(root.querySelector('[data-gnw-broadcast-status]').hidden, true);
  assert.equal(root.querySelector('[data-gnw-broadcast]').getAttribute('aria-pressed'), 'false');
  loader.newsItems = () => [...previousNews(), beforeStart, ...incoming, {
    ...beforeStart, id: 'ai:after-stop', title: '정지 후 뉴스', body: '정지 후 뉴스'
  }];
  w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai', { detail: null }));
  await new Promise(resolve => setTimeout(resolve, 30));
  assert.equal(calls.length, 4, 'news arriving after stop stays silent');
});

test('a big one-line headline caption shows only while each article is read aloud', async (t) => {
  const { root, w } = await widget(t);
  const originalFetch = w.fetch;
  w.fetch = async (url, options = {}) => {
    if (url === 'http://127.0.0.1:7788/v1/health') return { ok: true, json: async () => ({ status: 'ok' }) };
    if (url === 'http://127.0.0.1:7788/v1/tts') {
      return { ok: true, blob: async () => new w.Blob(['RIFF'], { type: 'audio/wav' }) };
    }
    return originalFetch(url, options);
  };
  w.URL.createObjectURL = () => 'blob:supertonic-caption-test';
  w.URL.revokeObjectURL = () => {};
  const shown = [];
  const caption = () => w.document.querySelector('[data-gnw-onair-caption]');
  let holdEnded = null;
  w.Audio = class {
    constructor(src) { this.src = src; this.listeners = {}; }
    addEventListener(name, callback) { this.listeners[name] = callback; }
    play() {
      const element = caption();
      shown.push(element?.classList.contains('is-visible')
        ? element.querySelector('[data-gnw-onair-keyword]').textContent : '(none)');
      if (shown.length === 5) holdEnded = this.listeners.ended;   // stays on screen until stopped
      else queueMicrotask(() => this.listeners.ended?.());
      return Promise.resolve();
    }
    pause() {}
  };
  w.GaemiGTPUsNewsAi.newsItems = () => [];
  w.GaemiGTPUsMacroNews.newsItems = () => [
    { id: 'own:caption-premarket', category: '기술적', source: '개미지티피',
      title: '장전 개미 인기종목 엔비디아의 일봉 기술적 신호는 스트롱 바이다.',
      summary: '', tickers: ['NVDA'], issues: ['기술적 신호 스트롱 바이'], keyword: '장전 스트롱 바이',
      published_at: '2026-12-06T05:40:00Z' },
    { id: 'own:caption-earnings', category: '실적', source: '개미지티피', title: '엔비디아 실적',
      summary: '엔비디아 EPS가 예상보다 높았어요.', tickers: ['$NVDA'], issues: ['EPS 예상치 상회'],
      published_at: '2026-12-06T05:30:00Z' },
    { id: 'wire:caption-speaker', source: 'FinancialJuice', category: '속보', rule_category: '',
      title: '파월 연준 의장: 금리 인하 서두르지 않아', summary: '', keyword: '파월, 금리 인하 서두르지 않아',
      issues: ['파월, 금리 인하 서두르지 않아'], published_at: '2026-12-06T05:20:00Z' },
    { id: 'wire:caption-plain', source: 'FinancialJuice', category: '속보', rule_category: '',
      title: '유가 급등', summary: '', keyword: '', issues: [], published_at: '2026-12-06T05:10:00Z' },
    { id: 'own:caption-market', category: '지표', source: '개미지티피', title: 'CPI 발표',
      summary: 'CPI가 예상보다 높았어요.', markets: ['나스닥100'], issues: ['CPI 예상 상회'],
      published_at: '2026-12-06T05:00:00Z' },
  ];

  assert.equal(caption(), null, 'nothing is added to the page before the broadcast reads');
  root.querySelector('[data-gnw-cat="전체"]').click();   // ▶ reads the chosen tab
  await new Promise(resolve => setTimeout(resolve, 20));
  root.querySelector('[data-gnw-settings-toggle]').click();
  const mode = root.querySelector('[data-gnw-mode]');
  mode.value = 'repeat';
  keepNewsWithinRepeatWindow(w);
  mode.dispatchEvent(new w.Event('change', { bubbles: true }));
  root.querySelector('[data-gnw-broadcast]').click();
  await new Promise(resolve => setTimeout(resolve, 150));

  assert.deepEqual(shown, ['엔비디아, 기술적 신호 스트롱 바이', '엔비디아 EPS 예상치 상회', '파월, 금리 인하 서두르지 않아', '(none)', '나스닥100 CPI 예상 상회'],
    'one line like the headline ticker: the name only where the keyword lacks it, no category or 외신 label, nothing without a keyword');
  assert.equal(caption().getAttribute('aria-hidden'), 'true');
  assert.ok(caption().classList.contains('is-visible'), 'the caption stays while the article is read');

  holdEnded();
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.equal(caption().classList.contains('is-visible'), false, 'the caption goes down when reading ends');
  root.querySelector('[data-gnw-broadcast]').click();
  assert.equal(caption().classList.contains('is-visible'), false);
});

test('a long caption shrinks its letters to stay on one line, a short one keeps the big size', async (t) => {
  const { root, w } = await widget(t);
  const originalFetch = w.fetch;
  w.fetch = async (url, options = {}) => {
    if (url === 'http://127.0.0.1:7788/v1/health') return { ok: true, json: async () => ({ status: 'ok' }) };
    if (url === 'http://127.0.0.1:7788/v1/tts') return { ok: true, blob: async () => new w.Blob(['RIFF'], { type: 'audio/wav' }) };
    return originalFetch(url, options);
  };
  w.URL.createObjectURL = () => 'blob:supertonic-one-line-test';
  w.URL.revokeObjectURL = () => {};
  const caption = () => w.document.querySelector('[data-gnw-onair-caption]');
  // jsdom has no layout: a 1920px screen whose caption line is 1820px wide, each letter one font size wide.
  const px = () => parseFloat(caption().style.getPropertyValue('--gnw-onair-size')) * 19.2;
  const isKeyword = element => element.hasAttribute?.('data-gnw-onair-keyword');
  const proto = w.HTMLElement.prototype;
  const scroll = Object.getOwnPropertyDescriptor(w.Element.prototype, 'scrollWidth');
  const client = Object.getOwnPropertyDescriptor(w.Element.prototype, 'clientWidth');
  Object.defineProperty(proto, 'scrollWidth', { configurable: true,
    get() { return isKeyword(this) ? this.textContent.length * px() : scroll.get.call(this); } });
  Object.defineProperty(proto, 'clientWidth', { configurable: true,
    get() { return isKeyword(this) ? 1820 : client.get.call(this); } });
  t.after(() => { delete proto.scrollWidth; delete proto.clientWidth; });
  const sizes = [];
  w.Audio = class {
    constructor(src) { this.src = src; this.listeners = {}; }
    addEventListener(name, callback) { this.listeners[name] = callback; }
    play() {
      const keyword = caption().querySelector('[data-gnw-onair-keyword]');
      sizes.push([keyword.textContent.length, Math.round(px()), keyword.scrollWidth <= keyword.clientWidth,
        caption().classList.contains('is-wrapped')]);
      queueMicrotask(() => this.listeners.ended?.());
      return Promise.resolve();
    }
    pause() {}
  };
  w.GaemiGTPUsNewsAi.newsItems = () => [];
  const long = '트럼프 대통령, 중국산 반도체와 전기차 배터리에 추가 관세 부과 검토';
  w.GaemiGTPUsMacroNews.newsItems = () => [
    { id: 'wire:one-line-short', source: 'FinancialJuice', category: '속보', title: '짧은', summary: '',
      keyword: '펫코 CEO 교체', issues: ['펫코 CEO 교체'], published_at: '2026-12-06T05:30:00Z' },
    { id: 'wire:one-line-long', source: 'FinancialJuice', category: '속보', title: '긴', summary: '',
      keyword: long, issues: [long], published_at: '2026-12-06T05:20:00Z' },
  ];
  root.querySelector('[data-gnw-cat="전체"]').click();   // ▶ reads the chosen tab
  await new Promise(resolve => setTimeout(resolve, 20));
  root.querySelector('[data-gnw-settings-toggle]').click();
  const mode = root.querySelector('[data-gnw-mode]');
  mode.value = 'repeat';
  keepNewsWithinRepeatWindow(w);
  mode.dispatchEvent(new w.Event('change', { bubbles: true }));
  root.querySelector('[data-gnw-broadcast]').click();
  await new Promise(resolve => setTimeout(resolve, 150));
  root.querySelector('[data-gnw-broadcast]').click();
  assert.deepEqual(sizes[0], [9, 130, true, false], 'a short caption keeps the biggest size');
  assert.equal(sizes[1][0], long.length);
  const fit = 1820 / long.length;
  assert.ok(sizes[1][1] <= fit && sizes[1][1] >= fit - 3, 'a long caption goes below 90px only as far as it must');
  assert.equal(sizes[1][2], true, 'the long caption fits the width');
  assert.equal(sizes[1][3], false, 'it never wraps to two lines');
});

test('the diagonal 속보 tag shows only on news read as breaking', async (t) => {
  const { root, w } = await widget(t);
  const calls = [];
  const originalFetch = w.fetch;
  w.fetch = async (url, options = {}) => {
    if (url === 'http://127.0.0.1:7788/v1/health') return { ok: true, json: async () => ({ status: 'ok' }) };
    if (url === 'http://127.0.0.1:7788/v1/tts') {
      calls.push(JSON.parse(options.body).text);
      return { ok: true, blob: async () => new w.Blob(['RIFF'], { type: 'audio/wav' }) };
    }
    return originalFetch(url, options);
  };
  w.URL.createObjectURL = () => 'blob:supertonic-breaking-tag-test';
  w.URL.revokeObjectURL = () => {};
  const caption = () => w.document.querySelector('[data-gnw-onair-caption]');
  const shown = [];
  let holdFirst = null;
  w.Audio = class {
    constructor(src) { this.src = src; this.listeners = {}; }
    addEventListener(name, callback) { this.listeners[name] = callback; }
    play() {
      const element = caption();
      shown.push(element.querySelector('[data-gnw-onair-keyword]').textContent
        + (element.classList.contains('is-breaking') ? ' [속보]' : ''));
      if (shown.length === 1) holdFirst = this.listeners.ended;
      else queueMicrotask(() => this.listeners.ended?.());
      return Promise.resolve();
    }
    pause() {}
  };
  const loader = w.GaemiGTPUsMacroNews;
  w.GaemiGTPUsNewsAi.newsItems = () => [];
  const old = { id: 'own:tag-old', category: '실적', source: '개미지티피', title: '엔비디아 실적',
    summary: '엔비디아 EPS가 예상보다 높았어요.', tickers: ['$NVDA'], issues: ['EPS 예상치 상회'],
    // inside the 24 hours when ▶ is pressed, past them two seconds later
    published_at: new Date(Date.now() - 24 * 3600 * 1000 + 2000).toISOString() };
  loader.newsItems = () => [old];
  root.querySelector('[data-gnw-cat="전체"]').click();   // ▶ reads the chosen tab
  await new Promise(resolve => setTimeout(resolve, 20));
  root.querySelector('[data-gnw-settings-toggle]').click();
  const mode = root.querySelector('[data-gnw-mode]');
  mode.value = 'repeat';
  mode.dispatchEvent(new w.Event('change', { bubbles: true }));
  root.querySelector('[data-gnw-broadcast]').click();
  await new Promise(resolve => setTimeout(resolve, 100));
  assert.equal(typeof holdFirst, 'function');

  loader.newsItems = () => [old, { id: 'wire:tag-new', source: 'FinancialJuice', category: '속보',
    title: '펫코 CEO 교체', summary: '', keyword: '펫코 CEO 교체', issues: ['펫코 CEO 교체'],
    published_at: new Date().toISOString() }];
  w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai', { detail: null }));
  holdFirst();
  await new Promise(resolve => setTimeout(resolve, 100));
  assert.equal(calls[1], '속보입니다. 펫코 CEO 교체');
  assert.deepEqual(shown, ['엔비디아 EPS 예상치 상회', '펫코 CEO 교체 [속보]'],
    'only the article announced with "속보입니다" gets the tag');
  assert.equal(caption().querySelector('[data-gnw-onair-breaking]').textContent, '속보');

  await new Promise(resolve => setTimeout(resolve, 3300));
  // 재방송 goes round again: the chosen tab's news of the last 24 hours, newest first,
  // this time without 속보. The first article is now older than 24 hours and stays out.
  assert.deepEqual(shown, ['엔비디아 EPS 예상치 상회', '펫코 CEO 교체 [속보]', '펫코 CEO 교체']);
  root.querySelector('[data-gnw-broadcast]').click();
});

test('▶ on the 종목 tab with 재방송 reads only 종목 news of the last 24 hours, over and over until stopped', async (t) => {
  const { root, w } = await widget(t);
  const calls = [];
  const originalFetch = w.fetch;
  w.fetch = async (url, options = {}) => {
    if (url === 'http://127.0.0.1:7788/v1/health') return { ok: true, json: async () => ({ status: 'ok' }) };
    if (url === 'http://127.0.0.1:7788/v1/tts') {
      calls.push(JSON.parse(options.body).text);
      return { ok: true, blob: async () => new w.Blob(['RIFF'], { type: 'audio/wav' }) };
    }
    return originalFetch(url, options);
  };
  w.URL.createObjectURL = () => 'blob:supertonic-all-repeat-test';
  w.URL.revokeObjectURL = () => {};
  w.Audio = class {
    constructor(src) { this.src = src; this.listeners = {}; }
    addEventListener(name, callback) { this.listeners[name] = callback; }
    play() { queueMicrotask(() => this.listeners.ended?.()); return Promise.resolve(); }
    pause() {}
  };
  const ago = hours => new Date(Date.now() - hours * 3600 * 1000).toISOString();
  const loader = w.GaemiGTPUsMacroNews;
  w.GaemiGTPUsNewsAi.newsItems = () => [];
  const nvda = { id: 'own:repeat-nvda', category: '실적', source: '개미지티피', title: '엔비디아 실적',
    summary: '엔비디아 EPS가 예상보다 높았어요.', tickers: ['$NVDA'], issues: ['EPS 예상치 상회'],
    published_at: ago(1) };
  const wire = { id: 'wire:repeat-wire', source: 'FinancialJuice', category: '속보', title: '펫코 CEO 교체',
    summary: '', keyword: '펫코 CEO 교체', issues: ['펫코 CEO 교체'], published_at: ago(1.5) };
  const mu = { id: 'own:repeat-mu', category: '투자의견', source: '개미지티피', title: '마이크론 목표가 상향',
    summary: '마이크론 목표가가 올랐어요.', tickers: ['$MU'], issues: ['목표가 상향'], published_at: ago(23) };
  const stale = { id: 'own:repeat-old', category: '실적', source: '개미지티피', title: '애플 실적',
    summary: '애플 매출이 예상보다 낮았어요.', tickers: ['$AAPL'], issues: ['매출 부진'], published_at: ago(25) };
  loader.newsItems = () => [nvda, wire, mu, stale];
  root.querySelector('[data-gnw-cat="종목"]').click();   // ▶ reads the chosen tab: 종목방송 is 종목 + 재방송
  await new Promise(resolve => setTimeout(resolve, 20));
  root.querySelector('[data-gnw-settings-toggle]').click();
  const mode = root.querySelector('[data-gnw-mode]');
  // Owner 2026-12-19: two modes in the three dots, 생방송 (live) and 재방송 (repeat).
  assert.deepEqual([...mode.options].map(option => [option.value, option.textContent]),
    [['live', '생방송'], ['repeat', '재방송']]);
  assert.equal(root.querySelector('[data-gnw-settings-menu] [data-gnw-broadcast]'), null,
    'the play button is not inside the three dots');
  mode.value = 'repeat';
  mode.dispatchEvent(new w.Event('change', { bubbles: true }));
  root.querySelector('[data-gnw-broadcast]').click();
  await new Promise(resolve => setTimeout(resolve, 150));
  const spoken = () => calls.map(text => text.replace(/^(종목 뉴스입니다\.|외신입니다\.) /, ''));   // drop the category intro
  assert.equal(spoken().length, 2, 'only the two 종목 articles of the last 24 hours are read');
  assert.ok(calls[0].startsWith('종목 뉴스입니다.') && !calls[1].startsWith('종목 뉴스입니다.'), 'replay keeps the existing category-change announcement');
  assert.ok(spoken()[0].includes('엔비디아') && spoken()[1].includes('마이크론'), 'newest first');
  assert.ok(!calls.some(text => text.includes('애플') || text.includes('펫코')),
    'an article older than 24 hours and 외신 are not in the rounds');

  await new Promise(resolve => setTimeout(resolve, 3300));
  assert.equal(spoken().length, 4, 'after a short pause the 종목 news is read again');
  assert.deepEqual(spoken().slice(2), spoken().slice(0, 2), 'the same order, without "속보입니다."');

  const tsla = { id: 'own:repeat-tsla', category: '실적', source: '개미지티피', title: '테슬라 실적',
    summary: '테슬라 인도량이 늘었어요.', tickers: ['$TSLA'], issues: ['인도량 증가'], published_at: ago(0) };
  const wire2 = { id: 'wire:repeat-wire2', source: 'FinancialJuice', category: '속보', title: '유가 급등',
    summary: '', keyword: '유가 급등', issues: ['유가 급등'], published_at: ago(0.01) };
  loader.newsItems = () => [tsla, wire2, nvda, wire, mu, stale];
  w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai', { detail: null }));
  await new Promise(resolve => setTimeout(resolve, 150));
  const breaking = spoken().filter(text => text.startsWith('속보입니다.'));
  assert.equal(breaking.length, 1, 'new news of the chosen tab is read right away as breaking; other tabs are not read');
  assert.ok(breaking[0].includes('테슬라') && !calls.some(text => text.includes('유가 급등')));

  const before = spoken().length;
  await new Promise(resolve => setTimeout(resolve, 3300));
  const round = spoken().slice(before);
  assert.equal(round.length, 3, 'the new 종목 article joins the next round; the new 외신 does not');
  assert.ok(round[0].includes('테슬라') && !round.some(text => text.includes('유가 급등') || text.includes('펫코')));
  assert.ok(!round.some(text => text.startsWith('속보입니다.')), 'a repeated article is not breaking');

  root.querySelector('[data-gnw-broadcast]').click();
  const stopped = calls.length;
  await new Promise(resolve => setTimeout(resolve, 3300));
  assert.equal(calls.length, stopped, 'nothing is read after the broadcast is stopped');
});

test('새 뉴스 자동 낭독 shows the newest 20 headlines one at a time, silently, and a new article interrupts it', async (t) => {
  const { root, w } = await widget(t);
  const calls = [];
  const originalFetch = w.fetch;
  w.fetch = async (url, options = {}) => {
    if (url === 'http://127.0.0.1:7788/v1/health') return { ok: true, json: async () => ({ status: 'ok' }) };
    if (url === 'http://127.0.0.1:7788/v1/tts') {
      calls.push(JSON.parse(options.body).text);
      return { ok: true, blob: async () => new w.Blob(['RIFF'], { type: 'audio/wav' }) };
    }
    return originalFetch(url, options);
  };
  w.URL.createObjectURL = () => 'blob:supertonic-rotation-test';
  w.URL.revokeObjectURL = () => {};
  const caption = () => w.document.querySelector('[data-gnw-onair-caption]');
  const text = () => (caption()?.classList.contains('is-visible')
    ? caption().querySelector('[data-gnw-onair-keyword]').textContent : '(none)');
  // Each headline shows 3 seconds, then the caption is down for 3 seconds; run those waits fast
  // and note what is on screen as each wait starts.
  const rotated = [];
  async function waitForCaptionSteps(count) {
    const deadline = Date.now() + 2000;
    while (rotated.length < count && Date.now() < deadline) {
      await new Promise(resolve => setTimeout(resolve, 10));
    }
    assert.ok(rotated.length >= count, 'caption rotation reached step ' + count);
  }
  const originalSetTimeout = w.setTimeout.bind(w);
  w.setTimeout = (callback, ms, ...args) => {
    if (ms !== 3000) return originalSetTimeout(callback, ms, ...args);
    rotated.push(text());
    return originalSetTimeout(callback, 5, ...args);
  };
  const spoken = [];
  let holdReading = null;
  w.Audio = class {
    constructor(src) { this.src = src; this.listeners = {}; }
    addEventListener(name, callback) { this.listeners[name] = callback; }
    play() { spoken.push(text()); holdReading = this.listeners.ended; return Promise.resolve(); }
    pause() {}
  };
  const wire = (n, minute) => ({ id: 'wire:rotate-' + n, source: 'FinancialJuice', category: '속보',
    title: '헤드라인 ' + n, summary: '', keyword: '헤드라인 ' + n, issues: ['헤드라인 ' + n],
    published_at: '2026-12-06T05:' + String(minute).padStart(2, '0') + ':00Z' });
  // 22 headlines, newest is 1; one more without a keyword gets no turn.
  const rows = Array.from({ length: 22 }, (_, i) => wire(i + 1, 50 - i));
  rows.push({ id: 'wire:rotate-plain', source: 'FinancialJuice', category: '속보', title: '키워드 없음',
    summary: '', keyword: '', issues: [], published_at: '2026-12-06T05:55:00Z' });
  const loader = w.GaemiGTPUsMacroNews;
  w.GaemiGTPUsNewsAi.newsItems = () => [];
  loader.newsItems = () => rows;
  root.querySelector('[data-gnw-cat="전체"]').click();   // ▶ reads the chosen tab
  await new Promise(resolve => setTimeout(resolve, 20));
  root.querySelector('[data-gnw-settings-toggle]').click();
  assert.equal(root.querySelector('[data-gnw-mode]').value, 'live');
  root.querySelector('[data-gnw-broadcast]').click();
  await waitForCaptionSteps(43);

  assert.equal(calls.length, 0, 'the rotation is silent');
  assert.equal(w.document.querySelector('[data-gnw-onair-character].is-visible'), null, 'no 개미롱 while rotating');
  const lap = Array.from({ length: 20 }, (_, i) => ['헤드라인 ' + (i + 1), '(none)']).flat();
  assert.ok(rotated.length > 42);
  assert.deepEqual(rotated.slice(0, 42), [...lap, '헤드라인 1', '(none)'],
    'the newest 20 with a keyword one at a time, each up 3 seconds then down 3, then again from the newest');

  loader.newsItems = () => [...rows, wire('새', 59)];
  w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai', { detail: null }));
  await new Promise(resolve => setTimeout(resolve, 100));
  assert.equal(calls.length, 1);
  assert.match(calls[0], /헤드라인 새/);
  assert.ok(!calls[0].startsWith('속보입니다.'), '새 뉴스 자동 낭독 does not announce 속보');
  assert.deepEqual(spoken, ['헤드라인 새'], 'the new article is read with its own caption');
  const duringReading = rotated.length;
  await new Promise(resolve => setTimeout(resolve, 100));
  assert.equal(rotated.length, duringReading, 'the rotation waits while the article is read');
  assert.equal(text(), '헤드라인 새');

  holdReading();
  await waitForCaptionSteps(duringReading + 3);
  assert.equal(rotated[duringReading], '헤드라인 새', 'the rotation starts again from the newest');
  assert.equal(rotated[duringReading + 1], '(none)', 'it goes down for 3 seconds');
  assert.equal(rotated[duringReading + 2], '헤드라인 1');

  root.querySelector('[data-gnw-broadcast]').click();
  assert.equal(text(), '(none)', 'stopping the broadcast takes the caption down');
  const afterStop = rotated.length;
  await new Promise(resolve => setTimeout(resolve, 50));
  assert.equal(rotated.length, afterStop, 'no rotation after stop');
});

test('broadcast page live mode hides idle captions and shows captions only for actually played news', async (t) => {
  const { root, w } = await widget(t, snapshot, 'broadcast');
  w.GaemiGTPHeadlines = { dwellMs: 1000 };
  const calls = [];
  const originalFetch = w.fetch;
  w.fetch = async (url, options = {}) => {
    if (url === 'http://127.0.0.1:7788/v1/health') return { ok: true, json: async () => ({ status: 'ok' }) };
    if (url === 'http://127.0.0.1:7788/v1/tts') {
      calls.push(JSON.parse(options.body).text);
      return { ok: true, blob: async () => new w.Blob(['RIFF'], { type: 'audio/wav' }) };
    }
    return originalFetch(url, options);
  };
  w.URL.createObjectURL = () => 'blob:live-only-test';
  w.URL.revokeObjectURL = () => {};
  let finishReading;
  w.Audio = class {
    constructor(src) { this.src = src; this.listeners = {}; }
    addEventListener(name, cb) { this.listeners[name] = cb; }
    play() { finishReading = this.listeners.ended; return Promise.resolve(); }
    pause() {}
  };
  const visible = () => w.document.querySelector('[data-gnw-onair-caption].is-visible');
  const timers = [];
  const originalSetTimeout = w.setTimeout.bind(w);
  w.setTimeout = (cb, ms, ...args) => {
    if (ms === 1000 || ms === 3000 || ms === 5000) timers.push(ms);
    return originalSetTimeout(cb, ms, ...args);
  };
  const article = (id, title, minute) => ({ id, source: 'FinancialJuice', category: '속보',
    title, keyword: title, issues: [title], summary: '', published_at: '2026-12-22T10:' + minute + ':00Z' });
  const old = article('wire:live-old', '지난 기사', '01');
  const incoming = article('wire:live-new', '신규 기사', '02');
  const second = article('wire:live-next', '두 번째 신규 기사', '03');
  const loader = w.GaemiGTPUsMacroNews;
  w.GaemiGTPUsNewsAi.newsItems = () => [];
  loader.newsItems = () => [old];
  root.querySelector('[data-gnw-cat="전체"]').click();
  await new Promise(resolve => setTimeout(resolve, 20));
  root.querySelector('[data-gnw-settings-toggle]').click();
  const mode = root.querySelector('[data-gnw-mode]');
  assert.equal(mode.value, 'repeat');
  assert.deepEqual([...mode.options].map(o=>[o.value,o.textContent]),[['live','생방송'],['repeat','재방송']]);
  mode.value = 'live';
  mode.dispatchEvent(new w.Event('change', { bubbles: true }));
  root.querySelector('[data-gnw-broadcast]').click();
  await new Promise(resolve => setTimeout(resolve, 120));
  assert.equal(visible(), null, 'no caption while the live broadcast waits for news');
  assert.equal(w.document.querySelector('[data-gnw-onair-character].is-visible'),null);
  assert.equal(calls.length, 0);
  assert.ok(!timers.includes(1000), 'no silent headline rotation timer');

  loader.newsItems = () => [incoming, old];
  w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai', { detail: null }));
  await new Promise(resolve => setTimeout(resolve, 120));
  assert.equal(calls.length, 1);
  assert.ok(calls[0].startsWith('외신입니다.'), 'each wire article has its live intro');
  assert.match(calls[0], /신규 기사/);
  assert.equal(visible()?.querySelector('[data-gnw-onair-keyword]').textContent, '신규 기사');
  finishReading();
  await new Promise(resolve => setTimeout(resolve, 120));
  assert.equal(visible(), null, 'caption disappears once the actual news ends');
  assert.equal(calls.length,1);

  loader.newsItems = () => [second, incoming, old];
  w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai', { detail: null }));
  await new Promise(resolve => setTimeout(resolve, 120));
  assert.equal(calls.length, 2, 'later new articles still read normally');
  assert.ok(calls[1].startsWith('외신입니다.'), 'the next same-category wire article has its own intro');
  assert.equal(visible()?.querySelector('[data-gnw-onair-keyword]').textContent, '두 번째 신규 기사');
  finishReading();
  await new Promise(resolve => setTimeout(resolve, 120));
  assert.equal(visible(),null, 'idle stays clear after later news');
  root.querySelector('[data-gnw-broadcast]').click();
  assert.equal(visible(),null);
});

test('개미롱 jumps or cries while an index close, earnings or analyst keyword says up or down', async (t) => {
  const { root, w } = await widget(t);
  w.GaemiGTPOnairRiseFall = true; // rise / fall are off on the site for now; this checks their rule.
  const originalFetch = w.fetch;
  w.fetch = async (url, options = {}) => {
    if (url === 'http://127.0.0.1:7788/v1/health') return { ok: true, json: async () => ({ status: 'ok' }) };
    if (url === 'http://127.0.0.1:7788/v1/tts') return { ok: true, blob: async () => new w.Blob(['RIFF'], { type: 'audio/wav' }) };
    if (url === '/character/rise.webp' || url === '/character/fall.webp') {
      characterFetches.push(url);
      return { ok: true, blob: async () => drawing(url) };
    }
    return originalFetch(url, options);
  };
  // rise / fall are loaded once at broadcast start; each item gets a new blob address of them.
  const characterFetches = [];
  const drawings = new Map();
  const drawing = url => { const blob = new w.Blob(['RIFF']); drawings.set(blob, url); return blob; };
  let blobs = 0;
  const revoked = [];
  w.URL.createObjectURL = blob => (drawings.has(blob) ? 'blob:' + drawings.get(blob) + '#' + (++blobs)
    : 'blob:supertonic-character-test');
  w.URL.revokeObjectURL = url => { revoked.push(url); };
  const character = () => w.document.querySelector('[data-gnw-onair-character]');
  // jsdom has no layout: give the caption 268px and its keyword a 65px top, as on a 1920px screen.
  const layout = (name, value) => Object.defineProperty(w.HTMLElement.prototype, name, { configurable: true,
    get() { return this.matches('[data-gnw-onair-caption]') ? value.caption
      : this.matches('[data-gnw-onair-keyword]') ? value.keyword : 0; } });
  layout('offsetHeight', { caption: 268, keyword: 161 });
  layout('offsetTop', { caption: 812, keyword: 65 });
  const shown = [];
  let holdLast = null;
  w.Audio = class {
    constructor(src) { this.src = src; this.listeners = {}; }
    addEventListener(name, callback) { this.listeners[name] = callback; }
    play() {
      const element = character();
      shown.push(element?.classList.contains('is-visible') ? element.querySelector('img').getAttribute('src') : '(none)');
      if (shown.length === 13) holdLast = this.listeners.ended;
      else queueMicrotask(() => this.listeners.ended?.());
      return Promise.resolve();
    }
    pause() {}
  };
  // Shaped like us-news-ai.js marketNewsItems(): the keyword comes as '#…' in issues.
  const close = (asset, name, keyword, line, minute) => ({
    id: 'ai:market:' + asset, category: '지수', title: line, summary: line, body: line,
    source: '개미지티피', published_at: '2026-12-06T05:' + minute + ':00Z', tickers: [], markets: [name],
    issues: keyword ? ['#' + keyword] : [], industries: [],
    ai: { market: true, asset, name, story: { type: 'market', lines: [line] } } });
  w.GaemiGTPUsNewsAi.newsItems = () => [
    close('nasdaq', '나스닥', 'AI 불안과 연준 고위 인사 매파 발언으로 하락',
      '나스닥은 AI 불안과 연준 고위 인사 매파 발언으로 하락했다.', '50'),
    close('sox', '필라델피아 반도체', '반도체주 반등으로 상승', '필라델피아 반도체 지수는 반도체주 반등으로 상승했다.', '45'),
    close('sp500', 'S&P 500', '중동 긴장 완화 기대와 유가 급락으로 상승', 'S&P 500은 유가 급락으로 상승했다.', '40'),
    close('dow', '다우존스', '', '다우존스는 금리 부담에 떨어졌다.', '35'),
    close('wti', 'WTI', '중동 긴장으로 상승', 'WTI는 중동 긴장으로 상승했다.', '30'),
    close('nasdaq2', '나스닥', '혼조', '나스닥은 혼조로 마감했다.', '25'),
  ];
  const own = (id, category, issues, keyword, minute, extra = {}) => ({
    id, category, source: '개미지티피', title: id, summary: id + ' 주가가 급등했다.', tickers: ['$NVDA'],
    issues, keyword, published_at: '2026-12-06T05:' + minute + ':00Z', ...extra });
  w.GaemiGTPUsMacroNews.newsItems = () => [
    own('earn-beat', '실적', ['EPS 예상치 12.3% 상회'], '실적 서프라이즈', '20'),
    own('earn-miss', '실적', ['매출 예상치 2.1% 하회'], '실적 쇼크', '18'),
    own('earn-flat', '실적', ['EPS 예상치 부합'], '실적 부합', '16'),
    own('pt-cut', '투자의견', ['목표주가하향'], '목표가 하향', '14'),
    // The caption picks 투자의견상향 first (us-news-ai.js ownTag), so the character follows it.
    own('rating-up', '투자의견', ['투자의견상향', '목표주가하향'], '투자의견 상향', '12'),
    own('wage', '지표', ['임금 상승 부담'], '임금 상승 부담', '10', { tickers: [] }),
    { id: 'wire:pt', category: '속보', source: 'FinancialJuice', title: 'Needham raises NVDA PT',
      summary: '', tickers: ['$NVDA'], issues: ['목표가 상향'], keyword: '목표가 상향',
      published_at: '2026-12-06T05:08:00Z' },
  ];

  root.querySelector('[data-gnw-cat="전체"]').click();   // ▶ reads the chosen tab
  await new Promise(resolve => setTimeout(resolve, 20));
  root.querySelector('[data-gnw-settings-toggle]').click();
  const mode = root.querySelector('[data-gnw-mode]');
  mode.value = 'repeat';
  keepNewsWithinRepeatWindow(w);
  mode.dispatchEvent(new w.Event('change', { bubbles: true }));
  root.querySelector('[data-gnw-broadcast]').click();
  await new Promise(resolve => setTimeout(resolve, 150));

  assert.deepEqual(shown.map(src => src.replace(/^blob:/, '').replace(/#\d+$/, '')),
    ['/character/fall.webp', '/character/rise.webp', '/character/rise.webp',
      '/character/fall.webp', '(none)', '(none)',
      '/character/rise.webp', '/character/fall.webp', '(none)', '/character/fall.webp', '/character/rise.webp', '(none)', '(none)'],
    'index close by its last direction word; earnings 상회/하회; analyst 상향/하향 as captioned; oil, flat, 지표 and 외신 show nothing');
  assert.deepEqual(characterFetches.sort(), ['/character/fall.webp', '/character/rise.webp'],
    'rise and fall are downloaded once when the broadcast starts');
  const played = shown.filter(src => src.startsWith('blob:/character/'));
  assert.equal(played.length, 8);
  assert.equal(new Set(played).size, 8, 'rise / fall play once and hold, so every item starts them over at a new address');
  assert.ok(played.slice(0, -2).every(src => revoked.includes(src)), 'the old addresses are let go');
  assert.equal(character().getAttribute('aria-hidden'), 'true');
  assert.equal(w.document.documentElement.style.getPropertyValue('--gnw-onair-above-caption'),
    Math.round(268 - 65 + w.innerWidth * 0.004) + 'px', '개미롱 stands right above the keyword caption');
  holdLast();
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.equal(character().classList.contains('is-visible'), false, 'the character goes when reading ends');
  root.querySelector('[data-gnw-broadcast]').click();
});

test('상승·하락 개미롱 are off for now: 속보 still runs, then nothing follows (owner 2026-12-15)', async (t) => {
  const { root, w } = await widget(t);
  const originalFetch = w.fetch;
  w.fetch = async (url, options = {}) => {
    if (url === 'http://127.0.0.1:7788/v1/health') return { ok: true, json: async () => ({ status: 'ok' }) };
    if (url === 'http://127.0.0.1:7788/v1/tts') return { ok: true, blob: async () => new w.Blob(['RIFF'], { type: 'audio/wav' }) };
    if (String(url).startsWith('/character/')) return { ok: false };
    return originalFetch(url, options);
  };
  w.URL.createObjectURL = () => 'blob:supertonic-rise-fall-off-test';
  w.URL.revokeObjectURL = () => {};
  const runner = () => w.document.querySelector('[data-gnw-onair-breaking-character]');
  const character = () => w.document.querySelector('[data-gnw-onair-character]');
  const visible = element => Boolean(element?.classList.contains('is-visible'));
  const enders = [];
  const seen = [];
  w.Audio = class {
    constructor(src) { this.src = src; this.listeners = {}; }
    addEventListener(name, callback) { this.listeners[name] = callback; }
    play() {
      seen.push({ runner: visible(runner()), character: visible(character()) });
      enders.push(this.listeners.ended);
      return Promise.resolve();
    }
    pause() {}
  };
  const loader = w.GaemiGTPUsMacroNews;
  w.GaemiGTPUsNewsAi.newsItems = () => [];
  const old = { id: 'own:off-old', category: '실적', source: '개미지티피', title: '엔비디아 실적',
    summary: '엔비디아 EPS가 예상보다 높았어요.', tickers: ['$NVDA'], issues: ['EPS 예상치 상회'],
    // inside the 24 hours when ▶ is pressed, past them two seconds later
    published_at: new Date(Date.now() - 24 * 3600 * 1000 + 2000).toISOString() };
  loader.newsItems = () => [old];
  root.querySelector('[data-gnw-cat="전체"]').click();   // ▶ reads the chosen tab
  await new Promise(resolve => setTimeout(resolve, 20));
  root.querySelector('[data-gnw-settings-toggle]').click();
  const mode = root.querySelector('[data-gnw-mode]');
  mode.value = 'repeat';
  mode.dispatchEvent(new w.Event('change', { bubbles: true }));
  root.querySelector('[data-gnw-broadcast]').click();
  await new Promise(resolve => setTimeout(resolve, 100));
  assert.deepEqual(seen[0], { runner: false, character: false }, '상회 news no longer shows rise');

  loader.newsItems = () => [old, { id: 'own:off-new', category: '실적', source: '개미지티피',
    title: '마이크론 실적', summary: '마이크론 EPS가 예상보다 낮았어요.', tickers: ['$MU'],
    issues: ['EPS 예상치 8.0% 하회'], published_at: new Date().toISOString() }];
  w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai', { detail: null }));
  enders[0]();
  await new Promise(resolve => setTimeout(resolve, 100));
  assert.equal(seen[1].runner, true, 'the 속보 runner still shows');
  await new Promise(resolve => setTimeout(resolve, 3050));
  assert.equal(visible(runner()), false);
  assert.equal(visible(character()), false, 'fall does not follow the 하회 keyword');
  enders[1]();
  await new Promise(resolve => setTimeout(resolve, 20));
  root.querySelector('[data-gnw-broadcast]').click();
});

test('속보 개미롱 runs once on news read as breaking, then rise or fall follows its keyword', async (t) => {
  const { root, w } = await widget(t);
  w.GaemiGTPOnairRiseFall = true; // rise / fall are off on the site for now; this checks their rule.
  const originalFetch = w.fetch;
  const fetched = [];
  w.fetch = async (url, options = {}) => {
    if (url === 'http://127.0.0.1:7788/v1/health') return { ok: true, json: async () => ({ status: 'ok' }) };
    if (url === 'http://127.0.0.1:7788/v1/tts') return { ok: true, blob: async () => new w.Blob(['RIFF'], { type: 'audio/wav' }) };
    if (url === '/character/breaking.webp') { fetched.push(url); return { ok: false }; }
    return originalFetch(url, options);
  };
  w.URL.createObjectURL = () => 'blob:supertonic-breaking-character-test';
  w.URL.revokeObjectURL = () => {};
  const runner = () => w.document.querySelector('[data-gnw-onair-breaking-character]');
  const character = () => w.document.querySelector('[data-gnw-onair-character]');
  const visible = element => Boolean(element?.classList.contains('is-visible'));
  const enders = [];
  const seen = [];
  w.Audio = class {
    constructor(src) { this.src = src; this.listeners = {}; }
    addEventListener(name, callback) { this.listeners[name] = callback; }
    play() {
      seen.push({ runner: visible(runner()), src: runner()?.querySelector('img').getAttribute('src') || '',
        character: visible(character()) });
      enders.push(this.listeners.ended);
      return Promise.resolve();
    }
    pause() {}
  };
  const loader = w.GaemiGTPUsMacroNews;
  w.GaemiGTPUsNewsAi.newsItems = () => [];
  const old = { id: 'own:runner-old', category: '실적', source: '개미지티피', title: '엔비디아 실적',
    summary: '엔비디아 EPS가 예상보다 높았어요.', tickers: ['$NVDA'], issues: ['EPS 예상치 상회'],
    // inside the 24 hours when ▶ is pressed, past them two seconds later
    published_at: new Date(Date.now() - 24 * 3600 * 1000 + 2000).toISOString() };
  loader.newsItems = () => [old];
  root.querySelector('[data-gnw-cat="전체"]').click();   // ▶ reads the chosen tab
  await new Promise(resolve => setTimeout(resolve, 20));
  root.querySelector('[data-gnw-settings-toggle]').click();
  const mode = root.querySelector('[data-gnw-mode]');
  mode.value = 'repeat';
  mode.dispatchEvent(new w.Event('change', { bubbles: true }));
  root.querySelector('[data-gnw-broadcast]').click();
  await new Promise(resolve => setTimeout(resolve, 100));
  assert.deepEqual(fetched, ['/character/breaking.webp'], 'the drawing is loaded once when the broadcast starts');
  assert.deepEqual(seen[0], { runner: false, src: '', character: true }, 'the stored list is not breaking');

  // New own earnings news while reading: breaking, and its keyword also says 상회.
  loader.newsItems = () => [old, { id: 'own:runner-new', category: '실적', source: '개미지티피',
    title: '마이크론 실적', summary: '마이크론 EPS가 예상보다 높았어요.', tickers: ['$MU'],
    issues: ['EPS 예상치 8.0% 상회'], published_at: new Date().toISOString() }];
  w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai', { detail: null }));
  enders[0]();
  await new Promise(resolve => setTimeout(resolve, 100));
  assert.equal(seen.length, 2);
  assert.equal(seen[1].runner, true, 'the 속보 runner shows first');
  assert.equal(seen[1].character, false, 'rise waits until the runner is done');
  assert.match(seen[1].src, /^\/character\/breaking\.webp\?play=\d+$/, 'a new address each time restarts the drawing');
  assert.equal(runner().getAttribute('aria-hidden'), 'true');

  await new Promise(resolve => setTimeout(resolve, 3050));
  assert.equal(visible(runner()), false, 'the runner plays once, about 3 seconds');
  assert.equal(visible(character()), true, 'then rise follows the 상회 keyword');
  assert.match(character().querySelector('img').getAttribute('src'), /^\/character\/rise\.webp\?play=\d+$/,
    'without the downloaded drawing, a new address still starts rise from its first frame');

  enders[1]();
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.equal(visible(runner()), false);
  assert.equal(visible(character()), false, 'everything goes when reading ends');
  root.querySelector('[data-gnw-broadcast]').click();
});

test('news widget selects and remembers an anchor voice for each news category', async (t) => {
  const { root, w } = await widget(t);
  const calls = [];
  const originalFetch = w.fetch;
  w.fetch = async (url, options = {}) => {
    if (url === 'http://127.0.0.1:7788/v1/health') {
      return { ok: true, json: async () => ({ status: 'ok', voices_loaded: 10 }) };
    }
    if (url === 'http://127.0.0.1:7788/v1/tts') {
      calls.push(JSON.parse(options.body));
      return { ok: true, blob: async () => new w.Blob(['RIFF'], { type: 'audio/wav' }) };
    }
    return originalFetch(url, options);
  };
  w.URL.createObjectURL = () => 'blob:supertonic-category-test';
  w.URL.revokeObjectURL = () => {};
  let finishFirstArticle;
  w.Audio = class {
    constructor(src) { this.src = src; this.listeners = {}; }
    addEventListener(name, callback) { this.listeners[name] = callback; }
    play() {
      if (calls.length === 2) finishFirstArticle = this.listeners.ended;
      else queueMicrotask(() => this.listeners.ended?.());
      return Promise.resolve();
    }
    pause() {}
  };

  root.querySelector('[data-gnw-cat="전체"]').click();   // ▶ reads the chosen tab
  await new Promise(resolve => setTimeout(resolve, 20));
  root.querySelector('[data-gnw-settings-toggle]').click();
  const mode = root.querySelector('[data-gnw-mode]');
  const breakingVoice = root.querySelector('[data-gnw-category-voice="속보"]');
  const marketVoice = root.querySelector('[data-gnw-category-voice="시장"]');
  const industryVoice = root.querySelector('[data-gnw-category-voice="업종"]');
  const stockVoice = root.querySelector('[data-gnw-category-voice="종목"]');
  const button = root.querySelector('[data-gnw-broadcast]');
  const preview = root.querySelector('[data-gnw-voice-preview="속보"]');
  assert.ok(mode);
  assert.ok(breakingVoice && marketVoice && industryVoice && stockVoice,
    'each of the four main news categories has its own anchor selector');
  assert.equal(mode.value, 'live');
  assert.equal(breakingVoice.value, 'M1', 'breaking news defaults to male M1');
  assert.equal(marketVoice.value, 'F1');
  assert.equal(industryVoice.value, 'F1');
  assert.equal(stockVoice.value, 'F1');
  assert.ok([breakingVoice, marketVoice, industryVoice, stockVoice].every(select => select.options.length === 10));

  breakingVoice.value = 'F4';
  breakingVoice.dispatchEvent(new w.Event('change', { bubbles: true }));
  marketVoice.value = 'M2';
  marketVoice.dispatchEvent(new w.Event('change', { bubbles: true }));
  industryVoice.value = 'F2';
  industryVoice.dispatchEvent(new w.Event('change', { bubbles: true }));
  stockVoice.value = 'F5';
  stockVoice.dispatchEvent(new w.Event('change', { bubbles: true }));

  preview.click();
  await new Promise(resolve => setTimeout(resolve, 30));
  assert.ok(calls.some(call => call.voice === 'F4' && /안녕하세요/.test(call.text)),
    'the breaking category preview uses its own selected voice');

  const saved = JSON.parse(w.localStorage.getItem('gaemiGTP_news_anchor_voices_v1'));
  assert.deepEqual(saved, { 속보: 'F4', 시장: 'M2', 업종: 'F2', 종목: 'F5' },
    'all category voice selections are persisted on this PC/browser');

  const macroLoader = w.GaemiGTPUsMacroNews;
  const originalMacroNews = macroLoader.newsItems.bind(macroLoader);
  macroLoader.newsItems = () => [...originalMacroNews(),
    { id: 'own:market-anchor', category: '지표', source: '개미지티피',
      title: '시장 자체 분석 뉴스', summary: '시장 자체 분석 뉴스 내용입니다.',
      body: '시장 자체 분석 뉴스 내용입니다.', published_at: '2026-12-06T05:30:00Z' },
    { id: 'own:industry-anchor', category: 'ETF', source: '개미지티피',
      title: '업종 자체 분석 뉴스', summary: '업종 자체 분석 뉴스 내용입니다.',
      body: '업종 자체 분석 뉴스 내용입니다.', published_at: '2026-12-06T05:31:00Z' },
    { id: 'own:stock-anchor', category: '실적', source: '개미지티피', tickers: ['NVDA'],
      title: '종목 자체 분석 뉴스', summary: '종목 자체 분석 뉴스 내용입니다.',
      body: '종목 자체 분석 뉴스 내용입니다.', published_at: '2026-12-06T05:32:00Z' }
  ];

  mode.value = 'repeat';
  keepNewsWithinRepeatWindow(w);
  mode.dispatchEvent(new w.Event('change', { bubbles: true }));
  button.click();
  await new Promise(resolve => setTimeout(resolve, 100));
  assert.equal(typeof finishFirstArticle, 'function');
  const originalRows = macroLoader.newsItems;
  macroLoader.newsItems = () => [...originalRows(), {
    id: 'wire:new-during-broadcast', source: 'FinancialJuice', category: '속보',
    title: '방송 중 신규 외신', published_at: new Date().toISOString()
  }];
  w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai'));
  assert.equal(calls.length, 2, 'the current article plays to the end');
  finishFirstArticle();
  await new Promise(resolve => setTimeout(resolve, 100));
  assert.equal(calls[2].text, '속보입니다. 방송 중 신규 외신');
  assert.equal(calls[2].voice, 'F4');
  assert.equal(calls.filter(call => /방송 중 신규 외신/.test(call.text)).length, 1);

  assert.ok(calls.some(call => call.voice === 'M2' && /연준/.test(call.text)),
    'Fed news is not 속보: it uses the market anchor');
  const ownMarketCall = calls.find(call => /시장 자체 분석 뉴스/.test(call.text));
  const ownIndustryCall = calls.find(call => /업종 자체 분석 뉴스/.test(call.text));
  const ownStockCall = calls.find(call => /종목 자체 분석 뉴스/.test(call.text));
  assert.ok(ownMarketCall?.voice === 'M2' && ownMarketCall.text.startsWith('시장 뉴스입니다.'),
    'market category changes trigger the market announcement with its configured anchor');
  assert.ok(ownIndustryCall?.voice === 'F2' && ownIndustryCall.text.startsWith('섹터 뉴스입니다.'),
    'industry category changes trigger the industry announcement with its configured anchor');
  assert.ok(ownStockCall?.voice === 'F5' && ownStockCall.text.startsWith('종목 뉴스입니다.'),
    'stock category changes trigger the stock announcement with its configured anchor');
  assert.ok(calls.some(call => call.voice === 'M2' && /국내총생산/.test(call.text)),
    'BEA economic news also uses the market anchor');
  assert.ok(calls.every(call => call.lang === 'ko' && call.response_format === 'wav'));
  assert.equal(button.getAttribute('aria-pressed'), 'true', 'the broadcast waits for further news after the backlog');
  button.click();
  assert.equal(mode.value, 'repeat');
  assert.equal(breakingVoice.value, 'F4');
  assert.equal(marketVoice.value, 'M2');
  assert.equal(industryVoice.value, 'F2');
  assert.equal(stockVoice.value, 'F5');
});

test('White House policy detail removes a repeated headline only from the displayed body', async (t) => {
  const { root, w } = await widget(t);
  const loader = w.GaemiGTPUsMacroNews;
  const originalNews = loader.newsItems.bind(loader);
  const tsmcTitle = '트럼프 대통령, 미국의 기술 주도권 강화를 위한 역사적인 투자 발표';
  const tsmcBody = '트럼프 대통령, 미국의 기술 주도권을 위한 역사적인 투자 발표 백악관 2026년 12월 5일 도널드 J. 트럼프 대통령은 기업 및 기술계 지도자들과 함께 TSMC 애리조나의 대규모 확장 프로젝트 착공식을 가졌으며, 이를 통해 미국이 반도체 제조 분야에서 세계 선두 주자로 자리매김할 미래를 확보했다.';
  const policyTitle = '트럼프 대통령, 에너지 비용 절감과 미국의 건설 산업 재가동을 위한 획기적인 허가 제도 개혁안에 서명';
  const policyBody = '트럼프 대통령, 에너지 비용 절감 및 미국의 재건 촉진을 위한 획기적인 허가 제도 개혁 법안에 서명 백악관 2026년 12월 3일 오늘, 도널드 J. 트럼프 대통령은 미국 생활비 부담 완화 및 일자리 창출 법안에 공식 서명했다.';
  const legalTitle = '미국의 상징인 존 웨인의 유산을 기리기 위해 캘리포니아주의 지명 변경';
  const legalBody = '미국 헌법 및 법률에 따라 대통령으로서 저에게 부여된 권한에 의거하여, 다음과 같이 명령합니다. 제1조. 캘리포니아주에 위치한 샌버나디노 국립산림은 존 웨인 국립산림으로 명칭이 변경된다.';
  loader.newsItems = () => [...originalNews(),
    { id: 'macro:wh-tsmc', category: '정책', source: '백악관', title: tsmcTitle, summary: tsmcBody, body: tsmcBody, published_at: '2026-12-06T06:00:00Z' },
    { id: 'macro:wh-permit', category: '정책', source: '백악관', title: policyTitle, summary: policyBody, body: policyBody, published_at: '2026-12-06T05:00:00Z' },
    { id: 'macro:wh-legal', category: '정책', source: '백악관', title: legalTitle, summary: legalBody, body: legalBody, published_at: '2026-12-06T04:00:00Z' }
  ];
  root.querySelector('[data-gnw-cat="시장"]').click();
  root.querySelector('[data-gnw-sub="정책"]').click();

  const tsmcRow = root.querySelector('[data-gnw-open="macro:wh-tsmc"]');
  assert.ok(tsmcRow);
  assert.equal(tsmcRow.querySelector('.gnw-title').textContent, tsmcTitle, 'the original headline remains unchanged in the list');
  tsmcRow.click();
  assert.equal(root.querySelector('.gnw-detail-title').textContent, tsmcTitle, 'the original headline remains unchanged in the detail view');
  assert.equal(root.querySelector('.gnw-article-body p').textContent,
    '도널드 J. 트럼프 대통령은 기업 및 기술계 지도자들과 함께 TSMC 애리조나의 대규모 확장 프로젝트 착공식을 가졌으며, 이를 통해 미국이 반도체 제조 분야에서 세계 선두 주자로 자리매김할 미래를 확보했다.');
  assert.ok(!root.querySelector('.gnw-article-body').textContent.includes('백악관 2026년 12월 5일'));

  root.querySelector('[data-gnw-back]').click();
  root.querySelector('[data-gnw-open="macro:wh-permit"]').click();
  assert.equal(root.querySelector('.gnw-detail-title').textContent, policyTitle);
  assert.equal(root.querySelector('.gnw-article-body p').textContent,
    '오늘, 도널드 J. 트럼프 대통령은 미국 생활비 부담 완화 및 일자리 창출 법안에 공식 서명했다.');

  root.querySelector('[data-gnw-back]').click();
  root.querySelector('[data-gnw-open="macro:wh-legal"]').click();
  assert.equal(root.querySelector('.gnw-article-body p').textContent, legalBody,
    'a White House policy body without a repeated headline is left exactly as received');
});

test('own analyst and earnings news show the complete headline and plain related issue labels', async (t) => {
  const { root, w } = await widget(t);
  w.Date.now = () => Date.parse('2026-12-02T08:00:00Z') + 3600000;   // tags show for 12 hours
  w.GaemiGTPNewsWidget.setItems([
    {
      id: 'legacy-analyst', source: '개미지티피', category: '투자의견',
      title: '마벨 목표주가 상향',
      summary: "비티아이지, 마벨 목표주가를 10달러에서 12달러로 20% 올렸어요. 투자의견 '매수'를 유지했어요. (증권사 비티아이지 · 투자의견 매수 · 목표주가 12달러)",
      issues: ['#투자의견'], tickers: ['MRVL'], published_at: '2026-12-02T08:00:00Z'
    },
    {
      id: 'legacy-earnings', source: '개미지티피', category: '실적',
      title: '크라우드스트라이크 실적 발표',
      summary: '크라우드스트라이크는 장 후 실적에서 EPS 0.41달러로 예상(0.36달러)보다 13.9% 높았어요. 매출은 17억 달러로 예상(16.4억 달러)보다 3.6% 높았어요. (EPS 발표 0.41달러 · 예상 0.36달러 / 매출 17억 달러 · 예상 16.4억 달러)',
      issues: ['EPS 예상치 13.9% 상회'], tickers: ['CRWD'], published_at: '2026-12-02T07:00:00Z'
    }
  ]);
  const analystRow = root.querySelector('[data-gnw-open="legacy-analyst"]');
  assert.ok(analystRow);
  assert.equal(analystRow.querySelector('.gnw-title').textContent,
    '비티아이지 증권사가 마벨의 목표주가를 10달러에서 12달러로 20% 올렸어요. 투자의견 매수는 유지했어요.');
  analystRow.click();
  assert.equal(root.querySelector('.gnw-detail-title').textContent,
    '비티아이지 증권사가 마벨의 목표주가를 10달러에서 12달러로 20% 올렸어요. 투자의견 매수는 유지했어요.');
  assert.equal(root.querySelector('.gnw-article-body'), null, 'the same sentence must not be repeated as a body');
  assert.deepEqual([...root.querySelectorAll('.gnw-detail-section h4')].map(n => n.textContent),
    ['관련 이슈', '관련 종목']);
  assert.deepEqual([...root.querySelectorAll('.gnw-chip')].map(n => n.textContent),
    ['목표주가 상향', '투자의견 유지']);
  root.querySelector('[data-gnw-back]').click();

  const earningsRow = root.querySelector('[data-gnw-open="legacy-earnings"]');
  assert.ok(earningsRow);
  assert.ok(earningsRow.querySelector('.gnw-title').textContent.includes('EPS 0.41달러'));
  earningsRow.click();
  assert.equal(root.querySelector('.gnw-article-body'), null);
  assert.deepEqual([...root.querySelectorAll('.gnw-chip')].map(n => n.textContent),
    ['EPS 예상치 13.9% 상회']);
});

test('own analyst and earnings news in 뉴스 기사체 (~했다) are read the same way', async (t) => {
  const { root, w } = await widget(t);
  w.Date.now = () => Date.parse('2026-12-02T08:00:00Z') + 3600000;   // tags show for 12 hours
  w.GaemiGTPNewsWidget.setItems([
    {
      id: 'news-analyst', source: '개미지티피', category: '투자의견',
      title: '마벨 목표주가 상향',
      summary: "비티아이지, 마벨 목표주가를 10달러에서 12달러로 20% 올렸다. 투자의견 '매수'를 유지했다. (증권사 비티아이지 · 투자의견 매수 · 목표주가 12달러)",
      issues: ['#투자의견'], tickers: ['MRVL'], published_at: '2026-12-02T08:00:00Z'
    },
    {
      id: 'news-earnings', source: '개미지티피', category: '실적',
      title: '크라우드스트라이크 실적 발표',
      summary: '크라우드스트라이크는 장 후 실적에서 EPS 0.41달러로 예상(0.36달러)보다 13.9% 높았다. 매출은 17억 달러로 예상(16.4억 달러)보다 3.6% 높았다. (EPS 발표 0.41달러 · 예상 0.36달러 / 매출 17억 달러 · 예상 16.4억 달러)',
      issues: ['EPS 예상치 13.9% 상회'], tickers: ['CRWD'], published_at: '2026-12-02T07:00:00Z'
    }
  ]);
  const analystRow = root.querySelector('[data-gnw-open="news-analyst"]');
  assert.ok(analystRow);
  assert.equal(analystRow.querySelector('.gnw-title').textContent,
    '비티아이지 증권사가 마벨의 목표주가를 10달러에서 12달러로 20% 올렸다. 투자의견 매수는 유지했다.');
  analystRow.click();
  assert.equal(root.querySelector('.gnw-detail-title').textContent,
    '비티아이지 증권사가 마벨의 목표주가를 10달러에서 12달러로 20% 올렸다. 투자의견 매수는 유지했다.');
  assert.equal(root.querySelector('.gnw-article-body'), null, 'the same sentence must not be repeated as a body');
  assert.deepEqual([...root.querySelectorAll('.gnw-detail-section h4')].map(n => n.textContent),
    ['관련 이슈', '관련 종목']);
  assert.deepEqual([...root.querySelectorAll('.gnw-chip')].map(n => n.textContent),
    ['목표주가 상향', '투자의견 유지']);
  root.querySelector('[data-gnw-back]').click();

  const earningsRow = root.querySelector('[data-gnw-open="news-earnings"]');
  assert.ok(earningsRow);
  assert.ok(earningsRow.querySelector('.gnw-title').textContent.includes('EPS 0.41달러'));
  earningsRow.click();
  assert.equal(root.querySelector('.gnw-article-body'), null);
  assert.deepEqual([...root.querySelectorAll('.gnw-chip')].map(n => n.textContent),
    ['EPS 예상치 13.9% 상회']);
});

test('legacy own news stays in its existing stock opinion category, not 속보', async (t) => {
  const { root, w } = await widget(t);
  w.Date.now = () => Date.parse('2026-12-02T08:00:00Z') + 3600000;   // tags show for 12 hours
  w.GaemiGTPUsMacroNews.newsItems = () => [{
    id: 'macro:legacy-mrvl', source: '개미지티피', category: '투자의견',
    title: '마벨 목표주가 상향',
    summary: "비티아이지, 마벨 목표주가를 10달러에서 12달러로 20% 올렸어요. 투자의견 '매수'를 유지했어요. (증권사 비티아이지 · 투자의견 매수 · 목표주가 12달러)",
    body: "비티아이지, 마벨 목표주가를 10달러에서 12달러로 20% 올렸어요. 투자의견 '매수'를 유지했어요.",
    issues: ['#투자의견'], tickers: ['$MRVL'], markets: [], industries: [],
    published_at: '2026-12-02T08:00:00Z', keyword: '목표가 상향'
  }];
  w.GaemiGTPNewsWidget.setItems([]);
  root.querySelector('[data-gnw-cat="속보"]').click();
  assert.equal(root.querySelector('[data-gnw-open="macro:legacy-mrvl"]'), null,
    'generated own news must not appear in 속보 (translated articles)');
  root.querySelector('[data-gnw-cat="종목"]').click();
  root.querySelector('[data-gnw-sub="투자의견"]').click();
  const row = root.querySelector('[data-gnw-open="macro:legacy-mrvl"]');
  assert.ok(row, 'the existing R2 own-news row remains in the news list');
  assert.equal(row.querySelector('.gnw-title').textContent,
    '비티아이지 증권사가 마벨의 목표주가를 10달러에서 12달러로 20% 올렸어요. 투자의견 매수는 유지했어요.');
  row.click();
  assert.equal(root.querySelector('.gnw-detail-title').textContent,
    '비티아이지 증권사가 마벨의 목표주가를 10달러에서 12달러로 20% 올렸어요. 투자의견 매수는 유지했어요.');
  assert.equal(root.querySelector('.gnw-article-body'), null);
  assert.deepEqual([...root.querySelectorAll('.gnw-chip')].map(node => node.textContent),
    ['목표주가 상향', '투자의견 유지']);
});

test('an empty news list is left blank', async (t) => {
  const dom = new JSDOM('<div data-central-widget-id="news-feed"><section data-gnw-root></section></div>',
    { url: 'https://example.test', runScripts: 'outside-only' });
  const w = dom.window;
  t.after(() => w.close());
  w.fetch = async () => ({ ok: true, json: async () => ({ ok: true, items: [
    { status: 'no_news', symbol: 'SNDK', name: '샌디스크' }] }) });
  w.eval(read('frontend/widgets/news/us-news-ai.js'));
  w.eval(read('frontend/widgets/news/news-widget.js'));
  w.GaemiGTPNewsWidget.mount();
  const root = w.document.querySelector('[data-gnw-root]');
  root.querySelector('[data-gnw-cat="종목"]').click();
  root.querySelector('[data-gnw-sub="움직임"]').click();
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.equal(root.querySelector('.gnw-list').textContent.trim(), '');
  assert.ok(!root.querySelector('.gnw-list').textContent.includes('뉴스'), 'no "뉴스 없음" style message');
});

test('전체 shows 개미지티피 articles and no design-file sample news', async (t) => {
  const { root } = await widget(t);
  root.querySelector('[data-gnw-cat="전체"]').click();
  await new Promise(resolve => setTimeout(resolve, 20));
  const titles = [...root.querySelectorAll('.gnw-item .gnw-title')].map(n => n.textContent);
  assert.deepEqual(titles, ['연준, FOMC 성명 발표', '2026년 3분기 국내총생산(GDP, 2차 추정치)']);   // newest first
  assert.ok(!root.textContent.includes('연준 의장 긴급 기자회견'));
  assert.ok(!read('frontend/widgets/news/news-widget.js').includes('SOURCE_PREVIEW_ITEMS'));
});

test('own article byline uses the requested display name without changing source or original link', async (t) => {
  const { w, root } = await widget(t);
  const url = 'https://example.com/source';
  const own = { id: 'gaemae-own', title: '신제품 발표', category: '움직임',
    source: '개미지티피', published_at: new Date().toISOString(), url };
  w.GaemiGTPNewsWidget.setItems([own]);
  root.querySelector('[data-gnw-open="gaemae-own"]').click();
  assert.equal(root.querySelector('.gnw-detail-source').textContent, '개매 FM');
  assert.equal(root.querySelector('.gnw-source-link').getAttribute('href'), url);
  assert.equal(own.source, '개미지티피');
});

test('company intro: the saved sentence shows under 관련 종목 for any news item', async (t) => {
  const { w, root } = await widget(t);
  w.GaemiGTPNewsWidget.setItems([{ id: 'n1', title: '엔비디아 신제품 발표', category: '종목',
    published_at: '2026-11-27T10:00:00Z', tickers: ['$NVDA', '$ZZZZ'] }]);
  root.querySelector('[data-gnw-open="n1"]').click();
  const intro = [...root.querySelectorAll('.gnw-stock-entry')].map(e => e.querySelector('.gnw-stock-intro')?.textContent || '');
  assert.deepEqual(intro, ['엔비디아는 AI 서버용 GPU를 만드는 회사예요.', '']);   // unknown ticker: blank
});

test('translated US macro headlines: own category, original title, official link', async (t) => {
  const { root, w } = await widget(t);
  w.Date.now = () => Date.parse('2026-11-27T19:00:00Z') + 3600000;   // tags show for 12 hours
  root.querySelector('[data-gnw-cat="시장"]').click();
  root.querySelector('[data-gnw-sub="금리"]').click();
  await new Promise(resolve => setTimeout(resolve, 20));
  const rows = [...root.querySelectorAll('.gnw-item')];
  assert.equal(rows.length, 1);
  assert.equal(rows[0].querySelector('.gnw-title').textContent, '연준, FOMC 성명 발표');
  assert.equal(rows[0].querySelector('.gnw-summary'), null);        // list: Korean only, nothing to read twice
  rows[0].click();
  assert.equal(root.querySelector('.gnw-article-body'), null);       // no English text to read aloud
  assert.ok(!root.textContent.includes('Federal Reserve issues FOMC statement'));
  assert.equal(root.querySelector('.gnw-detail-source').textContent, '연준');
  const sections = [...root.querySelectorAll('.gnw-detail-section h4')].map(h => h.textContent);
  assert.deepEqual(sections, ['관련 이슈', '관련 종목', '관련 시장']);
  assert.equal(root.querySelector('.gnw-stock-name').textContent, 'QQQ');
  assert.deepEqual([...root.querySelectorAll('.gnw-market-item .gnw-stock-name')].map(c => c.textContent),
    ['나스닥100', '미 국채', '달러']);
  assert.deepEqual([...root.querySelectorAll('.gnw-market-symbol')].map(c => c.textContent), ['QQQ', 'US10Y', 'DXY']);
  assert.deepEqual([...root.querySelectorAll('.gnw-chip')].map(c => c.textContent), ['#금리']);   // 관련 이슈
  assert.equal(root.querySelector('.gnw-source-link').getAttribute('href'), 'https://www.federalreserve.gov/x');
});

test('White House news: title and body as they are, 관련 이슈 is one short fixed word', async (t) => {
  const { w } = await widget(t);
  const shaped = w.GaemiGTPUsMacroNews.shape({
    id: 'wh1', category: '정책', source: '백악관', published_at: '2026-12-06T01:55:30+00:00', url: 'https://x',
    title: '트럼프 대통령, 미국의 기술 주도권 강화를 위한 역사적인 투자 발표',
    summary: '트럼프 대통령은 기업 및 기술계 지도자들과 함께 착공식을 가졌다.\n\n둘째 문단.'
  });
  assert.equal(shaped.title, '트럼프 대통령, 미국의 기술 주도권 강화를 위한 역사적인 투자 발표');
  assert.equal(shaped.summary, '트럼프 대통령은 기업 및 기술계 지도자들과 함께 착공식을 가졌다.');
  assert.equal(shaped.body, '트럼프 대통령은 기업 및 기술계 지도자들과 함께 착공식을 가졌다.\n\n둘째 문단.');
  assert.deepEqual([...shaped.issues], ['백악관 발표']);
  const order = w.GaemiGTPUsMacroNews.shape({ id: 'wh2', category: '정책', source: '백악관', published_at: '2026-12-06T01:55:30+00:00',
    title: '대통령 행정명령: 관세 부과', summary: '대통령은 관세를 부과하는 명령에 서명했다.' });
  assert.deepEqual([...order.issues], ['관세']);
});

test('economic data shows the translated release summary, not only the release name', async (t) => {
  const { root } = await widget(t);
  root.querySelector('[data-gnw-cat="시장"]').click();
  root.querySelector('[data-gnw-sub="지표"]').click();
  await new Promise(resolve => setTimeout(resolve, 20));
  const row = root.querySelector('.gnw-item');
  assert.equal(row.querySelector('.gnw-summary'), null);
  row.click();
  assert.deepEqual([...root.querySelectorAll('.gnw-article-body p')].map(p => p.textContent),
    ['실질 GDP는 3분기에 연율 4.3% 증가했어요.', '투자와 소비 증가가 성장을 이끌었어요.']);
});

test('switching tabs never cuts the list to five articles', async (t) => {
  const dom = new JSDOM('<div data-central-widget-id="news-feed"><section data-gnw-root></section></div>',
    { url: 'https://example.test', runScripts: 'outside-only' });
  const w = dom.window;
  t.after(() => w.close());
  const many = Array.from({ length: 12 }, (_, i) => ({ id: 'n' + i, title: '기사' + i, category: '종목',
    published_at: '2026-11-27T1' + (i % 10) + ':00:00Z' }));
  w.fetch = async url => ({ ok: true, json: async () => (url === '/news/macro/us' ? { ok: true, items: [] } : { ok: true, items: {} }) });
  w.eval(read('frontend/widgets/news/us-news-ai.js'));
  w.eval(read('frontend/widgets/news/us-macro-news.js'));
  w.eval(read('frontend/widgets/news/news-widget.js'));
  w.GaemiGTPNewsWidget.mount();
  await new Promise(resolve => setTimeout(resolve, 20));
  w.GaemiGTPNewsWidget.setItems(many);
  const root = w.document.querySelector('[data-gnw-root]');
  assert.equal(root.querySelectorAll('.gnw-item').length, 12);
  root.querySelector('[data-gnw-cat="종목"]').click();
  root.querySelector('[data-gnw-sub="움직임"]').click();
  root.querySelector('[data-gnw-cat="전체"]').click();
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.equal(root.querySelectorAll('.gnw-item').length, 12);
});

test('시장 shows its 소분류 and maps older macro categories into them', async (t) => {
  const { root } = await widget(t);
  root.querySelector('[data-gnw-cat="시장"]').click();
  // All known middle filters remain visible even if there are no matching articles.
  const subs = [...root.querySelectorAll('[data-gnw-sub]:not([disabled])')].map(b => b.textContent);
  assert.deepEqual(subs,ALL_MIDDLE);
  assert.equal(new Set(subs).size,subs.length);
  const titles = () => [...root.querySelectorAll('.gnw-item .gnw-title')].map(n => n.textContent);
  assert.deepEqual(titles(), ['연준, FOMC 성명 발표', '2026년 3분기 국내총생산(GDP, 2차 추정치)']);
  root.querySelector('[data-gnw-sub="금리"]').click();
  assert.deepEqual(titles(), ['연준, FOMC 성명 발표']);
  root.querySelector('[data-gnw-sub="금리"]').click();               // tap again: whole 시장
  assert.equal(titles().length, 2);
  assert.equal(root.querySelector('.gnw-subcategory.is-active'), null);
  root.querySelector('[data-gnw-cat="전체"]').click();
  assert.equal(root.querySelectorAll('[data-gnw-sub]').length,0);
  assert.ok(titles().includes('2026년 3분기 국내총생산(GDP, 2차 추정치)'));
  root.querySelector('[data-gnw-cat="업종"]').click();
  assert.equal(root.querySelector('[data-gnw-taxonomy-select]'),null);
  root.querySelector('[data-gnw-cat="속보"]').click();
  assert.deepEqual(titles(), []);   // 속보 is the FinancialJuice wire only
});

test('news widget uses compact 32px cells and expands long headlines', () => {
  const css = read('frontend/widgets/news/news-widget.css');
  const selectors = [
    '.gnw-search', '.gnw-tabbar', '.gnw-category', '.gnw-subcategory',
    '.gnw-more', '.gnw-back', '.gnw-tag',
    '.gnw-chip', '.gnw-stock-item', '.gnw-source-link'
  ];

  for (const selector of selectors) {
    const rule = css.split('}').find(block => block.trim().startsWith(selector + ' ') || block.trim().startsWith(selector + '{'));
    assert.ok(rule, selector + ' rule should exist');
    assert.ok(rule.includes('height:32px') || rule.includes('height: 32px'),
      selector + ' should have a fixed 32px height');
  }

  const ruleFor = selector => css.split('\n').find(line => line.startsWith(selector + ' {'));
  const item = ruleFor('.gnw-item');
  assert.match(item, /(?:^|[;{]\s*)height:auto/);
  assert.match(item, /min-height:32px/);
  assert.doesNotMatch(item, /overflow:hidden/);
  for (const selector of ['.gnw-list-row', '.gnw-list-heading']) {
    assert.doesNotMatch(ruleFor(selector), /(?:height:32px|overflow:hidden)/);
  }
  const title = ruleFor('.gnw-list-heading .gnw-title');
  assert.match(title, /white-space:normal/);
  assert.match(title, /overflow-wrap:anywhere/);
  assert.doesNotMatch(title, /(?:nowrap|ellipsis|line-clamp|overflow:hidden)/);
  assert.match(ruleFor('.gnw-subcategory'), /margin:0 0 6px/);
  assert.match(ruleFor('.gnw-tabbar'), /margin:0 0 6px/);
});


test('bare metric labels are hidden without dropping useful headline-only news', async (t) => {
  const { w, root } = await widget(t);
  const titleRows = [
    ['연준 금리 결정 확률', ''],
    ['연준금리결정확률', ''],
    ['S&P 500 종목명 내재 변동성', ''],
    ['S&amp;P 500 종목명 내재 변동성', ''],
    ['미국 국채 수익률', ''],
    ['미국 10년물 국채 금리', ''],
    ['Fed Rate Decision Probabilities', ''],
    ['연준 금리 인하 확률 85%로 상승', ''],
    ['미국 10년물 국채 수익률 4.2% 돌파', ''],
    ['S&P 500 종목 내재 변동성 급등', ''],
    ['마벨 평균 목표주가 하향', ''],
    ['연준 금리 결정 확률', '다음 회의 금리 인하 확률은 85%다.']
  ];
  const rows = titleRows.map(([title, summary], i) => ({
    id: 'metric:' + i, title, summary, category: '연준', published_at: '2026-12-02T09:00:00Z'
  }));
  // Check both normal news and the independently loaded macro feed.
  w.GaemiGTPUsMacroNews = { newsItems: () => rows.slice(3, 7) };
  w.GaemiGTPNewsWidget.setItems([...rows.slice(0, 3), ...rows.slice(7)]);
  const ids = () => [...root.querySelectorAll('[data-gnw-open]')].map(n => n.dataset.gnwOpen);
  for (let i = 0; i < 7; i++) assert.ok(!ids().includes('metric:' + i));
  for (let i = 7; i < 12; i++) assert.ok(ids().includes('metric:' + i));
  root.querySelector('[data-gnw-cat="속보"]').click();
  for (let i = 0; i < 12; i++) assert.ok(!ids().includes('metric:' + i)); // 속보: FinancialJuice only
  root.querySelector('[data-gnw-cat="시장"]').click();
  root.querySelector('[data-gnw-sub="금리"]').click();
  for (let i = 0; i < 7; i++) assert.ok(!ids().includes('metric:' + i));
  assert.ok(ids().includes('metric:11'));
});

test('stock keywords use news time, symbol matching, deduplication and rotation', async () => {
  const dom = new JSDOM('<div id="keyword"></div>', { runScripts: 'outside-only' });
  const w = dom.window;
  let now = Date.parse('2026-12-03T10:00:00Z');
  w.Date.now = () => now;
  const ago = ms => new Date(now - ms).toISOString();
  const own = (tickers, keyword, published_at, category = '계약') => ({ source: '개미지티피', category, tickers, keyword, published_at });
  const rows = [
    own(['NVDA'], 'GPU 공급 확대', ago(60000)),
    own(['$NVDA'], 'GPU공급확대', ago(120000)),
    own(['NVDA'], '신제품 공개', ago(180000), '제품'),
    own(['NVDA'], '만료', ago(86400000)),
    own(['NVDA'], '미래', new Date(now + 2 * 86400000).toISOString()),
    own(['NVDA'], '속보 제외', ago(60000), '속보'),
    own(['MU'], '메모리 수요', ago(60000), '제품')
  ];
  w.GaemiGTPUsMacroNews = { rows: () => rows };
  w.fetch = async () => ({ ok: true, json: async () => ({ ok: true, items: [] }) });
  let tick;
  w.setInterval = fn => { tick = fn; };
  w.eval(read('frontend/widgets/news/us-news-ai.js'));
  const loader = w.GaemiGTPUsNewsAi;
  assert.deepEqual(Array.from(loader.keywordsFor('$NVDA.O')), ['GPU 공급 확대', '신제품 공개']);
  assert.deepEqual(Array.from(loader.keywordsFor('MU')), ['메모리 수요']);
  const element = w.document.getElementById('keyword');
  loader.renderKeyword(element, 'NVDA');
  const first = element.textContent;
  now += 5000;
  tick();
  assert.notEqual(element.textContent, first);
  const replacement = w.document.createElement('div');
  w.document.body.append(replacement);
  loader.renderKeyword(replacement, 'NVDA');
  assert.equal(replacement.textContent, element.textContent, 'quote rerenders retain rotation phase');
  loader.renderKeyword(element, 'MU');
  now += 5000;
  tick();
  assert.equal(element.textContent, '메모리 수요 1분 전');
  now += 86400000;
  tick();
  assert.equal(element.textContent, '', 'stale keywords expire');
  assert.deepEqual(Array.from(loader.keywordsFor('NVDA')), []);
  dom.window.close();
});

test('news detail keeps 관련 이슈 tags however old the article is', async (t) => {
  const { root, w } = await widget(t);
  w.GaemiGTPNewsWidget.setItems([{ id: 'old', title: '오래된 종목 기사', category: '종목',
    published_at: '2026-11-27T15:30:05Z', tickers: ['$MU'], issues: ['#장기 공급계약 확대'] }]);
  w.Date.now = () => Date.parse('2026-11-27T15:30:05Z') + 13 * 3600000;
  root.querySelector('[data-gnw-open="old"]').click();
  const sections = [...root.querySelectorAll('.gnw-detail-section h4')].map(h => h.textContent);
  assert.ok(sections.includes('관련 이슈'));
  assert.ok(sections.includes('관련 종목'));
});

test('Bitcoin market AI appears only under 시장 and 전체, while SOX stays in 업종', async (t) => {
  const generated_at = new Date().toISOString();
  const item = (asset, name, title) => ({asset, name, status:'ok', generated_at, lines:[title,'분석 내용'], keywords:['수급 변화']});
  const { root, w } = await widget(t, {ok:true,items:[item('btc','비트코인','비트코인 분석'),item('sox','반도체','반도체 분석'),item('nasdaq','나스닥','나스닥 분석'),item('us10y','미 국채','미 국채 분석')]});
  const select = cat => root.querySelector('[data-gnw-cat="'+cat+'"]').click();
  const shown = asset => Boolean(root.querySelector('[data-gnw-open="ai:market:'+asset+'"]'));
  const btc = w.GaemiGTPUsNewsAi.newsItems().find(row => row.id === 'ai:market:btc');
  assert.equal(btc.category,'시장');
  assert.equal(btc.issues[0],'#수급 변화');
  select('시장'); assert.ok(shown('btc')); assert.ok(shown('nasdaq')); assert.ok(!shown('sox'));
  assert.doesNotMatch(root.querySelector('[data-gnw-open="ai:market:btc"] .gnw-list-time').textContent, /AI 분석/);
  const macroLoader = w.GaemiGTPUsMacroNews;
  const prior = macroLoader.newsItems.bind(macroLoader);
  macroLoader.newsItems = () => [...prior(), macroLoader.shape({
    id:'btc-own-test', category:'시장', article_format:'bitcoin_two_sentence_summary',
    source:'개미지티피', title:'비트코인 뉴스', body:'비트코인 자체뉴스 첫 문장.\n\n둘째 문장.',
    issues:['비트코인 ETF 유입'], markets:['비트코인'], published_at:generated_at
  })];
  root.querySelector('[data-gnw-sub="가상자산"]').click();
  assert.ok(shown('btc')); assert.ok(!shown('nasdaq')); assert.ok(!shown('sox'));
  assert.ok(root.querySelector('[data-gnw-open="btc-own-test"]'));
  root.querySelector('[data-gnw-sub="가상자산"]').click();
  root.querySelector('[data-gnw-sub="금리"]').click();
  assert.ok(shown('us10y')); assert.ok(!shown('btc'));
  assert.ok(root.querySelector('[data-gnw-open="macro:0123456789abcdef"]'));
  select('업종'); assert.ok(!shown('btc')); assert.ok(shown('sox'));
  select('전체'); assert.ok(shown('btc')); assert.ok(shown('sox'));
  select('종목'); assert.ok(!shown('btc'));
});

test('related stocks display Korean names with small tickers, retaining unknown ticker and favorite identity', async t=>{
  const {w,root}=await widget(t);
  const prior=w.fetch;
  let calls=0;
  w.fetch=async (url,...args)=>url==='/market/us-top100'?(calls++,{ok:true,json:async()=>({ok:true,captured_at:'2026-12-07T10:00:00Z',items:[{symbol:'XYZNEW',name:'테스트 종목'}]})}):prior(url,...args);
  w.GaemiGTPNewsWidget.setItems([{id:'related-names',title:'종목 뉴스',category:'종목',tickers:['$NVDA','$MU','$XYZNEW','$ZZZZ'],published_at:'2026-12-07T10:00:00Z'}]);
  root.querySelector('[data-gnw-open="related-names"]').click();
  await new Promise(resolve=>setTimeout(resolve,20));
  const rows=[...root.querySelectorAll('.gnw-stock-item')];
  assert.deepEqual(rows.map(r=>r.querySelector('.gnw-stock-name').textContent),['엔비디아','마이크론','테스트 종목','ZZZZ']);
  assert.deepEqual(rows.map(r=>r.querySelector('.gnw-stock-ticker')?.textContent||''),['NVDA','MU','XYZNEW','']);
  assert.equal(rows[0].querySelector('[data-gnw-favorite]').dataset.gnwFavorite,'$NVDA');
  rows[0].querySelector('[data-gnw-favorite]').click();
  assert.equal(rows[0].querySelector('[data-gnw-favorite]').getAttribute('aria-pressed'),'true');
  assert.equal(calls,1);
});

test('related stocks and news captions use the TOP100 short name before the long ranking name', async t=>{
  const {w,root}=await widget(t);
  const prior=w.fetch;
  w.fetch=async (url,...args)=>url==='/market/us-top100'?{ok:true,json:async()=>({ok:true,captured_at:'2026-12-15T00:00:00Z',items:[{symbol:'META',name:'메타 플랫폼스(페이스북)'},{symbol:'XYZNEW',name:'테스트 종목 홀딩스'}]})}:prior(url,...args);
  w.GaemiGTPTradingValueNames={nameFor:symbol=>({META:'메타'})[String(symbol).replace(/^\$/,'').toUpperCase()]||''};
  w.GaemiGTPNewsWidget.setItems([{id:'short-names',title:'종목 뉴스',category:'종목',tickers:['$META','$XYZNEW'],published_at:'2026-12-15T00:00:00Z'}]);
  root.querySelector('[data-gnw-open="short-names"]').click();
  await new Promise(resolve=>setTimeout(resolve,20));
  const names=[...root.querySelectorAll('.gnw-stock-item .gnw-stock-name')].map(el=>el.textContent);
  assert.deepEqual(names,['메타','테스트 종목 홀딩스']);
  assert.equal(w.GaemiGTPNewsWidget.relatedStockName('META'),'메타');
});

test('Alpaca news uses the same two-paragraph body and related-company intro layout', async t => {
  const id='macro:9876543210abcdef';
  const body='테스트 회사가 신제품을 공개했습니다.\n\n새 제품은 기존 서비스를 지원합니다.';
  macro.items.push({id,category:'제품',source:'개미지티피',title:'별도 제목',
    article_format:'ai_body',body,summary:body,tickers:['NVDA','ZZZZ'],
    keyword:'신제품 공개',issues:['신제품 공개'],published_at:'2026-11-27T19:30:00Z',
    company_profiles:{NVDA:'이 소개는 기존 저장 소개보다 우선하지 않습니다.',ZZZZ:'테스트용 서비스를 개발하는 회사입니다.'}});
  t.after(()=>{macro.items=macro.items.filter(x=>x.id!==id);});
  const {root}=await widget(t);
  root.querySelector('[data-gnw-sub="제품"]').click();
  const row=root.querySelector('[data-gnw-open="'+id+'"]');
  assert.ok(row);
  assert.equal(row.querySelector('.gnw-title').textContent,'별도 제목');
  row.click();
  assert.equal(root.querySelector('.gnw-detail-title').textContent,body);
  assert.equal(root.querySelector('.gnw-article-body'),null);
  assert.deepEqual([...root.querySelectorAll('.gnw-stock-intro')].map(x=>x.textContent),
    [intros.items.NVDA,'테스트용 서비스를 개발하는 회사입니다.']);
});


test('legacy indicator related-issue labels show only indicator name and forecast comparison', async t => {
  const {root, w}=await widget(t);
  w.GaemiGTPNewsWidget.setItems([{
    id:'indicator-legacy-label-test',
    category:'지표',
    source:'개미지티피',
    title:'상품수지 90억 달러, 예상(95억 달러)보다 5억 달러 낮았다.',
    issues:['상품수지'],
    published_at:'2026-12-08T13:30:00Z'
  }]);
  const row=root.querySelector('[data-gnw-open="indicator-legacy-label-test"]');
  assert.ok(row);
  row.click();
  assert.equal(root.querySelector('.gnw-detail-section .gnw-chip')?.textContent, '상품수지 예상 하회');
});

test('saved goods trade release with no forecast displays the previous comparison', async t => {
  const {root,w}=await widget(t);
  w.GaemiGTPNewsWidget.setItems([{id:'goods-previous',category:'지표',source:'개미지티피',
    title:'미국 상품수지는 -1,497억 달러로 발표됐다. 이전(-1,351억 달러)보다 146억 달러(10.8%) 낮아졌다.',
    issues:['상품수지'],published_at:'2026-12-08T13:30:00Z'}]);
  root.querySelector('[data-gnw-open="goods-previous"]').click();
  assert.equal(root.querySelector('.gnw-detail-section .gnw-chip')?.textContent,'상품수지 이전치 하회');
});

test('news widget keeps the indicator comparison period in related issues', async t => {
  const {root,w}=await widget(t);
  const rows=[
    ['monthly','미국 소비자물가(CPI) (전월비)는 0.3%로 예상(0.2%)보다 0.1%p 높았다.','소비자물가 예상 상회','CPI 전월비 예상 상회'],
    ['yearly','미국 소비자물가(CPI) (전년비)는 2.5%로 예상(2.6%)보다 0.1%p 낮았다.','소비자물가 예상 하회','CPI 전년비 예상 하회']
  ];
  for(const [id,title,old,expected] of rows){
    w.GaemiGTPNewsWidget.setItems([{id,category:'지표',source:'개미지티피',title,issues:[old],published_at:'2026-12-08T13:30:00Z'}]);
    root.querySelector('[data-gnw-open="'+id+'"]').click();
    assert.equal(root.querySelector('.gnw-detail-section .gnw-chip')?.textContent,expected);
    root.querySelector('[data-gnw-back]').click();
  }
});

test('news widget shortens the Fed rate decision related issue only', async t => {
  const {root,w}=await widget(t);
  const title='미국 연준 기준금리 결정은 3.5%로 예상과 같았다.';
  w.GaemiGTPNewsWidget.setItems([{id:'fed-short-issue',category:'지표',source:'개미지티피',title,issues:['연준 기준금리 결정 예상 부합'],published_at:'2026-12-08T13:30:00Z'}]);
  root.querySelector('[data-gnw-open="fed-short-issue"]').click();
  assert.equal(root.querySelector('.gnw-detail-section .gnw-chip')?.textContent,'금리 결정 예상 부합');
});


test('market own news keeps the existing list and adds a blank line only in detail', async t => {
  const {root,w}=await widget(t);
  const body='미국 소비자물가는 3.2% 상승했다.\n\n시장 예상보다 높았다.';
  const loader=w.GaemiGTPUsMacroNews;
  const prior=loader.newsItems.bind(loader);
  const stamp=new Date().toISOString();
  const samples=[
    {id:'reuters-paragraph',category:'금리',article_format:'reuters_two_sentence_summary',body,title:body,keyword:'물가 상승',issues:['물가 상승']},
    {id:'fed-paragraph',category:'연준',title:body,body,body_only:true},
    {id:'indicator-paragraph',category:'지표',title:body.replace('\n\n',' ')},
    {id:'bitcoin-paragraph',category:'시장',article_format:'bitcoin_two_sentence_summary',body,title:body},
    {id:'one-sentence-indicator',category:'지표',title:'미국 소비자물가는 3.2%로 발표됐다.'}
  ];
  loader.newsItems=()=>[...prior(),...samples.map(r=>loader.shape({source:'개미지티피',published_at:stamp,...r}))];
  root.querySelector('[data-gnw-cat="시장"]').click();
  for(const sample of samples){
    const row=root.querySelector('[data-gnw-open="'+sample.id+'"]');
    assert.ok(row,sample.id);
    const expected=sample.id==='one-sentence-indicator'?sample.title:body;
    const title=row.querySelector('.gnw-title');
    assert.equal(title.textContent,sample.title);
    assert.equal(title.classList.contains('gnw-market-paragraphs'),false);
    row.click();
    assert.equal(root.querySelector('.gnw-detail-title').textContent,expected);
    if(sample.keyword)assert.equal(root.querySelector('.gnw-chip').textContent,sample.keyword);
    root.querySelector('[data-gnw-back]').click();
  }
  assert.match(read('frontend/widgets/news/news-widget.css'),/\.gnw-detail-title\.gnw-market-paragraphs\s*\{\s*white-space:pre-wrap;/);
});

test('All generated article displays separate Korean sentences without changing stored text', async t => {
  let readShared;
  const {root,w}=await widget(t,snapshot,undefined,reader=>{readShared=reader;});
  const lines=[
    '알루미늄은 2,508.50달러에 거래됐다.',
    'U.S. Steel은 1.7% 하락했다.',
    '관계자는 “공급이 부족하다.”라고 말했다.',
    '다른 상품은 가격이 올랐다.'
  ];
  const body=lines.join(' ');
  const loader=w.GaemiGTPUsMacroNews;
  const prior=loader.newsItems.bind(loader);
  const stamp=new Date().toISOString();
  const rows=[
    {id:'reuters-market-long',provider:'Reuters',main_category:'시장',category:'원자재'},
    {id:'reuters-stock-long',provider:'Reuters',main_category:'종목',category:'움직임'},
    {id:'alpaca-stock-long',main_category:'종목',category:'움직임'},
    {id:'bein-market-long',provider:'BeInCrypto',main_category:'시장',category:'국제'}
  ].map(row=>loader.shape({source:'개미지티피',article_format:'ai_body',published_at:stamp,title:body,body,...row}));
  loader.newsItems=()=>[...prior(),...rows];
  root.querySelector('[data-gnw-cat="전체"]').click();
  for(const row of rows){
    const list=root.querySelector('[data-gnw-open="'+row.id+'"]');
    assert.ok(list,row.id);
    assert.equal(list.querySelector('.gnw-title').textContent,body);
    list.click();
    assert.equal(root.querySelector('.gnw-detail-title').textContent,lines.join('\n\n'));
    assert.equal(row.body,body);
    assert.equal(readShared().find(item=>item.id===row.id).display_body,lines.join('\n\n'));
    root.querySelector('[data-gnw-back]').click();
  }
  assert.match(read('frontend/widgets/news/news-widget.css'),/\.gnw-ai-detail-body\s*\{\s*white-space:pre-line/);
});

test('market AI keeps the compact list and preserves two paragraphs in detail', async t=>{
  const lines=['미 국채금리가 하락했다.','물가 상승 우려가 완화됐다.'];
  const {root}=await widget(t,{ok:true,items:[{asset:'us10y',name:'미 국채',status:'ok',generated_at:new Date().toISOString(),lines,keywords:['물가 우려 완화']}]});
  root.querySelector('[data-gnw-cat="시장"]').click();
  const row=root.querySelector('[data-gnw-open="ai:market:us10y"]');
  assert.ok(row);
  assert.equal(row.querySelector('.gnw-title').textContent,lines[0]);
  assert.equal(row.querySelector('.gnw-title').classList.contains('gnw-market-paragraphs'),false);
  row.click();
  assert.equal(root.querySelector('.gnw-detail-title').textContent,lines.join('\n\n'));
});


test('shared news data reads existing articles independently of the widget UI without fetching', async () => {
  const dom = new JSDOM('<div data-central-widget-id="news-feed"><section data-gnw-root></section></div><div id="chatArea">뉴스 검색 기능 준비 중</div>',
    { url: 'https://example.test', runScripts: 'outside-only' });
  const w=dom.window,d=w.document;
  let requests=0;
  w.fetch=()=>{requests++;throw new Error('shared data must not fetch');};
  const wire={id:'bridge-wire',title:'기존 속보',source:'FinancialJuice',category:'속보',published_at:'2026-12-13T00:00:00Z',tickers:['$NVDA']};
  let macroRows=[{id:'bridge-macro',title:'금리 뉴스',body:'금리 뉴스 본문입니다. 시장 관련 사실입니다.',source:'개미지티피',category:'금리',published_at:'2026-12-13T01:00:00Z',issues:['금리'],tickers:[]}];
  const stock={id:'ai:bridge',title:'엔비디아 뉴스 첫 문장입니다.',body:'엔비디아 뉴스 첫 문장입니다.\n\n둘째 문장입니다.',source:'개미지티피',category:'움직임',published_at:'2026-12-13T02:00:00Z',tickers:['$NVDA'],issues:['공급 확대'],ai:{story:{lines:['첫 문장','둘째 문장']}}};
  w.GaemiGTPUsMacroNews={newsItems:()=>macroRows};
  w.GaemiGTPUsNewsAi={newsItems:()=>[stock]};
  w.eval(read('frontend/widgets/news/news-data.js'));
  assert.equal(w.GaemiGTPNewsData.getLatest(),null);
  w.eval(read('frontend/widgets/news/news-widget.js'));
  const data=w.GaemiGTPNewsData;
  let updates=0;
  const unsubscribe=data.subscribe(()=>{updates++;});
  w.GaemiGTPNewsWidget.setItems([wire]);
  assert.equal(updates,1);
  const rows=data.getItems();
  assert.equal(rows.map(x=>x.id).join(','),'ai:bridge,bridge-macro,bridge-wire');
  assert.equal(data.getLatest().display_body,stock.body);
  assert.equal(data.getLatest().main_category,'종목');
  assert.equal(rows.map(x=>x.display_category).join(','),'움직임,금리,외신');
  rows[0].ai.story.lines[0]='수정 금지';
  rows[0].tickers.push('$AAPL');
  assert.equal(stock.ai.story.lines[0],'첫 문장');
  assert.equal(stock.tickers.length,1);
  const root=d.querySelector('[data-gnw-root]');
  root.querySelector('[data-gnw-cat="속보"]').click();
  assert.equal(data.getItems().length,3,'widget selection must not filter the shared snapshot');
  const newest={...macroRows[0],id:'bridge-new',published_at:'2026-12-13T03:00:00Z'};
  macroRows=[...macroRows,newest];
  w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai'));
  assert.equal(updates,2);
  assert.equal(data.getLatest().id,'bridge-new');
  unsubscribe();
  w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai'));
  assert.equal(updates,2);
  d.querySelector('[data-central-widget-id="news-feed"]').remove();
  assert.equal(data.getLatest().id,'bridge-new','data reader must not depend on mounted widget DOM');
  assert.equal(d.getElementById('chatArea').textContent,'뉴스 검색 기능 준비 중');
  assert.equal(requests,0);
  await Promise.resolve();
  await Promise.resolve();
  w.close();
});

test('the read-aloud caption adds a name only when the keyword does not already carry it', async (t) => {
  const { root, w } = await widget(t);
  const originalFetch = w.fetch;
  w.fetch = async (url, options = {}) => {
    if (url === 'http://127.0.0.1:7788/v1/health') return { ok: true, json: async () => ({ status: 'ok' }) };
    if (url === 'http://127.0.0.1:7788/v1/tts') return { ok: true, blob: async () => new w.Blob(['RIFF'], { type: 'audio/wav' }) };
    return originalFetch(url, options);
  };
  w.URL.createObjectURL = () => 'blob:supertonic-caption-name-test';
  w.URL.revokeObjectURL = () => {};
  const shown = [];
  w.Audio = class {
    constructor(src) { this.src = src; this.listeners = {}; }
    addEventListener(name, callback) { this.listeners[name] = callback; }
    play() {
      const element = w.document.querySelector('[data-gnw-onair-caption]');
      shown.push(element?.classList.contains('is-visible')
        ? element.querySelector('[data-gnw-onair-keyword]').textContent : '(none)');
      queueMicrotask(() => this.listeners.ended?.());
      return Promise.resolve();
    }
    pause() {}
  };
  const own = (id, minute, extra) => ({ id: 'own:name-' + id, source: '개미지티피', title: '기사 ' + id,
    summary: '기사 ' + id + ' 본문입니다.', published_at: `2026-12-06T05:${minute}:00Z`, ...extra });
  w.GaemiGTPUsNewsAi.newsItems = () => [];
  w.GaemiGTPUsMacroNews.newsItems = () => [
    own('btc', '40', { category: '시장', markets: ['비트코인'], keyword: '비트코인, 44,000달러로 하락',
      issues: ['비트코인, 44,000달러로 하락'] }),
    own('etf', '30', { category: '시장', markets: ['비트코인'], keyword: 'ETF 자금 유입', issues: ['ETF 자금 유입'] }),
    own('gold', '20', { category: '시장', markets: ['금'], keyword: '금리 인하 기대로 상승', issues: ['금리 인하 기대로 상승'] }),
    own('tsla', '10', { category: '제품', tickers: ['$TSLA'], keyword: 'TSLA 인도량 증가', issues: ['TSLA 인도량 증가'] })
  ];
  root.querySelector('[data-gnw-cat="전체"]').click();   // ▶ reads the chosen tab
  await new Promise(resolve => setTimeout(resolve, 20));
  root.querySelector('[data-gnw-settings-toggle]').click();
  const mode = root.querySelector('[data-gnw-mode]');
  mode.value = 'repeat';
  keepNewsWithinRepeatWindow(w);
  mode.dispatchEvent(new w.Event('change', { bubbles: true }));
  root.querySelector('[data-gnw-broadcast]').click();
  await new Promise(resolve => setTimeout(resolve, 150));
  root.querySelector('[data-gnw-broadcast]').click();
  assert.deepEqual(shown, ['비트코인, 44,000달러로 하락', '비트코인 ETF 자금 유입', '금 금리 인하 기대로 상승', '테슬라 인도량 증가']);
});

test('개미롱 prays while one-hour-ahead economic release or earnings 일정 news is read', async (t) => {
  const { root, w } = await widget(t);
  const originalFetch = w.fetch;
  w.fetch = async (url, options = {}) => {
    if (url === 'http://127.0.0.1:7788/v1/health') return { ok: true, json: async () => ({ status: 'ok' }) };
    if (url === 'http://127.0.0.1:7788/v1/tts') return { ok: true, blob: async () => new w.Blob(['RIFF'], { type: 'audio/wav' }) };
    return originalFetch(url, options);
  };
  w.URL.createObjectURL = () => 'blob:supertonic-prayer-test';
  w.URL.revokeObjectURL = () => {};
  const character = () => w.document.querySelector('[data-gnw-onair-character]');
  const shown = [];
  w.Audio = class {
    constructor(src) { this.src = src; this.listeners = {}; }
    addEventListener(name, callback) { this.listeners[name] = callback; }
    play() {
      const element = character();
      shown.push(element?.classList.contains('is-visible')
        ? element.querySelector('img').getAttribute('src') + ' ' + element.dataset.move : '(none)');
      queueMicrotask(() => this.listeners.ended?.());
      return Promise.resolve();
    }
    pause() {}
  };
  // Shaped like backend/us_econ_calendar.py upcoming_news() and the Alpaca 일정 export.
  const row = (id, minute, extra) => ({ id, category: '일정', source: '개미지티피', summary: '', url: '',
    published_at: '2026-12-06T05:' + minute + ':00Z', ...extra });
  w.GaemiGTPUsNewsAi.newsItems = () => [];
  w.GaemiGTPUsMacroNews.newsItems = () => [
    row('own:nfp', '50', { title: '미국 비농업 고용은 22시 30분(한국시간)에 발표된다. 예상 9만, 이전 7만이다.',
      tickers: [], markets: [], issues: ['22:30 발표 예정'], keyword: '비농업 고용 발표 예정' }),
    row('own:crwd', '40', { title: '크라우드스트라이크는 오늘 22시 5분(한국시간) 장 후 실적을 발표할 예정이다.',
      tickers: ['$CRWD'], markets: [], issues: ['22:05 발표 예정'], keyword: '실적 발표 예정' }),
    row('own:orcl', '30', { title: '오라클은 오늘 장 마감 후(한국시간 내일 새벽) 실적을 발표할 예정이다.',
      tickers: ['$ORCL'], markets: [], issues: ['발표 시간 미정'], keyword: '실적 발표 예정' }),
    row('own:alpaca', '20', { title: '애플 개발자 행사', summary: '애플이 다음 주 개발자 행사를 연다.',
      article_format: 'ai_body', tickers: ['$AAPL'], markets: [], issues: ['개발자 행사 예정'], keyword: '개발자 행사 예정' })
  ];
  root.querySelector('[data-gnw-cat="전체"]').click();   // ▶ reads the chosen tab
  await new Promise(resolve => setTimeout(resolve, 20));
  root.querySelector('[data-gnw-settings-toggle]').click();
  const mode = root.querySelector('[data-gnw-mode]');
  mode.value = 'repeat';
  keepNewsWithinRepeatWindow(w);
  mode.dispatchEvent(new w.Event('change', { bubbles: true }));
  root.querySelector('[data-gnw-broadcast]').click();
  await new Promise(resolve => setTimeout(resolve, 150));
  root.querySelector('[data-gnw-broadcast]').click();
  assert.deepEqual(shown, ['/character/prayer.webp prayer', '/character/prayer.webp prayer',
    '/character/prayer.webp prayer', '(none)'],
    'economic release and earnings 일정 news (time or 발표 시간 미정) pray; Alpaca 일정 shows nothing');
  const css = read('frontend/widgets/news/news-widget.css');
  assert.match(css, /\.gnw-onair-character\[data-move="prayer"\]\s*\{\s*aspect-ratio:768 \/ 880;\s*overflow:hidden;\s*\}/);
  assert.match(css, /\.gnw-onair-character\[data-move="prayer"\] img\s*\{\s*height:auto;\s*aspect-ratio:3 \/ 4;\s*margin-top:-10\.81%;\s*\}/);
  assert.ok(require('node:fs').statSync('frontend/character/prayer.webp').size > 0);
});

test('Chat Play shows the same keyword caption, without 개미롱, and leaves it to the broadcast reading while that is on', async (t) => {
  const { root, w } = await widget(t);
  const caption = () => w.document.querySelector('[data-gnw-onair-caption]');
  const text = () => caption().querySelector('[data-gnw-onair-keyword]').textContent;
  const earnings = { id: 'own:chat-caption-earnings', category: '실적', source: '개미지티피', title: '엔비디아 실적',
    summary: '엔비디아 EPS가 예상보다 높았어요.', tickers: ['$NVDA'], issues: ['EPS 예상치 상회'],
    published_at: '2026-12-06T05:30:00Z' };
  const wire = { id: 'wire:chat-caption', source: 'FinancialJuice', category: '속보', rule_category: '',
    title: '파월', summary: '', keyword: '파월, 금리 인하 서두르지 않아', issues: ['파월, 금리 인하 서두르지 않아'],
    published_at: '2026-12-06T05:20:00Z' };
  const bare = { id: 'wire:chat-caption-plain', source: 'FinancialJuice', category: '속보', rule_category: '',
    title: '유가 급등', summary: '', keyword: '', issues: [], published_at: '2026-12-06T05:10:00Z' };
  const api = w.GaemiGTPNewsWidget;

  assert.equal(api.showChatCaption(earnings), true);
  assert.equal(text(), '엔비디아 EPS 예상치 상회', 'worded exactly like the broadcast caption');
  assert.ok(caption().classList.contains('is-visible'));
  assert.equal(caption().classList.contains('is-breaking'), false, 'no 속보 band');
  assert.equal(w.document.querySelector('[data-gnw-onair-character].is-visible'), null, 'no 개미롱');
  assert.equal(api.showChatCaption(wire), true);
  assert.equal(caption().querySelector('[data-gnw-onair-breaking]').textContent,'외신');
  assert.equal(caption().classList.contains('is-breaking'),false);
  assert.equal(text(), '파월, 금리 인하 서두르지 않아');
  assert.equal(api.showChatCaption(bare), false, 'no keyword, no caption');
  assert.equal(caption().classList.contains('is-visible'), false);
  api.showChatCaption(earnings);
  api.hideChatCaption();
  assert.equal(caption().classList.contains('is-visible'), false);

  // Home playback uses the same keyword, but only its inline bubble (no second mascot).
  const homeCaption = w.document.createElement('div');
  homeCaption.setAttribute('data-home-news-caption','');
  homeCaption.hidden = true;
  w.document.body.appendChild(homeCaption);
  assert.equal(api.showChatCaption(earnings, true), true);
  assert.equal(homeCaption.textContent, '엔비디아 EPS 예상치 상회');
  assert.equal(homeCaption.hidden, false);
  assert.equal(caption().classList.contains('is-visible'), false);
  api.hideChatCaption();
  assert.equal(homeCaption.hidden, true);
  assert.equal(homeCaption.textContent, '');
  assert.equal(api.showChatCaption(bare, true), false);
  assert.equal(homeCaption.hidden, true);

  // The broadcast reading on: Chat neither shows nor hides the caption.
  const originalFetch = w.fetch;
  w.fetch = async (url, options = {}) => {
    if (url === 'http://127.0.0.1:7788/v1/health') return { ok: true, json: async () => ({ status: 'ok' }) };
    return originalFetch(url, options);
  };
  w.GaemiGTPUsNewsAi.newsItems = () => [];
  w.GaemiGTPUsMacroNews.newsItems = () => [];
  root.querySelector('[data-gnw-broadcast]').click();
  await new Promise(resolve => setTimeout(resolve, 50));
  assert.equal(root.querySelector('[data-gnw-broadcast]').getAttribute('aria-pressed'), 'true');
  assert.equal(api.showChatCaption(earnings), false);
  assert.equal(caption().classList.contains('is-visible'), false);
  caption().classList.add('is-visible');          // as if the broadcast is showing its own line
  api.hideChatCaption();
  assert.ok(caption().classList.contains('is-visible'), "Chat does not take down the broadcast's caption");
  root.querySelector('[data-gnw-broadcast]').click();
});

test('wire detail displays sector and theme separately, and omits empty sections', async (t) => {
  const { root, w } = await widget(t);
  const loader = w.GaemiGTPUsMacroNews;
  const base = { category: '속보', source: 'FinancialJuice',
    title: '미국이 농산물 관세를 철폐했다.', issues: ['농산물 관세 철폐'],
    published_at: '2026-12-17T00:01:00Z', url: 'https://www.financialjuice.com/News/1' };
  const tagged = loader.shape({ ...base, id: 'macro:taxonomy-classified',
    related_sectors: ['식품·농축수산'], related_themes: ['관세·무역정책'] });
  const blank = loader.shape({ ...base, id: 'macro:taxonomy-blank', related_sectors: [], related_themes: [] });
  loader.newsItems = () => [tagged, blank];
  w.GaemiGTPNewsWidget.setItems([]);
  root.querySelector('[data-gnw-cat="속보"]').click();
  root.querySelector('[data-gnw-open="macro:taxonomy-classified"]').click();
  const sections = () => [...root.querySelectorAll('.gnw-detail-section')].map(section =>
    [section.querySelector('h4')?.textContent, [...section.querySelectorAll('.gnw-chip')].map(chip => chip.textContent)]);
  assert.deepEqual(sections(), [['관련 이슈', ['농산물 관세 철폐']],
    ['관련 섹터', ['식품·농축수산']], ['관련 업종', ['관세·무역정책']]]);
  root.querySelector('[data-gnw-back]').click();
  root.querySelector('[data-gnw-open="macro:taxonomy-blank"]').click();
  assert.deepEqual(sections(), [['관련 이슈', ['농산물 관세 철폐']]]);
});

test('Alpaca detail retains body and issue with optional sector and theme sections', async (t) => {
  const { root,w } = await widget(t);
  const loader=w.GaemiGTPUsMacroNews;
  const base={ source:'개미지티피', category:'제품', article_format:'ai_body',
    title:'마이크론, 메모리 생산 확대', summary:'마이크론은 메모리 생산을 확대한다.\n\n신규 DRAM을 생산한다.',
    issues:['메모리 생산 확대'], published_at:'2026-12-17T00:01:00Z', ai_analyzed_at:'2026-12-17T00:03:00Z' };
  const tagged=loader.shape({...base,id:'macro:alpaca-taxonomy',related_sectors:['반도체'],related_themes:['DRAM']});
  const blank=loader.shape({...base,id:'macro:alpaca-taxonomy-blank'});
  loader.newsItems=()=>[tagged,blank];
  w.GaemiGTPNewsWidget.setItems([]);
  root.querySelector('[data-gnw-open="macro:alpaca-taxonomy"]').click();
  const sections=()=>[...root.querySelectorAll('.gnw-detail-section')].map(section=>
    [section.querySelector('h4')?.textContent,[...section.querySelectorAll('.gnw-chip')].map(chip=>chip.textContent)]);
  assert.equal(root.querySelector('.gnw-detail-title').textContent,base.summary);
  assert.deepEqual(sections(),[['관련 이슈',['메모리 생산 확대']],['관련 섹터',['반도체']],['관련 업종',['DRAM']]]);
  root.querySelector('[data-gnw-back]').click();
  root.querySelector('[data-gnw-open="macro:alpaca-taxonomy-blank"]').click();
  assert.deepEqual(sections(),[['관련 이슈',['메모리 생산 확대']]]);
});

test('sector and theme tabs list only our own sector news, not stock or wire news', async (t) => {
  const { w, root } = await widget(t);
  const loader = w.GaemiGTPUsMacroNews;
  loader.newsItems = () => [
    { id: 'tax:wire', title: '미국 LNG 협력', category: '속보', source: 'FinancialJuice',
      related_sectors: ['에너지'], related_themes: ['알래스카 LNG'] },
    { id: 'tax:wire-etf', title: '비트코인 ETF 자금 유입', category: '속보', source: 'FinancialJuice', rule_category: 'ETF' },
    { id: 'tax:own', title: '마이크론 투자', category: '움직임', source: '개미지티피',
      related_sectors: ['반도체'], related_themes: ['AI 인프라 투자'] },
    { id: 'tax:analyst', title: '엔비디아 목표가 상향', category: '투자의견', source: '개미지티피',
      related_sectors: ['반도체'], related_themes: ['AI 반도체'] },
    { id: 'tax:legacy', title: '반도체 ETF 뉴스', category: 'ETF', source: '개미지티피' },
    { id: 'tax:sector', title: '반도체 업종 뉴스', category: 'ETF', source: '개미지티피',
      related_sectors: ['반도체'], related_themes: ['메모리 반도체'] },
    { id: 'tax:unclassified', title: '일반 속보', category: '속보', source: 'FinancialJuice' }
  ];
  w.GaemiGTPNewsWidget.setItems([{ id: 'tax:normalized', title: '메모리 공급', category: '제품',
    source: '개미지티피', related_sectors: ['반도체'], related_themes: ['메모리 반도체'] }]);
  const ids = () => [...root.querySelectorAll('[data-gnw-open]')].map(el => el.dataset.gnwOpen).sort();
  const filter = () => root.querySelector('[data-gnw-taxonomy-select]');
  root.querySelector('[data-gnw-cat="업종"]').click();
  assert.deepEqual(ids(), ['tax:legacy','tax:sector']);
  assert.equal(filter(),null);
  root.querySelector('[data-gnw-cat="테마"]').click();
  assert.deepEqual(ids(), ['tax:sector']);
  assert.equal(filter(),null);
  root.querySelector('[data-gnw-open="tax:sector"]').click();
  assert.match(root.textContent, /관련 섹터.*반도체/s);
  assert.match(root.textContent, /관련 업종.*메모리 반도체/s);
  root.querySelector('[data-gnw-back]').click();
  assert.equal(filter(),null);
  // Stock and wire news keep their labels and stay in their own tabs.
  root.querySelector('[data-gnw-cat="종목"]').click();
  assert.deepEqual(ids(), ['tax:analyst','tax:normalized','tax:own']);
  root.querySelector('[data-gnw-cat="속보"]').click();
  assert.equal(filter(), null);
  assert.deepEqual(ids(), ['tax:unclassified','tax:wire','tax:wire-etf']);
  root.querySelector('[data-gnw-open="tax:wire"]').click();
  assert.match(root.textContent, /관련 업종.*알래스카 LNG/s);
  root.querySelector('[data-gnw-back]').click();
  root.querySelector('[data-gnw-cat="테마"]').click();
  loader.newsItems = () => [];
  w.dispatchEvent(new w.Event('gaemi:us-news-ai'));
  assert.equal(filter(),null);
  assert.deepEqual(ids(), []);
});

test('dock header owns the single broadcast settings menu across list, detail and collapse', (t) => {
  const dom = new JSDOM('<article data-central-widget-id="news-feed"><div class="gsc-head gnw-head"><span>뉴스</span><button data-news-toggle aria-expanded="true" aria-controls="newsWidgetBody">접기</button><button data-news-close>닫기</button></div><section data-gnw-root id="newsWidgetBody"></section></article>',
    { url: 'https://example.test', runScripts: 'outside-only' });
  const w = dom.window;
  t.after(() => w.close());
  w.eval(read('frontend/widgets/news/news-widget.js'));
  w.GaemiGTPNewsWidget.setItems([{ id: 'one', title: '방송 테스트 기사' }]);
  const header = w.document.querySelector('.gnw-head');
  const root = w.document.querySelector('[data-gnw-root]');
  const settings = header.querySelector('[data-gnw-settings-toggle]');
  const menu = header.querySelector('[data-gnw-settings-menu]');
  assert.ok(settings && menu);
  assert.deepEqual([...settings.querySelectorAll("circle")].map(dot => [dot.getAttribute("cx"), dot.getAttribute("cy")]), [["5","12"],["12","12"],["19","12"]], "settings uses horizontal ellipsis");
  assert.equal(settings.parentElement.nextElementSibling, header.querySelector('[data-news-toggle]'));
  assert.equal(root.querySelector('[data-gnw-settings-toggle]'), null);
  settings.click();
  assert.equal(menu.hidden, false);
  const voice = menu.querySelector('[data-gnw-category-voice="업종"]');
  voice.value = 'M3';
  voice.dispatchEvent(new w.Event('change',{bubbles:true}));
  assert.equal(JSON.parse(w.localStorage.getItem('gaemiGTP_news_anchor_voices_v1')).업종, 'M3');
  root.querySelector('[data-gnw-open="one"]').click();
  assert.equal(menu.hidden, true);
  assert.equal(header.querySelector('[data-gnw-settings-toggle]'), settings);
  assert.equal(w.document.querySelectorAll('[data-gnw-settings-toggle]').length, 1);
  settings.click();
  assert.equal(menu.hidden, false);
  header.querySelector('[data-news-toggle]').click();
  assert.equal(root.hidden, true);
  assert.equal(menu.hidden, true);
  settings.click();
  assert.equal(menu.hidden, false);
  header.querySelector('[data-news-toggle]').click();
  assert.equal(root.hidden, false);
  assert.equal(menu.hidden, true);
  root.querySelector('[data-gnw-back]').click();
  assert.equal(w.document.querySelectorAll('[data-gnw-settings-toggle]').length, 1);
  assert.equal(voice.value, 'M3');
});

test('말하는 개미롱: rises above the caption center while the broadcast reads, moves his mouth, leaves after', async (t) => {
  const { root, w } = await widget(t);
  const originalFetch = w.fetch;
  w.fetch = async (url, options = {}) => {
    if (url === 'http://127.0.0.1:7788/v1/health') return { ok: true, json: async () => ({ status: 'ok' }) };
    if (url === 'http://127.0.0.1:7788/v1/tts') return { ok: true, blob: async () => new w.Blob(['RIFF'], { type: 'audio/wav' }) };
    if (String(url).startsWith('/character/')) return { ok: false };
    return originalFetch(url, options);
  };
  w.URL.createObjectURL = () => 'blob:supertonic-talker-test';
  w.URL.revokeObjectURL = () => {};
  const talker = () => w.document.querySelector('[data-gnw-onair-talker]');
  const visible = element => Boolean(element?.classList.contains('is-visible'));
  const enders = [];
  const seen = [];
  w.Audio = class {
    constructor(src) { this.src = src; this.listeners = {}; }
    addEventListener(name, callback) { this.listeners[name] = callback; }
    play() {
      seen.push({ talker: visible(talker()) });
      enders.push(this.listeners.ended);
      return Promise.resolve();
    }
    pause() {}
  };
  const loader = w.GaemiGTPUsMacroNews;
  w.GaemiGTPUsNewsAi.newsItems = () => [];
  // One article object with one fixed time: building it on every call gave each call a new
  // published_at, so the same article could look like two (its key holds the time) when the
  // clock ticked between two reads, and the broadcast then found nothing to read.
  const talkArticle = { id: 'own:talk', category: '실적', source: '개미지티피', title: '엔비디아 실적',
    summary: '엔비디아 EPS가 예상보다 높았어요.', tickers: ['$NVDA'], issues: ['EPS 예상치 상회'],
    published_at: new Date().toISOString() };
  loader.newsItems = () => [talkArticle];
  root.querySelector('[data-gnw-cat="전체"]').click();   // ▶ reads the chosen tab
  await new Promise(resolve => setTimeout(resolve, 20));
  root.querySelector('[data-gnw-settings-toggle]').click();
  const mode = root.querySelector('[data-gnw-mode]');
  mode.value = 'repeat';
  mode.dispatchEvent(new w.Event('change', { bubbles: true }));
  root.querySelector('[data-gnw-broadcast]').click();
  await new Promise(resolve => setTimeout(resolve, 100));
  assert.deepEqual(seen[0], { talker: true }, 'he is in while the voice plays');
  assert.equal(talker().getAttribute('aria-hidden'), 'true');
  assert.deepEqual([...talker().querySelectorAll('img')].map(img => img.getAttribute('src')),
    ['/character/talk/mouth_closed.webp', '/character/talk/mouth_half.webp', '/character/talk/mouth_open.webp']);
  // jsdom cannot decode audio, so the mouth opens and closes in turn while the voice plays.
  const mouths = new Set();
  for (let i = 0; i < 12; i++) { mouths.add(talker().dataset.mouth); await new Promise(r => setTimeout(r, 40)); }
  assert.ok(mouths.has('open') && mouths.has('half'), [...mouths].join(','));
  enders[0]();
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.equal(visible(talker()), false, 'he leaves when the reading ends');
  assert.equal(talker().dataset.mouth, 'closed');
  root.querySelector('[data-gnw-broadcast]').click();

  // Switched off: no 개미롱.
  w.GaemiGTPOnairTalker = false;
  root.querySelector('[data-gnw-broadcast]').click();
  await new Promise(resolve => setTimeout(resolve, 100));
  assert.deepEqual(seen[1], { talker: false });
  enders[1]();
  await new Promise(resolve => setTimeout(resolve, 20));
  root.querySelector('[data-gnw-broadcast]').click();
  const css = read('frontend/widgets/news/news-widget.css');
  assert.doesNotMatch(css, /has-talker|no-band/, 'the caption is left as it is');
  assert.match(css, /\.gnw-onair-talker \{\s*position:fixed; bottom:var\(--gnw-onair-above-caption, 11\.2vw\); left:50%;/);
  for (const mouth of ['closed', 'half', 'open']) {
    assert.ok(require('node:fs').statSync(`frontend/character/talk/mouth_${mouth}.webp`).size > 0);
  }
});

test('News page reading caption follows the visible search box on phone and PC; broadcast stays independent', async (t) => {
  const { w } = await widget(t);
  const api = w.GaemiGTPNewsWidget;
  const item = { id: 'wire:mobile-caption', source: 'FinancialJuice', category: '속보', rule_category: '',
    title: '파월', summary: '', keyword: '파월, 금리 인하 서두르지 않아', issues: ['파월, 금리 인하 서두르지 않아'],
    published_at: '2026-12-06T05:20:00Z' };
  const caption = () => w.document.querySelector('[data-gnw-onair-caption]');
  let narrow = true;
  w.matchMedia = () => ({ matches: narrow });
  const main = w.document.createElement('main'); main.id = 'mainContent';
  const bottom = w.document.createElement('div'); bottom.className = 'gaemi-chat-bottom';
  main.appendChild(bottom); w.document.body.appendChild(main);
  Object.defineProperty(bottom, 'offsetParent', { get: () => w.document.body });
  bottom.getBoundingClientRect = () => ({ top: w.innerHeight - 100, height: 100 });

  api.showChatCaption(item);
  assert.equal(caption().style.getPropertyValue('--gaemi-caption-bottom'), '', 'broadcast page: no bubble position');
  assert.equal(caption().querySelector('[data-gnw-chat-peek]'),null,'no mascot in broadcast');

  w.document.documentElement.classList.add('gaemi-news-page');
  api.showChatCaption(item);
  assert.equal(caption().style.getPropertyValue('--gaemi-caption-bottom'), '138px', 'space for gaemi above the input box');
  assert.ok(caption().classList.contains('is-chat-read-caption'));
  assert.equal(caption().querySelectorAll('[data-gnw-chat-peek] .fm-gaemi-eye').length,2);
  assert.ok(caption().classList.contains('is-visible'));
  api.hideChatCaption();
  assert.equal(caption().classList.contains('is-visible'),false,'hide includes mascot');

  caption().style.removeProperty('--gaemi-caption-bottom');
  narrow = false;
  const form = w.document.createElement('form');
  bottom.appendChild(form);
  form.getBoundingClientRect = () => ({ top: w.innerHeight - 80, height: 64, left: 190, width: 704 });
  api.showChatCaption(item);
  assert.equal(caption().style.getPropertyValue('--gaemi-caption-bottom'), '92px', 'PC caption above the actual input');
  assert.equal(caption().style.getPropertyValue('--gaemi-caption-center'), '542px');
  assert.equal(caption().style.getPropertyValue('--gaemi-caption-width'), '704px');
  assert.ok(caption().classList.contains('is-chat-read-caption'));

  const css = require('node:fs').readFileSync('frontend/shell/center-chat/news-feed.css', 'utf8');
  assert.match(css, /@media \(max-width: 480px\) \{\n  \.gaemi-news-page \.gnw-onair-caption \{/);
  assert.match(css, /-webkit-line-clamp: 2;/);
  assert.match(css, /@media \(min-width: 481px\) \{\n  \.gaemi-news-page \.gnw-onair-caption\.is-chat-read-caption \{/);
  assert.match(css, /\.gaemi-news-page \.gnw-chat-peek \{ display: none; \}/);
  assert.match(css, /\.gnw-onair-caption\.is-chat-read-caption\.is-visible \.gnw-chat-peek \{/);
});

test('News page phone caption bubble is pastel mustard: light #F6E7B4 with dark text, dark mode #78633C with light text', () => {
  const css = require('node:fs').readFileSync('frontend/shell/center-chat/news-feed.css', 'utf8');
  assert.match(css, /--gaemi-caption-bg: #F6E7B4; --gaemi-caption-line: #E2CC86; --gaemi-caption-text: #3B3220;/);
  assert.match(css, /\.gaemi-news-page \.gnw-onair-caption:where\(\.dark \*\) \{ --gaemi-caption-bg: #78633C; --gaemi-caption-line: #A88B4F; --gaemi-caption-text: #FFF6DF; \}/);
});


test('published Korean popularity news has compact list text but full separated original detail', async t => {
  const {root,w}=await widget(t);
  const api=w.GaemiGTPUsMacroNews;
  const body='안랩은 수출탑을 받았다.\n\n양자보안 대응 기대감이 보안주에 반영됐다.';
  const row=api.shape({id:'macro:kr-popular-fixture', category:'종목', source:'개미지티피',
    article_format:'kr_popular_published_summary', stock_name:'안랩', title:'안랩 · 수출탑 수상과 양자보안 대응 기대감',
    tickers:['053800'],company_profiles:{'053800':'보안 제품을 만드는 기업이다.'},related_sectors:['사이버보안'],related_themes:['엔드포인트 보안'],
    body, summary:body, body_only:true, keyword:'수출탑 수상과 양자보안 대응 기대감', issues:['수출탑 수상과 양자보안 대응 기대감'],
    url:'https://example.test/story',published_at:new Date().toISOString()});
  api.newsItems=()=>[row];
  root.querySelector('[data-gnw-cat="전체"]').click();
  root.querySelector('[data-gnw-cat="종목"]').click();
  const button=root.querySelector('[data-gnw-open="macro:kr-popular-fixture"]');
  assert.ok(button,'the stock list contains the published article');
  assert.equal(button.querySelector('.gnw-title').textContent,row.title);
  assert.equal(button.querySelector('.gnw-kr-popular-paragraphs'),null);
  button.click();
  assert.equal(root.querySelector('.gnw-detail-title.gnw-kr-popular-paragraphs').textContent,body);
  assert.equal(root.querySelector('.gnw-chip').textContent,'수출탑 수상과 양자보안 대응 기대감');
  assert.equal(root.querySelector('.gnw-source-link').href,'https://example.test/story');
  assert.equal(root.querySelector('.gnw-stock-name').textContent,'안랩');
  assert.equal(root.querySelector('.gnw-stock-ticker'),null);
  assert.equal(root.querySelector('.gnw-stock-intro').textContent,'보안 제품을 만드는 기업이다.');
  const tags=[...root.querySelectorAll('.gnw-chip')].map(x=>x.textContent);
  assert.ok(tags.includes('사이버보안') && tags.includes('엔드포인트 보안'));
  assert.equal(w.GaemiGTPNewsWidget.captionOf(row),'안랩 수출탑 수상과 양자보안 대응 기대감');
  assert.equal(w.GaemiGTPNewsWidget.captionOf({...row,stock_name:'삼성전자',keyword:'삼성전자 HBM 전망'}),'삼성전자 HBM 전망');
  const mainList=read('frontend/js/news-app.js');
  assert.doesNotMatch(mainList,/keepParagraphs/);
  assert.match(mainList,/bodyText\.textContent = body\.replace/);
});

test('own Korean popularity surge has one caption and plays the existing rise mascot alone', async t => {
  const {root,w}=await widget(t);
  const originalFetch=w.fetch;
  const spoken=[];
  w.fetch = async (url, options={}) => {
    if (url === 'http://127.0.0.1:7788/v1/health') return {ok:true,json:async()=>({status:'ok'})};
    if (url === 'http://127.0.0.1:7788/v1/tts') {
      spoken.push(options.body);
      return {ok:true,blob:async()=>new w.Blob(['RIFF'],{type:'audio/wav'})};
    }
    if (String(url).startsWith('/character/')) return {ok:false};
    return originalFetch(url,options);
  };
  w.URL.createObjectURL=()=> 'blob:surge-audio';
  w.URL.revokeObjectURL=()=>{};
  const visible = selector => w.document.querySelector(selector)?.classList.contains('is-visible') === true;
  const loader=w.GaemiGTPUsMacroNews;
  const body='국내 인기순위 1위 한컴위드가 전일 대비 27.26% 급등했다.\n\n한컴위드는 전자 인증과 데이터 암호화 솔루션을 제공하는 기업이다.';
  const incoming=loader.shape({
    id:'macro:kr-popular-surge-2026-12-22-054920-20',category:'종목',source:'개미지티피',
    article_format:'kr_popular_surge',stock_name:'한컴위드',title:'한컴위드 20% 급등',
    body,summary:body,body_only:true,tickers:['054920'],issues:['한컴위드 20% 급등'],
    keyword:'한컴위드 20% 급등',url:'',published_at:new Date().toISOString(),
  });
  assert.equal(incoming.article_format,'kr_popular_surge');
  assert.equal(incoming.body,body);
  assert.equal(w.GaemiGTPNewsWidget.captionOf(incoming),'한컴위드 20% 급등');
  const old={id:'own:surge-test-earnings',category:'실적',source:'개미지티피',title:'엔비디아 실적',
    summary:'엔비디아 EPS가 예상보다 높았어요.',tickers:['$NVDA'],issues:['EPS 예상치 상회'],
    published_at:new Date(Date.now()-60*1000).toISOString()};
  w.GaemiGTPUsNewsAi.newsItems=()=>[];
  loader.newsItems=()=>[old];
  const seen=[],end=[];
  w.Audio=class {
    constructor(){this.listeners={};}
    addEventListener(name,fn){this.listeners[name]=fn;}
    play(){
      const character=w.document.querySelector('[data-gnw-onair-character].is-visible');
      seen.push({move:character?.dataset.move||'',src:character?.querySelector('img').getAttribute('src')||'',
        breaking:visible('[data-gnw-onair-breaking-character]'),talker:visible('[data-gnw-onair-talker]')});
      end.push(this.listeners.ended);
      return Promise.resolve();
    }
    pause(){}
  };
  root.querySelector('[data-gnw-cat="전체"]').click();
  root.querySelector('[data-gnw-settings-toggle]').click();
  const mode=root.querySelector('[data-gnw-mode]');
  mode.value='repeat';
  mode.dispatchEvent(new w.Event('change',{bubbles:true}));
  root.querySelector('[data-gnw-broadcast]').click();
  await new Promise(resolve=>setTimeout(resolve,100));
  assert.equal(seen[0].move,'','other rise animation is still disabled');
  loader.newsItems=()=>[incoming,old];
  w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai',{detail:null}));
  end[0]();
  await new Promise(resolve=>setTimeout(resolve,100));
  assert.deepEqual(seen[1],{move:'rise',src:'/character/rise.webp?play=1',breaking:false,talker:false});
  assert.ok(spoken.some(value=>value.includes('이십칠 점 이 육 퍼센트')&&value.includes('데이터 암호화')));
  end[1]();
  await new Promise(resolve=>setTimeout(resolve,20));
  assert.equal(visible('[data-gnw-onair-character]'),false);
  root.querySelector('[data-gnw-broadcast]').click();
});

test('own Korean popularity drop has one caption and plays the existing crying mascot alone', async t => {
  const {root,w}=await widget(t);
  const originalFetch=w.fetch;
  const spoken=[];
  w.fetch = async (url, options={}) => {
    if (url === 'http://127.0.0.1:7788/v1/health') return {ok:true,json:async()=>({status:'ok'})};
    if (url === 'http://127.0.0.1:7788/v1/tts') {
      spoken.push(options.body);
      return {ok:true,blob:async()=>new w.Blob(['RIFF'],{type:'audio/wav'})};
    }
    if (String(url).startsWith('/character/')) return {ok:false};
    return originalFetch(url,options);
  };
  w.URL.createObjectURL=()=> 'blob:surge-audio';
  w.URL.revokeObjectURL=()=>{};
  const visible = selector => w.document.querySelector(selector)?.classList.contains('is-visible') === true;
  const loader=w.GaemiGTPUsMacroNews;
  const body='한컴위드가 14% 이상 급락했다.\n\n한컴위드는 전자 인증과 데이터 암호화 솔루션을 제공하는 기업이다.';
  const incoming=loader.shape({
    id:'macro:kr-popular-surge-2026-12-22-054920-down10',category:'종목',source:'개미지티피',
    article_format:'kr_popular_surge',stock_name:'한컴위드',title:'한컴위드 14% 이상 급락',
    body,summary:body,body_only:true,tickers:['054920'],issues:['한컴위드 14% 이상 급락'],
    keyword:'한컴위드 14% 이상 급락',url:'',published_at:new Date().toISOString(),
  });
  assert.equal(incoming.article_format,'kr_popular_surge');
  assert.equal(incoming.body,body);
  assert.equal(w.GaemiGTPNewsWidget.captionOf(incoming),'한컴위드 14% 이상 급락');
  const old={id:'own:surge-test-earnings',category:'실적',source:'개미지티피',title:'엔비디아 실적',
    summary:'엔비디아 EPS가 예상보다 높았어요.',tickers:['$NVDA'],issues:['EPS 예상치 상회'],
    published_at:new Date(Date.now()-60*1000).toISOString()};
  w.GaemiGTPUsNewsAi.newsItems=()=>[];
  loader.newsItems=()=>[old];
  const seen=[],end=[];
  w.Audio=class {
    constructor(){this.listeners={};}
    addEventListener(name,fn){this.listeners[name]=fn;}
    play(){
      const character=w.document.querySelector('[data-gnw-onair-character].is-visible');
      seen.push({move:character?.dataset.move||'',src:character?.querySelector('img').getAttribute('src')||'',
        breaking:visible('[data-gnw-onair-breaking-character]'),talker:visible('[data-gnw-onair-talker]')});
      end.push(this.listeners.ended);
      return Promise.resolve();
    }
    pause(){}
  };
  root.querySelector('[data-gnw-cat="전체"]').click();
  root.querySelector('[data-gnw-settings-toggle]').click();
  const mode=root.querySelector('[data-gnw-mode]');
  mode.value='repeat';
  mode.dispatchEvent(new w.Event('change',{bubbles:true}));
  root.querySelector('[data-gnw-broadcast]').click();
  await new Promise(resolve=>setTimeout(resolve,100));
  assert.equal(seen[0].move,'','other rise animation is still disabled');
  loader.newsItems=()=>[incoming,old];
  w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai',{detail:null}));
  end[0]();
  await new Promise(resolve=>setTimeout(resolve,100));
  assert.deepEqual(seen[1],{move:'fall',src:'/character/fall.webp?play=1',breaking:false,talker:false});
  assert.ok(spoken.some(value=>value.includes('십사 퍼센트 이상 급락')&&value.includes('데이터 암호화')));
  end[1]();
  await new Promise(resolve=>setTimeout(resolve,20));
  assert.equal(visible('[data-gnw-onair-character]'),false);
  root.querySelector('[data-gnw-broadcast]').click();
});

test('down10 article still plays crying mascot when its headline has no direction word', async t => {
  const {root,w}=await widget(t);
  const originalFetch=w.fetch;
  const spoken=[];
  w.fetch = async (url, options={}) => {
    if (url === 'http://127.0.0.1:7788/v1/health') return {ok:true,json:async()=>({status:'ok'})};
    if (url === 'http://127.0.0.1:7788/v1/tts') {
      spoken.push(options.body);
      return {ok:true,blob:async()=>new w.Blob(['RIFF'],{type:'audio/wav'})};
    }
    if (String(url).startsWith('/character/')) return {ok:false};
    return originalFetch(url,options);
  };
  w.URL.createObjectURL=()=> 'blob:surge-audio';
  w.URL.revokeObjectURL=()=>{};
  const visible = selector => w.document.querySelector(selector)?.classList.contains('is-visible') === true;
  const loader=w.GaemiGTPUsMacroNews;
  const body='한컴위드가 14% 이상 급락했다.\n\n한컴위드는 전자 인증과 데이터 암호화 솔루션을 제공하는 기업이다.';
  const incoming=loader.shape({
    id:'macro:kr-popular-surge-2026-12-22-054920-down10',category:'종목',source:'개미지티피',
    article_format:'kr_popular_surge',stock_name:'한컴위드',title:'한컴위드 위험 회피 심리',
    body,summary:body,body_only:true,tickers:['054920'],issues:['한컴위드 위험 회피 심리'],
    keyword:'한컴위드 위험 회피 심리',url:'',published_at:new Date().toISOString(),
  });
  assert.equal(incoming.article_format,'kr_popular_surge');
  assert.equal(incoming.body,body);
  assert.equal(w.GaemiGTPNewsWidget.captionOf(incoming),'한컴위드 위험 회피 심리');
  const old={id:'own:surge-test-earnings',category:'실적',source:'개미지티피',title:'엔비디아 실적',
    summary:'엔비디아 EPS가 예상보다 높았어요.',tickers:['$NVDA'],issues:['EPS 예상치 상회'],
    published_at:new Date(Date.now()-60*1000).toISOString()};
  w.GaemiGTPUsNewsAi.newsItems=()=>[];
  loader.newsItems=()=>[old];
  const seen=[],end=[];
  w.Audio=class {
    constructor(){this.listeners={};}
    addEventListener(name,fn){this.listeners[name]=fn;}
    play(){
      const character=w.document.querySelector('[data-gnw-onair-character].is-visible');
      seen.push({move:character?.dataset.move||'',src:character?.querySelector('img').getAttribute('src')||'',
        breaking:visible('[data-gnw-onair-breaking-character]'),talker:visible('[data-gnw-onair-talker]')});
      end.push(this.listeners.ended);
      return Promise.resolve();
    }
    pause(){}
  };
  root.querySelector('[data-gnw-cat="전체"]').click();
  root.querySelector('[data-gnw-settings-toggle]').click();
  const mode=root.querySelector('[data-gnw-mode]');
  mode.value='repeat';
  mode.dispatchEvent(new w.Event('change',{bubbles:true}));
  root.querySelector('[data-gnw-broadcast]').click();
  await new Promise(resolve=>setTimeout(resolve,100));
  assert.equal(seen[0].move,'','other rise animation is still disabled');
  loader.newsItems=()=>[incoming,old];
  w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai',{detail:null}));
  end[0]();
  await new Promise(resolve=>setTimeout(resolve,100));
  assert.deepEqual(seen[1],{move:'fall',src:'/character/fall.webp?play=1',breaking:false,talker:false});
  assert.ok(spoken.some(value=>value.includes('십사 퍼센트 이상 급락')&&value.includes('데이터 암호화')));
  end[1]();
  await new Promise(resolve=>setTimeout(resolve,20));
  assert.equal(visible('[data-gnw-onair-character]'),false);
  root.querySelector('[data-gnw-broadcast]').click();
});

test('live stock captions use the available stock name instead of a raw code', async t => {
  const {w}=await widget(t);
  const caption=w.GaemiGTPNewsWidget.captionOf;
  const article={source:'개미지티피',category:'제품',title:'기사',keyword:'신제품 출시',issues:['신제품 출시']};
  assert.equal(caption({...article,tickers:['$TSLA']}),'테슬라 신제품 출시');
  assert.equal(caption({...article,tickers:['$123456'],stock_name:'테스트회사',keyword:'123456 제품 출시',issues:[]}), '테스트회사 제품 출시');
  assert.equal(caption({...article,tickers:['$123456']}),'신제품 출시');
  assert.equal(caption({...article,tickers:['$XYZTEST'],category:'기술적',title:'장전 개미 인기종목 테스트회사의 일봉 기술적 신호는 스트롱 바이다.',issues:['기술적 신호 스트롱 바이']}),'테스트회사, 기술적 신호 스트롱 바이');
  assert.equal(caption({...article,tickers:['$054920'],stock_name:'한컴위드',article_format:'kr_popular_surge',keyword:'한컴위드 20% 급등'}),'한컴위드 20% 급등');
});


test('Alpaca captions keep verified company names even when a brand equals its ticker', async t => {
  const {w}=await widget(t);
  const caption=w.GaemiGTPNewsWidget.captionOf;
  w.GaemiGTPTradingValueNames={nameFor: symbol=>symbol==='ASML'?'ASML':''};
  const article={source:'개미지티피',category:'제품',ai:{alpaca:true},title:'ASML, MATCH Act 표결에도 2027년 DUV 증설 계획 유지',keyword:'DUV 증설 계획 유지',issues:['DUV 증설 계획 유지']};
  assert.equal(caption({...article,tickers:['$ASML']}),'ASML DUV 증설 계획 유지');
  assert.equal(caption({...article,tickers:['$ASML'],keyword:'ASML DUV 증설 계획 유지',issues:['ASML DUV 증설 계획 유지']}),'ASML DUV 증설 계획 유지');
  assert.equal(caption({...article,tickers:['$SKHY'],issues:['항공기 관리 계약'],keyword:'항공기 관리 계약'}),'SK하이닉스 항공기 관리 계약');
  assert.equal(caption({...article,tickers:['$TSM'],title:'알칩 테크놀로지, TSMC로부터 장비 구매',issues:['장비 구매 계약'],keyword:'장비 구매 계약'}),'TSMC 장비 구매 계약');
  assert.equal(caption({...article,tickers:['$BABA'],issues:['트레일러 공개'],keyword:'트레일러 공개'}),'알리바바 트레일러 공개');
  assert.equal(caption({...article,tickers:['$UNKNOWNXYZ']}),'DUV 증설 계획 유지','unknown codes remain hidden');
  assert.equal(caption({...article,tickers:['$ASML'],ai:undefined}),'DUV 증설 계획 유지','other news retains the existing rule');
});


test('broadcast dropdown defaults to 재방송 without changing option order', async (t) => {
  const { root } = await widget(t, snapshot, 'broadcast');
  const mode = root.querySelector('[data-gnw-mode]');
  assert.equal(mode.value,'repeat');
  assert.deepEqual([...mode.options].map(o=>[o.value,o.textContent]),[['live','생방송'],['repeat','재방송']]);
});

test('public news widget default and ordering remain live-first', async (t) => {
  const {root} = await widget(t,snapshot,'news');
  const mode = root.querySelector('[data-gnw-mode]');
  assert.equal(mode.value,'live');
  assert.deepEqual([...mode.options].map(o=>[o.value,o.textContent]),[['live','생방송'],['repeat','재방송']]);
});

test('broadcast header live playback works with hidden widget, reads only new news and retains widget repeat default',async(t)=>{
  const {root,w}=await widget(t,snapshot,'broadcast');
  const doc=w.document,host=root.closest('[data-central-widget-id="news-feed"]');
  const top=doc.createElement('button');top.setAttribute('data-chat-play','');top.innerHTML='<i data-chat-play-icon="play"></i><i data-chat-play-icon="stop" class="hidden"></i>';doc.body.append(top);
  let source=[{id:'wire:top-existing',source:'FinancialJuice',category:'속보',title:'기존에 있던 뉴스',keyword:'기존 뉴스',issues:['기존 뉴스'],published_at:new Date().toISOString()}];
  w.GaemiGTPUsMacroNews.newsItems=()=>source;w.GaemiGTPUsNewsAi.newsItems=()=>[];
  let spoken=[],pauseCount=0,healthCount=0;
  const oldFetch=w.fetch;
  w.fetch=async(url,options={})=>{
    if(url==='http://127.0.0.1:7788/v1/health'){healthCount++;return {ok:true,json:async()=>({status:'ok'})};}
    if(url==='http://127.0.0.1:7788/v1/tts'){spoken.push(JSON.parse(options.body).text);return {ok:true,blob:async()=>new w.Blob(['RIFF'],{type:'audio/wav'})};}
    return oldFetch(url,options);
  };
  w.URL.createObjectURL=()=> 'blob:top-live';w.URL.revokeObjectURL=()=>{};
  w.Audio=class{constructor(){this.listeners={};}addEventListener(n,f){this.listeners[n]=f;}play(){return Promise.resolve();}pause(){pauseCount++;}};
  w.eval(read('frontend/js/news-play.js'));
  root.querySelector('[data-gnw-cat="전체"]').click();
  const mode=()=>root.querySelector('[data-gnw-mode]');
  assert.equal(mode().value,'repeat');
  top.click();await new Promise(resolve=>setTimeout(resolve,120));
  assert.equal(top.getAttribute('aria-pressed'),'true');
  assert.equal(root.querySelector('[data-gnw-broadcast]').getAttribute('aria-pressed'),'false');
  assert.equal(mode().value,'repeat','live header never changes widget replay default');
  assert.equal(spoken.length,0,'live does not read existing news');
  host.remove();
  source=[{id:'wire:top-new',source:'FinancialJuice',category:'속보',title:'새 뉴스 도착',keyword:'새 뉴스',issues:['새 뉴스'],published_at:new Date(Date.now()+1000).toISOString()},...source];
  w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai'));await new Promise(resolve=>setTimeout(resolve,160));
  assert.equal(spoken.length,1);assert.match(spoken[0],/새 뉴스 도착/);
  assert.equal(top.getAttribute('aria-pressed'),'true');
  doc.body.append(host);w.GaemiGTPNewsWidget.mount();
  root.querySelector('[data-gnw-broadcast]').click();await new Promise(resolve=>setTimeout(resolve,160));
  assert.equal(top.getAttribute('aria-pressed'),'false');
  assert.equal(root.querySelector('[data-gnw-broadcast]').getAttribute('aria-pressed'),'true');
  assert.ok(pauseCount>=1,'switching to replay stops active live audio first');
  assert.ok(spoken.length>=2,'widget repeat starts existing news');
  top.click();await new Promise(resolve=>setTimeout(resolve,120));
  assert.equal(top.getAttribute('aria-pressed'),'true');
  assert.equal(root.querySelector('[data-gnw-broadcast]').getAttribute('aria-pressed'),'false');
  assert.equal(mode().value,'repeat');
  assert.equal(healthCount,3);
  top.click();assert.equal(top.getAttribute('aria-pressed'),'false');
});


test('Reuters captions use the AI keyword without adding related market or stock names',async t=>{
  const {w}=await widget(t);
  const article={source:'개미지티피',ai:{alpaca:true,reuters:true},provider:'Reuters',category:'정책',title:'트럼프, 중국 반도체 규제 법안 서명 예정',keyword:'중국 반도체 규제 법안',issues:['중국 반도체 규제 법안'],markets:['필라델피아 반도체'],tickers:['$NVDA','$AMD']};
  assert.equal(w.GaemiGTPNewsWidget.captionOf(article),'중국 반도체 규제 법안');
  assert.equal(w.GaemiGTPNewsWidget.captionOf({...article,keyword:'',issues:[]}),'');
  assert.equal(w.GaemiGTPNewsWidget.captionOf({...article,ai:{market:true,name:'필라델피아 반도체'},provider:'',keyword:'반도체주 반등으로 상승',issues:['반도체주 반등으로 상승']}),'필라델피아 반도체 반도체주 반등으로 상승');
});


test('feature reason tabs isolate upside and downside without changing surge alerts',async t=>{
  const {root,w}=await widget(t);
  w.GaemiGTPUsMacroNews.newsItems=()=>[];w.GaemiGTPUsNewsAi.newsItems=()=>[];
  const shared={source:'개미지티피',body:'원인 분석.',body_only:true,published_at:new Date().toISOString()};
  w.GaemiGTPNewsWidget.setItems([{...shared,id:'up',title:'상승 테스트',category:'왜 올랐어?',article_format:'kr_popular_published_summary'},{...shared,id:'down',title:'하락 테스트',category:'왜 떨어졌어?',article_format:'us_popular_close'},{...shared,id:'surge',title:'급등 알림',category:'움직임',article_format:'kr_popular_surge'}]);
  root.querySelector('[data-gnw-cat="종목"]').click();
  root.querySelector('[data-gnw-sub="왜 올랐어?"]').click();
  assert.deepEqual([...root.querySelectorAll('[data-gnw-open]')].map(el=>el.dataset.gnwOpen),['up']);
  root.querySelector('[data-gnw-sub="왜 하락했어?"]').click();
  assert.deepEqual([...root.querySelectorAll('[data-gnw-open]')].map(el=>el.dataset.gnwOpen),['down']);
  root.querySelector('[data-gnw-sub="움직임"]').click();
  assert.deepEqual([...root.querySelectorAll('[data-gnw-open]')].map(el=>el.dataset.gnwOpen),['surge']);
});

test('broadcast actual audio shows sector left and theme right beside the on-air talker, never stale', async t=>{
  const {root,w}=await widget(t,snapshot,'broadcast');
  const doc=w.document;
  const originalFetch=w.fetch;
  w.fetch=async(url,options={})=>{
    if(url==='http://127.0.0.1:7788/v1/health')return {ok:true,json:async()=>({status:'ok'})};
    if(url==='http://127.0.0.1:7788/v1/tts')return {ok:true,blob:async()=>new w.Blob(['RIFF'],{type:'audio/wav'})};
    if(String(url).startsWith('/character/'))return {ok:false};
    return originalFetch(url,options);
  };
  w.URL.createObjectURL=()=> 'blob:onair-taxonomy';w.URL.revokeObjectURL=()=>{};
  const labels=kind=>[...doc.querySelectorAll('[data-gnw-onair-tag="'+kind+'"]')].map(x=>x.textContent).filter(Boolean);
  const node=()=>doc.querySelector('[data-gnw-onair-taxonomy]');
  const enders=[],frames=[];
  const headings=kind=>doc.querySelector('[data-gnw-onair-side-title="'+kind+'"]')?.textContent||'';
  w.Audio=class{constructor(){this.listeners={};}addEventListener(n,f){this.listeners[n]=f;}play(){
    frames.push({talker:doc.querySelector('[data-gnw-onair-talker]')?.classList.contains('is-visible'),sector:labels('sector'),theme:labels('theme'),hidden:node()?.hidden,sectorTitle:headings('sector'),themeTitle:headings('theme')});
    enders.push(this.listeners.ended);return Promise.resolve();
  }pause(){}};
  const now=Date.now();
  w.GaemiGTPUsNewsAi.newsItems=()=>[];
  w.GaemiGTPUsMacroNews.newsItems=()=>[
    {id:'wire:taxonomy-copper',source:'FinancialJuice',category:'속보',title:'희토류 수혜',keyword:'희토류 수혜 기대 상승',related_sectors:['전력·전기설비'],related_themes:['전력 케이블','전력망·스마트그리드','희토류'],published_at:new Date(now).toISOString()},
    {id:'wire:taxonomy-fx',source:'FinancialJuice',category:'속보',title:'환율 변동',keyword:'환율 변동',published_at:new Date(now-1000).toISOString()},
    {id:'wire:taxonomy-sector',source:'FinancialJuice',category:'속보',title:'반도체',keyword:'반도체',related_sectors:['반도체'],published_at:new Date(now-2000).toISOString()},
    {id:'wire:taxonomy-theme',source:'FinancialJuice',category:'속보',title:'희토류',keyword:'희토류',related_themes:['희토류'],published_at:new Date(now-3000).toISOString()}
  ];
  root.querySelector('[data-gnw-cat="전체"]').click();
  assert.equal(node(),null,'no classification before actual voice');
  root.querySelector('[data-gnw-broadcast]').click();
  await new Promise(r=>setTimeout(r,160));
  assert.deepEqual(frames[0],{talker:true,sector:['전력·전기설비'],theme:['전력 케이블','전력망·스마트그리드','희토류'],hidden:false,sectorTitle:'섹터',themeTitle:'업종'});
  enders[0]();await new Promise(r=>setTimeout(r,100));
  assert.deepEqual(frames[1],{talker:true,sector:[],theme:[],hidden:true,sectorTitle:'',themeTitle:''});
  enders[1]();await new Promise(r=>setTimeout(r,100));
  assert.deepEqual(frames[2],{talker:true,sector:['반도체'],theme:[],hidden:false,sectorTitle:'섹터',themeTitle:''});
  enders[2]();await new Promise(r=>setTimeout(r,100));
  assert.deepEqual(frames[3],{talker:true,sector:[],theme:['희토류'],hidden:false,sectorTitle:'',themeTitle:'업종'});
  root.querySelector('[data-gnw-broadcast]').click();
  await new Promise(r=>setTimeout(r,10));
  assert.equal(node().hidden,true);
  assert.deepEqual(labels('sector'),[]);assert.deepEqual(labels('theme'),[]);
});

test('broadcast move badge uses saved market direction and stock classification only, clearing it for regular articles', async t=>{
  const now=Date.now();
  const {root,w}=await widget(t,{ok:true,items:[
    {asset:'kospi',name:'코스피',status:'ok',article_format:'market_free_summary',change_pct:-1.4,unit:'%',keywords:['유가 상승 부담'],lines:['코스피가 하락했다.'],generated_at:new Date(now-1000).toISOString()},
    {asset:'kosdaq',name:'코스닥',status:'ok',article_format:'market_free_summary',change_pct:0,unit:'%',keywords:['보합'],lines:['코스닥이 보합이었다.'],generated_at:new Date(now-3000).toISOString()}
  ]},'broadcast');
  const oldFetch=w.fetch, doc=w.document, frames=[],mainCategories=[],displayCategories=[],ends=[];
  w.fetch=async(url,options={})=>{
    if(url==='http://127.0.0.1:7788/v1/health')return {ok:true,json:async()=>({status:'ok'})};
    if(url==='http://127.0.0.1:7788/v1/tts')return {ok:true,blob:async()=>new w.Blob(['RIFF'],{type:'audio/wav'})};
    if(String(url).startsWith('/character/'))return {ok:false};
    return oldFetch(url,options);
  };
  w.URL.createObjectURL=()=> 'blob:move-badge';w.URL.revokeObjectURL=()=>{};
  w.Audio=class{constructor(){this.listeners={};}addEventListener(n,f){this.listeners[n]=f;}play(){
    const el=doc.querySelector('[data-gnw-onair-caption]');
    frames.push({label:el.querySelector('[data-gnw-onair-breaking]').textContent,move:el.classList.contains('is-movement'),breaking:el.classList.contains('is-breaking')});
    const headline=doc.querySelector('[data-gnw-onair-headline]');
    mainCategories.push(headline.dataset.mainCategory);
    displayCategories.push(headline.querySelector('[data-gnw-onair-main]').textContent || headline.querySelector('[data-gnw-onair-subject]').textContent);
    ends.push(this.listeners.ended);return Promise.resolve();
  }pause(){}};
  const stock=(id,category,at)=>({id,category,source:'개미지티피',title:'테스트 종목 소식',stock_name:'테스트주',keyword:'계약 수주',issues:['계약 수주'],summary:'회사의 수주 소식이 확인됐다.',published_at:new Date(now-at).toISOString(),article_format:'kr_popular_published_summary'});
  w.GaemiGTPUsMacroNews.newsItems=()=>[
    stock('stock:move-up','왜 올랐어?',0),
    stock('stock:move-down','왜 떨어졌어?',2000),
    {id:'wire:ordinary',source:'FinancialJuice',category:'속보',title:'일반 외신',keyword:'일반 외신',published_at:new Date(now-4000).toISOString()}
  ];
  assert.equal(w.GaemiGTPUsNewsAi.newsItems().find(i=>i.ai.asset==='kospi').ai.change_pct,-1.4);
  root.querySelector('[data-gnw-cat="전체"]').click();
  root.querySelector('[data-gnw-broadcast]').click();
  await new Promise(r=>setTimeout(r,160));
  for(let i=0;i<4;i++){assert.equal(typeof ends[i],'function');ends[i]();await new Promise(r=>setTimeout(r,130));}
  assert.deepEqual(frames.slice(0,5),[
    {label:'왜 올랐어?',move:true,breaking:false},
    {label:'왜 하락했어?',move:true,breaking:false},
    {label:'왜 하락했어?',move:true,breaking:false},
    {label:'속보',move:false,breaking:false},
    {label:'외신',move:false,breaking:false}
  ]);
  assert.deepEqual(mainCategories.slice(0,5),['종목','시장','종목','시장','속보']);
  assert.deepEqual(displayCategories.slice(0,5),['종목','시장','종목','시장','외신']);
  root.querySelector('[data-gnw-broadcast]').click();
  await new Promise(r=>setTimeout(r,30));
  assert.equal(doc.querySelector('[data-gnw-onair-caption]').classList.contains('is-visible'),false);
});

test('sector why-up selection plays the same dedicated article, not individual stock analysis or ordinary ETF news',async t=>{
 const {w,root}=await widget(t);
 const loader=w.GaemiGTPUsMacroNews,now=new Date().toISOString();
 const sector=loader.shape({id:'macro:verified-sector',source:'개미지티피',provider:'개미 FM',main_category:'업종',category:'왜 올랐어?',article_format:'us_sector_why_up',market:'us',session_date:'2026-12-29',sector_code:'CIBR',sector_name:'사이버보안',industries:['사이버보안'],related_sectors:['사이버보안'],title:'제미나이 코드 유출에 사이버보안 주가 강세',body:'구글이 코드 유출을 밝혔다.\n\n보안 수요 기대에 업종이 상승했다.',summary:'구글이 코드 유출을 밝혔다.\n\n보안 수요 기대에 업종이 상승했다.',keyword:'제미나이 코드 유출에 보안주 상승',issues:['제미나이 코드 유출에 보안주 상승'],tickers:[],published_at:now});
 const ordinary=loader.shape({id:'macro:etf',source:'개미지티피',category:'ETF',title:'일반 ETF',keyword:'ETF 일반 뉴스',related_sectors:['사이버보안'],summary:'일반 뉴스',published_at:now});
 const stock=loader.shape({id:'macro:stock',source:'개미지티피',category:'왜 올랐어?',article_format:'us_popular_close',stock_name:'포티넷',title:'포티넷 종목 뉴스',keyword:'개별 종목 상승 이유',tickers:['FTNT'],body:'종목 뉴스',summary:'종목 뉴스',published_at:now});
 loader.newsItems=()=>[sector,ordinary,stock];
 w.GaemiGTPNewsWidget.setItems([]);
 const shown=id=>Boolean(root.querySelector('[data-gnw-open="'+id+'"]'));
 root.querySelector('[data-gnw-cat="업종"]').click();
 assert.equal(root.querySelector('[data-gnw-cat="업종"]').textContent,'섹터');
 assert.ok(w.GaemiGTPNewsWidget.categoriesOf(sector).includes('섹터'));
 assert.ok(!w.GaemiGTPNewsWidget.categoriesOf(sector).includes('업종'));
 assert.ok(shown(sector.id));assert.ok(shown(ordinary.id));assert.ok(!shown(stock.id));
 root.querySelector('[data-gnw-sub="왜 올랐어?"]').click();
 assert.ok(shown(sector.id));assert.ok(!shown(ordinary.id));assert.ok(!shown(stock.id));
 assert.equal(w.GaemiGTPNewsWidget.captionOf(sector),'제미나이 코드 유출에 보안주 상승');
 const calls=[],originalFetch=w.fetch;
 w.fetch=async (url,options={})=>{
   if(url==='http://127.0.0.1:7788/v1/health')return {ok:true,json:async()=>({status:'ok'})};
   if(url==='http://127.0.0.1:7788/v1/tts'){calls.push(JSON.parse(options.body).text);return {ok:true,blob:async()=>new w.Blob(['RIFF'],{type:'audio/wav'})};}
   return originalFetch(url,options);
 };
 w.URL.createObjectURL=()=> 'blob:sector-why-up';w.URL.revokeObjectURL=()=>{};
 w.Audio=class{constructor(){this.listeners={};}addEventListener(name,fn){this.listeners[name]=fn;}play(){queueMicrotask(()=>this.listeners.ended?.());return Promise.resolve();}pause(){}};
 root.querySelector('[data-gnw-settings-toggle]').click();
 const mode=root.querySelector('[data-gnw-mode]');mode.value='repeat';mode.dispatchEvent(new w.Event('change',{bubbles:true}));
 root.querySelector('[data-gnw-broadcast]').click();await new Promise(r=>setTimeout(r,150));root.querySelector('[data-gnw-broadcast]').click();
 assert.ok(calls.some(text=>text.includes('섹터 뉴스입니다')&&text.includes('보안 수요 기대에 업종이 상승했다')));
 assert.ok(calls.every(text=>!text.includes('종목 뉴스입니다')&&!text.includes('일반 뉴스')));
 root.querySelector('[data-gnw-cat="종목"]').click();
 assert.ok(!shown(sector.id));assert.ok(shown(stock.id));
});


test('one 일정 filter serves macro, Fed and company schedules while releases stay indicators', async t => {
  const {root,w}=await widget(t);
  const loader=w.GaemiGTPUsMacroNews;
  const base={source:'개미지티피',category:'일정',published_at:new Date().toISOString(),summary:'',url:''};
  const rows=[
    loader.shape({...base,id:'schedule:claims',title:'미국 신규실업수당 청구건수 발표 예정',tickers:[],markets:['나스닥100','미 국채','달러'],indicator_intro:'고용 지표다.',keyword:'신규실업수당 발표 예정'}),
    loader.shape({...base,id:'schedule:fed',title:'연준 인사 연설 예정',tickers:[],markets:[],keyword:'연준 인사 연설 예정'}),
    loader.shape({...base,id:'schedule:pair',title:'미국 고용지표 발표 예정',tickers:[],markets:[],article_format:'indicator_schedule_pair',keyword:'미국 고용지표 발표 예정'}),
    loader.shape({...base,id:'schedule:aal',title:'아메리칸항공 실적 발표 예정',tickers:['AAL'],markets:[],article_format:'ai_body',keyword:'실적 발표 예정'}),
    loader.shape({...base,id:'release:claims',category:'지표',title:'미국 신규실업수당 청구건수 발표',tickers:[],markets:['미 국채'],keyword:'신규실업수당 발표'}),
    loader.shape({...base,id:'release:fed',category:'연준',title:'연준 기준금리 결정',tickers:[],markets:['미 국채'],keyword:'기준금리 결정'})
  ];
  loader.newsItems=()=>rows;
  w.GaemiGTPUsNewsAi.newsItems=()=>[];
  const ids=()=>[...root.querySelectorAll('[data-gnw-open]')].map(x=>x.dataset.gnwOpen).sort();
  const cat=name=>root.querySelector('[data-gnw-cat="'+name+'"]').click();
  const sub=name=>root.querySelector('[data-gnw-sub="'+name+'"]').click();
  cat('전체');assert.equal(root.querySelectorAll('[data-gnw-sub]').length,0);
  assert.deepEqual(ids(),['release:claims','release:fed','schedule:aal','schedule:claims','schedule:fed','schedule:pair']);
  cat('시장'); sub('일정');
  assert.deepEqual(ids(),['schedule:claims','schedule:fed','schedule:pair']);
  assert.equal(root.querySelectorAll('[data-gnw-sub="일정"]').length,1);
  assert.ok(!root.querySelector('[data-gnw-sub="일정"]').disabled);
  cat('시장'); sub('지표');
  assert.deepEqual(ids(),['release:claims']);
  cat('시장'); sub('금리');
  assert.deepEqual(ids(),['release:fed']);
  cat('종목'); sub('일정');
  assert.deepEqual(ids(),['schedule:aal']);
  for(const row of rows.slice(0,3)) {
    assert.equal(row.category,'일정');
    const cats=w.GaemiGTPNewsWidget.categoriesOf(row);
    assert.ok(cats.includes('시장') && cats.includes('일정') && !cats.includes('지표') && !cats.includes('종목'));
  }
  assert.ok(w.GaemiGTPNewsWidget.categoriesOf(rows[3]).includes('종목'));
});
test('directional analyses have why subcategories while preserving source data, main group and old aggregates', async t => {
  const now=new Date().toISOString();
  const mk=(asset,change_pct,extra={})=>({asset,change_pct,status:'ok',name:asset,generated_at:now,lines:['시장 분석 기사'],keywords:['원인 키워드'],...extra});
  let reader;
  const {root,w}=await widget(t,{ok:true,items:[mk('nasdaq',1),mk('gold',-1),mk('usclose',null),mk('btc',0),mk('sox',1),mk('krclose',null,{market_direction:'down'})]},undefined,r=>{reader=r});
  const ids=()=>[...root.querySelectorAll('[data-gnw-open]')].map(x=>x.dataset.gnwOpen).sort();
  const cat=name=>root.querySelector('[data-gnw-cat="'+name+'"]').click();
  const sub=name=>root.querySelector('[data-gnw-sub="'+name+'"]').click();
  cat('시장');sub('왜 올랐어?');
  assert.deepEqual(ids(),['ai:market:nasdaq']);
  cat('시장');sub('왜 하락했어?');
  assert.deepEqual(ids(),['ai:market:gold','ai:market:krclose']);
  cat('시장');sub('지수');
  assert.deepEqual(ids(),['ai:market:usclose']);
  cat('전체');assert.equal(root.querySelectorAll('[data-gnw-sub]').length,0);
  assert.ok(ids().includes('ai:market:nasdaq')&&ids().includes('ai:market:sox'));
  cat('업종');sub('왜 올랐어?');
  assert.deepEqual(ids(),['ai:market:sox']);
  const nasdaq=w.GaemiGTPUsNewsAi.newsItems().find(x=>x.ai.asset==='nasdaq');
  assert.equal(nasdaq.category,'지수');assert.ok(nasdaq.issues.includes('#원인 키워드'));
  const cats=w.GaemiGTPNewsWidget.categoriesOf(nasdaq);
  assert.ok(cats.includes('시장') && !cats.includes('지수') && cats.includes('왜 올랐어?'));
  const displayed=reader();
  assert.equal(displayed.find(x=>x.id==='ai:market:nasdaq').display_category,'왜 올랐어?');
  assert.equal(displayed.find(x=>x.id==='ai:market:sox').display_category,'왜 올랐어?');
  assert.equal(displayed.find(x=>x.id==='ai:market:sox').main_category,'업종');
  assert.equal(displayed.find(x=>x.id==='ai:market:usclose').display_category,'지수');
});


test('all non-overview categories expose the full middle list; sector and industry remove dropdown',async t=>{
  const {w,root}=await widget(t);
  const loader=w.GaemiGTPUsMacroNews,now=new Date().toISOString(),base={source:'개미지티피',published_at:now,issues:['테스트']};
  const rows=[
    loader.shape({...base,id:'check:up-sector',category:'왜 올랐어?',article_format:'us_sector_why_up',sector_name:'보안',related_sectors:['보안'],title:'보안 상승 원인',body:'보안 수요 증가',keyword:'보안 수요 증가'}),
    loader.shape({...base,id:'check:product-sector',category:'제품',provider:'Reuters',main_category:'업종',article_format:'ai_body',related_sectors:['보안'],title:'보안 업종 제품 뉴스',body:'보안 제품 소식',keyword:'보안 제품'}),
    loader.shape({...base,id:'check:theme-up',category:'테마',article_format:'us_theme_close',related_themes:['희토류'],theme_movement:'up',title:'희토류 상승 원인',body:'공급망 재편',keyword:'희토류 강세'}),
    loader.shape({...base,id:'check:theme-plain',category:'테마',article_format:'us_theme_close',related_themes:['배터리'],title:'배터리 순위',body:'배터리 등락률 순위',keyword:'배터리 순위'}),
    loader.shape({...base,id:'check:theme-down',category:'테마',article_format:'us_theme_close',related_themes:['반도체'],theme_movement:'down',title:'반도체 하락 원인',body:'수요 감소',keyword:'반도체 약세'})
  ];
  loader.newsItems=()=>rows;w.GaemiGTPNewsWidget.setItems([]);
  const buttons=()=>[...root.querySelectorAll('[data-gnw-sub]')];
  const cat=name=>root.querySelector('[data-gnw-cat="'+name+'"]').click();
  const list=()=>buttons().map(b=>b.dataset.gnwSub);
  for(const main of ['전체','속보','시장','종목','업종','테마']){
    cat(main);assert.equal(new Set(list()).size,list().length);
    assert.ok(buttons().every(b=>!b.disabled));assert.equal(root.querySelector('[data-gnw-taxonomy-select]'),null);
    if(main==='전체')assert.deepEqual(list(),[]);
    else assert.deepEqual(list(),ALL_MIDDLE);
  }
  const ids=()=>[...root.querySelectorAll('[data-gnw-open]')].map(el=>el.dataset.gnwOpen).sort();
  cat('업종');
  assert.deepEqual(ids(),['check:product-sector','check:up-sector']);
  root.querySelector('[data-gnw-sub="제품"]').click();
  assert.deepEqual(ids(),['check:product-sector']);
  cat('테마');
  assert.deepEqual(ids(),['check:theme-down','check:theme-plain','check:theme-up']);
  root.querySelector('[data-gnw-sub="왜 올랐어?"]').click();
  assert.deepEqual(ids(),['check:theme-up']);
  root.querySelector('[data-gnw-sub="왜 하락했어?"]').click();
  assert.deepEqual(ids(),['check:theme-down']);
  assert.ok(w.GaemiGTPNewsWidget.categoriesOf(rows[2]).includes('왜 올랐어?'));
  assert.ok(!w.GaemiGTPNewsWidget.categoriesOf(rows[3]).includes('왜 올랐어?'));
});

test('live voice never creates a word pop while reading, even when registered names are spoken', async t=>{
 const {root,w}=await widget(t,snapshot,'broadcast');
 for(const file of ['editorial-stock-mentions.js','editorial-mention-taxonomy.js','ticker-marks.js'])w.eval(read('frontend/js/'+file));
 const doc=w.document, oldFetch=w.fetch;
 let voice='',audio=null;
 w.fetch=async(url,options={})=>{
  if(url==='http://127.0.0.1:7788/v1/health')return {ok:true,json:async()=>({status:'ok'})};
  if(url==='http://127.0.0.1:7788/v1/tts'){voice=JSON.parse(options.body).text;return {ok:true,blob:async()=>new w.Blob(['RIFF'],{type:'audio/wav'})};}
  if(String(url).startsWith('/character/'))return {ok:false};
  return oldFetch(url,options);
 };
 w.URL.createObjectURL=()=> 'blob:pop';w.URL.revokeObjectURL=()=>{};
 w.Audio=class{constructor(){this.listeners={};this.duration=12;this.currentTime=0;this.paused=true;audio=this;}
  addEventListener(n,f){this.listeners[n]=f;}
  play(){this.paused=false;return Promise.resolve();}pause(){this.paused=true;}
 };
 const now=Date.now(),body='나스닥, 반도체, HBM, 엔비디아, 브로드컴, 엔비디아, AI 소프트웨어, 모바일 D램, CPI, 관세.';
 w.GaemiGTPUsNewsAi.newsItems=()=>[];
 w.GaemiGTPUsMacroNews.newsItems=()=>[{id:'wire:pop-fixture',source:'FinancialJuice',category:'속보',title:'시장 테스트',body,body_only:true,keyword:'반도체 테스트',tickers:['NVDA','AVGO'],markets:['나스닥'],related_sectors:['반도체'],related_themes:['HBM'],published_at:new Date(now).toISOString()}];
 root.querySelector('[data-gnw-cat="전체"]').click();
 const pop=()=>doc.querySelector('[data-gnw-onair-mention-pop]');
 assert.equal(pop(),null,'no popup before voice');
 root.querySelector('[data-gnw-broadcast]').click();
 for(let i=0;i<20&&(!audio||audio.paused);i++)await new Promise(r=>setTimeout(r,50));
 assert.ok(audio&&!audio.paused);
 assert.ok(voice.includes('엔비디아')&&voice.includes('반도체'));
 const caption=()=>doc.querySelector('[data-gnw-onair-caption]');
 assert.ok(caption()?.classList.contains('is-visible'),'existing caption remains during reading');
 for(const time of [0.1,1.2,3,5,7,10]){
   audio.currentTime=time;
   await new Promise(r=>setTimeout(r,55));
   assert.equal(pop(),null,'no non-admin pop at '+time);
   assert.equal(audio.paused,false,'the existing voice stays on');
 }
 root.querySelector('[data-gnw-broadcast]').click();
 await new Promise(r=>setTimeout(r,30));
 assert.equal(pop(),null);
 assert.equal(caption()?.classList.contains('is-visible'),false,'stop clears the normal caption');

});

test('selected repeat reads only exact chosen articles in click order, ignoring new arrivals',async t=>{
 const {root,w}=await widget(t,{ok:true,items:[]},'broadcast');
 const now=Date.now(),make=(id,name,ms)=>({id,title:name,body:name,summary:name,source:'개미지티피',category:'제품',published_at:new Date(now-ms).toISOString(),tickers:['NVDA']});
 const alpha=make('chosen-a','선택한 첫 기사',1000),beta=make('unchosen','선택하지 않은 기사',2000),gamma=make('chosen-c','선택한 둘째 기사',3000);
 let source=[alpha,beta,gamma];w.GaemiGTPUsNewsAi.newsItems=()=>[];w.GaemiGTPUsMacroNews.newsItems=()=>source;
 w.GaemiGTPNewsWidget.setItems([]);
 const open=id=>root.querySelector('[data-gnw-open="'+id+'"]').click();
 const back=()=>root.querySelector('[data-gnw-back]').click();
 const choice=()=>root.querySelector('[data-gnw-select]');
 const next=()=>root.querySelector('[data-gnw-next]');
 const toggle=id=>{open(id);choice().click();back();};
 assert.equal(root.querySelectorAll('[data-gnw-select]').length,0);
 open('chosen-a');choice().click();assert.equal(choice().textContent,'1');
 next().click();assert.equal(JSON.parse(choice().dataset.gnwSelect)[0],'unchosen');
 choice().click();assert.equal(choice().textContent,'2');
 next().click();assert.equal(JSON.parse(choice().dataset.gnwSelect)[0],'chosen-c');
 choice().click();assert.equal(choice().textContent,'3');assert.equal(next().disabled,true);
 back();toggle('unchosen');toggle('chosen-a');
 open('chosen-c');assert.equal(choice().textContent,'1');back();
 toggle('chosen-a');open('chosen-a');assert.equal(choice().textContent,'2');back();
 // Changing tabs must not reset the selection order.
 root.querySelector('[data-gnw-cat="시장"]').click();root.querySelector('[data-gnw-cat="전체"]').click();
 open('chosen-c');assert.equal(choice().textContent,'1');back();
 open('chosen-a');assert.equal(choice().textContent,'2');back();
 assert.match(root.querySelector('.gnw-replay-selection').textContent,/선택 2건/);
 assert.equal(root.querySelectorAll('[data-gnw-select]').length,0);
 const calls=[],old=w.fetch;let endFirst;
 w.fetch=async(url,options={})=>{
   if(url==='http://127.0.0.1:7788/v1/health')return {ok:true,json:async()=>({status:'ok'})};
   if(url==='http://127.0.0.1:7788/v1/tts'){calls.push(JSON.parse(options.body).text);return {ok:true,blob:async()=>new w.Blob(['RIFF'],{type:'audio/wav'})};}
   return old(url,options);
 };
 w.URL.createObjectURL=()=> 'blob:selected';w.URL.revokeObjectURL=()=>{};
 w.Audio=class {constructor(){this.listeners={};}addEventListener(name,fn){this.listeners[name]=fn;}play(){if(calls.length===1)endFirst=this.listeners.ended;else queueMicrotask(()=>this.listeners.ended?.());return Promise.resolve();}pause(){}};
 root.querySelector('[data-gnw-broadcast]').click();await new Promise(r=>setTimeout(r,140));
 assert.equal(calls.length,1);assert.match(calls[0],/선택한 둘째 기사/);assert.equal(typeof endFirst,'function');
 source=[make('incoming','새로 도착한 미선택 기사',500),...source];w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai'));
 assert.equal(calls.length,1);endFirst();await new Promise(r=>setTimeout(r,140));
 assert.equal(calls.length,2);assert.match(calls[1],/선택한 첫 기사/);
 await new Promise(r=>setTimeout(r,3250));
 assert.ok(calls.length>=4);assert.match(calls[2],/선택한 둘째 기사/);assert.match(calls[3],/선택한 첫 기사/);
 assert.ok(calls.every(x=>!x.includes('선택하지 않은 기사')&&!x.includes('미선택 기사')));
 root.querySelector('[data-gnw-broadcast]').click();
 root.querySelector('[data-gnw-clear-selection]').click();
 assert.equal(root.querySelector('.gnw-replay-selection'),null);
});

test('news widget flows unchanged headline and canonical article labels after time, category and ticker',async t=>{
 const {root,w}=await widget(t,{ok:true,items:[]});
 w.eval(read('frontend/js/ticker-marks.js'));
 const title='엔비디아 수요 증가와 공급 계약을 설명하는 실제 긴 기사 제목';
 const row={id:'ordered-row',source:'개미지티피',category:'계약',title,stock_name:'엔비디아',tickers:['NVDA'],published_at:'2027-01-02T00:11:00Z',related_classifications:{sectors:['정보기술'],industries:['반도체']},stock_classifications:[{symbol:'NVDA',sector:'금융',industry:'틀린 소속'}]};
 w.GaemiGTPNewsWidget.setItems([row,{id:'no-time',source:'개미지티피',category:'경제',title:'시장 일반 소식'}]);
 const heading=root.querySelector('[data-gnw-open="ordered-row"] .gnw-list-heading');
 assert.deepEqual([...heading.children].map(x=>x.className),['gnw-list-time','gnw-list-category','gnw-list-identity','gnw-title','gnw-list-sector','gnw-list-industry']);
 assert.equal(heading.querySelector('.gnw-list-time').textContent,'09:11');
 assert.equal(heading.querySelector('.gnw-list-category').textContent,'계약');
 assert.equal(heading.querySelector('.gnw-list-mark').textContent,'NVDA');
 assert.equal(heading.querySelector('.gnw-list-subject').textContent,'엔비디아');
 assert.equal(heading.querySelector('.gnw-list-identity').nextSibling,heading.querySelector('.gnw-title'),'no stretchable whitespace between stock name and title');
 assert.equal(heading.querySelector('.gnw-list-category').nextSibling,heading.querySelector('.gnw-list-identity'));
 assert.equal(heading.querySelector('.gnw-list-time').nextSibling,heading.querySelector('.gnw-list-category'));
 assert.match(read('frontend/widgets/news/news-widget.css'),/\.gnw-list-identity \{[^}]*align-items:baseline; gap:4px;[^}]*vertical-align:baseline; margin-inline-end:6px/);
 assert.equal(heading.querySelector('.gnw-list-mark').title,'NVDA 엔비디아');
 assert.equal(heading.querySelector('.gnw-title').textContent,title);
 assert.equal(heading.querySelector('.gnw-list-sector').textContent,'정보기술');
 assert.equal(heading.querySelector('.gnw-list-industry').textContent,'반도체');
 assert.doesNotMatch(heading.textContent,/틀린 소속|금융/);
 const missing=root.querySelector('[data-gnw-open="no-time"]');
 assert.equal(missing.querySelector('.gnw-list-time'),null);assert.equal(missing.querySelector('.gnw-list-mark'),null);
 assert.equal(root.querySelectorAll('[data-gnw-cat]').length,6);assert.equal(root.querySelectorAll('[data-gnw-sub]').length,0);
});


test('wire middle filters preserve saved rule categories even in directly supplied feed rows',async t=>{
 const {root,w}=await widget(t);
 const now=new Date().toISOString();
 w.GaemiGTPNewsWidget.setItems([
 {id:'wire-policy',source:'FinancialJuice',category:'속보',rule_category:'정책',title:'정책 소식',published_at:now},
 {id:'wire-rates',source:'FinancialJuice',category:'속보',rule_category:'연준·금리',title:'금리 소식',published_at:now}
 ]);
 root.querySelector('[data-gnw-cat="속보"]').click();
 assert.deepEqual([...root.querySelectorAll('[data-gnw-sub]')].map(x=>x.dataset.gnwSub),ALL_MIDDLE);
 root.querySelector('[data-gnw-sub="금리"]').click();
 assert.ok(root.querySelector('[data-gnw-open="wire-rates"]'));
 assert.equal(root.querySelector('[data-gnw-open="wire-policy"]'),null);
});


test('empty market directions and future saved middle labels remain selectable without reclassifying news',async t=>{
 const {root,w}=await widget(t);
 const now=new Date().toISOString();
 root.querySelector('[data-gnw-cat="시장"]').click();
 assert.ok(root.querySelector('[data-gnw-sub="왜 올랐어?"]'));
 root.querySelector('[data-gnw-sub="왜 올랐어?"]').click();
 assert.equal(root.querySelectorAll('[data-gnw-open]').length,0);
 w.GaemiGTPNewsWidget.setItems([{id:'future-wire',source:'FinancialJuice',category:'속보',rule_category:'신규분류',title:'새 분류 기사',published_at:now}]);
 for(const cat of ['속보','시장','업종','테마','종목']){
  root.querySelector('[data-gnw-cat="'+cat+'"]').click();
  const middle=[...root.querySelectorAll('[data-gnw-sub]')].map(x=>x.dataset.gnwSub);
  assert.deepEqual(middle,[...ALL_MIDDLE,'신규분류']);
  root.querySelector('[data-gnw-sub="신규분류"]').click();
  assert.equal(Boolean(root.querySelector('[data-gnw-open="future-wire"]')),cat==='속보');
 }
});


test('news list shows round local marks and names, and omits unknown marks',async t=>{
 const {root,w}=await widget(t);
 w.eval(read('frontend/js/ticker-marks.js'));
 w.eval(read('frontend/shell/left-market-sidebar/stock-marks.js'));
 const now=new Date().toISOString();
 const items=[
 {id:'logo',source:'개미지티피',category:'제품',title:'엔비디아 새 제품',stock_name:'엔비디아',tickers:['NVDA'],published_at:now},
 {id:'kr',source:'개미지티피',category:'실적',title:'삼성전자 실적 발표',stock_name:'삼성전자',tickers:['005930'],published_at:now},
 {id:'amazon',source:'개미지티피',category:'법률',title:'인도 전자상거래 소비자 보호 개정안 시행',stock_name:'아마존',tickers:['AMZN'],published_at:now},
 {id:'unknown',source:'FinancialJuice',category:'속보',title:'시장 일반 외신',published_at:now},
 {id:'ambiguous',source:'개미지티피',category:'제품',title:'여러 관련 기업 기사',tickers:['NVDA','TSLA'],published_at:now}
 ];
 w.GaemiGTPNewsWidget.setItems(items);
 const row=id=>root.querySelector('[data-gnw-open="'+id+'"]');
 for(const [id,ticker,name] of [['logo','NVDA','엔비디아'],['kr','005930','삼성전자'],['amazon','AMZN','아마존']]){
  const mark=row(id).querySelector('.gnw-list-mark');
  assert.ok(mark.title.startsWith(ticker));
  assert.equal(row(id).querySelector('.gnw-list-subject').textContent,name);
  assert.equal(Boolean(mark.querySelector('svg')),Boolean(w.GaemiGTPStockMarks[ticker]));
  if(!w.GaemiGTPStockMarks[ticker])assert.equal(mark.textContent,ticker);
 }
 assert.equal(row('amazon').querySelector('.gnw-title').textContent,items[2].title);
 assert.equal(row('unknown').querySelector('.gnw-list-mark'),null);
 assert.equal(row('ambiguous').querySelector('.gnw-list-mark'),null);
 assert.match(read('frontend/widgets/news/news-widget.css'),/\.gnw-list-mark \{[^}]*width:24px; min-width:24px; height:24px; border-radius:50%/);
 const css=read('frontend/widgets/news/news-widget.css');
 for(const rule of ['.gnw-list-sector { color:#177c57; }','.gnw-list-industry { color:#285fbb; }','.dark .gnw-list-sector { color:#6cc5a0; }','.dark .gnw-list-industry { color:#80a9ef; }'])assert.ok(css.includes(rule));
});


test('detail next arrow follows the opened filtered list, and public readers have no selection checkbox',async t=>{
 const {root,w}=await widget(t);
 const now=Date.now();
 w.GaemiGTPUsMacroNews.newsItems=()=>[];
 w.GaemiGTPUsNewsAi.newsItems=()=>[];
 w.GaemiGTPNewsWidget.setItems([
 {id:'p1',source:'개미지티피',category:'제품',title:'첫 제품 기사',published_at:new Date(now-1000).toISOString()},
 {id:'skip',source:'개미지티피',category:'계약',title:'다른 분류 기사',published_at:new Date(now-2000).toISOString()},
 {id:'p2',source:'개미지티피',category:'제품',title:'두번째 제품 기사',published_at:new Date(now-3000).toISOString()}
 ]);
 root.querySelector('[data-gnw-cat="종목"]').click();
 root.querySelector('[data-gnw-sub="제품"]').click();
 root.querySelector('[data-gnw-open="p1"]').click();
 assert.equal(root.querySelector('[data-gnw-select]'),null);
 assert.equal(root.querySelector('[data-gnw-next]').disabled,false);
 root.querySelector('[data-gnw-next]').click();
 assert.equal(root.querySelector('.gnw-detail-title').textContent,'두번째 제품 기사');
 assert.equal(root.querySelector('[data-gnw-next]').disabled,true);
 root.querySelector('[data-gnw-back]').click();
 assert.deepEqual([...root.querySelectorAll('[data-gnw-open]')].map(x=>x.dataset.gnwOpen),['p1','p2']);
 const css=read('frontend/widgets/news/news-widget.css');
 assert.match(css,/\.gnw-list-heading[^}]*text-align:justify; text-align-last:left/);
 assert.match(css,/\.gnw-list-heading \.gnw-title \{ font-size:21px; line-height:24px;/);
 assert.match(css,/\.gnw-detail-nav \{ display:grid; grid-template-columns:32px minmax\(0,1fr\) 32px/);
});


test('shared latest card identity is reused without altering the news widget title or labels',async t=>{
 const {root,w}=await widget(t);
 w.eval(read('frontend/js/ticker-marks.js'));
 const now=new Date().toISOString();
 w.GaemiGTPNewsData={getLatestBroadcastNews:()=>({items:[{id:'shared',kind:'market',mark:w.GaemiGTPTickerMarks.market('WTI'),name:'국제유가'}]})};
 w.GaemiGTPNewsWidget.setItems([{id:'shared',source:'FinancialJuice',category:'속보',title:'유가 기사',published_at:now}]);
 root.querySelector('[data-gnw-cat="전체"]').click();
 const row=root.querySelector('[data-gnw-open="shared"]');
 assert.equal(row.querySelector('.gnw-list-mark').textContent,'WTI');
 assert.equal(row.querySelector('.gnw-list-subject').textContent,'유가');
 assert.equal(row.querySelector('.gnw-title').textContent,'유가 기사');
});


test('shared middle labels do not change the explicitly stored main category',async t=>{
 const {root,w}=await widget(t);
 const now=new Date().toISOString();
 const row={id:'macro:stock-commodity',source:'개미지티피',main_category:'종목',category:'원자재',title:'구리 수입 관세 기사',body:'구리 관련 기사다.',summary:'구리 관련 기사다.',tickers:['FCX'],issues:['구리 관세'],keyword:'구리 관세',published_at:now,ai:{alpaca:true}};
 w.GaemiGTPUsMacroNews.newsItems=()=>[row];w.GaemiGTPUsNewsAi.newsItems=()=>[];
 w.GaemiGTPNewsWidget.setItems([]);
 root.querySelector('[data-gnw-cat="종목"]').click();root.querySelector('[data-gnw-sub="원자재"]').click();
 assert.ok(root.querySelector('[data-gnw-open="macro:stock-commodity"]'));
 root.querySelector('[data-gnw-cat="시장"]').click();root.querySelector('[data-gnw-sub="원자재"]').click();
 assert.equal(root.querySelector('[data-gnw-open="macro:stock-commodity"]'),null);
});


test('single sector tab and article tags use verified sector_labels without mixing company classifications',async t=>{
 const {root,w}=await widget(t,{ok:true,items:[]},'news',undefined,true);
 const loader=w.GaemiGTPUsMacroNews;
 const base={source:'개미지티피',published_at:new Date().toISOString(),related_sectors:['기초소재'],related_themes:['귀금속']};
 const sector=loader.shape({...base,id:'sector-test',category:'왜 올랐어?',main_category:'업종',article_format:'us_sector_why_up',sector_name:'금광',title:'금광 상승 분석',body:'원문 유지',related_classifications:{sectors:['기초소재'],industries:['귀금속'],sector_labels:['금광']}});
 const theme=loader.shape({...base,id:'theme-test',category:'움직임',main_category:'테마',article_format:'us_theme_close',title:'구리 뉴스',related_classifications:{sectors:['기초소재'],industries:['기타 금속/광물'],sector_labels:['구리']}});
 const stock=loader.shape({...base,id:'stock-test',category:'계약',main_category:'종목',title:'종목 계약',tickers:['COPR'],related_classifications:{sectors:['기초소재'],industries:['귀금속'],sector_labels:['금광']},stock_classifications:[{symbol:'COPR',sector:'기초소재',industry:'기타 금속/광물',sector_labels:['구리']}]});
 const unknown=loader.shape({...base,id:'unknown-test',category:'계약',main_category:'종목',title:'미확인 뉴스',related_classifications:{sectors:['기초소재'],industries:['귀금속'],sector_labels:[]}});
 loader.newsItems=()=>[sector,theme,stock,unknown];
 w.GaemiGTPNewsWidget.setItems([]);
 assert.deepEqual([...root.querySelectorAll('[data-gnw-cat]')].map(n=>n.textContent),['전체','외신','시장','섹터','종목']);
 root.querySelector('[data-gnw-cat="업종"]').click();
 assert.deepEqual([...root.querySelectorAll('[data-gnw-open]')].map(n=>n.dataset.gnwOpen).sort(),['sector-test','theme-test']);
 assert.ok(w.GaemiGTPNewsWidget.categoriesOf(theme).includes('섹터'));
 assert.ok(!w.GaemiGTPNewsWidget.categoriesOf(theme).includes('업종'));
 assert.deepEqual(Array.from(w.GaemiGTPNewsWidget.articleSectorLabels(stock)),['금광']);
 assert.deepEqual(Array.from(w.GaemiGTPNewsWidget.articleSectorLabels(unknown)),[]);
 root.querySelector('[data-gnw-open="sector-test"]').click();
 const related=[...root.querySelectorAll('.gnw-detail-section')].filter(n=>/관련 (섹터|업종)/.test(n.querySelector('h4')?.textContent));
 assert.equal(related.length,1);assert.equal(related[0].querySelector('h4').textContent,'관련 섹터');assert.equal(related[0].querySelector('.gnw-chip').textContent,'금광');
});
