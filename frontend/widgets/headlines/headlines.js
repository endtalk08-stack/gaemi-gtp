/* Rotates existing FinancialJuice, market, industry, and stock news keywords. */
(function () {
  'use strict';
  const DWELL = 5000;          // ms each headline stays
  const REFRESH = 180000;      // new list every 3 minutes
  const MAX_AGE = 24 * 60 * 60 * 1000;
  const MAX_ITEMS = 30;
  let items = [];
  let wireItems = [];
  let index = -1;
  let timer = null;
  let loading = null;

  const host = () => document.querySelector('[data-central-widget-id="news-caption"] [data-news-caption-title]');
  function show() {
    const box = host();
    if (!box || !items.length) { schedule(DWELL); return; }
    index = (index + 1) % items.length;
    box.classList.add('hl-roll');
    const next = document.createElement('span');
    next.className = 'hl-item hl-item--enter';
    next.textContent = items[index].title;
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

  const cleanKeyword = value => typeof value === 'string'
    ? value.replace(/^#+/, '').trim().replace(/\s+/g, ' ') : '';

  function load() {
    if (loading || typeof fetch !== 'function') return loading;
    const macro = window.GaemiGTPUsMacroNews;
    const ai = window.GaemiGTPUsNewsAi;
    const news = window.GaemiGTPNewsWidget;
    const wire = fetch('/news/headlines', { cache: 'no-store' })
      .then(r => (r.ok ? r.json() : null));
    loading = Promise.allSettled([wire, macro?.load?.(), ai?.load?.(), news?.loadRelatedRankingNames?.()])
      .then(([wireResult]) => {
        if (wireResult.status === 'fulfilled' && Array.isArray(wireResult.value?.items)) {
          wireItems = wireResult.value.items;
        }
        const own = [...(macro?.newsItems?.() || []), ...(ai?.newsItems?.() || [])]
          .filter(row => row.source === '개미지티피')
          .map(row => {
            const keyword = cleanKeyword(ai?.ownTag?.(row.category, row.issues))
              || cleanKeyword(row.keyword) || cleanKeyword(row.ai?.headline_keyword)
              || (row.issues || []).map(cleanKeyword).find(Boolean);
            if (!keyword) return null;
            const symbol = (row.tickers?.[0] || row.ai?.symbol || '').replace(/^\$/, '');
            const subject = row.ai?.market ? row.markets?.[0]
              : news?.relatedStockName?.(symbol) || row.ai?.name || symbol;
            const title = subject && !keyword.toLowerCase().includes(subject.toLowerCase())
              ? subject + ' ' + keyword : keyword;
            return { title, published_at: row.ai_analyzed_at || row.published_at };
          }).filter(Boolean);
        const now = Date.now();
        const seen = new Set();
        const currentTitle = items[index]?.title;
        const next = [...wireItems, ...own].filter(item => {
          const at = Date.parse(item?.published_at);
          return typeof item?.title === 'string' && item.title.trim()
            && at >= now - MAX_AGE && at <= now + 300000;
        }).sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at))
          .filter(item => {
            const key = item.title.replace(/\s+/g, '').toLowerCase();
            if (seen.has(key)) return false;
            seen.add(key);
            return true;
          }).slice(0, MAX_ITEMS);
        const first = !items.length;
        items = next;
        index = items.findIndex(item => item.title === currentTitle);
        if (first && items.length) show();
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
