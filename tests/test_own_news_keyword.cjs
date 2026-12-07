// 투자의견 / 실적 own news: one hashtag, and that tag joins the industry-map / 거래대금 keyword rotation.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { JSDOM } = require('jsdom');
const read = file => fs.readFileSync(path.join(__dirname, '..', file), 'utf8');

async function load(ownRows, aiItems = [], now = Date.now()) {
  const dom = new JSDOM('<!doctype html><body></body>', { runScripts: 'outside-only' });
  const w = dom.window;
  w.Date.now = () => now;
  w.fetch = async url => ({ ok: true, json: async () => (String(url).includes('/news/macro/us')
    ? { ok: true, items: ownRows } : { ok: true, items: String(url).includes('/market') ? [] : aiItems }) });
  w.eval(read('frontend/widgets/news/us-macro-news.js'));
  w.eval(read('frontend/widgets/news/us-news-ai.js'));
  await w.GaemiGTPUsMacroNews.load();
  await w.GaemiGTPUsNewsAi.load();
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

test('24-hour boundary uses source publication time and keeps 13-hour-old issues', async () => {
  const now = Date.parse('2026-12-07T00:10:00Z');
  const stamp = hours => new Date(now - hours * 3600e3).toISOString();
  const own = (tag, hours) => ({ source: '개미지티피', category: '투자의견', tickers: ['CRM'],
    issues: [tag], published_at: stamp(hours) });
  const w = await load([own('목표주가상향', 13), own('목표주가하향', 24)], [
    { status: 'ok', symbol: 'CRM', generated_at: stamp(0.1), stories: [
      { tag: '#오래된 뉴스', published_at: stamp(25) },
      { tag: '#공급 계약', published_at: stamp(14) }
    ] }
  ], now);
  assert.deepEqual([...w.GaemiGTPUsNewsAi.keywordsFor('CRM')], ['목표주가 상향', '공급 계약']);
  w.close();
});

test('rolling labels show Korean publication time, yesterday and analysis fallback', async () => {
  const now = Date.parse('2026-12-07T00:10:00Z'); // 09:10 KST
  const w = await load([], [], now);
  const el = w.document.createElement('div');
  w.document.body.append(el);
  const render = entry => w.GaemiGTPUsNewsAi.renderRotating(el, () => [entry]);
  render({ tag: '목표주가 상향', at: '2026-12-07T00:00:00Z' });
  assert.equal(el.textContent, '09:00 목표주가 상향');
  render({ tag: '공급 계약', at: '2026-12-06T14:59:00Z' });
  assert.equal(el.textContent, '어제 23:59 공급 계약');
  render({ tag: 'AI 수요', at: '2026-12-07T00:01:00Z', timeKind: 'analysis' });
  assert.equal(el.textContent, '분석 09:01 AI 수요');
  render({ tag: '만료', at: '2026-12-06T00:10:00Z' });
  assert.equal(el.textContent, '');
  render({ tag: '미래', at: '2026-12-07T01:00:00Z' });
  assert.equal(el.textContent, '');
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
