const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { JSDOM } = require('jsdom');

const read = file => fs.readFileSync(path.join(__dirname, '..', file), 'utf8');

test('market RSS own-news appears under its existing market category and opens like Alpaca news', async t => {
  const dom = new JSDOM('<div data-central-widget-id="news-feed"><section data-gnw-root></section></div>',
    { url: 'https://example.test', runScripts: 'outside-only' });
  const w = dom.window;
  w.Date.now = () => Date.parse('2026-12-09T08:00:00Z');
  const snapshot = { ok: true, items: [{
    id: 'fed-001', status: 'ok', category: '연준', title: '연준 인사, 금리 인하 시점 논의',
    body: '연준 인사들이 향후 금리 인하 시점을 논의했다.\n\n기사에는 발언의 구체적인 내용과 배경이 담겼다.',
    keyword: '금리 인하 시점 논의', issues: ['금리 인하 시점 논의'],
    markets: ['나스닥100', '미 국채'], url: 'https://investinglive.com/fed-story',
    published_at: '2026-12-09T07:50:00Z', generated_at: '2026-12-09T07:55:00Z',
    provider: 'InvestingLive'
  }] };
  const requested = [];
  w.fetch = async url => {
    requested.push(url);
    return { ok: true, json: async () => url === '/news/ai/us/market-news' ? snapshot : { ok: true, items: [] } };
  };
  w.eval(read('frontend/widgets/news/us-market-own-news.js'));
  w.eval(read('frontend/widgets/news/news-widget.js'));
  w.GaemiGTPNewsWidget.mount();
  t.after(() => dom.window.close());
  await w.GaemiGTPUsMarketOwnNews.load();
  await new Promise(resolve => setTimeout(resolve, 10));
  const root = w.document.querySelector('[data-gnw-root]');
  const row = root.querySelector('[data-gnw-open="market-own:fed-001"]');
  assert.ok(row, 'market own-news is shown in the news widget');
  assert.match(row.querySelector('.gnw-title').textContent, /연준 인사들이/);
  assert.equal(row.querySelector('.gnw-list-time').textContent, '16:55');
  root.querySelector('[data-gnw-sub="연준"]').click();
  assert.ok(root.querySelector('[data-gnw-open="market-own:fed-001"]'));
  root.querySelector('[data-gnw-open="market-own:fed-001"]').click();
  assert.match(root.querySelector('.gnw-detail-title').textContent, /금리 인하 시점을 논의했다/);
  assert.equal(root.querySelector('.gnw-time').textContent, '16:55');
  assert.equal(root.querySelector('.gnw-detail-source').textContent, '개미지티피 · InvestingLive');
  assert.equal(root.querySelector('.gnw-chip').textContent, '금리 인하 시점 논의');
  assert.equal(root.querySelector('.gnw-market-item .gnw-stock-name').textContent, '나스닥100');
  assert.equal(root.querySelector('.gnw-source-link').href, 'https://investinglive.com/fed-story');
  assert.ok(requested.includes('/news/ai/us/market-news'));
});
