import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { US_ETF_REGISTRY, US_ETF_INTROS } from '../functions/_lib/us-etf-profiles.js';
import { onRequestGet } from '../functions/news/ai/us/etfs.js';

const table = JSON.parse(readFileSync('backend/data/stock_sector_theme.json', 'utf8'));
const source = JSON.parse(readFileSync('backend/data/us/etf_profiles.json', 'utf8'));
const rows = new Map(source.items.map(x => [x.ticker, x]));
test('registered ETF profiles preserve all existing taxonomy mappings, with no invented holdings', () => {
  assert.deepEqual(US_ETF_REGISTRY, source);
  assert.equal(rows.size, table.etfs.length);
  for (const e of table.etfs) {
    const p = rows.get(e.ticker);
    assert.ok(p, e.ticker);
    for (const k of ['name_ko','tracks','leverage','primary_sector_id','theme_ids','non_industry_labels','gics_sector','underlying_ticker']) assert.deepEqual(p[k], e[k], e.ticker + ' ' + k);
    assert.ok(p.intro && p.broadcast_intro.startsWith(p.intro) && p.broadcast_intro.length <= 160);
    assert.equal(US_ETF_INTROS[e.ticker], p.broadcast_intro);
    for (const k of ['objective_source_url','constituents_source_url']) assert.match(p[k], /^https:\/\//);
    assert.equal(new Set(p.constituents.map(x=>x.ticker)).size, p.constituents.length);
    if (p.constituent_basis === 'non_equity') {
      assert.equal(p.constituents.length, 0);
      assert.equal(p.constituents_as_of, null);
    } else if (p.constituent_basis === 'single_stock') {
      assert.equal(p.constituents.length, 1);
      assert.equal(p.constituents[0].ticker, e.underlying_ticker);
      assert.equal(p.constituents[0].weight_pct, null);
    } else {
      assert.ok(['fund_holdings','index_constituents'].includes(p.constituent_basis));
      assert.match(p.constituents_as_of, /^2026-\d{2}-\d{2}$/);
      assert.ok(p.constituents.length >= 5 && p.constituents.length <= 10);
      assert.ok(p.constituents.every((c,i,a) => c.name_ko && c.weight_pct > 0 && c.weight_pct <= 100 && (i===0 || c.weight_pct<=a[i-1].weight_pct)));
      if (p.constituent_basis==='index_constituents') assert.ok(rows.has(p.reference_etf) && p.broadcast_intro.includes('추종 지수의 주요 구성 종목'));
    }
    if (Math.abs(e.leverage)>1) assert.ok(p.daily_target && p.intro.includes('하루 수익률') && (e.leverage>0 || p.intro.includes('반대 방향')));
  }
  assert.deepEqual(rows.get('SOXL').constituents,rows.get('SOXS').constituents);
  assert.deepEqual(rows.get('TQQQ').constituents,rows.get('SQQQ').constituents);
});
test('public read-only ETF registry returns exactly the saved data', async () => {
  const response = await onRequestGet();
  assert.equal(response.status,200);
  assert.deepEqual(await response.json(),{ok:true,...source});
});
