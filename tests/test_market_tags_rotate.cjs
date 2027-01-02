// Market cards: display the saved own-news issue on the markets saved with that news.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { JSDOM } = require('jsdom');
const read = file => fs.readFileSync(path.join(__dirname, '..', file), 'utf8');

test('saved issues are mapped by saved related markets and still rotate one at a time', async () => {
  const cardIds = ['us-10y', 'us-2y', 'dollar-index', 'usdkrw', 'wti', 'sox',
    'btc-usd', 'btc-krw', 'qqq', 'spy', 'dia', 'gold'];
  const cards = cardIds.map(id =>
    '<div class="central-widget-card--kospi" data-central-widget-id="' + id + '"></div>').join('');
  const dom = new JSDOM('<!doctype html><body>' + cards + '</body>', { runScripts: 'outside-only' });
  const w = dom.window;
  let now = Date.parse('2026-12-05T14:00:00Z');
  w.Date.now = () => now;
  const ticks = [];
  w.setInterval = fn => { ticks.push(fn); };
  const rows = [
    { source: '개미지티피', category: '지표', keyword: '비농업 고용 예상 상회',
      issues: ['비농업 고용 12만 예상 상회'], markets: ['미 국채'], published_at: '2026-12-05T13:30:00Z' },
    { source: '개미지티피', category: '지표', keyword: '신규 실업수당 청구 예상 하회',
      issues: ['신규 실업수당 청구 18만 예상 하회'], markets: ['미 국채'], published_at: '2026-12-05T13:00:00Z' },
    { source: '개미지티피', category: '지표', keyword: '상품수지 발표',
      issues: ['상품수지 -1,300억 달러'], markets: ['달러'], published_at: '2026-12-05T12:50:00Z' },
    { source: '개미지티피', category: '지표', keyword: '원유재고 발표',
      issues: ['원유 재고 320만 배럴'], markets: ['WTI 유가'], published_at: '2026-12-05T12:40:00Z' },
    { source: '개미지티피', category: '지표', keyword: '반도체 지표',
      issues: ['반도체 지수 발표'], markets: ['필라델피아 반도체'], published_at: '2026-12-05T12:30:00Z' },
    { source: '개미지티피', category: '지표', keyword: '가상자산 지표',
      issues: ['비트코인 관련 지표'], markets: ['비트코인'], published_at: '2026-12-05T12:20:00Z' },
    { source: '개미지티피', category: '지표', keyword: '물가 지표',
      issues: ['물가 지표 발표'], markets: ['S&P500'], published_at: '2026-12-05T12:10:00Z' },
    { source: '개미지티피', category: '지표', keyword: '나스닥 지표',
      issues: ['나스닥 지표 발표'], markets: ['나스닥100'], published_at: '2026-12-05T12:00:00Z' },
    { source: '개미지티피', category: '지표', keyword: '다우 지표',
      issues: ['다우 지표 발표'], markets: ['다우'], published_at: '2026-12-05T11:50:00Z' },
    { source: '개미지티피', category: '지표', keyword: '금 지표',
      issues: ['금 지표 발표'], markets: ['금'], published_at: '2026-12-05T11:40:00Z' },
    { source: '개미지티피', category: '지표', keyword: '키워드만 있는 뉴스',
      issues: ['키워드 추측으로 표시되면 안 됨'], markets: [], published_at: '2026-12-05T11:30:00Z' },
    { source: 'FinancialJuice', category: '지표', keyword: '외부 속보',
      issues: ['외부 뉴스는 제외'], markets: ['나스닥100'], published_at: '2026-12-05T11:20:00Z' }
  ];
  w.GaemiGTPUsMacroNews = { load: async () => rows, rows: () => rows };
  w.fetch = async () => ({ ok: true, json: async () => ({ ok: true, items: [] }) });
  w.eval(read('frontend/widgets/news/us-news-ai.js'));
  w.eval(read('frontend/widgets/market-tags/market-tags.js'));

  const byCard = w.GaemiGTPMarketTags.tagsByCard(rows, now);
  const treasuryTags = JSON.stringify(byCard['us-10y'].map(entry => entry.tag));
  assert.equal(treasuryTags, JSON.stringify(['비농업 고용 12만 예상 상회', '신규 실업수당 청구 18만 예상 하회']));
  assert.equal(JSON.stringify(byCard['us-2y'].map(entry => entry.tag)), treasuryTags);
  assert.equal(byCard['dollar-index'][0].tag, '상품수지 -1,300억 달러');
  assert.equal(byCard.usdkrw[0].tag, '상품수지 -1,300억 달러');
  assert.equal(byCard.wti[0].tag, '원유 재고 320만 배럴');
  assert.equal(byCard.sox[0].tag, '반도체 지수 발표');
  assert.equal(byCard['btc-usd'][0].tag, '비트코인 관련 지표');
  assert.equal(byCard['btc-krw'][0].tag, '비트코인 관련 지표');
  assert.equal(byCard.spy[0].tag, '물가 지표 발표');
  assert.equal(byCard.qqq[0].tag, '나스닥 지표 발표');
  assert.equal(byCard.dia[0].tag, '다우 지표 발표');
  assert.equal(byCard.gold[0].tag, '금 지표 발표');
  assert.ok(!Object.values(byCard).flat().some(entry => entry.tag === '키워드 추측으로 표시되면 안 됨'),
    'keyword-only news must not be guessed onto a market');
  assert.ok(!Object.values(byCard).flat().some(entry => entry.tag === '외부 뉴스는 제외'));

  await w.GaemiGTPMarketTags.refresh();
  const line = w.document.querySelector('[data-market-tags]');
  const first = line.textContent;
  assert.ok([
    '비농업 고용 12만 예상 상회 30분 전',
    '신규 실업수당 청구 18만 예상 하회 1시간 전'
  ].includes(first), first);
  assert.ok(!first.includes('·'), 'one tag at a time');
  now += 5000;
  ticks.forEach(fn => fn());
  assert.notEqual(line.textContent, first);
  const issue = line.querySelector('.ai-stock-keyword-text').textContent;
  const age = line.querySelector('.ai-stock-keyword-age').textContent;
  assert.equal(age, issue === '비농업 고용 12만 예상 상회' ? '30분 전' : '1시간 전',
    'issue and age rotate as one pair');
  dom.window.close();
});


test('index cards display two grounded causes as a single market headline', () => {
  const dom = new JSDOM('', { runScripts: 'outside-only' });
  const w = dom.window;
  const now = Date.now();
  w.eval(read('frontend/widgets/market-tags/market-tags.js'));
  const headline = 'AI 자금난·금리 인상 우려로 하락';
  const rows = ['nasdaq', 'sp500', 'dow', 'sox'].map(asset => ({
    asset, status: 'ok', generated_at: new Date(now).toISOString(),
    keywords: ['AI 자금난', '금리 인상 우려'], headline
  }));
  const cards = w.GaemiGTPMarketTags.aiTagsByCard(rows, now);
  for (const id of ['qqq', 'spy', 'dia', 'sox']) {
    assert.deepEqual(Array.from(cards[id], entry => entry.tag), [headline]);
  }
  dom.window.close();
});

test('QQQ rotates its linked reason and every fresh indicator on the same line', async () => {
  const dom = new JSDOM('<div class="central-widget-card--kospi" data-central-widget-id="qqq">' +
    '<a data-qqq-reason href="https://example.com/reason">별도 상승 사유</a></div>',
  { runScripts: 'outside-only' });
  const w = dom.window;
  const start = Date.parse('2026-12-11T19:00:00Z');
  let now = start;
  w.Date.now = () => now;
  const ticks = [];
  w.setInterval = (fn, ms) => { if (ms === 5000) ticks.push(fn); };
  const labels = ['재정수지 예상 상회', '물가 예상 부합', '고용 예상 상회'];
  const rows = labels.map((keyword, index) => ({
    source: '개미지티피', category: '지표', keyword, markets: ['나스닥100'],
    published_at: new Date(start - (index + 1) * 60000).toISOString()
  }));
  rows.push({ ...rows[0], keyword: '만료 지표', published_at: new Date(start - 86460000).toISOString() });
  w.document.querySelector('[data-qqq-reason]').dataset.publishedAt = new Date(start - 240000).toISOString();
  w.GaemiGTPUsMacroNews = { load: async () => rows };
  w.fetch = async () => ({ ok: true, json: async () => ({ ok: true, items: [] }) });
  w.eval(read('frontend/widgets/news/us-news-ai.js'));
  w.eval(read('frontend/widgets/market-tags/market-tags.js'));

  await w.GaemiGTPMarketTags.refresh();
  const line = w.document.querySelector('[data-market-tags="rotating"]');
  assert.ok(line);
  const seen = new Set();
  for (let i = 0; i < 4; i++) {
    const keyword = line.querySelector('.ai-stock-keyword-text');
    seen.add(keyword.textContent);
    if (keyword.textContent === '별도 상승 사유') {
      assert.equal(keyword.getAttribute('href'), 'https://example.com/reason');
    }
    now += 5000;
    ticks.forEach(fn => fn());
  }
  assert.deepEqual(seen, new Set([...labels, '별도 상승 사유']));
  dom.window.close();
});

test('remarks: only Trump and Fed speakers from the 외신 정책 / 연준 rows, between 지표 and 마감시황', async () => {
  const cardIds = ['qqq', 'spy', 'dia', 'us-10y', 'us-2y', 'dollar-index', 'usdkrw', 'gold'];
  const cards = cardIds.map(id =>
    '<div class="central-widget-card--kospi" data-central-widget-id="' + id + '"></div>').join('');
  const dom = new JSDOM('<!doctype html><body>' + cards + '</body>', { runScripts: 'outside-only' });
  const w = dom.window;
  const now = Date.parse('2026-12-16T03:00:00Z');
  w.Date.now = () => now;
  w.setInterval = () => {};
  const wire = (title_en, rule_category, keyword, minutesAgo) => ({
    source: 'FinancialJuice', category: '속보', rule_category, title_en, keyword, issues: [keyword],
    markets: [], published_at: new Date(now - minutesAgo * 60000).toISOString()
  });
  const rows = [
    wire("Fed's Waller: Further rate cuts may not be needed", '연준', '월러 이사, 추가 금리인하 불필요', 5),
    wire('Trump: Will raise tariffs on chips next month', '정책', '트럼프, 다음 달 반도체 관세 인상', 10),
    wire('Fed Chair Powell: Inflation remains elevated', '연준', '파월 의장, 물가 여전히 높아', 20),
    wire('US Treasury 10-year yield rises to 4.5%', '채권', '미 10년물 금리 4.5% 상승', 6),
    wire('Senate passes funding bill', '정책', '상원 예산안 통과', 7),
    wire("RBI's Malhotra: rate cut possible", '연준', '인도 중앙은행 금리인하 시사', 8),
    wire("India's Modi: G20 agrees on trade", '정책', 'G20 무역 합의', 9),
    wire('Fed Chair Powell Speech', '연준', '파월 연설', 11),
    wire("Fed's Daly: Old remark", '연준', '데일리 오래된 발언', 25 * 60),
    { source: '개미지티피', category: '지표', keyword: 'CPI 예상 상회', issues: ['CPI 예상 상회'],
      markets: ['나스닥100'], published_at: new Date(now - 30 * 60000).toISOString() }
  ];
  w.GaemiGTPUsMacroNews = { load: async () => rows };
  w.fetch = async () => ({ ok: true, json: async () => ({ ok: true, items: [{
    asset: 'nasdaq', status: 'ok', generated_at: new Date(now - 3600000).toISOString(), keywords: ['매파 발언에 하락'] }] }) });
  w.eval(read('frontend/widgets/market-tags/market-tags.js'));

  const byCard = JSON.parse(JSON.stringify(w.GaemiGTPMarketTags.remarksByCard(rows, now)));
  assert.deepEqual(byCard.qqq.map(e => e.tag), ['월러 이사, 추가 금리인하 불필요', '트럼프, 다음 달 반도체 관세 인상', '파월 의장, 물가 여전히 높아']);
  assert.deepEqual(byCard.dia.map(e => e.tag), byCard.qqq.map(e => e.tag));
  assert.deepEqual(byCard['us-10y'].map(e => e.tag), ['월러 이사, 추가 금리인하 불필요', '파월 의장, 물가 여전히 높아']);
  assert.deepEqual(byCard.usdkrw.map(e => e.tag), byCard['us-10y'].map(e => e.tag));
  assert.equal(byCard.gold, undefined);

  await w.GaemiGTPMarketTags.refresh();
  const line = w.document.querySelector('[data-central-widget-id="qqq"] .central-widget-card__market-tags');
  assert.ok(line);
  assert.equal(line.textContent,
    ['CPI 예상 상회', '월러 이사, 추가 금리인하 불필요', '트럼프, 다음 달 반도체 관세 인상', '파월 의장, 물가 여전히 높아', '매파 발언에 하락'].join(' · '));
  dom.window.close();
});

test('KOSPI and KOSDAQ closing keywords use their own cards and existing market endpoint', async()=>{
 const dom = new JSDOM('<div class="central-widget-card--kospi" data-central-widget-id="night-futures"><strong data-night-futures-price>802.20</strong></div><div class="central-widget-card--kospi" data-central-widget-id="qqq"></div><div class="central-widget-card--kospi" data-central-widget-id="kospi-index"></div><div class="central-widget-card--kospi" data-central-widget-id="kosdaq-index"></div>', {runScripts:'outside-only'});
 const w=dom.window, now=Date.parse('2026-12-22T07:30:00Z');
 w.Date.now=()=>now; w.setInterval=()=>{};
 const requests=[];
 const headline='미국 대중국 반도체 수출통제 법안 통과로 반도체주 하락';
 w.GaemiGTPUsMacroNews={load:async()=>[]};
 w.fetch=async url=>{requests.push(url);return {ok:true,json:async()=>({ok:true,items:[
   {asset:'kospi',status:'ok',generated_at:'2026-12-22T07:10:10Z',headline,keywords:[headline]},
   {asset:'kosdaq',status:'ok',generated_at:'2026-12-22T07:13:13Z',headline:'코스닥 관련 키워드',keywords:['코스닥 관련 키워드']},
   {asset:'nasdaq',status:'ok',generated_at:'2026-12-22T06:00:00Z',headline:'나스닥 뉴스',keywords:['나스닥 뉴스']}
 ]})}};
 w.eval(read('frontend/widgets/market-tags/market-tags.js'));
 await w.GaemiGTPMarketTags.refresh();
 const night=w.document.querySelector('[data-central-widget-id="night-futures"]');
 assert.equal(night.querySelector('[data-market-tags]').textContent,headline);
 assert.equal(night.querySelector('[data-night-futures-price]').textContent,'802.20');
 assert.equal(w.document.querySelector('[data-central-widget-id="kospi-index"] [data-market-tags]').textContent,headline);
 assert.equal(w.document.querySelector('[data-central-widget-id="kosdaq-index"] [data-market-tags]').textContent,'코스닥 관련 키워드');
 assert.equal(w.document.querySelector('[data-central-widget-id="qqq"] [data-market-tags]').textContent,'나스닥 뉴스');
 assert.ok(requests.every(url=>url==='/news/ai/us/market?include=kr'));
 const stale=w.GaemiGTPMarketTags.aiTagsByCard([{asset:'kospi',status:'ok',generated_at:new Date(now-86400001).toISOString(),headline}],now);
 assert.equal(stale['night-futures'],undefined);
 dom.window.close();
});


test('broadcast market cards keep the newest related issue fixed across all existing sources', async () => {
  const dom = new JSDOM('<html data-broadcast-market-layout><body>' +
    '<div class="central-widget-card--kospi" data-central-widget-id="qqq"><a data-qqq-reason href="https://example.com/reason">관련 시장 이유</a></div>' +
    '<div class="central-widget-card--kospi" data-central-widget-id="gold"></div>' +
    '</body></html>', {runScripts:'outside-only'});
  const w = dom.window;
  const start = Date.parse('2026-12-23T00:00:00Z');
  let now = start;
  w.Date.now = () => now;
  w.matchMedia = () => ({matches:true});
  const ticks = [];
  const frames = [];
  w.setInterval = (fn,ms) => { if(ms===5000) ticks.push(fn); };
  w.requestAnimationFrame = fn => { frames.push(fn); return frames.length; };
  Object.defineProperty(w.HTMLElement.prototype,'scrollWidth',{get(){return 500;}});
  Object.defineProperty(w.HTMLElement.prototype,'clientWidth',{get(){return 100;}});
  const row = (tag, minutes, markets=['나스닥100']) => ({
    source:'개미지티피', category:'지표', keyword:tag, issues:[tag], markets,
    published_at:new Date(start-minutes*60000).toISOString()
  });
  let rows = [row('이전 시장 소식',100),row('더 최근 지표',30),row('금 관련 오래된 이슈',1320,['금'])];
  w.document.querySelector('[data-qqq-reason]').dataset.publishedAt = new Date(start-40*60000).toISOString();
  w.GaemiGTPUsMacroNews = {load:async()=>rows,rows:()=>rows};
  w.fetch = async () => ({ok:true,json:async()=>({ok:true,items:[
    {asset:'nasdaq',status:'ok',generated_at:new Date(start-10*60000).toISOString(),headline:'최신 마감시황'},
    {asset:'gold',status:'ok',generated_at:new Date(start-1330*60000).toISOString(),headline:'이전 금 시황'}
  ]})});
  w.eval(read('frontend/widgets/news/us-news-ai.js'));
  w.eval(read('frontend/widgets/market-tags/market-tags.js'));
  await w.GaemiGTPMarketTags.refresh();
  const qqq = w.document.querySelector('[data-central-widget-id="qqq"] [data-market-tags]');
  const gold = w.document.querySelector('[data-central-widget-id="gold"] [data-market-tags]');
  const keyword = node => node.querySelector('.ai-stock-keyword-text').textContent;
  const age = node => node.querySelector('.ai-stock-keyword-age').textContent;
  assert.equal(qqq.dataset.marketTags,'latest');
  assert.equal(keyword(qqq),'최신 마감시황');
  assert.equal(age(qqq),'10분 전');
  assert.equal(keyword(gold),'금 관련 오래된 이슈');
  assert.equal(age(gold),'22시간 전');
  for(let i=0;i<8;i++){
    now+=5000;
    ticks.forEach(fn=>fn());
    while(frames.length) frames.shift()();
    assert.equal(keyword(qqq),'최신 마감시황');
    assert.equal(keyword(gold),'금 관련 오래된 이슈');
    assert.equal(qqq.querySelectorAll('.is-marquee,.is-marquee-inner').length,0);
    assert.equal(gold.querySelectorAll('.is-marquee,.is-marquee-inner').length,0);
  }
  rows = [...rows,row('새로 나온 지표',1)];
  w.dispatchEvent(new w.CustomEvent('gaemi:us-news-ai'));
  assert.equal(keyword(qqq),'새로 나온 지표');
  assert.equal(age(qqq),'1분 전');
  w.document.querySelector('[data-qqq-reason]').dataset.publishedAt = new Date(now-1000).toISOString();
  ticks.forEach(fn=>fn());
  assert.equal(keyword(qqq),'관련 시장 이유');
  assert.equal(qqq.querySelector('a').getAttribute('href'),'https://example.com/reason');
  // News-site behavior is checked by the rotation tests above, with no broadcast marker.
  dom.window.close();
});


test('only the optional US broadcast board shows three fresh, deduplicated news rows with relative ages',async()=>{
  const dom=new JSDOM('<html data-broadcast-market-layout><body><section class="industry-sector-us-board"><div class="central-widget-card--kospi" data-central-widget-id="nasdaq-futures"><a data-qqq-reason href="https://example.com/reason" data-published-at="2026-12-24T20:10:00Z">최신 트럼프 발언</a></div><div class="central-widget-card--kospi" data-central-widget-id="btc-usd"></div></section><div class="central-widget-card--kospi" data-central-widget-id="qqq"></div><div class="central-widget-card--kospi" data-central-widget-id="spy"></div></body></html>',{runScripts:'outside-only'});
  const w=dom.window;let now=Date.parse('2026-12-24T21:00:00Z');w.Date.now=()=>now;w.setInterval=()=>0;
  const rows=[['CPI 발표','2026-12-24T20:40:00Z'],['고용 지표','2026-12-24T20:25:00Z'],['Latest old','2026-12-24T14:40:00Z'],['CPI 발표','2026-12-24T19:40:00Z'],['만료','2026-12-23T20:00:00Z'],['미래','2026-12-24T21:10:00Z']].map(([tag,at])=>({source:'개미지티피',category:'지표',keyword:tag,issues:[tag],markets:['나스닥100','S&P500'],published_at:at}));
  w.GaemiGTPUsMacroNews={load:async()=>rows,rows:()=>rows};
  w.fetch=async()=>({ok:true,json:async()=>({ok:true,items:[{asset:'nasdaq',status:'ok',generated_at:'2026-12-24T20:50:00Z',headline:'장 마감 시황'},{asset:'btc',status:'ok',generated_at:'2026-12-24T14:40:00Z',headline:'비트코인 시황'}]})});
  w.eval(read('frontend/widgets/news/us-news-ai.js'));w.eval(read('frontend/widgets/market-tags/market-tags.js'));
  await w.GaemiGTPMarketTags.refresh();
  const doc=w.document,card=doc.querySelector('[data-central-widget-id="nasdaq-futures"]'),q=card.querySelector('[data-market-tags="board-three"]');
  assert.deepEqual([...q.querySelectorAll('.us-board-news-title')].map(x=>x.textContent),['장 마감 시황','CPI 발표','고용 지표']);
  assert.deepEqual([...q.querySelectorAll('time')].map(x=>x.textContent),['10분전','20분전','35분전']);
  assert.equal(q.querySelector('time').dateTime,'2026-12-24T20:50:00Z');
  const firstRow=q.firstElementChild;now+=120000;w.GaemiGTPMarketTags.paint();
  assert.equal(q.firstElementChild,firstRow,'age update must not re-create the headline');
  assert.deepEqual([...q.querySelectorAll('time')].map(x=>x.textContent),['12분전','22분전','37분전']);
  assert.equal(q.dataset.boardNewsCount,'3');
  assert.equal(doc.querySelector('[data-central-widget-id="btc-usd"] .us-board-news-title').textContent,'비트코인 시황');
  assert.equal(doc.querySelector('[data-central-widget-id="btc-usd"] time'),null);
  assert.equal(doc.querySelectorAll('[data-central-widget-id="btc-usd"] .us-board-news-row').length,1);
  assert.equal(doc.querySelector('[data-central-widget-id="spy"] [data-market-tags]').dataset.marketTags,'latest');
  assert.equal(doc.querySelector('[data-central-widget-id="qqq"] [data-market-tags]').dataset.marketTags,'latest');
  w.GaemiGTPMarketTags.paint();assert.equal(card.querySelector('[data-market-tags]'),q,'stable when nothing changed');
  card.parentElement.classList.remove('industry-sector-us-board');w.GaemiGTPMarketTags.paint();
  assert.equal(card.querySelector('[data-market-tags]').dataset.marketTags,'latest');assert.equal(q.isConnected,false);
  assert.ok(doc.querySelector('[data-central-widget-id="btc-usd"] [data-market-tags]'),'BTC recovers its original news outside selected board');
  dom.window.close();
});

test('broadcast QQQ excludes Reuters, shows four central and three sidebar headlines, preserves quotes',async()=>{
 const dom=new JSDOM('<html data-broadcast-market-layout><body><div class="central-widget-dock__body" id="centralWidgetDockBody" data-center-manual><div class="central-widget-card--kospi" data-central-widget-id="qqq"><strong data-kospi-price>650.00</strong><span data-kospi-change>-1.25%</span></div><div class="central-widget-card--kospi" data-central-widget-id="btc-krw"></div><div class="central-widget-card--kospi" data-central-widget-id="btc-usd"></div></div><aside id="leftMarketSidebar"><div data-portable-widget-slot="left"><div class="central-widget-card--kospi" data-central-widget-id="dollar-index"></div></div></aside></body></html>',{runScripts:'outside-only'});
 const w=dom.window,now=Date.parse('2026-12-28T11:00:00Z');w.Date.now=()=>now;w.setInterval=()=>0;let feedCalls=0;const requests=[];
 const row=(tag,minutes,fields={})=>({source:'개미지티피',category:'정책',main_category:'시장',provider:'Reuters',keyword:tag,issues:[tag],markets:['나스닥100'],published_at:new Date(now-minutes*60000).toISOString(),url:'https://example.com/news',...fields});
 const rows=[row('나스닥 하락 원인',2),row('미국 금리 압박',5),row('나스닥 하락 원인',6),row('기업 개별 소식',1,{main_category:'종목'}),row('다른 시장',1,{markets:['금']}),row('어제 기사',1500),row('PCE 예상 상회',8,{category:'지표',provider:undefined}),row('연준 발언',12,{source:'FinancialJuice',provider:undefined,rule_category:'연준',title_en:'Fed Waller: rates'}),row('추가 오래된 뉴스',20),row('미국 고용 지표',6,{category:'지표',provider:undefined}),row('트럼프 발언',7,{source:'FinancialJuice',provider:undefined,rule_category:'정책',title_en:'Trump: policy'}),row('로이터 이전 금리 기사',1,{category:'금리',article_format:'reuters_two_sentence_summary'}),row('달러 지표',4,{category:'지표',provider:undefined,markets:['달러']})];
 w.GaemiGTPUsMacroNews={load:async()=>{feedCalls++;return rows;},rows:()=>rows};
 w.fetch=async url=>{requests.push(url);return {ok:true,json:async()=>({ok:true,items:[{asset:'nasdaq',status:'ok',generated_at:new Date(now-3*60000).toISOString(),headline:'정책 긴축으로 하락'}]})};};
 w.eval(read('frontend/widgets/market-tags/market-tags.js'));await w.GaemiGTPMarketTags.refresh();
 const d=w.document,line=d.querySelector('[data-central-widget-id="qqq"] [data-market-tags="nasdaq-list"]');
 assert.ok(line);assert.equal(line.dataset.boardNewsCount,'4');
 assert.deepEqual([...line.querySelectorAll('.us-board-news-title')].map(x=>x.textContent),['정책 긴축으로 하락','미국 고용 지표','트럼프 발언','PCE 예상 상회']);
 assert.deepEqual([...line.querySelectorAll('time')].map(x=>x.textContent),['3분전','6분전','7분전','8분전']);
 assert.equal(d.querySelector('[data-central-widget-id="qqq"] [data-kospi-change]').textContent,'-1.25%');
 assert.equal(d.querySelector('[data-central-widget-id="dollar-index"] [data-market-tags]').dataset.marketTags,'latest');
 assert.equal(feedCalls,1);assert.deepEqual(requests,['/news/ai/us/market']);
 const first=line.firstElementChild;w.GaemiGTPMarketTags.paint();assert.equal(line.firstElementChild,first);
 const qqq=d.querySelector('[data-central-widget-id="qqq"]');
 d.querySelector('#leftMarketSidebar [data-portable-widget-slot="left"]').append(qqq);
 w.GaemiGTPMarketTags.paint();
 assert.equal(qqq.querySelector('[data-market-tags]').dataset.boardNewsCount,'3');
 assert.deepEqual([...qqq.querySelectorAll('.us-board-news-title')].map(x=>x.textContent),['정책 긴축으로 하락','미국 고용 지표','트럼프 발언']);
 assert.equal(qqq.querySelector('[data-kospi-price]').textContent,'650.00');
 assert.equal(feedCalls,1);assert.deepEqual(requests,['/news/ai/us/market']);
 dom.window.close();
});


test('Bitcoin widgets retain explicit market articles and analyses independently of typed taxonomy search', async (t) => {
  const dom=new JSDOM('<!doctype html><body><div class="central-widget-card--kospi" data-central-widget-id="btc-usd"></div><div class="central-widget-card--kospi" data-central-widget-id="btc-krw"></div><div class="central-widget-card--kospi" data-central-widget-id="wti"></div></body>',{runScripts:'outside-only'});
  const w=dom.window; t.after(()=>w.close());
  const now=Date.parse('2026-12-29T06:40:00+09:00');w.Date.now=()=>now;w.setInterval=()=>0;
  const base={source:'개미지티피',published_at:'2026-12-28T15:58:28Z'};
  const btc={...base,id:'btc-own',provider:'The Block',category:'시장',article_format:'bitcoin_two_sentence_summary',keyword:'스트래티지 STRC 매입',issues:['스트래티지 STRC 매입'],markets:['비트코인']};
  const theme={...base,id:'stock',category:'경영',article_format:'ai_body',keyword:'비트코인 매입 중단',related_themes:['비트코인'],markets:[]};
  const both={...btc,id:'both',keyword:'시장 테마 기사',issues:['시장 테마 기사'],related_themes:['비트코인']};
  const oil={...base,id:'oil',category:'지표',issues:['원유 재고 발표'],markets:['WTI 유가']};
  let rows=[btc,theme,oil];
  w.GaemiGTPUsMacroNews={load:async()=>rows,rows:()=>rows};w.fetch=async()=>({ok:true,json:async()=>({ok:true,items:[{asset:'btc',status:'ok',generated_at:'2026-12-28T21:00:00Z',headline:'비트코인 시장 분석'}]})});
  w.eval(read('frontend/widgets/market-tags/market-tags.js'));
  const tags=w.GaemiGTPMarketTags.tagsByCard(rows,now);
  assert.equal(tags['btc-usd'][0].tag,btc.keyword);assert.equal(tags['btc-krw'][0].tag,btc.keyword);assert.equal(tags.wti[0].tag,'원유 재고 발표');
  const shared=w.GaemiGTPMarketTags.tagsByCard([...rows,both],now);
  assert.deepEqual(Array.from(shared['btc-usd'],x=>x.tag),[btc.keyword,'시장 테마 기사']);
  await w.GaemiGTPMarketTags.refresh();
  const d=w.document;const selector=id=>'[data-central-widget-id="'+id+'"] [data-market-tags]';
  assert.ok(d.querySelector(selector('btc-usd')));assert.ok(d.querySelector(selector('btc-krw')));
  assert.match(d.querySelector(selector('btc-usd')).textContent,/비트코인 시장 분석/);
  assert.ok(d.querySelector(selector('wti')));
  rows=[btc,oil]; await w.GaemiGTPMarketTags.refresh();
  assert.ok(d.querySelector(selector('btc-usd')));assert.ok(d.querySelector(selector('btc-krw')));
});

// The line block uses the existing allocated card height; no change to quote grid.
test('Nasdaq list keeps four wide central and three narrow natural rows bottom-aligned at normal stock-name size',()=>{
 const css=read('frontend/shell/center-chat/widget-dock/widget-dock.css');
 assert.match(css,/\[data-market-tags="nasdaq-list"\]\{\s*display:grid;grid-template-rows:repeat\(3,max-content\);gap:4px;align-content:end/);
 assert.match(css,/container-type:size;min-width:0;min-height:0;text-align:left/);
 assert.match(css,/grid-template-rows:repeat\(4,max-content\);gap:2px/);
 assert.match(css,/\.us-board-news-row:nth-child\(n\+4\)\{display:none\}/);
 assert.match(css,/\.us-board-news-row:nth-child\(n\+4\)\{display:flex\}/);
 assert.match(css,/\[data-market-tags="nasdaq-list"\] \.us-board-news-row\{font-size:21px;line-height:24px;font-weight:400\}/);
 assert.doesNotMatch(css,/font-size:min\(32px,28cqb,max\(20px,10cqi\)\)/);
});

test('market news check is decorative and restricted to actual market news rows',()=>{
 const css=read('frontend/shell/center-chat/widget-dock/widget-dock.css');
 const block=css.slice(css.indexOf('/* Market news checks'),css.indexOf('/* Broadcast market cards: all smaller market headlines'));
 assert.equal((block.match(/content: '✓'/g)||[]).length,2);
 const selectors=[...block.matchAll(/([^{}]+)\{[^}]*content: '✓'[^}]*\}/g)].flatMap(m=>m[1].replace(/\/\*[\s\S]*?\*\//g,'').split(',').map(s=>s.trim().replace(/::before$/,'')));
 const dom=new JSDOM('<div class="central-widget-card--kospi"><div data-market-tags="nasdaq-list"><div class="us-board-news-row">뉴스</div></div><div data-market-tags="latest"><span class="ai-stock-keyword-line"><span class="ai-stock-keyword-text">뉴스</span></span><span class="ai-stock-keyword-line"></span></div><div data-market-tags="latest">뉴스</div><div data-market-tags="latest"></div><a data-qqq-reason>뉴스</a><strong>가격</strong></div><div class="ai-stock-keyword-line"><span class="ai-stock-keyword-text">종목 뉴스</span></div>');
 const matched=selectors.flatMap(s=>[...dom.window.document.querySelectorAll(s)]);
 assert.equal(matched.length,4);
 assert.ok(matched.every(node=>node.textContent==='뉴스'));
 dom.window.close();
});

test('whole-provider market stories carry their verified oil issue without altering other cards',()=>{
 const dom=new JSDOM('',{runScripts:'outside-only'}),w=dom.window,now=Date.now();
 w.eval(read('frontend/widgets/market-tags/market-tags.js'));
 const row=(keyword,markets,other={})=>({source:'개미지티피',provider:'Reuters',main_category:'시장',category:'국제',article_format:'ai_body',keyword,issues:[keyword],markets,published_at:new Date(now-60000).toISOString(),...other});
 const cards=w.GaemiGTPMarketTags.tagsByCard([row('이란 사태 유가 상승',['WTI 유가']),row('정부 유가 점검',['WTI 유가'],{category:'정책'}),row('연결 없는 기사',[]),row('개별 기업',['WTI 유가'],{main_category:'종목'}),row('나스닥 제외 유지',['나스닥100'])],now);
 assert.deepEqual(Array.from(cards.wti,x=>x.tag),['이란 사태 유가 상승','정부 유가 점검']);
 assert.equal(cards.qqq,undefined);
 assert.equal(cards.gold,undefined);
 dom.window.close();
});

test('explicit industry-linked headline reaches the semiconductor widget',()=>{const dom=new JSDOM('',{runScripts:'outside-only'}),w=dom.window,now=Date.now();w.eval(read('frontend/widgets/market-tags/market-tags.js'));const row={source:'개미지티피',main_category:'종목',category:'정책',article_format:'ai_body',market_relation:'industry',keyword:'AI 칩 수출 규제',issues:['AI 칩 수출 규제'],markets:['필라델피아 반도체'],published_at:new Date(now-60000).toISOString()};const cards=w.GaemiGTPMarketTags.tagsByCard([row,{...row,market_relation:undefined,issues:['개별 기업']}],now);assert.deepEqual(Array.from(cards.sox,x=>x.tag),['AI 칩 수출 규제']);dom.window.close();});

test('explicit copper links and grouped market members remain independent of Nasdaq futures and Reuters direct Nasdaq',async()=>{
 const now=Date.parse('2027-01-02T14:10:00Z');
 const dom=new JSDOM('<html data-broadcast-market-layout><body><div class="central-widget-card--kospi" data-central-widget-id="gold" data-market-group="2"></div><div class="central-widget-card--kospi" data-central-widget-id="copper" data-market-group-source="gold"></div><div class="central-widget-card--kospi" data-central-widget-id="us-10y" data-market-group="2"></div><div class="central-widget-card--kospi" data-central-widget-id="us-2y" data-market-group-source="us-10y"></div><div class="central-widget-card--kospi" data-central-widget-id="qqq" data-market-group="3"></div><div class="central-widget-card--kospi" data-central-widget-id="nasdaq-futures"></div></body></html>',{runScripts:'outside-only'});
 const w=dom.window;w.Date.now=()=>now;w.setInterval=()=>0;
 const row=(keyword,markets,fields={})=>({source:'개미지티피',main_category:'시장',category:'원자재',article_format:'ai_body',keyword,issues:[keyword],markets,published_at:new Date(now-60000).toISOString(),...fields});
 const rows=[row('정제동 수입 관세 15%',['구리'],{main_category:'종목',market_relation:'commodity'}),row('미국채 금리 전망',['미 국채'],{category:'금리'}),row('SPY 관련 시장 뉴스',['S&P500'],{category:'지수',provider:'Reuters'}),row('Reuters QQQ 제외',['나스닥100'],{category:'지수',provider:'Reuters'}),row('관련 없는 뉴스',[],{main_category:'종목'})];
 w.GaemiGTPUsMacroNews={load:async()=>rows,rows:()=>rows};w.fetch=async()=>({ok:true,json:async()=>({ok:true,items:[]})});
 w.eval(read('frontend/widgets/market-tags/market-tags.js'));
 const api=w.GaemiGTPMarketTags,cards=api.tagsByCard(rows,now);
 assert.equal(cards.copper[0].tag,'정제동 수입 관세 15%');
 assert.equal(cards.gold,undefined);assert.equal(cards.qqq,undefined);
 assert.equal(cards['us-2y'][0].tag,'미국채 금리 전망');assert.equal(cards['us-10y'][0].tag,'미국채 금리 전망');
 assert.deepEqual(Array.from(api.groupedNewsIds('gold',true)),['gold','copper']);
 assert.deepEqual(Array.from(api.groupedNewsIds('qqq',true)),['qqq','spy','dia']);
 assert.deepEqual(Array.from(api.groupedNewsIds('nasdaq-futures',false)),['qqq']);
 await api.refresh();
 const line=id=>w.document.querySelector('[data-central-widget-id="'+id+'"] [data-market-tags]');
 assert.equal(line('gold').textContent,'정제동 수입 관세 15%');
 assert.equal(line('us-10y').textContent,'미국채 금리 전망');
 assert.equal(line('qqq').textContent,'SPY 관련 시장 뉴스');
 assert.equal(line('nasdaq-futures'),null);assert.equal(line('copper'),null);assert.equal(line('us-2y'),null);
 dom.window.close();
});
