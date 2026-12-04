/* Loader for US macro headlines (Fed, White House, BEA) translated to Korean (Pages Function -> R2). */
(function () {
  'use strict';
  const ENDPOINT = '/news/macro/us';
  const TTL = 30000;
  let rows = [];
  let fetchedAt = 0;
  let pending = null;

  function load() {
    if (fetchedAt && Date.now() - fetchedAt < TTL) return Promise.resolve(rows);
    if (pending) return pending;
    pending = fetch(ENDPOINT, { cache: 'no-store' })
      .then(response => (response.ok ? response.json() : null))
      .then(data => {
        if (data?.ok === true && Array.isArray(data.items)) {
          const changed = JSON.stringify(data.items.map(r => r && r.id)) !== JSON.stringify(rows.map(r => r && r.id));
          rows = data.items;
          fetchedAt = Date.now();
          // Own 투자의견 / 실적 tags join the AI keyword rotation (industry map, 거래대금).
          if (changed) window.dispatchEvent(new CustomEvent('gaemi:us-news-ai', { detail: null }));
        }
        return rows;
      })
      .catch(() => rows)
      .finally(() => { pending = null; });
    return pending;
  }

  // Shaped like any other news item: the translated headline and the translated first
  // paragraph of the official release in the list (nothing else, so it can be read aloud);
  // the official link only in the detail view (기사 원문).
  function newsItems() {
    return rows.map(row => {
      const summary = String(row.summary || '').trim();
      return {
      id: row.id, category: row.category, title: row.title,
      summary: summary ? summary.split(/\n\s*\n/)[0] : '',
      // Korean only (it is read aloud); the original is reached through the 기사 원문 link.
      body: summary,
      source: row.source, published_at: row.published_at, time: '', url: row.url,
      // 관련 종목 / 이슈 / 시장 labelled on the server by fixed rules (backend/news_rules.py).
      tickers: (Array.isArray(row.tickers) ? row.tickers : []).map(t => '$' + String(t).replace(/^\$/, '')),
      issues: Array.isArray(row.issues) ? row.issues : [],
      markets: Array.isArray(row.markets) ? row.markets : [], industries: [],
      // Short Toss-style label for boards (empty when no rule fits).
      keyword: typeof row.keyword === 'string' ? row.keyword : ''
      };
    });
  }

  window.GaemiGTPUsMacroNews = { load, newsItems, rows: () => rows };
}());
