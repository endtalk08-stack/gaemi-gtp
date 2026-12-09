// Pages Function /news/ai/us/market-news serves the independent RSS market own-news feed.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
const functionSource = fs.readFileSync(new URL('../functions/news/ai/us/market-news.js', import.meta.url), 'utf8');
const { onRequestGet } = await import('data:text/javascript;base64,' + Buffer.from(functionSource).toString('base64'));

const env = data => ({ DATA_R2: { get: async key => {
  assert.equal(key, 'news/ai/us/MARKET-NEWS.json');
  return data === null ? null : { json: async () => data };
} } });

test('serves only valid market own-news and keeps it separate from the market analysis object', async () => {
  const response = await onRequestGet({ env: env({ ok: true, generated_at: '2026-12-09T08:00:00Z', items: [
    { id: 'fed-1', status: 'ok', category: '연준', title: '연준 인사 금리 발언',
      body: '연준 인사가 금리 정책에 관해 발언했다.\n\n기사에 발언의 배경이 담겼다.',
      keyword: '금리 정책 발언', markets: ['미 국채', '달러'], url: 'https://investinglive.com/fed',
      published_at: '2026-12-09T07:50:00Z', generated_at: '2026-12-09T07:55:00Z' },
    { id: 'bad-1', status: 'ok', category: '종목', title: '종목 뉴스',
      body: '본문', keyword: '주가', markets: [], url: 'https://investinglive.com/stock',
      published_at: '2026-12-09T07:50:00Z', generated_at: '2026-12-09T07:55:00Z' },
    { id: 'bad-2', status: 'rejected', category: '정책', title: '미게시',
      body: '본문', keyword: '정책', url: 'https://investinglive.com/no',
      published_at: '2026-12-09T07:50:00Z', generated_at: '2026-12-09T07:55:00Z' },
    { id: 'bad-3', status: 'ok', category: '지표', title: 'CPI 발표',
      body: '지표 발표 본문이다.\n\n기존 일정 시스템에서 처리한다.',
      keyword: '소비자물가 발표', markets: ['나스닥100'], url: 'https://investinglive.com/cpi',
      published_at: '2026-12-09T07:50:00Z', generated_at: '2026-12-09T07:55:00Z' }
  ] }) });
  const body = await response.json();
  assert.equal(body.ok, true);
  assert.equal(body.items.length, 1);
  assert.equal(body.items[0].source, '개미지티피');
  assert.equal(body.items[0].provider, 'InvestingLive');
  assert.deepEqual(body.items[0].markets, ['미 국채', '달러']);
  assert.equal(body.items[0].keyword, '금리 정책 발언');
});

test('returns an empty feed before the first RSS publication and 503 without R2', async () => {
  const empty = await (await onRequestGet({ env: env(null) })).json();
  assert.deepEqual([empty.ok, empty.items], [true, []]);
  assert.equal((await onRequestGet({ env: {} })).status, 503);
});
