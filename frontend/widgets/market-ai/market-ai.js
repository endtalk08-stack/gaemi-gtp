/* Market AI move analysis on the market cards (나스닥, S&P, 다우, 10년물, 달러인덱스, 금, WTI, 환율):
   the keywords and the two lines written by backend/us_market_ai.py (Pages Function /news/ai/us/market).
   Shown as plain text under the card so every answer can be read and checked. */
(function () {
  'use strict';
  const ENDPOINT = '/news/ai/us/market';
  const MAX_AGE_MS = 24 * 3600 * 1000;   // one after-close analysis each US trading day (07:10 KST)
  const CARD_BY_ASSET = {
    usclose: 'qqq', nasdaq: 'qqq', sp500: 'spy', dow: 'dia', us10y: 'us-10y', dxy: 'dollar-index', gold: 'gold', wti: 'wti', usdkrw: 'usdkrw'
  };

  function byCard(data, now = Date.now()) {
    const out = {};
    for (const item of Array.isArray(data?.items) ? data.items : []) {
      const id = CARD_BY_ASSET[item?.asset];
      if (!id || !Array.isArray(item.keywords) || !Array.isArray(item.lines)) continue;
      const at = Date.parse(item.generated_at);
      if (Number.isFinite(at) && now - at > MAX_AGE_MS) continue;
      const keywords = item.keywords.filter(k => typeof k === 'string' && k.trim()).slice(0, 3);
      const lines = item.lines.filter(l => typeof l === 'string' && l.trim());
      if (item.asset !== 'usclose' && item.article_format !== 'market_free_summary') lines.splice(3);
      if (keywords.length && lines.length) out[id] = { keywords, lines, at: item.generated_at || '' };
    }
    return out;
  }

  let latest = {};
  function ensureStyle() {
    if (document.getElementById('gaemi-market-ai-style')) return;
    const style = document.createElement('style');
    style.id = 'gaemi-market-ai-style';
    style.textContent = '.central-widget-card__market-ai{margin-top:6px;color:#bfc3cb;font-size:12px;line-height:17px;'
      + 'text-align:left;word-break:keep-all;}'
      + '.central-widget-card__market-ai-keywords{color:#e5e7eb;font-weight:600;margin-bottom:2px;}';
    document.head.appendChild(style);
  }

  function paint() {
    ensureStyle();
    document.querySelectorAll('.central-widget-card--kospi[data-central-widget-id]').forEach(card => {
      const id = card.dataset.centralWidgetId;
      let block = card.querySelector('[data-market-ai]');
      const entry = latest[id];
      if (!entry) { block?.remove(); return; }
      if (!block) {
        block = document.createElement('div');
        block.className = 'central-widget-card__market-ai';
        block.dataset.marketAi = '';
        card.appendChild(block);
      }
      const keywords = entry.keywords.map(k => '#' + k.replace(/^#+/, '')).join(' ');
      const key = keywords + '|' + entry.lines.join('|');
      if (block.dataset.marketAiKey === key) return;
      block.dataset.marketAiKey = key;
      block.textContent = '';
      const kw = document.createElement('div');
      kw.className = 'central-widget-card__market-ai-keywords';
      kw.textContent = keywords;
      block.appendChild(kw);
      entry.lines.forEach(line => {
        const row = document.createElement('div');
        row.textContent = line;
        block.appendChild(row);
      });
      block.title = entry.at ? 'AI 분석 · ' + entry.at : 'AI 분석';
    });
  }

  async function refresh() {
    try {
      const response = await fetch(ENDPOINT, { cache: 'no-store' });
      const data = response.ok ? await response.json() : null;
      if (data?.ok === true) latest = byCard(data);
    } catch (_) {}
    paint();
  }

  if (typeof window !== 'undefined' && typeof document !== 'undefined') {
    window.addEventListener('gaemi:widget-change', () => { paint(); void refresh(); });
    document.addEventListener('visibilitychange', () => { if (!document.hidden) void refresh(); });
    window.setInterval(() => { if (!document.hidden) void refresh(); }, 60000);
    void refresh();
    window.GaemiGTPMarketAi = { refresh, paint, byCard };
  }
}());
