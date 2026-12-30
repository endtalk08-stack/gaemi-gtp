const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { JSDOM } = require('jsdom');

const source = fs.readFileSync(path.join(__dirname, '../frontend/widgets/schedule/schedule.js'), 'utf8');

test('earnings rows show the exact KST release time and keep session as secondary context', () => {
  const dom = new JSDOM('<div data-schedule-root></div>', {
    url: 'https://gaemigtp.test/',
    runScripts: 'outside-only'
  });
  const { window } = dom;
  window.setInterval = () => 0;
  window.fetch = () => Promise.resolve({
    ok: true,
    json: () => Promise.resolve({ ok: true, items: [] })
  });

  window.eval(source);
  window.GaemiGTPSchedule.setItems([{
    id: 'er:MRVL:2026-12-02',
    kind: 'earnings',
    time: '2026-12-01T21:05:00Z',
    title: '마벨',
    session: 'after',
    eps_actual: null,
    eps_forecast: '1.10'
  }]);
  window.GaemiGTPSchedule.setDay(Date.parse('2026-12-02T00:00:00+09:00'));

  const row = window.document.querySelector('.gsc-row:not(.gsc-row--head)');
  assert.ok(row, 'earnings row should be visible on the selected KST date');
  assert.equal(row.querySelector('.gsc-time').textContent, '06:05'); // UTC 21:05 on Dec 1 equals 06:05 KST on Dec 2.
  assert.equal(row.querySelector('.gsc-name').firstChild.textContent, '마벨');
  assert.equal(row.querySelector('.gsc-session').textContent, '장 후'); // The session must not replace the time.
  dom.window.close(); // Keep the widget test isolated from later DOM tests.
});



test('earnings with a stand-in clock (time_tbd) show 미정, not the stand-in time', () => {
  const dom = new JSDOM('<div data-schedule-root></div>', {
    url: 'https://gaemigtp.test/',
    runScripts: 'outside-only'
  });
  const { window } = dom;
  window.setInterval = () => 0;
  window.fetch = () => Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, items: [] }) });
  window.eval(source);
  window.GaemiGTPSchedule.setItems([
    { id: 'er:ORCL:2026-12-14', kind: 'earnings', time: '2026-12-14T12:00:00Z', title: '오라클',
      session: 'after', time_tbd: true, eps_actual: null, eps_forecast: '1.89' },
    { id: 'er:XYZ:2026-12-14', kind: 'earnings', time: '2026-12-14T12:00:00Z', title: '엑스와이지',
      session: null, time_tbd: true, eps_actual: null, eps_forecast: null }
  ]);
  window.GaemiGTPSchedule.setDay(Date.parse('2026-12-14T00:00:00+09:00'));
  const rows = [...window.document.querySelectorAll('.gsc-row:not(.gsc-row--head)')];
  const oracle = rows.find(row => row.querySelector('.gsc-name').firstChild.textContent === '오라클');
  assert.equal(oracle.querySelector('.gsc-time').textContent, '미정');
  assert.equal(oracle.querySelector('.gsc-session').textContent, '장 마감 후');
  const other = rows.find(row => row.querySelector('.gsc-name').firstChild.textContent === '엑스와이지');
  assert.equal(other.querySelector('.gsc-time').textContent, '미정');
  assert.equal(other.querySelector('.gsc-session'), null);
  dom.window.close();
});

test('a 시간 미정 earnings row shows 발표 and the EPS once results are in', () => {
  const dom = new JSDOM('<div data-schedule-root></div>', {
    url: 'https://gaemigtp.test/',
    runScripts: 'outside-only'
  });
  const { window } = dom;
  window.setInterval = () => 0;
  window.fetch = () => Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, items: [] }) });
  window.eval(source);
  window.GaemiGTPSchedule.setItems([
    { id: 'er:ORCL:2026-12-14', kind: 'earnings', time: '2026-12-14T12:00:00Z', title: '오라클',
      session: null, time_tbd: true, eps_actual: '2.04', eps_forecast: '1.89' }
  ]);
  window.GaemiGTPSchedule.setDay(Date.parse('2026-12-14T00:00:00+09:00'));
  const row = window.document.querySelector('.gsc-row:not(.gsc-row--head)');
  assert.equal(row.querySelector('.gsc-time').textContent, '발표');
  assert.equal(row.querySelector('.gsc-cell--actual').textContent, '2.04');
  dom.window.close();
});

test('all schedule widget boxes use the same 32px height as industry tiles', () => {
  const scheduleCss = fs.readFileSync(path.join(__dirname, '../frontend/widgets/schedule/schedule.css'), 'utf8');
  const industryCss = fs.readFileSync(path.join(__dirname, '../frontend/shell/left-market-sidebar/market-sidebar.css'), 'utf8');

  assert.match(scheduleCss, /\.gsc-head\s*\{[^}]*height:\s*32px;/s);
  assert.match(scheduleCss, /\.gsc-head__button\s*\{[^}]*width:\s*32px;[^}]*height:\s*32px;/s);
  assert.match(scheduleCss, /\.gsc-tab\s*\{[^}]*height:\s*32px;/s);
  assert.match(scheduleCss, /\.gsc-rows\s*>\s*\.gsc-row--head\s*\{[^}]*height:\s*32px;[^}]*min-height:\s*32px;/s);
  assert.match(scheduleCss, /\.gsc-row:not\(\.gsc-row--head\)\s*\{[^}]*height:\s*32px;[^}]*min-height:\s*32px;/s);
  assert.match(scheduleCss, /\.gsc-more\s*\{[^}]*height:\s*32px;/s);
  assert.match(industryCss, /\.industry-map-stock\s*\{[^}]*min-height:\s*32px;/s);
});

test('earnings session label uses the same font size as the stock name', () => {
  const scheduleCss = fs.readFileSync(path.join(__dirname, '../frontend/widgets/schedule/schedule.css'), 'utf8');
  assert.match(scheduleCss, /\.gsc-session\s*\{[^}]*font-size:\s*inherit;/s);
});

test('each schedule event cell matches the 32px height of an industry stock tile', () => {
  const scheduleCss = fs.readFileSync(path.join(__dirname, '../frontend/widgets/schedule/schedule.css'), 'utf8');
  const industryCss = fs.readFileSync(path.join(__dirname, '../frontend/shell/left-market-sidebar/market-sidebar.css'), 'utf8');

  assert.match(scheduleCss, /\.gsc-row:not\(\.gsc-row--head\)\s*\{[^}]*height:\s*32px;[^}]*min-height:\s*32px;/s);
  assert.match(industryCss, /\.industry-map-stock\s*\{[^}]*min-height:\s*32px;/s);
});

test('Fed official schedule rows show the converted KST time without economic result columns', () => {
  const dom = new JSDOM('<div data-schedule-root></div>', {
    url: 'https://gaemigtp.test/',
    runScripts: 'outside-only'
  });
  const { window } = dom;
  window.setInterval = () => 0;
  window.fetch = () => Promise.resolve({
    ok: true,
    json: () => Promise.resolve({ ok: true, items: [] })
  });

  window.eval(source);
  window.GaemiGTPSchedule.setItems([{
    id: 'fed:abc123',
    kind: 'fed_event',
    event_type: 'speech',
    time: '2026-12-11T19:15:00Z',
    title: '연준 위원 발언 · 리사 쿡',
    speaker: '리사 쿡',
    detail: 'Continuous Improvement in Financial Stability Analysis'
  }]);
  window.GaemiGTPSchedule.setDay(Date.parse('2026-12-12T00:00:00+09:00'));

  const row = window.document.querySelector('.gsc-row--event');
  assert.ok(row, 'Fed schedule event should be visible on its Korean calendar date');
  assert.equal(row.querySelector('.gsc-time').textContent, '04:15');
  assert.equal(row.querySelector('.gsc-name').textContent, '연준 위원 리사 쿡');
  assert.match(row.querySelector('.gsc-name').title, /Continuous Improvement/);
  assert.equal(row.children.length, 2);
  assert.equal(row.querySelectorAll('.gsc-cell').length, 0);

  window.GaemiGTPSchedule.setItems([{
    id: 'fed:minutes', kind: 'fed_event', event_type: 'fomc_minutes',
    time: '2026-12-30T19:00:00Z', title: 'FOMC 의사록', speaker: '',
    detail: 'Meeting of December 8-9'
  }]);
  window.GaemiGTPSchedule.setDay(Date.parse('2026-12-31T00:00:00+09:00'));
  const minutes = window.document.querySelector('.gsc-row--event');
  assert.equal(minutes.querySelector('.gsc-time').textContent, '04:00');
  assert.equal(minutes.querySelector('.gsc-name').textContent, 'FOMC 의사록');
  assert.match(minutes.querySelector('.gsc-name').title, /Meeting of December 8-9/);
  assert.equal(minutes.children.length, 2);
  assert.equal(minutes.querySelectorAll('.gsc-cell').length, 0);

  window.GaemiGTPSchedule.setItems([{
    id: 'trump:1', kind: 'president_event', time: '2026-12-12T20:00:00Z',
    title: '트럼프 공개 행사', detail: 'MetLife Stadium'
  }]);
  window.GaemiGTPSchedule.setDay(Date.parse('2026-12-13T00:00:00+09:00'));
  const trump = window.document.querySelector('.gsc-row--event');
  assert.equal(trump.querySelector('.gsc-time').textContent, '05:00');
  assert.equal(trump.querySelector('.gsc-name').textContent, '트럼프 공개 행사');
  assert.equal(trump.children.length, 2);
  dom.window.close();
});

