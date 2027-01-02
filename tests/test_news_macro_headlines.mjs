import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';
import { cleanItems as cleanHeadlines, onRequestGet as getHeadlines } from '../functions/news/headlines.js';
import { onRequestGet as getMacroNews, withRelatedIndustryMarket } from '../functions/news/macro/us.js';
import { readUsSectorWhyUp } from '../functions/_lib/us-sector-why-up.js';

const now = Date.now();
const url = 'https://www.financialjuice.com/News/1';

test('headline ticker shows only fresh FinancialJuice keywords', () => {
  const items = cleanHeadlines([
    { source: 'FinancialJuice', category: '속보', title: '번역 제목 A', rule_category: '채권',
      headline_keyword: '영국 3년물 국채 수익률 상승', url, published_at: new Date(now - 60_000).toISOString(),
      translated_at: new Date(now - 30_000).toISOString() },
    { source: 'FinancialJuice', category: '속보', title: 'Google 번역 제목 B',
      headline_keyword: '', url, published_at: new Date(now - 120_000).toISOString() },
    { source: 'FinancialJuice', category: '속보', title: '노르웨이 CPI 전년비 실제 3.3%',
      title_en: 'Norway CPI YoY Actual 3.3% (Forecast 3.3%, Previous 3.6%)',
      headline_keyword: '노르웨이 CPI 발표', url, published_at: new Date(now - 90_000).toISOString() },
    { source: 'FinancialJuice', category: '속보', title: 'WASDE 면화 최종 재고량 실제 300만',
      title_en: 'WASDE Cotton Final Stocks Actual 3.0M (Forecast 3.4M, Previous 3.7M)',
      headline_keyword: 'WASDE 면화 재고 발표', url, published_at: new Date(now - 80_000).toISOString() },
    { source: '연준', category: '연준', title: '연준 발언', url, published_at: new Date(now - 30_000).toISOString() },
    { source: 'FinancialJuice', category: '시장', title: '시장 분류 기사',
      headline_keyword: '시장 기사 키워드', url, published_at: new Date(now - 30_000).toISOString() },
    { source: 'FinancialJuice', category: '속보', title: '오래된 기사',
      headline_keyword: '오래된 키워드', url, published_at: new Date(now - 25 * 60 * 60_000).toISOString() },
  ], now);
  assert.equal(items.length, 1);
  assert.equal(items[0].title, '영국 3년물 국채 수익률 상승');
  assert.equal(items[0].translated_at, new Date(now - 30_000).toISOString());
  assert.deepEqual(items.map(item => item.source), ['속보']);
  assert.equal(items[0].rule_category, '채권', 'the rule label reaches the headline widget');
});

test('/news/headlines reads MACROFEED and exposes the short headline text', async () => {
  const keys = [];
  const env = { DATA_R2: { get: async key => {
    keys.push(key);
    return { json: async () => ({
      ok: true, generated_at: new Date(now).toISOString(),
      items: [
        {
          id: 'a'.repeat(16), source: 'FinancialJuice', category: '속보',
          title: '영국 3년물 국채 수익률 실제 4.852%, 이전 4.463%',
          title_en: 'UK 3-year Gilt Yield Actual 4.852% (Forecast -, Previous 4.463%)',
          headline_keyword: '영국 3년물 국채 수익률 상승',
          url, published_at: new Date(now - 60_000).toISOString(),
          translated_at: new Date(now - 25_000).toISOString(),
        },
        {
          id: 'g'.repeat(16), source: 'FinancialJuice', category: '속보',
          title: 'WASDE 면화 최종 재고량 실제 300만',
          title_en: 'WASDE Cotton Final Stocks Actual 3.0M (Forecast 3.4M, Previous 3.7M)',
          headline_keyword: 'WASDE 면화 재고 발표',
          url, published_at: new Date(now - 40_000).toISOString(),
          translated_at: new Date(now - 35_000).toISOString(),
        },
        {
          id: 'c'.repeat(16), source: 'FinancialJuice', category: '속보',
          title: '연준, 고금리 장기화 시사',
          title_en: 'Fed signals rates will remain higher for longer',
          headline_keyword: '고금리 장기화 시사',
          url, published_at: new Date(now - 30_000).toISOString(),
          translated_at: new Date(now - 20_000).toISOString(),
        },
      ],
    }) };
  } } };
  const response = await getHeadlines({
    request: new Request('https://example.test/news/headlines'), env,
  });
  const data = await response.json();
  assert.equal(response.status, 200);
  assert.deepEqual(keys, ['news/stocks/us/MACROFEED.json', 'editorial/desk-v1.json']);
  assert.equal(data.items.length, 1, 'the existing indicator release is hidden');
  assert.equal(data.items[0].title, '고금리 장기화 시사');
  assert.equal(data.items[0].source, '속보');
  assert.equal(data.items[0].translated_at, new Date(now - 20_000).toISOString());
});


test('macro news hides stored global indicator releases but preserves own calendar and wire commentary', async () => {
  const macroRows = [
    {
      id: 'd'.repeat(16), source: 'FinancialJuice', category: '속보',
      title_en: 'Norway CPI YoY Actual 3.3% (Forecast 3.3%, Previous 3.6%)',
      title: '노르웨이 CPI 전년비 실제 3.3%', headline_keyword: '노르웨이 CPI 발표',
      url, published_at: new Date(now - 180_000).toISOString(),
      translated_at: new Date(now - 170_000).toISOString(),
    },
    {
      id: 'e'.repeat(16), source: 'FinancialJuice', category: '속보',
      title_en: 'UK 3-year Gilt Yield Actual 4.852% (Forecast -, Previous 4.463%)',
      title: '영국 3년물 국채 수익률 실제 4.852%',
      url, published_at: new Date(now - 120_000).toISOString(),
      translated_at: new Date(now - 110_000).toISOString(),
    },
    {
      id: '7'.repeat(16), source: 'FinancialJuice', category: '속보',
      title_en: 'WASDE Cotton Final Stocks Actual 3.0M (Forecast 3.4M, Previous 3.7M)',
      title: 'WASDE 면화 최종 재고량 실제 300만',
      url, published_at: new Date(now - 90_000).toISOString(),
      translated_at: new Date(now - 80_000).toISOString(),
    },
    {
      id: 'f'.repeat(16), source: 'FinancialJuice', category: '속보',
      title_en: 'Fed signals rates will remain higher for longer',
      title: '연준, 고금리 장기화 시사', headline_keyword: '고금리 장기화 시사',
      url, published_at: new Date(now - 60_000).toISOString(),
      translated_at: new Date(now - 50_000).toISOString(),
    },
  ];
  const ownRow = {
    id: '1'.repeat(16), source: '개미지티피', category: '지표',
    title: '미국 소비자물가 일정 발표', summary: '', url: '',
    published_at: new Date(now - 30_000).toISOString(),
  };
  const env = { DATA_R2: { get: async key => {
    if (key === 'news/stocks/us/MACROFEED.json') {
      return { json: async () => ({ ok: true, generated_at: new Date(now).toISOString(), items: macroRows }) };
    }
    if (key === 'news/stocks/us/OWNNEWS.json') {
      return { json: async () => ({ ok: true, items: [ownRow] }) };
    }
    return null;
  } } };
  const response = await getMacroNews({ env });
  const data = await response.json();
  assert.equal(data.items.length, 2);
  assert.deepEqual(data.items.map(item => item.source).sort(), ['FinancialJuice', '개미지티피']);
  assert.ok(data.items.every(item => !/Norway CPI|UK 3-year Gilt|WASDE Cotton/i.test(item.title_en)));
});

test('FinancialJuice detail keeps the translated title and shows AI keyword as related issue only', async () => {
  const macroRow = {
     id: 'b'.repeat(16), source: 'FinancialJuice', category: '속보', rule_category: '연준',
    title_en: 'Barkin denies receiving emails from a Trump associate',
    title: '바킨: 트럼프 측근 이메일을 받은 적 없다',
    headline_keyword: '트럼프 측근 이메일 수신 부인',
    wire_subject: '바킨 연은 총재',
    url, published_at: new Date(now - 60_000).toISOString(),
    translated_at: new Date(now - 20_000).toISOString(),
  };
  const hearing = {
    ...macroRow, id: 'c'.repeat(16),
    title_en: 'US Senate Appropriations Committee to hold AI hearing on December 17',
    title: '미 상원 세출위원회, 12월 17일 AI 청문회 개최',
    headline_keyword: '12월 17일 AI 청문회 개최',
    wire_subject: '미 상원 세출위원회',
  };
  const waller = {
    ...macroRow, id: 'e'.repeat(16), wire_subject: undefined,
    title_en: 'Fed Governor Waller: We need to see inflation continue lower before cutting rates',
    title: '연준 월러 이사: 금리 인하 전 물가 하락세가 지속되는지 확인 필요',
    headline_keyword: '금리 인하 전 물가 하락세 확인 필요',
  };
  const items = [
    macroRow, hearing, { ...hearing, id: 'd'.repeat(16), headline_keyword: hearing.title }, waller,
    { ...waller, id: '9'.repeat(16), title: '월러 연준 이사: 4분기 성장률 전망',
      wire_subject: '연준 월러 이사', headline_keyword: '월러 연준 이사, 4분기 성장률 전망' },
  ];
  const env = { DATA_R2: { get: async key => {
    if (key === 'news/stocks/us/MACROFEED.json') {
      return { json: async () => ({ ok: true, generated_at: new Date(now).toISOString(), items }) };
    }
    return null;
  } } };
  const response = await getMacroNews({ env });
  const data = await response.json();
  assert.equal(data.items.length, 5);
  assert.equal(data.items[0].title, macroRow.title);
  assert.equal(data.items[0].category, '속보');
  assert.equal(data.items[0].rule_category, '연준');
  assert.deepEqual(data.items[0].issues, ['바킨 연은 총재, 트럼프 측근 이메일 수신 부인']);
  assert.equal(data.items[0].keyword, '트럼프 측근 이메일 수신 부인');
  assert.equal(data.items[0].translated_at, macroRow.translated_at);

  assert.deepEqual(data.items.find(i => i.id === 'macro:' + hearing.id).issues,
    ['미 상원 세출위원회, 12월 17일 AI 청문회 개최']);
  assert.deepEqual(data.items.find(i => i.id === 'macro:' + 'd'.repeat(16)).issues, [hearing.title]);
  assert.deepEqual(data.items.find(i => i.id === 'macro:' + waller.id).issues,
    ['연준 월러 이사, 금리 인하 전 물가 하락세 확인 필요']);
  assert.deepEqual(cleanHeadlines(items, now).map(item => item.title), data.items.map(item => item.issues[0]));
  assert.equal(data.items.at(-1).issues[0], '월러 연준 이사, 4분기 성장률 전망');
});


test('upper headline keeps market wire and market/industry; lower headline takes stock wire and own stock keywords', async () => {
  const stamp = seconds => new Date(Date.now() - seconds * 1000).toISOString();
  let renderedTop;
  let renderedBottom;
  const makeBox = setter => ({
    classList: { add() {} }, querySelectorAll: () => [], querySelector: () => null,
    appendChild: element => { setter(element.textContent); }
  });
  const topBox = makeBox(value => { renderedTop = value; });
  const bottomBox = makeBox(value => { renderedBottom = value; });
  const requested = [];
  const window = {
    addEventListener() {},
    GaemiGTPNewsWidget: {
      loadRelatedRankingNames: async () => {},
      relatedStockName: symbol => ({
        DIS: '디즈니', AAPL: '애플', NVDA: '엔비디아', TSLA: '테슬라'
      })[symbol] || ''
    },
    GaemiGTPUsMacroNews: {
      load: async () => {},
      newsItems: () => [
        { source: '개미지티피', category: '지표', keyword: '재정수지 예상 상회', published_at: stamp(3) },
        {source:'개미지티피',main_category:'업종',category:'왜 올랐어?',sector_name:'반도체',keyword:'수요 증가로 상승',published_at:stamp(15)},
        {source:'개미지티피',main_category:'섹터',category:'정책',sector_name:'우주항공',keyword:'위성 수요 확대',published_at:stamp(16)},
        { source: '개미지티피', provider: 'Reuters', category: '금리', keyword: '연준 금리 동결 전망', markets: [], published_at: stamp(13) },
        { source: '개미지티피', provider: 'Reuters', category: '국제', keyword: '벨기에 총리 사임', markets: [], published_at: stamp(14) },
        { source: '개미지티피', category: '실적', tickers: ['$TSLA'], title: '키워드 없는 자체뉴스', published_at: stamp(1) },
        { source: 'FinancialJuice', category: '속보', keyword: '외신 중복', published_at: stamp(1) }
      ]
    },
    GaemiGTPUsNewsAi: {
      load: async () => {},
      ownTag: (category, issues) => {
        const tags = Array.isArray(issues) ? issues.map(value => String(value).replace(/^#/, '')) : [];
        if (category === '투자의견') return tags.find(tag => /목표주가|투자의견/.test(tag)) || tags[0] || '';
        if (category === '실적') return tags.find(tag => /^EPS\s*예상치|^매출\s*예상치|^실적\s*예상치/.test(tag)) || tags[0] || '';
        return '';
      },
      newsItems: () => [
        { source: '개미지티피', ai: { market: true, asset: 'dxy', name: '달러 인덱스' }, markets: ['달러'], issues: ['#중동 긴장 완화 기대와 유가 급락으로 하락'], published_at: stamp(7) },
        { source: '개미지티피', ai: { market: true, asset: 'gold', name: '금' }, markets: ['금'], issues: ['#금리 인하 기대로 상승'], published_at: stamp(8) },
        { source: '개미지티피', ai: { market: true, asset: 'nasdaq', name: '나스닥' }, markets: ['나스닥100'], issues: ['#반도체주 반등으로 상승'], published_at: stamp(9) },
        { source: '개미지티피', ai: { market: true, asset: 'sp500' }, markets: ['S&P500'], issues: ['#반도체 주 반등으로 상승'], published_at: stamp(6) },
        { source: '개미지티피', ai: { market: true }, markets: ['금'], issues: ['#안전자산 수요'], published_at: stamp(4) },
        { source: '개미지티피', ai: { market: true }, markets: ['반도체'], issues: ['#반도체 투자 확대'], published_at: stamp(2) },
        { source: '개미지티피', category: '투자의견', tickers: ['$DIS'], issues: ['#목표주가 상향'], published_at: stamp(5) },
        { source: '개미지티피', category: '실적', tickers: ['$AAPL'], keyword: '실적 발표',
          issues: ['EPS 예상치 7.3% 상회'], published_at: stamp(10) },
        { source: '개미지티피', category: '제품', tickers: ['$NVDA'], keyword: '엔비디아 신제품 공개',
          ai: { headline_keyword: '신제품 공개' }, issues: ['#신제품'], published_at: stamp(11) },
        { source: '개미지티피', category: '움직임', tickers: ['$TSLA'],
          ai: { name: '테슬라', headline_keyword: '로보택시 일정 지연' },
          issues: ['#로보택시 일정 지연'], published_at: stamp(12) }
      ]
    }
  };
  runInNewContext(readFileSync(new URL('../frontend/widgets/headlines/headlines.js', import.meta.url), 'utf8'), {
    window, document: {
      readyState: 'loading', addEventListener() {},
      querySelector: selector => selector.includes('securities-caption') ? bottomBox : topBox,
      createElement: () => ({ classList: { remove() {} }, scrollWidth: 0 })
    },
    fetch: async path => {
      requested.push(path);
      return { ok: true, json: async () => ({
        items: [
          { title: '한미 협의 재개', source: '속보', rule_category: '국제', published_at: stamp(1) },
          { title: '유가 급등', source: '속보', published_at: stamp(1.5) },
          { title: '오라클, 오픈AI와 데이터센터 계약', source: '속보', rule_category: '계약', published_at: stamp(4) },
          { title: '비트코인 ETF 자금 유입', source: '속보', rule_category: 'ETF', published_at: stamp(5) }
        ]
      }) };
    },
    requestAnimationFrame() {}, setInterval() {}, setTimeout() {}, clearTimeout() {}
  });
  await window.GaemiGTPHeadlines.load();
  assert.deepEqual(Array.from(window.GaemiGTPHeadlines.items(), item => item.title), [
    '한미 협의 재개', '유가 급등', '반도체 투자 확대', '재정수지 예상 상회', '금 안전자산 수요',
    '비트코인 ETF 자금 유입', 'S&P500 반도체 주 반등으로 상승',
    '달러 인덱스 중동 긴장 완화 기대와 유가 급락으로 하락',
    '금 금리 인하 기대로 상승', '나스닥 반도체주 반등으로 상승',
    '연준 금리 동결 전망', '벨기에 총리 사임'
  ]);
  assert.deepEqual(Array.from(window.GaemiGTPHeadlines.securitiesItems(), item => item.title), [
    '오라클, 오픈AI와 데이터센터 계약', '디즈니 목표주가 상향', '애플 EPS 예상치 7.3% 상회',
    '엔비디아 신제품 공개', '테슬라 로보택시 일정 지연','반도체 수요 증가로 상승','우주항공 위성 수요 확대'
  ]);
  assert.ok(!requested.includes('/news/securities-headlines'), 'the lower ticker no longer requests Google RSS headlines');
  assert.deepEqual(requested, ['/news/headlines']);
  assert.equal(renderedTop, '한미 협의 재개');
  assert.equal(renderedBottom, '오라클, 오픈AI와 데이터센터 계약');
});

test('own dividend changes reach the matching stock and own crude inventory reaches WTI', async () => {
  const published_at = new Date(now - 60000).toISOString();
  const rows = [
    { id: '1'.repeat(16), source: '개미지티피', category: '재무', tickers: ['LMT'],
      title: '록히드 마틴은 주당 배당금을 3.45달러에서 3.60달러로 4.3% 올렸다.',
      keyword: '배당 인상', issues: ['배당'], published_at },
    { id: '2'.repeat(16), source: '개미지티피', category: '재무', tickers: ['ABC'],
      title: 'ABC는 주당 배당금을 1.00달러에서 0.90달러로 10% 내렸다.',
      keyword: '배당', issues: ['배당'], published_at },
    { id: '3'.repeat(16), source: '개미지티피', category: '지표', markets: [],
      title: '미국 EIA 원유재고는 320만 배럴로 예상(100만 배럴)보다 높았다.',
      keyword: 'EIA 원유재고 예상 상회', issues: [], published_at }
  ];
  const response = await getMacroNews({ env: { DATA_R2: { get: async key =>
    ({ json: async () => ({ ok: true, items: key.endsWith('/OWNNEWS.json') ? rows : [] }) })
  } } });
  const { items } = await response.json();
  const [increase, cut, oil] = rows.map(row => items.find(item => item.id === 'macro:' + row.id));
  assert.deepEqual([increase.keyword, increase.issues, increase.tickers], ['배당금 인상', ['배당금 인상'], ['LMT']]);
  assert.deepEqual([cut.keyword, cut.issues], ['배당금 인하', ['배당금 인하']]);
  assert.deepEqual(oil.issues, ['원유 재고 예상 상회']);
  assert.deepEqual(oil.markets, ['WTI 유가']);

  const window = { addEventListener() {}, setInterval() {}, GaemiGTPUsMacroNews: { rows: () => items } };
  const context = { window, document: { addEventListener() {} } };
  for (const widget of ['market-tags/market-tags.js', 'news/us-news-ai.js']) {
    runInNewContext(readFileSync(new URL('../frontend/widgets/' + widget, import.meta.url), 'utf8'), context);
  }
  assert.equal(window.GaemiGTPMarketTags.tagsByCard(items, now).wti[0].tag, '원유 재고 예상 상회');
  assert.equal(window.GaemiGTPMarketTags.tagsByCard([{ ...oil, issues: [] }], now).wti[0].tag, oil.keyword);
  assert.equal(window.GaemiGTPUsNewsAi.keywordsFor('LMT', now)[0], '배당금 인상');
  assert.equal(window.GaemiGTPUsNewsAi.keywordsFor('ABC', now)[0], '배당금 인하');
});

test('both news surfaces exclude routine wire items while preserving policy and supply news', async () => {
  const titles = [
    'JPMorgan cuts target price of SK Hynix to $175 from $260',
    "Cloudflare CEO Matthew Prince: Added a Cloudflare WAF rule to protect customers against Microsoft's IIS flaw.",
    'US Baker Hughes Oil Rig Count Actual 472 (Forecast -, Previous 470)',
    'Crypto Fear & Greed Index: 5/100 - Extreme Fear',
    'Traders mostly erase wagers on more than two Fed hikes in 2027.',
    'WATCH LIVE: US Energy Secretary Wright Speaks',
    "Fed's Barkin: In an \"odd\" labor market with the workforce not growing",
    'TikTok no longer banned on Senate devices or network',
    'OPEC cuts crude oil supply as a pipeline outage continues',
    "Fed's Goolsbee: CPI services inflation remains high.",
  ];
  const items = titles.map((title, index) => ({
    id: index.toString(16).padStart(16, 'a'), source: 'FinancialJuice', category: '속보',
    title, title_en: title, headline_keyword: title, url, published_at: new Date(now - index * 1000).toISOString()
  }));
  const response = await getMacroNews({
    env: { DATA_R2: { async get(key) {
      return key.endsWith('MACROFEED.json') ? { async json() { return { ok: true, items }; } } : null;
    } } }
  });
  assert.deepEqual((await response.json()).items.map(item => item.title), titles.slice(7));
  assert.deepEqual(cleanHeadlines(items, now).map(item => item.title), titles.slice(7));
});

test('both news surfaces exclude only option-expiry calendars, CFTC position reports and major-stock implied volatility', async () => {
  const blocked = [
    'Monday FX Options Expiries',
    'CFTC Positions in the Week Ended December 8th',
    'CFTC Commitment of Traders Report',
    'S&P 500 Major Stocks Implied Volatility',
    'Top Stocks Implied Volatility',
    '주요 종목 내재 변동성',
  ];
  const retained = [
    'CFTC proposes new derivatives position limits',
    'CFTC opens enforcement action against a crypto exchange',
    'US tightens semiconductor export licensing rules',
    'OpenAI debuts a new AI model',
    'Fed warns about financial stability risks from AI financing',
  ];
  const titles = [...blocked, ...retained];
  const items = titles.map((title, index) => ({
    id: index.toString(16).padStart(16, 'a'),
    source: 'FinancialJuice', category: '속보',
    title, title_en: title, headline_keyword: title,
    url, published_at: new Date(now - index * 1000).toISOString(),
  }));
  const env = { DATA_R2: { get: async key => key.endsWith('MACROFEED.json')
    ? { json: async () => ({ ok: true, generated_at: new Date(now).toISOString(), items }) }
    : null } };
  const macro = await getMacroNews({ env });
  const macroData = await macro.json();
  assert.deepEqual(macroData.items.map(item => item.title_en), retained);
  assert.deepEqual(cleanHeadlines(items, now).map(item => item.title), retained);
});

test('corporate earnings releases are excluded from FinancialJuice only', async () => {
  const { isExcludedFinancialJuiceNews } = await import('../functions/_lib/financialjuice-filter.js');
  const blocked = ["Costco Q1 Earnings","Nvidia Q3 adjusted EPS $1.20","Acme reports quarterly earnings","Acme announces Q4 results","Acme Q2 revenue beats estimates","Acme EPS: $2.00","Acme to report earnings","코스트코 1분기 실적","엔비디아 3분기 매출 발표","코스트코 실적 발표 예정"];
  const retained = ["Fed's Waller: Q4 growth may be around 2.5%","Fed's Cook: Corporate earnings are resilient","US Q3 corporate profits rise","S&P 500 Q3 earnings growth accelerates","Nvidia Q3 earnings outlook improves on AI demand","Nvidia shares rise after Q3 earnings","Nvidia wins AI data center contract","US tightens semiconductor export licensing rules"];
  for (const title of blocked) {
    assert.equal(isExcludedFinancialJuiceNews({ source: 'FinancialJuice', title_en: title }), true, title);
    assert.equal(isExcludedFinancialJuiceNews({ source: '개미지티피', title_en: title }), false, title);
  }
  for (const title of retained) assert.equal(isExcludedFinancialJuiceNews({ source: 'FinancialJuice', title_en: title }), false, title);
  const titles = ['Costco Q1 Earnings', 'Acme Q2 revenue beats estimates', 'Nvidia wins AI data center contract', "Fed's Cook: Corporate earnings are resilient"];
  const items = titles.map((title, index) => ({ id: index.toString(16).padStart(16, 'a'), source: 'FinancialJuice', category: '속보', title, title_en: title, headline_keyword: title, url, published_at: new Date(now - index * 1000).toISOString() }));
  const macro = await getMacroNews({ env: { DATA_R2: { async get(key) { return key.endsWith('MACROFEED.json') ? { async json() { return { ok: true, items }; } } : null; } } } });
  assert.deepEqual((await macro.json()).items.map(item => item.title_en), titles.slice(2));
  assert.deepEqual(cleanHeadlines(items, now).map(item => item.title), titles.slice(2));
});

test('securities headlines exclude price-move questions and return the publisher separately', async () => {
  const { cleanItems } = await import('../functions/news/securities-headlines.js');
  const published_at = new Date(now).toISOString();
  const items = [
    { title: '삼성전자 주가가 상승하는 이유는?', source: '한국경제', published_at },
    { title: '코스피가 오르는 이유는？ - 매일경제', source: '매일경제', published_at },
    { title: 'Tidewater 주가가 하락하는 이유는?', source: '인베스팅닷컴', published_at },
    { title: 'Nuvation Bio 주가, 오늘 왜 상승했나?', published_at },
    { title: 'Carnival 주가, 오늘 왜 오르나?', published_at },
    { title: '알파벳 주가, 오늘 왜 하락하나?', published_at },
    { title: '코스피 상승 이유는 외국인 순매수 - 한국경제', source: '한국경제', published_at },
    { title: '코스닥 거래대금 증가', published_at },
  ];

  assert.deepEqual(cleanItems(items, now), [
    { title: '코스피 상승 이유는 외국인 순매수', source: '한국경제', published_at },
    { title: '코스닥 거래대금 증가', published_at },
  ]);
});


test('new FinancialJuice keywords already include the subject and are displayed unchanged', async () => {
  const rows = [
    { id: 'a'.repeat(16), source: 'FinancialJuice', category: '속보',
      title: '사우디는 후티 반군의 주장에 대해 즉각적인 확인을 하지 않았다.',
      headline_keyword: '사우디 후티 반군 주장 미확인',
      headline_keyword_includes_subject: true, wire_subject: '사우디아라비아',
      url, published_at: new Date(now - 60_000).toISOString() },
    { id: 'b'.repeat(16), source: 'FinancialJuice', category: '속보',
      title: '트럼프는 긴장된 통화에서 젤렌스키가 평화 회담을 방해하고 있다고 비난했다고 파이낸셜타임스가 보도했다.',
      headline_keyword: '트럼프 젤렌스키 평화 회담 방해 비난',
      headline_keyword_includes_subject: true, wire_subject: '도널드 트럼프',
      url, published_at: new Date(now - 90_000).toISOString() },
  ];
  const env = { DATA_R2: { get: async key => key === 'news/stocks/us/MACROFEED.json'
    ? { json: async () => ({ ok: true, items: rows }) } : null } };
  const data = await (await getMacroNews({ env })).json();
  assert.deepEqual(cleanHeadlines(rows, now).map(item => item.title), rows.map(row => row.headline_keyword));
  assert.deepEqual(data.items.map(item => item.issues[0]), rows.map(row => row.headline_keyword));
});


test('Reuters market summaries are no longer served, even when the old R2 object still has them', async () => {
  const published_at = new Date(Date.now() - 60000).toISOString();
  const keyword = '미 국채금리 하락';
  const summary = '미국 국채금리가 하락했다.\n\n유가 하락에 물가 우려가 완화됐다.';
  const item = { id: 'a123456789abcdef', source: '개미지티피', provider: 'Reuters',
    category: '금리', article_format: 'reuters_two_sentence_summary', title: '', summary,
    keyword, issues: [keyword], markets: ['미 국채'], tickers: [],
    source_url: 'https://www.tradingview.com/news/reuters.com,2026:test/', published_at,
    ai_analyzed_at: new Date().toISOString() };
  const wire = { id: '123456789abcdefa', source: 'FinancialJuice', category: '속보',
    title: '연준 발표', headline_keyword: '연준 발표', url, published_at };
  const read = [];
  const env = { DATA_R2: { get: async key => {
    read.push(key);
    if (key.endsWith('/MACROFEED.json')) return { json: async () => ({ ok: true, items: [wire] }) };
    if (key.endsWith('/REUTERSOWN.json')) return { json: async () => ({ ok: true, items: [item] }) };
    return null;
  } } };
  const data = await (await getMacroNews({ env })).json();
  assert.equal(data.items.length, 1);
  assert.equal(data.items[0].source, 'FinancialJuice');
  assert.equal(data.items.some(x => x.provider === 'Reuters'), false);
  assert.equal(read.some(key => key.endsWith('/REUTERSOWN.json')), false);
});

test('Reuters gold and rate summaries reach the 금 and 미 국채 market cards; other Reuters categories do not', () => {
  const at = new Date(now - 60000).toISOString();
  const reuters = (id, category, keyword, markets) => ({ id, source: '개미지티피', provider: 'Reuters', category,
    article_format: 'reuters_two_sentence_summary', keyword, issues: [keyword], markets, published_at: at });
  const window = { addEventListener() {}, setInterval() {} };
  runInNewContext(readFileSync(new URL('../frontend/widgets/market-tags/market-tags.js', import.meta.url), 'utf8'),
    { window, document: { addEventListener() {} } });
  const cards = window.GaemiGTPMarketTags.tagsByCard([
    reuters('r1', '원자재', '금리 인상 우려로 금 가격 하락', ['미 국채', '금']),
    reuters('r2', '금리', '미 국채금리 하락', ['미 국채']),
    reuters('r3', '지수', '미 증시 상승 마감', ['나스닥100', 'S&P500']),
    reuters('r4', '국제', '달러 약세', ['달러'])
  ], now);
  assert.equal(cards.gold.map(x => x.tag).join('|'), '금리 인상 우려로 금 가격 하락');
  assert.equal(cards['us-10y'].map(x => x.tag).join('|'), '금리 인상 우려로 금 가격 하락|미 국채금리 하락');
  assert.equal(cards['us-2y'].map(x => x.tag).join('|'), '금리 인상 우려로 금 가격 하락|미 국채금리 하락');
  assert.equal(cards.qqq, undefined);
  assert.equal(cards['dollar-index'], undefined);
});

test('hourly sector news is switched off: its object is not read and its rows are not shown', async () => {
  const sectorRow = {
    id: 'd'.repeat(16), source: '개미지티피', category: 'ETF', article_format: 'sector_hourly',
    title: '반도체 업종 1위', summary: '반도체 업종이 2.1% 올라 10개 업종 중 1위다.',
    url: '', published_at: new Date(now - 60_000).toISOString(),
    tickers: [], markets: [], issues: ['반도체 업종 1위'], keyword: '반도체 업종 1위',
  };
  const macroRow = { id: 'a'.repeat(16), source: 'FinancialJuice', category: '속보', title: '속보 제목',
    title_en: 'Some headline', url, published_at: new Date(now - 60_000).toISOString() };
  const read = [];
  const env = { DATA_R2: { get: async key => {
    read.push(key);
    if (key === 'news/stocks/us/MACROFEED.json') return { json: async () => ({ ok: true, items: [macroRow] }) };
    if (key === 'news/stocks/us/SECTOROWN.json') return { json: async () => ({ ok: true, items: [sectorRow], sectors: {} }) };
    return null;
  } } };
  const data = await (await getMacroNews({ env })).json();
  assert.equal(data.ok, true);
  assert.equal(read.includes('news/stocks/us/SECTOROWN.json'), false);
  assert.deepEqual(data.items.map(row => row.article_format === 'sector_hourly'), [false]);
  assert.equal(data.items.length, 1);
});

test('any FinancialJuice "Actual (Forecast, Previous)" release line is excluded from both surfaces', async () => {
  const blocked = [
    'US 6-Month Awarded High Actual 76.630% (Forecast -, Previous 29.270%)',
    'US 3-Month Bill High Yield Actual 4.28% (Forecast -, Previous 4.255%)',
    'Japanese Tankan Big Non-Mfg Index Actual 36 (Forecast 35, Previous 35)',
  ];
  const retained = [
    "BOJ Tankan: big makers' sentiment index reaches highest since May 1991",
    "Fed's Musalem: To bring inflation to 2%, we need a few rate increases",
  ];
  const titles = [...blocked, ...retained];
  const items = titles.map((title, index) => ({
    id: index.toString(16).padStart(16, 'c'), source: 'FinancialJuice', category: '속보',
    title, title_en: title, headline_keyword: title,
    url, published_at: new Date(now - index * 1000).toISOString(),
  }));
  const macro = await getMacroNews({ env: { DATA_R2: { async get(key) {
    return key.endsWith('MACROFEED.json') ? { async json() { return { ok: true, items }; } } : null;
  } } } });
  assert.deepEqual((await macro.json()).items.map(item => item.title_en), retained);
  const kept = cleanHeadlines(items, now).map(item => item.title);
  assert.equal(kept.length, retained.length);
  kept.forEach((title, index) => assert.ok(retained[index].startsWith(title), title));
});

test('headline ticker adds a name only when the keyword does not already carry it (comma, particle, bracket, middle, ticker)', async () => {
  const stamp = seconds => new Date(Date.now() - seconds * 1000).toISOString();
  const box = { classList: { add() {} }, querySelectorAll: () => [], querySelector: () => null, appendChild() {} };
  const market = (keyword, extra, seconds) => ({ source: '개미지티피', category: '시장', keyword,
    markets: ['비트코인'], ...extra, published_at: stamp(seconds) });
  const stock = (keyword, symbol, extra, seconds) => ({ source: '개미지티피', category: '제품',
    tickers: ['$' + symbol], keyword, ...extra, published_at: stamp(seconds) });
  const window = {
    addEventListener() {},
    GaemiGTPNewsWidget: {
      loadRelatedRankingNames: async () => {},
      relatedStockName: symbol => ({ NVDA: '엔비디아', GOOGL: '알파벳', TSLA: '테슬라', INTC: '인텔' })[symbol] || ''
    },
    GaemiGTPUsMacroNews: { load: async () => {}, newsItems: () => [
      market('비트코인, 44,000달러로 하락', {}, 1),
      market('비트코인이 9일 만에 최저', {}, 2),
      market('비트코인(BTC) 반등', {}, 3),
      market('연말 매도에 비트코인 하락', {}, 4),
      market('ETF 자금 유입', {}, 5),
      market('나스닥100 사상 최고', { ai: { name: '나스닥' }, markets: ['나스닥100'] }, 6),
      market('금리 인하 기대로 상승', { markets: ['금'] }, 7)
    ] },
    GaemiGTPUsNewsAi: { load: async () => {}, ownTag: () => '', newsItems: () => [
      stock('Nvidia 신제품 공개', 'NVDA', { ai: { name: 'Nvidia' } }, 8),
      stock('구글 클라우드 계약', 'GOOGL', {}, 9),
      stock('TSLA 인도량 증가', 'TSLA', {}, 10),
      stock('AMD와 공급 계약', 'INTC', {}, 11),
      stock('엔비디아는 신고가', 'NVDA', {}, 12)
    ] }
  };
  runInNewContext(readFileSync(new URL('../frontend/widgets/headlines/headlines.js', import.meta.url), 'utf8'), {
    window, document: { readyState: 'loading', addEventListener() {}, querySelector: () => box,
      createElement: () => ({ classList: { remove() {} }, scrollWidth: 0 }) },
    fetch: async () => ({ ok: true, json: async () => ({ items: [] }) }),
    requestAnimationFrame() {}, setInterval() {}, setTimeout() {}, clearTimeout() {}
  });
  await window.GaemiGTPHeadlines.load();
  assert.deepEqual(Array.from(window.GaemiGTPHeadlines.items(), item => item.title), [
    '비트코인, 44,000달러로 하락', '비트코인이 9일 만에 최저', '비트코인(BTC) 반등',
    '연말 매도에 비트코인 하락', '비트코인 ETF 자금 유입', '나스닥100 사상 최고', '금 금리 인하 기대로 상승'
  ]);
  assert.deepEqual(Array.from(window.GaemiGTPHeadlines.securitiesItems(), item => item.title), [
    'Nvidia 신제품 공개', '구글 클라우드 계약', 'TSLA 인도량 증가', '인텔 AMD와 공급 계약', '엔비디아는 신고가'
  ]);
});

test('registered wire taxonomy reaches detail metadata without replacing the related issue', async () => {
  const original = { id: 'a'.repeat(16), source: 'FinancialJuice', category: '속보',
    title: '미국이 농산물 관세를 철폐했다.', title_en: 'US lifts tariffs on agricultural products',
    headline_keyword: '농산물 관세 철폐', headline_keyword_includes_subject: true,
    url, published_at: new Date(now - 30_000).toISOString() };
  const tags = { related_sectors: ['식품·농축수산'], related_sector_ids: ['food_agri'],
    related_themes: ['관세·무역정책'], related_theme_ids: ['tariffs'], taxonomy_version: '0.1.0-review' };
  const rows = [{ ...original, ...tags }, { ...original, id: 'b'.repeat(16), related_sectors: [], related_themes: [] },
    { ...original, ...tags, id: 'c'.repeat(16), source: '개미지티피', category: '정책' }];
  const env = { DATA_R2: { get: async key => key === 'news/stocks/us/MACROFEED.json'
    ? { json: async () => ({ ok: true, items: rows }) } : null } };
  const data = await (await getMacroNews({ env })).json();
  const wire = data.items.find(row => row.id === 'macro:' + original.id);
  assert.equal(wire.title, original.title);
  assert.equal(wire.keyword, original.headline_keyword);
  assert.deepEqual(wire.issues, [original.headline_keyword]);
  for (const [field, value] of Object.entries(tags)) assert.deepEqual(wire[field], value);
  for (const row of data.items.filter(row => row.id !== wire.id)) {
    assert.equal(row.related_sectors, undefined);
    assert.equal(row.related_themes, undefined);
  }
  const context = { window: {} };
  runInNewContext(readFileSync(new URL('../frontend/widgets/news/us-macro-news.js', import.meta.url), 'utf8'), context);
  const shaped = context.window.GaemiGTPUsMacroNews.shape(wire);
  assert.deepEqual(Array.from(shaped.related_sectors), tags.related_sectors);
  assert.deepEqual(Array.from(shaped.related_themes), tags.related_themes);
  assert.equal(shaped.industries.length, 0);
});

test('Alpaca own news preserves normalized taxonomy, other own-news routes stay unchanged', async () => {
  const tags = { related_sectors: ['반도체'], related_sector_ids: ['semiconductor'],
    related_themes: ['DRAM'], related_theme_ids: ['dram'], taxonomy_version: '0.1.0-review' };
  const base = { source: '개미지티피', category: '제품', title: '마이크론, 메모리 생산 확대',
    summary: '마이크론은 생산을 확대한다.\n\n신규 메모리를 생산할 계획이다.',
    keyword: '메모리 생산 확대', issues: ['메모리 생산 확대'], tickers: ['MU'],
    published_at: new Date(now - 30_000).toISOString(), url: '' };
  const rows = [{ ...base, ...tags, id: 'a'.repeat(16), article_format: 'ai_body' },
    { ...base, id: 'b'.repeat(16), article_format: 'ai_body' }];
  const own = { ...base, ...tags, id: 'c'.repeat(16) };
  const env = { DATA_R2: { get: async key => key.endsWith('/MACROFEED.json')
    ? { json: async () => ({ ok: true, items: [] }) } : key.endsWith('/ALPACAOWN.json')
      ? { json: async () => ({ ok: true, publication_enabled: true, items: rows }) }
      : key.endsWith('/OWNNEWS.json') ? { json: async () => ({ ok: true, items: [own] }) } : null } };
  const data = await (await getMacroNews({ env })).json();
  const article = data.items.find(row => row.id === 'macro:' + rows[0].id);
  assert.equal(article.title, base.title);
  assert.equal(article.body, base.summary);
  assert.equal(article.keyword, base.keyword);
  for (const [key,value] of Object.entries(tags)) assert.deepEqual(article[key],value);
  for (const row of data.items.filter(row => row.id !== article.id)) {
    assert.equal(row.related_sectors,undefined);
    assert.equal(row.related_themes,undefined);
  }
  const context = { window: {} };
  runInNewContext(readFileSync(new URL('../frontend/widgets/news/us-macro-news.js', import.meta.url), 'utf8'), context);
  const shaped=context.window.GaemiGTPUsMacroNews.shape(article);
  assert.deepEqual(Array.from(shaped.related_sectors),tags.related_sectors);
  assert.deepEqual(Array.from(shaped.related_themes),tags.related_themes);
  assert.equal(shaped.industries.length,0);
  assert.equal(shaped.ai.alpaca,true);
});

test('own analyst and earnings news take sector and themes from the per-ticker table', async () => {
  const base = { source: '개미지티피', url: '', published_at: new Date(now - 30_000).toISOString() };
  const rows = [
    { ...base, id: 'a'.repeat(16), category: '투자의견', title: '니덤 증권사가 마이크론의 목표주가를 올렸다.',
      tickers: ['MU'], keyword: '목표가 상향', issues: ['목표주가 10% 상향'] },
    { ...base, id: 'b'.repeat(16), category: '실적', title: '오라클 실적 발표', tickers: ['ORCL'], keyword: '실적 발표',
      related_sectors: ['가짜'], related_themes: ['가짜'] },
    { ...base, id: 'c'.repeat(16), category: '투자의견', title: '미등록 소형주 목표주가', tickers: ['ZZZZ'], keyword: '목표가 하향' },
    { ...base, id: 'd'.repeat(16), category: '투자의견', title: '텍사스 인스트루먼트 목표주가', tickers: ['TXN'], keyword: '목표가 상향' },
    { ...base, id: 'e'.repeat(16), category: '정책', title: '자체 정책 기사', tickers: ['MU'] },
  ];
  const env = { DATA_R2: { get: async key => key.endsWith('/OWNNEWS.json')
    ? { json: async () => ({ ok: true, items: rows }) } : null } };
  const data = await (await getMacroNews({ env })).json();
  const byId = id => data.items.find(row => row.id === 'macro:' + id.repeat(16));
  const mu = byId('a');
  assert.deepEqual(mu.related_sectors, ['반도체']);
  assert.deepEqual(mu.related_sector_ids, ['semiconductor']);
  assert.deepEqual(mu.related_themes, ['HBM', 'DRAM', 'NAND·플래시']);
  assert.deepEqual(mu.related_theme_ids, ['hbm', 'dram', 'nand']);
  assert.equal(mu.taxonomy_version, '0.1.0-review');
  assert.deepEqual(byId('b').related_sectors, ['AI·소프트웨어'], 'the table wins over labels written in the row');
  assert.equal(byId('c').related_sectors, undefined, 'a ticker outside the table stays unlabelled');
  assert.deepEqual(byId('d').related_sectors, ['반도체']);
  assert.equal(byId('d').related_themes, undefined, 'no theme in the table means no theme field');
  assert.equal(byId('e').related_sectors, undefined, 'other own-news categories are unchanged');
  const context = { window: {} };
  runInNewContext(readFileSync(new URL('../frontend/widgets/news/us-macro-news.js', import.meta.url), 'utf8'), context);
  const shaped = context.window.GaemiGTPUsMacroNews.shape(mu);
  assert.deepEqual(Array.from(shaped.related_sectors), ['반도체']);
  assert.deepEqual(Array.from(shaped.related_themes), ['HBM', 'DRAM', 'NAND·플래시']);
  assert.equal(context.window.GaemiGTPUsMacroNews.shape({ ...byId('e'), related_sectors: ['반도체'] }).related_sectors, undefined);
});

test('confirmed US sector analysis reaches news as one exact sector, separate title and keyword',async t=>{
 const fixed=Date.parse('2026-12-29T22:20:00Z');t.mock.method(Date,'now',()=>fixed);
 const record={status:'confirmed',market:'us',session_date:'2026-12-29',sector_code:'CIBR',sector_name:'사이버보안',rank:1,change_pct:1.98,
   title:'구글 코드 유출 공개에 보안업종 강세',keyword:'제미나이 코드 유출에 보안주 상승',
   lines:['구글이 AI 모델 코드 유출 사실을 밝혔다.','보안 수요 기대감에 업종이 상승했다.','기업 보안 투자 확대 기대도 상승 배경으로 거론됐다.'],published_at:'2026-12-29T22:10:00Z',
   sources:[{title:'공식 발표',url:'https://blog.google/test'},{title:'시장 기사',url:'https://www.benzinga.com/test'}]};
 const payload={ok:true,version:1,publication_enabled:true,items:[record,record,{...record,sector_code:'SOXX'},{...record,keyword:'단순 키워드'},{...record,session_date:'2026-12-28'}]};
 const env={DATA_R2:{get:async key=>key==='news/stocks/us/SECTOR_WHY_UP.json'?{size:1000,json:async()=>payload}:key==='news/stocks/us/MACROFEED.json'?{json:async()=>({ok:true,items:[]})}:null}};
 const direct=await readUsSectorWhyUp(env,fixed);assert.equal(direct.length,1);
 const weak={...record,sector_code:'SOXX',sector_name:'반도체',change_pct:-2.1,rank:1,title:'반도체 수요 둔화로 약세',keyword:'반도체 수요 둔화로 하락'};
 payload.items.push(weak,{...weak,keyword:'반도체 수요 둔화로 상승'});
 const both=await readUsSectorWhyUp(env,fixed);
 assert.equal(both.length,2);assert.equal(both.find(r=>r.sector_code==='SOXX').category,'왜 하락했어?');
 const data=await (await getMacroNews({env})).json();
 const item=data.items.find(x=>x.article_format==='us_sector_why_up');assert.ok(item);
 assert.equal(item.main_category,'업종');assert.equal(item.category,'왜 올랐어?');assert.equal(item.keyword,record.keyword);
 assert.equal(item.title,record.title);assert.deepEqual(item.industries,['사이버보안']);assert.deepEqual(item.tickers,[]);
 assert.equal(item.session_date,record.session_date);assert.deepEqual(item.source_articles,record.sources);
 const window={};runInNewContext(readFileSync(new URL('../frontend/widgets/news/us-macro-news.js',import.meta.url),'utf8'),{window});
 const shaped=window.GaemiGTPUsMacroNews.shape(item);
 assert.equal(shaped.main_category,'업종');assert.equal(shaped.sector_code,'CIBR');assert.equal(shaped.session_date,record.session_date);
 assert.equal(shaped.body,record.lines.join('\n\n'));assert.equal(shaped.keyword,record.keyword);
 assert.equal((await readUsSectorWhyUp({DATA_R2:{get:async()=>({json:async()=>({...payload,publication_enabled:false})})}},fixed)).length,0);
});

test('domestic sector analysis is published without crossing markets or duplicating slots',async t=>{
 const fixed=Date.parse('2026-12-30T03:20:00Z');t.mock.method(Date,'now',()=>fixed);
 const record={status:'confirmed',market:'kr',session_date:'2026-12-30',slot:'12',sector_code:'305720',sector_name:'2차전지',rank:1,change_pct:2.1,
 title:'전기차 수요 회복 기대에 2차전지 강세',keyword:'전기차 수요 회복에 상승',
 lines:['수요 회복 기대가 2차전지 업종에 반영됐다.','관련 공급사들의 실적 개선 기대가 확산됐다.','배터리 분야 신규 수요 전망이 개선됐다.'],published_at:'2026-12-30T03:10:00Z',
 sources:[{title:'산업 기사',url:'https://a.example/news'},{title:'증시 기사',url:'https://b.example/news'}]};
 const payload={ok:true,version:1,publication_enabled:true,items:[record,record,{...record,sector_code:'091160'},{...record,market:'us'},{...record,session_date:'2026-12-29'}]};
 const env={DATA_R2:{get:async key=>key==='news/stocks/kr/SECTOR_WHY_UP.json'?{size:1000,json:async()=>payload}:key==='news/stocks/us/MACROFEED.json'?{json:async()=>({ok:true,items:[]})}:null}};
 const data=await (await getMacroNews({env})).json();
 const rows=data.items.filter(x=>x.article_format==='kr_sector_why_up');
 assert.equal(rows.length,1);const item=rows[0];assert.equal(item.market,'kr');assert.equal(item.main_category,'업종');assert.equal(item.category,'왜 올랐어?');assert.deepEqual(item.tickers,[]);assert.equal(item.keyword,record.keyword);assert.equal(item.sector_name,'2차전지');
 const window={};runInNewContext(readFileSync(new URL('../frontend/widgets/news/us-macro-news.js',import.meta.url),'utf8'),{window});
 const shaped=window.GaemiGTPUsMacroNews.shape(item);assert.equal(shaped.market,'kr');assert.equal(shaped.sector_code,'305720');assert.equal(shaped.body,record.lines.join('\n\n'));
});

test('weak sector feed preserves exact sector and downward subcategory across markets',async t=>{
 const fixed=Date.parse('2026-12-30T03:20:00Z');t.mock.method(Date,'now',()=>fixed);
 const record={status:'confirmed',market:'kr',session_date:'2026-12-30',slot:'12',sector_code:'305720',sector_name:'2차전지',rank:1,change_pct:-2.1,title:'수요 둔화로 업종 약세',keyword:'전기차 수요 둔화로 하락',lines:['수요 둔화가 주가에 반영됐다.'],published_at:'2026-12-30T03:10:00Z',sources:[{title:'산업 기사',url:'https://a.example/news'},{title:'증시 기사',url:'https://b.example/news'}]};
 const payload={ok:true,version:1,publication_enabled:true,items:[record,{...record,keyword:'전기차 수요 회복에 상승'}]};
 const env={DATA_R2:{get:async key=>key==='news/stocks/kr/SECTOR_WHY_UP.json'?{size:1000,json:async()=>payload}:key==='news/stocks/us/MACROFEED.json'?{json:async()=>({ok:true,items:[]})}:null}};
 const data=await (await getMacroNews({env})).json();
 const rows=data.items.filter(x=>x.article_format==='kr_sector_why_down');assert.equal(rows.length,1);
 const item=rows[0];assert.equal(item.category,'왜 하락했어?');assert.equal(item.sector_code,'305720');assert.deepEqual(item.tickers,[]);
 const window={};runInNewContext(readFileSync(new URL('../frontend/widgets/news/us-macro-news.js',import.meta.url),'utf8'),{window});
 const shaped=window.GaemiGTPUsMacroNews.shape(item);assert.equal(shaped.market,'kr');assert.equal(shaped.sector_name,'2차전지');assert.equal(shaped.category,'왜 하락했어?');
});

test('Alpaca shared middle classifications retain independent stock main category', async () => {
  const base={source:'개미지티피',summary:'실제 기사 본문이다.',keyword:'핵심 사실',issues:['핵심 사실'],published_at:new Date(now-30000).toISOString(),article_format:'ai_body'};
  const rows=[{...base,id:'1'.repeat(16),title:'미 정부, 정제동 수입 관세 부과',body:'미국 정부는 정제동 수입 관세를 부과했다.',category:'원자재',main_category:'종목',tickers:[]},{...base,id:'2'.repeat(16),title:'ARK 팔란티어 지분 매도',category:'수급',tickers:['PLTR']}];
  const env={DATA_R2:{get:async key=>key.endsWith('/MACROFEED.json')?{json:async()=>({ok:true,items:[]})}:key.endsWith('/ALPACAOWN.json')?{json:async()=>({ok:true,publication_enabled:true,items:rows})}:null}};
  const data=await (await getMacroNews({env})).json();
  const policy=data.items.find(row=>row.id==='macro:'+rows[0].id);
  assert.equal(policy.category,'원자재');assert.equal(policy.main_category,'종목');assert.deepEqual(policy.tickers,[]);
  assert.deepEqual(policy.markets,['구리']);assert.equal(policy.market_relation,'commodity');
  const trade=data.items.find(row=>row.id==='macro:'+rows[1].id);
  assert.equal(trade.category,'수급');assert.deepEqual(trade.tickers,['PLTR']);
});

test('semiconductor market relations follow article industry, not stock tags',()=>{const b={source:'개미지티피',markets:[],related_themes:['반도체']};assert.deepEqual(withRelatedIndustryMarket({...b,main_category:'종목',category:'정책'}).markets,['필라델피아 반도체']);assert.deepEqual(withRelatedIndustryMarket({...b,main_category:'업종',market:'us'}).markets,['필라델피아 반도체']);assert.deepEqual(withRelatedIndustryMarket({...b,main_category:'종목',category:'재무'}).markets,[]);assert.deepEqual(withRelatedIndustryMarket({...b,main_category:'업종',market:'kr'}).markets,[]);});

test('BeInCrypto whole-provider news preserves classified market and original link even without keyword',async()=>{
 const at=new Date(Date.now()-13*3600000).toISOString(),published_at=new Date().toISOString();
 const record={id:'9'.repeat(16),source:'개미지티피',provider:'BeInCrypto',publication_enabled:true,main_category:'시장',category:'국제',article_format:'ai_body',title:'국제 시장 기사',body:'검증된 원문을 기반으로 작성한 내용.',summary:'검증된 원문을 기반으로 작성한 내용.',source_published_at:at,published_at,ai_analyzed_at:published_at,url:'https://kr.tradingview.com/news/beincrypto:abc:0/',tickers:[],markets:['비트코인'],keyword:'',issues:[]};
 const env={DATA_R2:{get:async key=>key.endsWith('/BICOWN.json')?{json:async()=>({ok:true,provider:'BeInCrypto',publication_enabled:true,items:[record,{...record,id:'8'.repeat(16),source_published_at:new Date(Date.now()-25*3600000).toISOString()}]})}:key.endsWith('/MACROFEED.json')?{json:async()=>({ok:true,items:[]})}:null}};
 const body=await (await getMacroNews({env})).json();const a=body.items.filter(x=>x.provider==='BeInCrypto');assert.equal(a.length,1);assert.equal(a[0].main_category,'시장');assert.equal(a[0].url,record.url);assert.deepEqual(a[0].markets,['비트코인']);assert.deepEqual(a[0].issues,[]);
});

test('copper market widget links require commodity subject in the title and body, not stock taxonomy',()=>{
 const base={source:'개미지티피',main_category:'종목',category:'원자재',article_format:'ai_body',markets:[],title:'미 정부, 정제동 수입 관세 15% 부과',body:'정제동 수입 비용이 상승할 것으로 예상된다.'};
 assert.deepEqual(withRelatedIndustryMarket(base).markets,['구리']);
 assert.equal(withRelatedIndustryMarket(base).main_category,'종목');
 assert.deepEqual(withRelatedIndustryMarket({...base,title:'구리 광산 기업 실적 발표'}).markets,[]);
 assert.deepEqual(withRelatedIndustryMarket({...base,body:'관련 원문 본문 없음'}).markets,[]);
 assert.deepEqual(withRelatedIndustryMarket({...base,category:'실적'}).markets,[]);
 assert.deepEqual(withRelatedIndustryMarket({...base,market:'kr'}).markets,[]);
});

test('explicit US/Fed policy-rate article attaches to Treasury widgets, not unrelated foreign-rate news',()=>{
 const base={source:'개미지티피',main_category:'시장',category:'금리',article_format:'ai_body',markets:['달러'],title:'연준, 기준금리 동결 전망',body:'미국 연준은 기준금리 동결 가능성을 시사했다.'};
 const related=withRelatedIndustryMarket(base);assert.deepEqual(related.markets,['달러','미 국채']);
 assert.equal(related.market_relation,'rate');assert.equal(related.title,base.title);assert.equal(related.body,base.body);
 assert.deepEqual(withRelatedIndustryMarket({...base,title:'영국 기준금리 인상, 연준 상황도 주목'}).markets,['달러']);
 assert.deepEqual(withRelatedIndustryMarket({...base,title:'연준, 일본 기준금리 인상 영향 평가'}).markets,['달러']);
 assert.deepEqual(withRelatedIndustryMarket({...base,title:'연준 발언에 시장 긴장'}).markets,['달러']);
 assert.deepEqual(withRelatedIndustryMarket({...base,body:'일본은행 기준금리 인상 가능성'}).markets,['달러']);
 assert.deepEqual(withRelatedIndustryMarket({...base,category:'경영'}).markets,['달러']);
});
