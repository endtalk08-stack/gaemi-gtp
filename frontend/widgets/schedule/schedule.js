/* 주요일정: calendar list (country · period · date · importance) for the left sidebar and the widget.
   US only. Data: GaemiGTPSchedule.setItems([...]) with
     economic: { time, title, importance: 1-3, actual, forecast, previous }
     earnings: { kind: 'earnings', time, title, session: 'before'|'after',
                 eps_actual, eps_forecast, revenue_actual, revenue_forecast }
     holiday:  { holiday: true, time, title }
   time is an ISO timestamp, shown in Korean time.
   Tabs: 오늘 (today, 더보기 opens the next days), 주별 (this week), 월별 (this month). */
(function () {
  'use strict';
  const KST = 9 * 3600 * 1000;
  const DAY = 86400000;
  const WEEKDAYS = ['일요일', '월요일', '화요일', '수요일', '목요일', '금요일', '토요일'];
  let items = [];
  // day: Korean date at 00:00 (UTC ms); from/to: 사용자 지정 range (Korean dates).
  const state = { period: 'today', day: null, more: false };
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
    const [from, to] = range();
    return items.filter(i => i && typeof i.title === 'string' && Number.isFinite(Date.parse(i.time)))
      .filter(i => { const d = dayOf(Date.parse(i.time)); return d >= from && d < to; })
      .sort((a, b) => Date.parse(a.time) - Date.parse(b.time));
  }
  function stars(n) {
    n = Math.max(0, Math.min(3, n || 0));
    return n ? '<span class="gsc-stars" aria-label="중요도 ' + n + '">' + '★'.repeat(n) + '<span class="gsc-stars__off">' + '★'.repeat(3 - n) + '</span></span>' : '';
  }
  function card(item) {
    const d = kst(Date.parse(item.time));
    const time = pad(d.getUTCHours()) + ':' + pad(d.getUTCMinutes());
    if (item.kind === 'earnings') {
      const when = item.session === 'before' ? '장 전' : item.session === 'after' ? '장 후' : time;
      const part = (label, actual, forecast) => {
        if (actual != null && actual !== '') {
          const a = num(actual), f = num(forecast);
          const tone = a != null && f != null && a !== f ? (a > f ? ' gsc-val--up' : ' gsc-val--down') : '';
          return label + ' <span class="gsc-val' + tone + '">' + esc(actual) + '</span>' + (forecast != null && forecast !== '' ? ' (예상: ' + esc(forecast) + ')' : '');
        }
        return forecast != null && forecast !== '' ? label + ' 예상: ' + esc(forecast) : '';
      };
      const released = (item.eps_actual != null && item.eps_actual !== '') || (item.revenue_actual != null && item.revenue_actual !== '');
      const parts = [part('EPS', item.eps_actual, item.eps_forecast), part('매출', item.revenue_actual, item.revenue_forecast)].filter(Boolean).join(' · ');
      return '<div class="gsc-card"><span class="gsc-card__time">' + when + '</span><div class="gsc-card__body">'
        + stars(item.importance) + '<div class="gsc-card__title">' + esc(item.title) + '</div>'
        + '<div class="gsc-card__line">' + (released ? '' : '<span class="gsc-card__pending">발표 예정</span> ') + parts + '</div></div></div>';
    }
    if (item.holiday) {
      return '<div class="gsc-card"><span class="gsc-card__time">휴장</span><div class="gsc-card__body"><div class="gsc-card__title">' + esc(item.title) + '</div></div></div>';
    }
    const released = item.actual != null && item.actual !== '';
    const a = num(item.actual), f = num(item.forecast);
    const tone = released && a != null && f != null && a !== f ? (a > f ? ' gsc-val--up' : ' gsc-val--down') : '';
    const extra = [item.forecast != null && item.forecast !== '' ? '예상: ' + esc(item.forecast) : '',
                   item.previous != null && item.previous !== '' ? '이전: ' + esc(item.previous) : ''].filter(Boolean).join(' ');
    return '<div class="gsc-card"><span class="gsc-card__time">' + time + '</span><div class="gsc-card__body">'
      + stars(item.importance) + '<div class="gsc-card__title">' + esc(item.title) + '</div>'
      + '<div class="gsc-card__line">'
      + (released ? '<span class="gsc-val' + tone + '">' + esc(item.actual) + '</span> ' : '<span class="gsc-card__pending">발표 예정</span> ')
      + (extra ? '<span class="gsc-card__extra">(' + extra + ')</span>' : '') + '</div></div></div>';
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
      return '<section class="gsc-day"><h3 class="gsc-day__title">' + (d.getUTCMonth() + 1) + '월 ' + d.getUTCDate() + '일 ' + WEEKDAYS[d.getUTCDay()] + '</h3>'
        + dayItems.map(card).join('') + '</section>';
    }).join('');
  }
  function more() {
    return state.period === 'today' ? '<button type="button" class="gsc-more" data-gsc-more>' + (state.more ? '접기' : '더보기') + '</button>' : '';
  }
  function controls() {
    return '<div class="gsc-tabs">' + [['today', '오늘'], ['week', '주별'], ['month', '월별']].map(([v, l]) =>
      '<button type="button" class="gsc-tab' + (state.period === v ? ' is-active' : '') + '" data-gsc-period="' + v + '">' + l + '</button>').join('') + '</div>';
  }
  function render() {
    document.querySelectorAll('[data-schedule-root]').forEach(host => {
      host.innerHTML = '<div class="gsc">' + controls() + '<div class="gsc-list">' + list() + '</div>' + (items.length ? more() : '') + '</div>';
    });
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
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', render); else render();
  window.GaemiGTPSchedule = { setItems, render, setDay: ms => { state.day = ms == null ? null : dayOf(ms); render(); } };
}());
