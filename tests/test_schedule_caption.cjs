const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { JSDOM } = require('jsdom');

const source = fs.readFileSync(path.join(__dirname, '../frontend/widgets/schedule-caption/schedule-caption.js'), 'utf8');

function boot() {
  const dom = new JSDOM('<div></div>', { url: 'https://gaemigtp.test/', runScripts: 'outside-only' });
  dom.window.setInterval = () => 0;
  dom.window.fetch = () => Promise.resolve({ ok: true, json: () => Promise.resolve({ ok: true, items: [] }) });
  dom.window.eval(source);
  return dom;
}

// Wednesday 2026-12-16 21:00 KST (winter: the US close is 06:00 KST).
const NOW = Date.parse('2026-12-16T21:00:00+09:00');
const ITEMS = [
  { time: '2026-12-16T05:30:00+09:00', title: '어제 밤 지표', importance: 2 },          // before this day's start
  { kind: 'earnings', time: '2026-12-16T06:05:00+09:00', title: '어제장후', session: 'after' }, // yesterday's after-close
  { kind: 'president_event', time: '2026-12-16T07:30:00+09:00', title: '트럼프 공개 행사' },
  { kind: 'dividend', time: '2026-12-16T09:00:00+09:00', title: '디즈니 배당' },
  { time: '2026-12-16T22:30:00+09:00', title: '소매판매 (전월비)', importance: 3 },
  { time: '2026-12-16T23:45:00+09:00', title: 'S&P 서비스업 PMI (속보)', importance: 2 },
  { kind: 'fed_event', time: '2026-12-17T00:00:00+09:00', title: '연준 연설 · Bowman', speaker: '미셸 보먼' },
  { kind: 'president_event', time: '2026-12-17T00:00:00+09:00', title: '트럼프 공개 행사' },
  { kind: 'earnings', time: '2026-12-16T12:00:00Z', title: '장전미정', session: 'before', time_tbd: true },
  { kind: 'earnings', time: '2026-12-16T12:00:00Z', title: '오라클', session: 'after', time_tbd: true },
  { kind: 'earnings', time: '2026-12-17T06:05:00+09:00', title: '마이크론', session: 'after' },
  { kind: 'earnings', time: '2026-12-16T12:00:00Z', title: '세션없음', session: null, time_tbd: true },
  { time: '2026-12-17T22:30:00+09:00', title: '내일 밤 지표', importance: 2 }             // next trading day
];

test('one US trading day (close to close) in time order, 장 후 실적 at the end of their own day', () => {
  const dom = boot();
  const titles = dom.window.GaemiGTPScheduleCaption.titlesFor(ITEMS, NOW);
  assert.deepEqual([...titles], [
    '07:30 트럼프 공개 행사',
    '22:30 소매판매 (전월비)',
    '장 전 장전미정 실적',
    '23:45 S&P 서비스업 PMI',      // "(속보)" is left off; other brackets stay         // no set time: placed at the open, 09:30 New York = 23:30 KST
    '00:00 연준 위원 미셸 보먼',
    '00:00 트럼프 공개 행사',
    '장 후 오라클 실적',           // no set time: placed at tonight's close
    '06:05 마이크론 실적'          // reported after tonight's close, still tonight's list
  ]);
  dom.window.close();
});

test('summer time moves the day boundary to 05:00 KST', () => {
  const dom = boot();
  const [from, to] = dom.window.GaemiGTPScheduleCaption.tradingDay(Date.parse('2026-07-15T21:00:00+09:00'));
  assert.equal(new Date(from).toISOString(), '2026-07-14T20:00:00.000Z'); // 05:00 KST on the 15th
  assert.equal(new Date(to).toISOString(), '2026-07-15T20:00:00.000Z');   // 05:00 KST on the 16th
  dom.window.close();
});

test('right after the close the list moves on to the next trading day', () => {
  const dom = boot();
  const [from, to] = dom.window.GaemiGTPScheduleCaption.tradingDay(Date.parse('2026-12-17T06:00:00+09:00'));
  assert.equal(new Date(from).toISOString(), '2026-12-16T21:00:00.000Z');
  assert.equal(new Date(to).toISOString(), '2026-12-17T21:00:00.000Z');
  dom.window.close();
});


test('live caption uses the schedule roller dwell without changing other surfaces', () => {
  const fs = require('node:fs');
  const live = fs.readFileSync('frontend/widgets/news/news-widget.js','utf8');
  const roller = fs.readFileSync('frontend/widgets/headlines/headlines.js','utf8');
  const css = fs.readFileSync('frontend/widgets/news/news-widget.css','utf8');
  assert.match(roller,/const DWELL = 5000/);
  assert.match(roller,/dwellMs: DWELL/);
  assert.match(live,/window\.GaemiGTPPageMode === 'broadcast'[\s\S]*?\? \(window\.GaemiGTPHeadlines\?\.dwellMs \|\| 5000\) : 3000/);
  assert.match(live,/const BROADCAST_ROTATE_GAP_MS = 3000/);
  assert.match(css,/\.gnw-onair-caption\.is-live-broadcast-caption \{ transition-duration:500ms; \}/);
});
