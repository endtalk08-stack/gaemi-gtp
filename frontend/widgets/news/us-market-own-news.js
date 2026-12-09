/* Independent loader for RSS-based market own-news (separate from MARKET.json). */
(function () {
  'use strict';
  const ENDPOINT = '/news/ai/us/market-news';
  const TTL = 30000;
  let rows = [];
  let fetchedAt = 0;
  let pending = null;

  function shape(row) {
    const body = String(row.body || (Array.isArray(row.lines) ? row.lines.join('\n\n') : '')).trim();
    const keyword = String(row.keyword || '').trim();
    return {
      id: 'market-own:' + String(row.id || ''),
      status: 'ok',
      category: String(row.category || ''),
      title: String(row.title || ''),
      summary: body,
      body,
      source: '개미지티피',
      provider: String(row.provider || 'InvestingLive'),
      published_at: String(row.published_at || ''),
      generated_at: String(row.generated_at || ''),
      ai_analyzed_at: String(row.generated_at || ''),
      ai: { market: true, marketOwn: true },
      url: String(row.url || ''),
      issues: keyword ? [keyword] : [],
      keyword,
      markets: Array.isArray(row.markets) ? row.markets : [],
      tickers: [],
      industries: []
    };
  }

  function load() {
    if (fetchedAt && Date.now() - fetchedAt < TTL) return Promise.resolve(rows);
    if (pending) return pending;
    pending = fetch(ENDPOINT, { cache: 'no-store' })
      .then(response => response.ok ? response.json() : null)
      .then(data => {
        if (data?.ok === true && Array.isArray(data.items)) {
          const next = data.items.map(shape).filter(item =>
            item.id !== 'market-own:' && item.category && item.body && item.keyword
            && Number.isFinite(Date.parse(item.ai_analyzed_at))
            && Number.isFinite(Date.parse(item.published_at))
            && Date.now() - Date.parse(item.published_at) <= 24 * 3600 * 1000
            && Date.now() - Date.parse(item.published_at) >= -10 * 60 * 1000
          );
          const changed = JSON.stringify(next.map(item => item.id)) !== JSON.stringify(rows.map(item => item.id));
          rows = next;
          fetchedAt = Date.now();
          if (changed) window.dispatchEvent(new CustomEvent('gaemi:market-own-news'));
        }
        return rows;
      })
      .catch(() => rows)
      .finally(() => { pending = null; });
    return pending;
  }

  function newsItems() { return rows.slice(); }
  window.GaemiGTPUsMarketOwnNews = { load, newsItems, rows: newsItems, shape };
}());
