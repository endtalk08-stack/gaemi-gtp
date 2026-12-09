const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { JSDOM } = require('jsdom');
const read = file => fs.readFileSync(path.join(__dirname, '..', file), 'utf8');

test('market own-news keywords map only to their explicit related market cards', async () => {
  const ids = ['qqq','spy','dia','us-2y','us-10y','dollar-index','usdkrw','wti','gold','btc-usd','btc-krw'];
  const cards = ids.map(id => '<div class="central-widget-card--kospi" data-central-widget-id="' + id + '"></div>').join('');
  const dom = new JSDOM('<!doctype html><body>' + cards + '</body>', { runScripts: 'outside-only' });
  const w = dom.window;
  const now = Date.parse('2026-12-09T08:00:00Z');
  w.Date.now = () => now;
  const rows = [{
    id: 'market-own:fed', status: 'ok', source: '개미지티피', category: '연준',
    ai: { market: true }, keyword: '금리 인하 시점 논의',
    markets: ['미 국채','달러'], generated_at: '2026-12-09T07:55:00Z',
    published_at: '2026-12-09T07:50:00Z'
  }, {
    id: 'market-own:oil', status: 'ok', source: '개미지티피', category: '원자재',
    ai: { market: true }, keyword: '원유 공급 조정',
    markets: ['WTI 유가'], generated_at: '2026-12-09T07:45:00Z',
    published_at: '2026-12-09T07:40:00Z'
  }];
  w.GaemiGTPUsMacroNews = { load: async () => [] };
  w.GaemiGTPUsMarketOwnNews = { load: async () => rows, newsItems: () => rows };
  w.fetch = async () => ({ ok: true, json: async () => ({ ok: true, items: [] }) });
  w.eval(read('frontend/widgets/market-tags/market-tags.js'));
  const tags = w.GaemiGTPMarketTags.marketOwnTagsByCard(rows, now);
  assert.equal(tags['us-2y'][0].tag, '금리 인하 시점 논의');
  assert.equal(tags['us-10y'][0].tag, '금리 인하 시점 논의');
  assert.equal(tags['dollar-index'][0].tag, '금리 인하 시점 논의');
  assert.equal(tags.usdkrw[0].tag, '금리 인하 시점 논의');
  assert.equal(tags.wti[0].tag, '원유 공급 조정');
  assert.ok(!tags.qqq, 'no unrelated Nasdaq tag is inferred');
  assert.ok(!tags.gold, 'no unrelated gold tag is inferred');
  dom.window.close();
});
