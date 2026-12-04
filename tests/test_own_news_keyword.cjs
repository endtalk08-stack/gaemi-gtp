// 투자의견 / 실적 own news: one hashtag, and that tag joins the industry-map / 거래대금 keyword rotation.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { JSDOM } = require('jsdom');
const read = file => fs.readFileSync(path.join(__dirname, '..', file), 'utf8');

async function load(ownRows) {
  const dom = new JSDOM('<!doctype html><body></body>', { runScripts: 'outside-only' });
  const w = dom.window;
  w.fetch = async url => ({ ok: true, json: async () => (String(url).includes('/news/macro/us')
    ? { ok: true, items: ownRows } : { ok: true, items: [] }) });
  w.eval(read('frontend/widgets/news/us-macro-news.js'));
  w.eval(read('frontend/widgets/news/us-news-ai.js'));
  await w.GaemiGTPUsMacroNews.load();
  return w;
}

test('one tag: a change beats a hold', async () => {
  const w = await load([]);
  const tag = w.GaemiGTPUsNewsAi.ownTag;
  assert.equal(tag('투자의견', ['목표주가상향', '투자의견유지']), '목표주가상향');
  assert.equal(tag('투자의견', ['목표주가유지', '투자의견상향']), '투자의견상향');
  assert.equal(tag('투자의견', ['#목표주가하향', '#투자의견유지']), '목표주가하향');
  assert.equal(tag('실적', ['실적', '실적예상치상회', 'EPS예상치상회']), '실적예상치상회');
  assert.equal(tag('실적', ['실적', 'EPS예상치하회', '매출예상치상회']), 'EPS예상치하회');
  w.close();
});

test('own tags of the last 24 hours rotate with the AI keywords', async () => {
  const now = Date.now();
  const w = await load([
    { id: 'a', source: '개미지티피', category: '투자의견', tickers: ['CRM'],
      issues: ['목표주가하향', '투자의견유지'], published_at: new Date(now - 3600e3).toISOString() },
    { id: 'b', source: '개미지티피', category: '투자의견', tickers: ['CRM'],
      issues: ['목표주가상향'], published_at: new Date(now - 30 * 3600e3).toISOString() },
    { id: 'c', source: '개미지티피', category: '실적', tickers: ['SNOW'],
      issues: ['실적', '실적예상치상회'], published_at: new Date(now - 7200e3).toISOString() },
    { id: 'd', source: '연합뉴스', category: '투자의견', tickers: ['CRM'],
      issues: ['투자의견상향'], published_at: new Date(now - 60e3).toISOString() }
  ]);
  assert.deepEqual([...w.GaemiGTPUsNewsAi.keywordsFor('CRM', now)], ['목표주가 하향']);
  assert.deepEqual([...w.GaemiGTPUsNewsAi.keywordsFor('$SNOW', now)], ['실적예상치상회']);
  assert.deepEqual([...w.GaemiGTPUsNewsAi.keywordsFor('NVDA', now)], []);
  w.close();
});
