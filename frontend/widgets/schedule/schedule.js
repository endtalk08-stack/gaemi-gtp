/* 주요일정: calendar list (country · period · date · importance) for the left sidebar and the widget.
   US only. Data: GaemiGTPSchedule.setItems([...]) with
     economic: { time, title, importance: 1-3, actual, forecast, previous }
     earnings: { kind: 'earnings', time, title, session: 'before'|'after',
                 eps_actual, eps_forecast, revenue_actual, revenue_forecast }
     holiday:  { holiday: true, time, title }
   time is an ISO timestamp, shown in Korean time. The first day is shown; 더보기 opens the rest. */
(function () {
  'use strict';
  const KST = 9 * 3600 * 1000;
  const DAY = 86400000;
  const WEEKDAYS = ['일요일', '월요일', '화요일', '수요일', '목요일', '금요일', '토요일'];
  let items = [];
  // day: Korean date at 00:00 (UTC ms); from/to: 사용자 지정 range (Korean dates).
  const state = { period: 'all', minStars: 0, day: null, from: null, to: null, more: false };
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
    if (state.period === 'custom') {
      const from = state.from ?? start, to = state.to ?? from;
      return [Math.min(from, to), Math.max(from, to) + DAY];
    }
    if (state.period === 'month') {
      const d = new Date(start);
      return [Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 1), Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 1)];
    }
    return [start, start + 7 * DAY];                         // 전체: the selected day and the next six
  }
  function visible() {
    const [from, to] = range();
    return items.filter(i => i && typeof i.title === 'string' && Number.isFinite(Date.parse(i.time)))
      .filter(i => { const d = dayOf(Date.parse(i.time)); return d >= from && d < to; })
      .filter(i => i.holiday || !state.minStars || (i.importance || 0) === state.minStars)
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
    const shown = state.more ? all : all.slice(0, 1);
    return shown.map(([k, dayItems]) => {
      const d = new Date(k);
      return '<section class="gsc-day"><h3 class="gsc-day__title">' + (d.getUTCMonth() + 1) + '월 ' + d.getUTCDate() + '일 ' + WEEKDAYS[d.getUTCDay()] + '</h3>'
        + dayItems.map(card).join('') + '</section>';
    }).join('')
      + (all.length > 1 ? '<button type="button" class="gsc-more" data-gsc-more>' + (state.more ? '접기' : '더보기') + '</button>' : '');
  }
  function controls() {
    const day = new Date(state.day ?? today());
    const chip = (group, value, label) => '<button type="button" class="gsc-chip' + (state[group] === value ? ' is-active' : '') + '" data-gsc-' + group + '="' + value + '">' + label + '</button>';
    const iso = ms => { const x = new Date(ms); return x.getUTCFullYear() + '-' + pad(x.getUTCMonth() + 1) + '-' + pad(x.getUTCDate()); };
    const custom = state.period === 'custom'
      ? '<div class="gsc-range"><input type="date" data-gsc-from value="' + iso(state.from ?? (state.day ?? today())) + '">'
        + '<span>~</span><input type="date" data-gsc-to value="' + iso(state.to ?? (state.from ?? (state.day ?? today()))) + '"></div>' : '';
    return '<div class="gsc-controls">'
      + '<div class="gsc-tabs">' + [['all', '전체'], ['week', '주별'], ['month', '월별'], ['custom', '사용자 지정']].map(([v, l]) =>
          '<button type="button" class="gsc-tab' + (state.period === v ? ' is-active' : '') + '" data-gsc-period="' + v + '">' + l + '</button>').join('') + '</div>'
      + custom
      + (state.period === 'custom' ? '' : '<div class="gsc-date"><button type="button" class="gsc-icon" data-gsc-move="-1" aria-label="이전 날짜">‹</button>'
        + '<span class="gsc-date__text">' + day.getUTCFullYear() + '.' + pad(day.getUTCMonth() + 1) + '.' + pad(day.getUTCDate()) + '</span>'
        + '<button type="button" class="gsc-icon" data-gsc-move="1" aria-label="다음 날짜">›</button>'
        + '<button type="button" class="gsc-today" data-gsc-today>오늘</button></div>')
      + '<div class="gsc-stars-filter">' + [[0, '전체'], [3, '★★★'], [2, '★★'], [1, '★']].map(([v, l]) =>
          '<button type="button" class="gsc-chip' + (state.minStars === v ? ' is-active' : '') + '" data-gsc-stars="' + v + '">' + l + '</button>').join('') + '</div>'
      + '</div>';
  }
  function render() {
    document.querySelectorAll('[data-schedule-root]').forEach(host => {
      host.innerHTML = '<div class="gsc">' + controls() + '<div class="gsc-list">' + list() + '</div></div>';
    });
  }
  function setItems(next) { items = Array.isArray(next) ? next : []; render(); }
  document.addEventListener('click', event => {
    const t = event.target.closest?.('[data-gsc-period],[data-gsc-move],[data-gsc-today],[data-gsc-stars],[data-gsc-more],[data-schedule-toggle],[data-schedule-close]');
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
    if (t.dataset.gscStars != null) state.minStars = Number(t.dataset.gscStars);
    if (t.dataset.gscMove) state.day = (state.day ?? today()) + Number(t.dataset.gscMove) * DAY;
    if (t.matches('[data-gsc-today]')) state.day = null;
    render();
  });
  // 사용자 지정: date inputs (Korean dates).
  document.addEventListener('change', event => {
    const input = event.target.closest?.('[data-gsc-from],[data-gsc-to]');
    if (!input || !input.value) return;
    const ms = Date.parse(input.value + 'T00:00:00Z');
    if (!Number.isFinite(ms)) return;
    if (input.matches('[data-gsc-from]')) state.from = ms; else state.to = ms;
    render();
  });
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', render); else render();
  window.GaemiGTPSchedule = { setItems, render, setDay: ms => { state.day = ms == null ? null : dayOf(ms); render(); } };
}());
