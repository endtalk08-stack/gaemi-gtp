const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const { JSDOM } = require('jsdom');

test('the AI keyword and its saved tag are one related issue even when · or % differ', async (t) => {
  const snapshot = { ok: true, generated_at: new Date().toISOString(), items: [{
    symbol: 'NVDA', name: '엔비디아', status: 'ok', generated_at: new Date().toISOString(),
    keywords: ['엔비디아·MS·오픈AI 컨소시엄'],
    stories: [{ type: 'reason', tag: '#엔비디아MS오픈AI 컨소시엄', lines: ['a다.', 'b다.'], hashtags: [], sources: [] }] }] };
  const dom = new JSDOM('<div></div>', { url: 'https://example.test', runScripts: 'outside-only' });
  const w = dom.window;
  w.fetch = async () => ({ ok: true, json: async () => snapshot });
  t.after(() => w.close());
  w.eval(fs.readFileSync('frontend/widgets/news/us-news-ai.js', 'utf8'));
  await w.GaemiGTPUsNewsAi.load();
  const nvda = w.GaemiGTPUsNewsAi.newsItems().find(item => item.tickers.includes('$NVDA'));
  assert.deepStrictEqual(Array.from(nvda.issues), ['#엔비디아·MS·오픈AI 컨소시엄']);
  assert.strictEqual(w.GaemiGTPUsNewsAi.keywordsFor('NVDA').length, 1);
});
