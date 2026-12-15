/* 일정 헤드라인: the 주요일정 events of one US trading day, one line at a time ("22:30 소매판매").
   The day runs from one US regular close (16:00 New York, 06:00 KST in winter, 05:00 in summer)
   to the next, so an evening broadcast keeps the whole night through the next morning's close.
   Same data as the 주요일정 widget (/news/calendar/us) and the same roller as the 헤드라인 widgets.
   장 후 실적 belong to the day whose close they follow, so tonight's after-close reports (early
   next morning in Korea) stay in tonight's list, at the end. Earnings with no set time show 장 전/장 후
   instead of a clock. Events with no real clock (배당락, 상장, 휴장) are left out. */
(function () {
  'use strict';
  const KST = 9 * 3600 * 1000;
  const REFRESH = 60000;
  const pad = n => String(n).padStart(2, '0');
  let titles = [];
  let index = -1;
  let loading = null;

  const nyParts = new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/New_York', hourCycle: 'h23',
    year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit'
  });
  function newYork(ms) {
    const p = Object.fromEntries(nyParts.formatToParts(new Date(ms)).map(part => [part.type, part.value]));
    return { year: +p.year, month: +p.month, day: +p.day,
      offset: Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour % 24, +p.minute, +p.second) - Math.floor(ms / 1000) * 1000 };
  }
  // A New York wall-clock time (16:00 by default, the close) on the given date, as UTC ms.
  function closeOn(year, month, day, hour = 16, minute = 0) {
    const guess = Date.UTC(year, month - 1, day, hour, minute);
    return guess - newYork(guess).offset;
  }
  const onNyDate = (ms, hour, minute) => { const ny = newYork(ms); return closeOn(ny.year, ny.month, ny.day, hour, minute); };
  // [previous close, next close]: the trading day that now belongs to.
  function tradingDay(now) {
    const ny = newYork(now);
    let end = closeOn(ny.year, ny.month, ny.day);
    if (now >= end) end = closeOn(ny.year, ny.month, ny.day + 1);
    const before = newYork(end - 86400000);
    return [closeOn(before.year, before.month, before.day), end];
  }

  function line(item) {
    if (!item || typeof item.title !== 'string' || !item.title.trim()) return null;
    if (item.holiday || item.kind === 'dividend' || item.kind === 'ipo') return null;
    const at = Date.parse(item.time);
    if (!Number.isFinite(at)) return null;
    const d = new Date(at + KST);
    let time = pad(d.getUTCHours()) + ':' + pad(d.getUTCMinutes());
    // "(속보)" (TradingView Adv/Flash) reads as breaking news on air; this broadcast is not first with it.
    let name = item.title.replace(/\s*\(속보\)/g, '').trim();
    let key = at;                                    // where it sits in the day's order
    if (item.kind === 'fed_event' && item.speaker) name = '연준 위원 ' + item.speaker;
    if (item.kind === 'earnings') {
      name += ' 실적';
      // 장 후: at that New York date's close (the end of its trading day). 장 전 with no set time: at the open.
      if (item.session === 'after') key = onNyDate(at, 16, 0);
      if (item.time_tbd === true) {
        if (item.session === 'after') time = '장 후';
        else if (item.session === 'before') { time = '장 전'; key = onNyDate(at, 9, 30); }
        else return null;                            // no clock and no session: nothing true to show
      }
    }
    return { at, key, title: time + ' ' + name };
  }
  // Calendar rows -> this trading day's lines in time order.
  function titlesFor(items, now) {
    const [from, to] = tradingDay(now);
    return (Array.isArray(items) ? items : []).map(line)
      .filter(row => row && row.key > from && row.key <= to)
      .sort((a, b) => a.key - b.key || a.at - b.at)
      .map(row => row.title);
  }

  const host = () => document.querySelector('[data-central-widget-id="schedule-caption"] [data-news-caption-title]');
  let show = null;
  function roller() {
    if (!show && window.GaemiGTPHeadlines?.createRoller) {
      show = window.GaemiGTPHeadlines.createRoller(host, () => {
        if (!titles.length) return '';
        index = (index + 1) % titles.length;
        return titles[index];
      });
    }
    return show;
  }

  function setItems(items) {
    const current = titles[index];
    const first = !titles.length;
    titles = titlesFor(items, Date.now());
    index = titles.indexOf(current);
    const box = host();
    if (!box) return;
    if (!titles.length) {
      box.querySelectorAll('.hl-item').forEach(item => item.remove());
      box.textContent = '오늘 일정이 없습니다';
      return;
    }
    if (first || !box.querySelector('.hl-item')) roller()?.();
  }

  function load() {
    if (loading || !host() || typeof fetch !== 'function') return loading;
    loading = fetch('/news/calendar/us', { cache: 'no-store' })
      .then(r => (r.ok ? r.json() : null))
      .then(data => { if (data?.ok && Array.isArray(data.items)) setItems(data.items); })
      .catch(() => {})
      .finally(() => { loading = null; });
    return loading;
  }

  window.GaemiGTPScheduleCaption = { load, setItems, titlesFor, tradingDay, titles: () => titles.slice() };
  window.addEventListener('gaemi:widget-change', () => { if (host() && !host().querySelector('.hl-item')) load(); });
  setInterval(load, REFRESH);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', load); else load();
}());
