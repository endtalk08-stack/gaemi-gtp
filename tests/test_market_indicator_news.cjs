const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { JSDOM } = require('jsdom');

const source = fs.readFileSync(path.join(__dirname, '../frontend/widgets/market-indicator-news/market-indicator-news.js'), 'utf8');

test('economic indicator own news appears on the market cards listed in related markets', async () => {
  const ids = ['qqq', 'spy', 'dia', 'us-2y', 'us-10y', 'dollar-index', 'wti', 'gold', 'btc-usd', 'btc-krw'];
  const dom = new JSDOM('<!doctype html><body>' + ids.map(id =>
    '<article class="central-widget-card--kospi" data-central-widget-id="' + id + '"></article>'
  ).join('') + '</body>', { runScripts: 'outside-only' });
  const w = dom.window;
  const now = Date.parse('2026-12-09T14:00:00Z');
  w.Date.now = () => now;
  w.setInterval = () => 0;

  const tradeNews = {
    id: 'macro:trade-balance', source: '개미지티피', category: '지표',
    title: '미국 상품수지가 예상보다 개선됐다. 이전보다 무역적자가 축소됐다.',
    published_at: new Date(now).toISOString(),
    markets: ['나스닥100', '미 국채', '달러']
  };
  const oilNews = {
    id: 'macro:eia', source: '개미지티피', category: '지표',
    title: '미국 원유재고가 증가했다. 시장은 공급 변화를 주시하고 있다.',
    published_at: new Date(now - 60000).toISOString(),
    markets: ['WTI 유가']
  };
  const unrelated = {
    id: 'macro:policy', source: '백악관', category: '정책',
    title: '백악관 정책 발표', published_at: new Date(now).toISOString(),
    markets: ['나스닥100']
  };
  w.GaemiGTPUsMacroNews = { load: async () => [tradeNews, oilNews, unrelated] };
  w.eval(source);
  await w.GaemiGTPIndicatorOwnNews.refresh();

  const textFor = id => w.document.querySelector('[data-central-widget-id="' + id + '"] [data-indicator-own-news]')?.textContent || '';
  assert.equal(textFor('qqq'), tradeNews.title);
  assert.equal(textFor('us-2y'), tradeNews.title);
  assert.equal(textFor('us-10y'), tradeNews.title);
  assert.equal(textFor('dollar-index'), tradeNews.title);
  assert.equal(textFor('wti'), oilNews.title);
  assert.equal(textFor('spy'), '');
  assert.equal(textFor('dia'), '');
  assert.equal(textFor('gold'), '');
  assert.equal(textFor('btc-usd'), '');
  assert.equal(textFor('btc-krw'), '');
  dom.window.close();
});

test('indicator-news routing uses related markets, not keyword or issues fields', async () => {
  const dom = new JSDOM('<!doctype html><body><article class="central-widget-card--kospi" data-central-widget-id="qqq"></article></body>', { runScripts: 'outside-only' });
  const w = dom.window;
  w.setInterval = () => 0;
  w.GaemiGTPUsMacroNews = { load: async () => [] };
  w.eval(source);
  await w.GaemiGTPIndicatorOwnNews.refresh();
  const rows = [{
    id: 'macro:existing', source: '개미지티피', category: '지표',
    title: '기존 지표 자체뉴스 본문',
    published_at: new Date(w.Date.now()).toISOString(),
    markets: ['나스닥100'], keyword: '기존 키워드', issues: ['기존 관련 이슈']
  }];
  const result = w.GaemiGTPIndicatorOwnNews.byCard(rows);
  assert.equal(result.qqq[0].title, '기존 지표 자체뉴스 본문');
  assert.deepEqual(Object.keys(result), ['qqq']);
  dom.window.close();
});
