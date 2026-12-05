// The market AI widget keeps only well-formed, fresh analyses and maps them to the market cards.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const source = fs.readFileSync(path.join(__dirname, '../frontend/widgets/market-ai/market-ai.js'), 'utf8');
const box = { window: { addEventListener() {}, setInterval() {} },
  document: { addEventListener() {}, hidden: false, getElementById: () => null,
    createElement: () => ({}), head: { appendChild() {} }, querySelectorAll: () => [] },
  fetch: async () => ({ ok: false }) };
box.window.window = box.window;
vm.runInNewContext(source, { ...box, window: box.window, setInterval() {} });
const { byCard } = box.window.GaemiGTPMarketAi;

const now = Date.parse('2026-12-05T10:00:00Z');
test('maps assets to cards, drops old or broken ones', () => {
  const out = byCard({ ok: true, items: [
    { asset: 'nasdaq', keywords: ['AI 투자 확대'], lines: ['나스닥은 올랐어요.', '투자심리가 좋아졌어요.'], generated_at: '2026-12-05T09:00:00Z' },
    { asset: 'gold', keywords: ['달러 강세'], lines: ['금은 내렸어요.'], generated_at: '2026-12-03T09:00:00Z' },
    { asset: 'wti', keywords: [], lines: ['x'], generated_at: '2026-12-05T09:00:00Z' },
    { asset: 'btc', keywords: ['a'], lines: ['x'], generated_at: '2026-12-05T09:00:00Z' },
  ] }, now);
  assert.deepEqual(Object.keys(out), ['qqq']);
  assert.deepEqual(out.qqq.keywords, ['AI 투자 확대']);
});
