/* 지표 자체뉴스의 기존 관련 이슈를 저장된 관련 시장에 연결해 시장 카드에 표시한다. */
(function () {
  'use strict';
  const MAX_AGE_MS = 24 * 3600 * 1000;
  const MAX_TAGS = 2;
  // Use the related markets already saved on each own-news row; do not infer from keyword text.
  const MARKET_CARDS = {
    '나스닥100': ['qqq'],
    'S&P500': ['spy'],
    '다우': ['dia'],
    '미 국채': ['us-2y', 'us-10y'],
    '달러': ['dollar-index', 'usdkrw'],
    'WTI 유가': ['wti'],
    '금': ['gold'],
    '필라델피아 반도체': ['sox'],
    '비트코인': ['btc-usd', 'btc-krw'],
    '비트코인': ['btc-usd', 'btc-krw']
  };

  function tagsByCard(rows, now = Date.now()) {
    const out = {};
    const fresh = (Array.isArray(rows) ? rows : [])
      .filter(r => r && r.source === '개미지티피' && r.category === '지표')
      .map(r => ({ r, t: Date.parse(r.published_at) }))
      .filter(x => Number.isFinite(x.t) && now - x.t <= MAX_AGE_MS && now - x.t >= -300000)
      .sort((a, b) => b.t - a.t);
    for (const { r } of fresh) {
      const tag = String((r.issues || [])[0] || '').replace(/^#+/, '').trim();
      if (!tag) continue;
      const ids = new Set((Array.isArray(r.markets) ? r.markets : [])
        .flatMap(name => MARKET_CARDS[String(name || '').trim()] || []));
      for (const id of ids) {
        const list = out[id] || (out[id] = []);
        if (!list.some(entry => entry.tag === tag) && list.length < MAX_TAGS) {
          list.push({ tag, at: r.published_at });
        }
      }
    }
    return out;
  }

  // Market AI keywords (backend/us_market_ai.py -> /news/ai/us/market): same one-line rolling tags.
  const AI_CARDS = { nasdaq: 'qqq', sp500: 'spy', dow: 'dia', us10y: 'us-10y', dxy: 'dollar-index', gold: 'gold', wti: 'wti', usdkrw: 'usdkrw', btc: ['btc-usd', 'btc-krw'] };
  function aiTagsByCard(items, now = Date.now()) {
    const out = {};
    for (const item of Array.isArray(items) ? items : []) {
      const ids = AI_CARDS[item?.asset];
      const at = Date.parse(item?.generated_at);
      if (!ids || item.status !== 'ok' || !Number.isFinite(at) || now - at > MAX_AGE_MS || at - now > 300000) continue;
      const tags = (Array.isArray(item.keywords) ? item.keywords : []).map(k => String(k || '').replace(/^#+/, '').trim()).filter(Boolean).slice(0, 3);
      if (tags.length) for (const id of Array.isArray(ids) ? ids : [ids]) {
        out[id] = tags.map(tag => ({ tag, at: item.generated_at, timeKind: 'analysis' }));
      }
    }
    return out;
  }
  function marketOwnTagsByCard(items, now = Date.now()) {
    const out = {};
    const fresh = (Array.isArray(items) ? items : [])
      .filter(item => item && item.source === '개미지티피' && item.ai?.market === true && item.status === 'ok')
      .map(item => ({ item, at: Date.parse(item.generated_at || item.ai_analyzed_at || item.published_at) }))
      .filter(row => Number.isFinite(row.at) && now - row.at <= MAX_AGE_MS && now - row.at >= -300000)
      .sort((a, b) => b.at - a.at);
    for (const { item } of fresh) {
      const tag = String(item.keyword || (item.issues || [])[0] || '').replace(/^#+/, '').trim();
      if (!tag) continue;
      const ids = new Set((Array.isArray(item.markets) ? item.markets : [])
        .flatMap(name => MARKET_CARDS[String(name || '').trim()] || []));
      for (const id of ids) {
        const list = out[id] || (out[id] = []);
        if (!list.some(entry => entry.tag === tag) && list.length < MAX_TAGS) {
          list.push({ tag, at: item.generated_at || item.ai_analyzed_at || item.published_at, timeKind: 'analysis' });
        }
      }
    }
    return out;
  }
  async function loadAi() {
    try {
      const response = await fetch('/news/ai/us/market', { cache: 'no-store' });
      const data = response.ok ? await response.json() : null;
      return data?.ok === true ? aiTagsByCard(data.items) : {};
    } catch (_) { return {}; }
  }

  let latest = {};
  function paint() {
    document.querySelectorAll('.central-widget-card--kospi[data-central-widget-id]').forEach(card => {
      const id = card.dataset.centralWidgetId;
      let line = card.querySelector('[data-market-tags]');
      const tags = latest[id] || [];
      // QQQ shows its AI reason on this line; tags only when there is none.
      const reason = card.querySelector('[data-qqq-reason]');
      if (!tags.length || (reason && !reason.hidden)) { line?.remove(); return; }
      if (!line) {
        line = document.createElement('div');
        line.className = 'central-widget-card__market-tags';
        line.dataset.marketTags = '';
        card.appendChild(line);
      }
      // One tag at a time, rolling like the 거래대금 keywords (owner 2026-12-05).
      const loader = window.GaemiGTPUsNewsAi;
      if (loader?.renderRotating) {
        if (!line.gaemiTags || line.gaemiTagsKey !== JSON.stringify(tags)) {
          line.gaemiTagsKey = JSON.stringify(tags);
          const list = tags;
          line.gaemiTags = () => list;
        }
        loader.renderRotating(line, line.gaemiTags);
      } else {
        const text = tags.map(entry => entry.tag).join(' · ');
        if (line.textContent !== text) line.textContent = text;
        line.title = text;
      }
    });
  }

  async function refresh() {
    const feed = window.GaemiGTPUsMacroNews;
    let macro = {}, own = {};
    try { if (feed?.load) macro = tagsByCard(await feed.load()); } catch (_) {}
    try {
      const ownFeed = window.GaemiGTPUsMarketOwnNews;
      if (ownFeed?.load) {
        await ownFeed.load();
        own = marketOwnTagsByCard(ownFeed.newsItems?.() || []);
      }
    } catch (_) {}
    const ai = await loadAi();
    latest = {};
    for (const id of new Set([...Object.keys(own), ...Object.keys(ai), ...Object.keys(macro)])) {
      latest[id] = [...(own[id] || []), ...(ai[id] || []), ...(macro[id] || [])];
    }
    paint();
  }

  window.addEventListener('gaemi:widget-change', () => { paint(); void refresh(); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) void refresh(); });
  window.setInterval(() => { if (!document.hidden) void refresh(); }, 60000);
  window.GaemiGTPMarketTags = { refresh, paint, tagsByCard, aiTagsByCard, marketOwnTagsByCard };
}());
