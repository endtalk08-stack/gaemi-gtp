// Pages Function /news/ai/us/market serves only well-formed market analyses, never their sources.
import test from 'node:test';
import assert from 'node:assert/strict';
import { onRequestGet } from '../functions/news/ai/us/market.js';

const env = data => ({ DATA_R2: { get: async key => {
  assert.equal(key, 'news/ai/us/MARKET.json');
  return data === null ? null : { json: async () => data };
} } });

test('keeps valid market analyses, drops broken ones and never exposes sources', async () => {
  const response = await onRequestGet({ env: env({ ok: true, generated_at: 'x', items: [
    { asset: 'gold', name: '금', status: 'ok', change_pct: -1.2, change: -30, unit: '%',
      keywords: ['#금리 인상 우려', '달러 강세'], lines: ['금은 하락했어요.', '달러가 올라서예요.'],
      sources: [{ title: 't', url: 'https://secret.example' }], generated_at: 'g' },
    { asset: 'us10y', name: '미국 10년물', status: 'ok', change: 0.04, change_pct: 1, unit: '%p',
      keywords: ['국채 매도'], lines: ['금리가 올랐어요.'] },
    { asset: 'wti', status: 'ok', keywords: [], lines: ['x'] },
    { asset: 'btc', status: 'invalid', keywords: ['a'], lines: ['x'] },
    { asset: 'BAD KEY', status: 'ok', keywords: ['a'], lines: ['x'] },
  ] }) });
  const body = await response.json();
  assert.deepEqual(body.items.map(i => i.asset), ['gold', 'us10y']);
  assert.deepEqual(body.items[0].keywords, ['금리 인상 우려', '달러 강세']);
  assert.equal(body.items[1].unit, '%p');
  assert.equal('sources' in body.items[0], false);
});

test('empty list before the first analysis and 503 without R2', async () => {
  const empty = await (await onRequestGet({ env: env(null) })).json();
  assert.deepEqual([empty.ok, empty.items], [true, []]);
  const none = await onRequestGet({ env: {} });
  assert.equal(none.status, 503);
});


test('index analysis keeps its body and uses exactly one body-grounded keyword', async () => {
  const lines = ['S&P 500 지수는 반도체 주 반등으로 상승했다.', 'AI 수요 기대가 지수 상승을 견인했다.'];
  const analysis = { status: 'ok', keywords: ['반도체 주 반등', '유가 급락'], lines, change_pct: 0.62 };
  const response = await onRequestGet({ env: env({ ok: true, items: [
    { ...analysis, asset: 'sp500', headline: '반도체 주 반등·유가 급락으로 상승' },
    { ...analysis, asset: 'sp500' },
    { ...analysis, asset: 'sox', lines: ['필라델피아 반도체지수는 AI 데이터센터 투자 차질 우려가 완화되면서 반등했다.', '매수세가 가속화됐다.'] },
    { ...analysis, asset: 'gold' }
  ] }) });
  const body = await response.json();
  assert.deepEqual(body.items.map(i => i.asset), ['sp500', 'sp500', 'sox', 'gold']);
  for (const item of body.items.slice(0, 2)) {
    assert.deepEqual(item.lines, lines);
    assert.deepEqual(item.keywords, ['반도체 주 반등으로 상승']);
    assert.equal(item.headline, item.keywords[0]);
  }
  assert.deepEqual(body.items[2].keywords, ['AI 데이터센터 투자 차질 우려가 완화되면서 반등']);
  assert.deepEqual(body.items[3].keywords, analysis.keywords);
});
