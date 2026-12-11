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
  let loading = null;

  const host = () => document.querySelector('[data-central-widget-id="news-caption"] [data-news-caption-title]');
  function createRoller(host, nextTitle) {
    let timer = null;
    function show() {
      const box = host();
      const title = box && nextTitle();
      if (!title) { schedule(DWELL); return; }
      box.classList.add('hl-roll');
      const next = document.createElement('span');
      next.className = 'hl-item hl-item--enter';
      next.textContent = title;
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
    return show;
  }

  const show = createRoller(host, () => {
    if (!items.length) return '';
    index = (index + 1) % items.length;
    return items[index].title;
  });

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
            const subject = row.ai?.market ? row.ai.name || row.markets?.[0]
              : news?.relatedStockName?.(symbol) || row.ai?.name || symbol;
            const hasSubject = subject && (row.ai?.market
              ? keyword.toLowerCase() === subject.toLowerCase() || keyword.toLowerCase().startsWith(subject.toLowerCase() + ' ')
              : keyword.toLowerCase().includes(subject.toLowerCase()));
            const title = subject && !hasSubject ? subject + ' ' + keyword : keyword;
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

  const securitiesHost = () => document.querySelector('[data-central-widget-id="securities-caption"] [data-news-caption-title]');
  let securities = [];
  let securitiesIndex = -1;
  let securitiesLoading = false;
  const showSecurities = createRoller(securitiesHost, () => {
    if (!securities.length) return '';
    securitiesIndex = (securitiesIndex + 1) % securities.length;
    const { title, source } = securities[securitiesIndex];
    return source ? title + ' - ' + source : title;
  });

  async function loadSecurities() {
    const box = securitiesHost();
    if (!box || securitiesLoading) return;
    securitiesLoading = true;
    try {
      const response = await fetch('/news/securities-headlines');
      if (!response.ok) throw new Error('securities_headlines_unavailable');
      const data = await response.json();
      const current = securities[securitiesIndex]?.title;
      securities = data.items;
      securitiesIndex = securities.findIndex(item => item.title === current);
      if (securities.length) showSecurities();
      else box.textContent = '최근 증권 헤드라인이 없습니다';
    } catch (_) {
      if (!securities.length) box.textContent = '증권 헤드라인을 불러오지 못했습니다';
    } finally {
      securitiesLoading = false;
    }
  }

  function startSecurities() {
    const box = securitiesHost();
    if (box && !box.querySelector('.hl-item')) loadSecurities();
  }
  window.addEventListener('gaemi:widget-change', startSecurities);
  document.addEventListener('DOMContentLoaded', startSecurities);
  setInterval(loadSecurities, REFRESH);

  window.GaemiGTPHeadlines = { load, hasItems: () => items.length > 0, items: () => items.slice() };
  window.addEventListener('gaemi:widget-change', () => { if (host() && !items.length) load(); });
  setInterval(load, REFRESH);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', load); else load();
}());
