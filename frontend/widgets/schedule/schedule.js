/* 주요일정 widget: US economic and earnings calendar, one line per event.
   US only. Data: GaemiGTPSchedule.setItems([...]) with
     economic: { time, title, importance: 1-3, actual, forecast, previous }
     earnings: { kind: 'earnings', time, title, session: 'before'|'after',
                 eps_actual, eps_forecast, revenue_actual, revenue_forecast }
     holiday:  { holiday: true, time, title }
     dividend: { kind: 'dividend', time (ex-date), title, actual (this), previous (last) }
     ipo:      { kind: 'ipo', time, title, actual (offer price), forecast (price range) }
   time is an ISO timestamp, shown in Korean time.
   Tabs: 오늘 (today, 더보기 opens the next days), 주별 (this week), 월별 (this month). */
(function () {
  'use strict';
  const KST = 9 * 3600 * 1000;
  const DAY = 86400000;
  const WEEKDAYS = ['일요일', '월요일', '화요일', '수요일', '목요일', '금요일', '토요일'];
  let items = [];
  // day: Korean date at 00:00 (UTC ms); null means today.
  const state = { period: 'today', day: null, more: false, recording: false };
  const esc = v => String(v == null ? '' : v).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#039;' }[c]));
  const kst = ms => new Date(ms + KST);                      // read with getUTC* = Korean wall clock
  const today = () => { const d = kst(Date.now()); return Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()); };
  const dayOf = ms => { const d = kst(ms); return Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()); };
  const pad = n => String(n).padStart(2, '0');
  const num = v => { const n = parseFloat(String(v ?? '').replace(/[^0-9.+-]/g, '')); return Number.isFinite(n) ? n : null; };

  function range() {
    const start = state.day ?? today();
    if (state.period === 'week') {
      const d = new Date(start); const monday = start - ((d.getUTCDay() + 6) % 7) * DAY;
      return [monday, monday + 7 * DAY];
    }
    if (state.period === 'month') {
      const d = new Date(start);
      return [Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 1), Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 1)];
    }
    return [start, start + (state.more ? 7 : 1) * DAY];      // 오늘, or today and the next six after 더보기
  }
  function visible() {
    const [from, to] = state.recording ? [-Infinity, Infinity] : range();
    return items.filter(i => i && typeof i.title === 'string' && Number.isFinite(Date.parse(i.time)))
      .filter(i => { const d = dayOf(Date.parse(i.time)); return d >= from && d < to; })
      .sort((a, b) => Date.parse(a.time) - Date.parse(b.time));
  }
  // One line per event: time · name · 발표 · 예상 · 이전 (the name is cut with … when narrow).
  function cell(value, cls) {
    return '<span class="gsc-cell' + (cls || '') + '">' + (value != null && value !== '' ? esc(value) : '–') + '</span>';
  }
  function tone(actual, forecast) {
    const a = num(actual), f = num(forecast);
    return a != null && f != null && a !== f ? (a > f ? ' gsc-val--up' : ' gsc-val--down') : '';
  }
  function card(item) {
    const d = kst(Date.parse(item.time));
    let time = pad(d.getUTCHours()) + ':' + pad(d.getUTCMinutes());
    if (item.holiday) {
      return '<div class="gsc-row"><span class="gsc-time">휴장</span><span class="gsc-name">' + esc(item.title) + '</span></div>';
    }
    if (item.kind === 'fed_event' || item.kind === 'president_event' || item.kind === 'kr_ipo' || item.kind === 'earnings_call') {
      const title = item.kind === 'fed_event' && item.speaker ? '연준 위원 ' + item.speaker : item.title;
      const detail = [item.title, item.detail].filter(Boolean).join(' · ');
      return '<div class="gsc-row gsc-row--event"><span class="gsc-time">' + time + '</span>'
        + '<span class="gsc-name" title="' + esc(detail) + '">' + esc(title) + '</span></div>';
    }
    if (Array.isArray(item.periods) && item.periods.length === 2 &&
        item.periods[0]?.period === '전월비' && item.periods[1]?.period === '전년비') {
      const readings = item.periods.map((p,index) => {
        const released = p.actual != null && p.actual !== '';
        const name = index === 0 ? '<span class="gsc-period-title">' + esc(item.title) + '</span>' : '';
        return '<span class="gsc-name gsc-period-name" title="' + esc(item.title + ' ' + p.period) + '">'
          + name + '<span class="gsc-period-label">' + esc(p.period) + '</span></span>'
          + cell(released ? p.actual : '', ' gsc-cell--actual' + (released ? tone(p.actual, p.forecast) : ''))
          + cell(p.forecast) + cell(p.previous,' gsc-period-last');
      }).join('');
      return '<div class="gsc-row gsc-row--periods"><span class="gsc-time">' + time + '</span>' + readings + '</div>';
    }
    let actual = item.actual, forecast = item.forecast, previous = item.previous;
    let sessionLabel = '';
    if (item.kind === 'earnings') {
      // TradingView's ISO timestamp is the scheduled time. Keep it visible;
      // show 장 전/장 후 as secondary context instead of replacing the clock.
      sessionLabel = item.session === 'before' ? '장 전' : item.session === 'after' ? '장 후' : '';
      // A stand-in clock (time_tbd, e.g. 21:00 for an after-close report) is not shown.
      // Once results are in, the time is no longer unknown: show 발표 instead of 미정.
      if (item.time_tbd === true) {
        time = item.eps_actual != null && item.eps_actual !== '' ? '발표' : '미정';
        sessionLabel = item.session === 'before' ? '장 시작 전' : item.session === 'after' ? '장 마감 후' : '';
      }
      actual = item.eps_actual; forecast = item.eps_forecast; previous = null;
    }
    if (item.kind === 'dividend') time = '배당락';
    if (item.kind === 'ipo') time = '상장';
    const released = actual != null && actual !== '';
    return '<div class="gsc-row"><span class="gsc-time">' + time + '</span>'
      + '<span class="gsc-name" title="' + esc(item.title) + '">' + esc(item.title)
      + (sessionLabel ? '<span class="gsc-session">' + sessionLabel + '</span>' : '') + '</span>'
      + cell(released ? actual : '', ' gsc-cell--actual' + (released ? tone(actual, forecast) : ''))
      + cell(forecast) + cell(previous) + '</div>';
  }
  // Date on the left and the column labels on the right, on one line.
  function header(date) {
    return '<div class="gsc-row gsc-row--head"><h3 class="gsc-day__title">' + date + '</h3>'
      + '<span class="gsc-cell">발표</span><span class="gsc-cell">예상</span><span class="gsc-cell">이전</span></div>';
  }
  function list() {
    const rows = visible();
    if (!items.length) return '<div class="gsc-placeholder">주요일정이 여기에 표시됩니다</div>';
    if (!rows.length) return '<div class="gsc-placeholder">일정이 없어요</div>';
    const days = new Map();
    for (const item of rows) {
      const k = dayOf(Date.parse(item.time));
      if (!days.has(k)) days.set(k, []);
      days.get(k).push(item);
    }
    const all = [...days];
    return all.map(([k, dayItems]) => {
      const d = new Date(k);
      const date = (d.getUTCMonth() + 1) + '월 ' + d.getUTCDate() + '일 ' + WEEKDAYS[d.getUTCDay()];
      return '<section class="gsc-day"><div class="gsc-rows">' + header(date) + dayItems.map(card).join('') + '</div></section>';
    }).join('');
  }
  function more() {
    return !state.recording && state.period === 'today' ? '<button type="button" class="gsc-more" data-gsc-more>' + (state.more ? '접기' : '더보기') + '</button>' : '';
  }
  function controls() {
    return '<div class="gsc-tabs">' + (state.recording ? [['today', '오늘'], ['week', '주별'], ['month', '월별'], ['all','전체']] : [['today', '오늘'], ['week', '주별'], ['month', '월별']]).map(([v, l]) =>
      '<button type="button" class="gsc-tab' + (state.period === v ? ' is-active' : '') + '" data-gsc-period="' + v + '">' + l + '</button>').join('') + '</div>';
  }
  function renderHost(host) {
    host.innerHTML = '<div class="gsc">' + controls() + '<div class="gsc-list">' + list() + '</div>' + (items.length ? more() : '') + '</div>';
  }
  function render() {
    document.querySelectorAll('[data-schedule-root]').forEach(renderHost);
  }
  // Recording uses the very same weekly widget, with only the selected rows.
  function renderSnapshot(host,next,startMs,period='week'){
    if(!host?.isConnected||!Array.isArray(next)||!Number.isFinite(startMs))return false;
    const savedItems=items,savedState={...state};
    try{items=next;state.period=['today','week','month','all'].includes(period)?period:'week';state.day=dayOf(startMs);state.more=false;state.recording=true;renderHost(host);return true;}
    finally{items=savedItems;Object.assign(state,savedState);}
  }
  function setItems(next) { items = Array.isArray(next) ? next : []; render(); }
  document.addEventListener('click', event => {
    const t = event.target.closest?.('[data-gsc-period],[data-gsc-more],[data-schedule-toggle],[data-schedule-close]');
    if (!t) return;
    if (t.matches('[data-schedule-close]')) { window.GaemiGTPWidgetDock?.remove?.('schedule'); return; }
    if (t.matches('[data-schedule-toggle]')) {
      const open = t.getAttribute('aria-expanded') !== 'false';
      t.setAttribute('aria-expanded', String(!open));
      t.setAttribute('aria-label', '주요일정 ' + (open ? '펼치기' : '접기'));
      t.title = t.getAttribute('aria-label');
      const target = document.getElementById(t.getAttribute('aria-controls'));
      if (target) target.hidden = open;
      return;
    }
    if (t.matches('[data-gsc-more]')) { state.more = !state.more; render(); return; }
    if (t.dataset.gscPeriod) { state.period = t.dataset.gscPeriod; state.more = false; }
    render();
  });
  // US economic calendar from the server (/news/calendar/us); refreshed every 30 seconds while
  // the widget is on screen so released numbers (발표) appear without a reload.
  let loading = null;
  function load() {
    if (loading || !document.querySelector('[data-schedule-root]') || typeof fetch !== 'function') return loading;
    loading = fetch('/news/calendar/us', { cache: 'no-store' })
      .then(r => (r.ok ? r.json() : null))
      .then(data => { if (data?.ok && Array.isArray(data.items)) setItems(data.items); })
      .catch(() => {})
      .finally(() => { loading = null; });
    return loading;
  }
  if (!document.documentElement?.hasAttribute?.('data-recording-snapshot')) {
    setInterval(load, 30000);
    window.addEventListener('gaemi:widget-change', load);
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => { render(); load(); });
    else { render(); load(); }
  }
  window.GaemiGTPSchedule = { setItems, render, load, renderSnapshot, setDay: ms => { state.day = ms == null ? null : dayOf(ms); render(); } };
}());
