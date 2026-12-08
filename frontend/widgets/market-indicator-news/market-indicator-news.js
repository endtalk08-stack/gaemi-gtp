/* Show existing economic-indicator own news on the market cards named by its related-markets field.
   This is display-only: it does not read or modify keywords, issues, prompts, or collection. */
(function () {
  'use strict';

  const MAX_AGE_MS = 24 * 60 * 60 * 1000;
  const ROTATE_MS = 7000;
  const MARKET_CARDS = {
    '나스닥100': ['qqq'], '나스닥': ['qqq'],
    's&p500': ['spy'],
    '다우': ['dia'], '다우존스': ['dia'],
    '미국채': ['us-2y', 'us-10y'], '미국국채': ['us-2y', 'us-10y'],
    '미국2년물': ['us-2y'], '미국2년물국채금리': ['us-2y'],
    '미국10년물': ['us-10y'], '미국10년물국채금리': ['us-10y'],
    '달러': ['dollar-index'], 'dxy': ['dollar-index'], '달러인덱스': ['dollar-index'],
    '달러/원': ['usdkrw'], 'usd/krw': ['usdkrw'],
    'wti': ['wti'], 'wti유가': ['wti'],
    '금': ['gold'],
    '필라델피아반도체': ['sox'], 'sox': ['sox'],
    '비트코인': ['btc-usd', 'btc-krw'], 'btc': ['btc-usd', 'btc-krw']
  };

  function normalizeMarket(value) {
    return String(value || '').trim().toLowerCase().replace(/\\s+/g, '');
  }

  function cardsForMarkets(markets) {
    const ids = new Set();
    for (const market of Array.isArray(markets) ? markets : []) {
      for (const id of MARKET_CARDS[normalizeMarket(market)] || []) ids.add(id);
    }
    return [...ids];
  }

  function byCard(rows, now = Date.now()) {
    const out = {};
    const fresh = (Array.isArray(rows) ? rows : [])
      .filter(row => row && row.source === '개미지티피' && row.category === '지표' &&
        typeof row.title === 'string' && row.title.trim())
      .map(row => ({ row, at: Date.parse(row.published_at) }))
      .filter(entry => Number.isFinite(entry.at) && now - entry.at <= MAX_AGE_MS && now - entry.at >= -300000)
      .sort((a, b) => b.at - a.at);

    for (const { row, at } of fresh) {
      const entry = { id: String(row.id || row.published_at), title: row.title.trim(), at: row.published_at };
      for (const id of cardsForMarkets(row.markets)) {
        const list = out[id] || (out[id] = []);
        if (!list.some(item => item.id === entry.id)) list.push(entry);
      }
    }
    for (const id of Object.keys(out)) out[id] = out[id].slice(0, 6);
    return out;
  }

  let latest = {};

  function paint(now = Date.now()) {
    document.querySelectorAll('.central-widget-card--kospi[data-central-widget-id]').forEach(card => {
      const entries = latest[card.dataset.centralWidgetId] || [];
      let line = card.querySelector('[data-indicator-own-news]');
      if (!entries.length) {
        line?.remove();
        return;
      }
      if (!line) {
        line = document.createElement('div');
        line.className = 'central-widget-card__indicator-own-news';
        line.dataset.indicatorOwnNews = '';
        card.appendChild(line);
      }
      const index = entries.length > 1 ? Math.floor(now / ROTATE_MS) % entries.length : 0;
      const entry = entries[index];
      if (line.dataset.indicatorOwnNewsId !== entry.id) {
        line.dataset.indicatorOwnNewsId = entry.id;
        line.textContent = entry.title;
      }
      line.title = entry.title;
      line.setAttribute('aria-label', '경제지표 발표 뉴스: ' + entry.title);
    });
  }

  async function refresh() {
    const feed = window.GaemiGTPUsMacroNews;
    if (!feed?.load) return;
    try {
      latest = byCard(await feed.load());
    } catch (_) {
      // Keep the last valid display if the news endpoint is temporarily unavailable.
    }
    paint();
  }

  window.addEventListener('gaemi:widget-change', () => { paint(); void refresh(); });
  window.addEventListener('gaemi:us-news-ai', () => { void refresh(); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) void refresh(); });
  window.setInterval(() => {
    if (!document.hidden) {
      paint();
      void refresh();
    }
  }, 60000);
  window.setInterval(() => { if (!document.hidden) paint(); }, 5000);
  window.GaemiGTPIndicatorOwnNews = { refresh, paint, byCard, cardsForMarkets };
  void refresh();
}());
