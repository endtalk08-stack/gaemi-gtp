// Market cards: 지표 tags roll one at a time, like the 거래대금 keywords.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { JSDOM } = require('jsdom');
const read = file => fs.readFileSync(path.join(__dirname, '..', file), 'utf8');

test('market tags rotate one tag at a time', async () => {
  const dom = new JSDOM('<!doctype html><body><div class="central-widget-card--kospi" data-central-widget-id="us-10y"></div></body>', { runScripts: 'outside-only' });
  const w = dom.window;
  let now = Date.parse('2026-12-05T14:00:00Z');
  w.Date.now = () => now;
  const ticks = [];
  w.setInterval = fn => { ticks.push(fn); };
  const rows = [
    { source: '개미지티피', category: '지표', keyword: '고용보고서', issues: ['#고용 견조'], published_at: '2026-12-05T13:30:00Z' },
    { source: '개미지티피', category: '지표', keyword: 'CPI', issues: ['#물가 부담'], published_at: '2026-12-05T13:00:00Z' }
  ];
  w.GaemiGTPUsMacroNews = { load: async () => rows, rows: () => rows };
  w.fetch = async () => ({ ok: true, json: async () => ({ ok: true, items: [] }) });
  w.eval(read('frontend/widgets/news/us-news-ai.js'));
  w.eval(read('frontend/widgets/market-tags/market-tags.js'));
  await w.GaemiGTPMarketTags.refresh();
  const line = w.document.querySelector('[data-market-tags]');
  const first = line.textContent;
  assert.ok(['고용 견조 30분 전', '물가 부담 1시간 전'].includes(first), first);
  assert.ok(!first.includes('·'), 'one tag at a time');
  now += 5000;
  ticks.forEach(fn => fn());
  assert.notEqual(line.textContent, first);
  const issue = line.querySelector('.ai-stock-keyword-text').textContent;
  const age = line.querySelector('.ai-stock-keyword-age').textContent;
  assert.equal(age, issue === '고용 견조' ? '30분 전' : '1시간 전', 'issue and age rotate as one pair');
  dom.window.close();
});
