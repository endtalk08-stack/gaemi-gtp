/* 헤드라인 caption widget: Korean top stories (/news/headlines, Google News RSS) rolling up one
   line at a time, for the broadcast. A long title slides sideways so it can be read to the end.
   Uses the existing news-caption card ([data-news-caption-title]). */
(function () {
  'use strict';
  const DWELL = 5000;          // ms each headline stays
  const REFRESH = 180000;      // new list every 3 minutes
  let items = [];
  let index = -1;
  let timer = null;
  let loading = null;

  const host = () => document.querySelector('[data-central-widget-id="news-caption"] [data-news-caption-title]');
  function translatedTime(item) {
    const date = new Date(item?.translated_at || '');
    if (Number.isNaN(date.getTime())) return '';
    return new Intl.DateTimeFormat('ko-KR', {
      timeZone: 'Asia/Seoul', hour: '2-digit', minute: '2-digit', hour12: false
    }).format(date);
  }
  const label = item => {
    const time = translatedTime(item);
    return item.title + (item.source ? '  ·  ' + item.source : '')
      + (time ? '  ·  번역 ' + time : '');
  };

  function show() {
    const box = host();
    if (!box || !items.length) { schedule(DWELL); return; }
    index = (index + 1) % items.length;
    box.classList.add('hl-roll');
    const next = document.createElement('span');
    next.className = 'hl-item hl-item--enter';
    next.textContent = label(items[index]);
    box.querySelectorAll('.hl-item').forEach(old => {
      old.classList.add('hl-item--leave');
      setTimeout(() => old.remove(), 600);
    });
    if (!box.querySelector('.hl-item')) box.textContent = '';
    box.appendChild(next);
    requestAnimationFrame(() => requestAnimationFrame(() => next.classList.remove('hl-item--enter')));
    // Too long for one line: after it settles, slide it left to reveal the end.
    let extra = 0;
    let overflow = next.scrollWidth - box.clientWidth;
    if (overflow > 8) {
      // Start a long title at the left edge (centred text would cut its beginning), then slide.
      next.classList.add('hl-item--long');
      overflow = next.scrollWidth - box.clientWidth;
      extra = Math.min(12000, overflow * 18);
      setTimeout(() => {
        next.style.transition = 'transform ' + extra + 'ms linear';
        next.style.transform = 'translateX(' + (-overflow) + 'px)';
      }, 1200);
      extra += 1200;
    }
    schedule(DWELL + extra);
  }

  function schedule(ms) {
    clearTimeout(timer);
    timer = setTimeout(show, ms);
  }

  function load() {
    if (loading || typeof fetch !== 'function') return loading;
    loading = fetch('/news/headlines', { cache: 'no-store' })
      .then(r => (r.ok ? r.json() : null))
      .then(data => {
        const next = (data?.items || []).filter(i => i && typeof i.title === 'string' && i.title.trim());
        if (next.length) {
          const first = !items.length;
          items = next;
          if (first) { index = -1; show(); }
        }
      })
      .catch(() => {})
      .finally(() => { loading = null; });
    return loading;
  }

  window.GaemiGTPHeadlines = { load, hasItems: () => items.length > 0, items: () => items.slice() };
  window.addEventListener('gaemi:widget-change', () => { if (host() && !items.length) load(); });
  setInterval(load, REFRESH);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', load); else load();
}());
