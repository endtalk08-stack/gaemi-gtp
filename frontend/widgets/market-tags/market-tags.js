/* 지표 해시태그 on the market cards: what today's US releases mean (#고용 견조, #물가 부담),
   from our own 지표 news (/news/macro/us, written by backend/us_econ_calendar.py). */
(function () {
  'use strict';
  const MAX_AGE_MS = 12 * 3600 * 1000;   // owner 2026-12-05: hide tags older than 12 hours
  const MAX_TAGS = 2;
  // Indicator (in the news keyword) -> the cards it moves.
  const GROUPS = [
    [/원유재고/, ['wti']],
    [/CPI|PCE|PPI|물가|임금|인플레/, ['us-2y', 'us-10y', 'dollar-index', 'gold', 'qqq']],
    [/고용|실업|ADP|JOLT|구인|경제활동/, ['us-2y', 'us-10y', 'dollar-index', 'qqq']],
    [/주택|건축/, ['us-10y']],
    [/소비자신뢰|소비자심리|미시간/, ['spy', 'dia']],
    [/무역|상품수지|재정수지/, ['dollar-index', 'usdkrw']],
    [/기준금리|FOMC|연준|파월/, ['us-2y', 'us-10y', 'dollar-index', 'qqq', 'gold']],
    [/ISM|PMI|GDP|소매|산업생산|주문|내구재|연은|제조업|개인소득|개인소비|생산성/, ['spy', 'dia', 'us-10y', 'dollar-index']],
  ];
  // The first 관련 이슈 of a release carries its meaning ('고용 견조'); older rows do not.
  const MEANING = /(호조|부진|둔화|견조|증가|감소|부담|개선|악화|축소|확대|인상|인하|동결|상승|하락)$/;

  function cardsFor(keyword) {
    for (const [pattern, ids] of GROUPS) if (pattern.test(keyword)) return ids;
    return [];
  }

  function tagsByCard(rows, now = Date.now()) {
    const out = {};
    const fresh = (Array.isArray(rows) ? rows : [])
      .filter(r => r && r.source === '개미지티피' && r.category === '지표')
      .map(r => ({ r, t: Date.parse(r.published_at) }))
      .filter(x => Number.isFinite(x.t) && now - x.t <= MAX_AGE_MS && now - x.t >= -300000)
      .sort((a, b) => b.t - a.t);
    for (const { r } of fresh) {
      const tag = String((r.issues || [])[0] || '').replace(/^#+/, '').trim();
      if (!tag || !MEANING.test(tag)) continue;
      for (const id of cardsFor(String(r.keyword || ''))) {
        const list = out[id] || (out[id] = []);
        if (!list.some(entry => entry.tag === tag) && list.length < MAX_TAGS) list.push({ tag, at: r.published_at });
      }
    }
    return out;
  }

  let latest = {};
  function paint() {
    document.querySelectorAll('.central-widget-card--kospi[data-central-widget-id]').forEach(card => {
      const id = card.dataset.centralWidgetId;
      let line = card.querySelector('[data-market-tags]');
      // Market AI keywords first (owner 2026-12-05), then the 지표 tags.
      const aiTags = window.GaemiGTPUsNewsAi?.marketEntriesFor?.(id) || [];
      const tags = [...aiTags, ...(latest[id] || []).filter(entry => !aiTags.some(a => a.tag === entry.tag))];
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
    window.GaemiGTPUsNewsAi?.loadMarket?.();
    if (!feed?.load) return;
    try { latest = tagsByCard(await feed.load()); } catch (_) {}
    paint();
  }

  window.addEventListener('gaemi:widget-change', () => { paint(); void refresh(); });
  window.addEventListener('gaemi:us-news-ai', () => paint());
  document.addEventListener('visibilitychange', () => { if (!document.hidden) void refresh(); });
  window.setInterval(() => { if (!document.hidden) void refresh(); }, 60000);
  window.GaemiGTPMarketTags = { refresh, paint, tagsByCard };
}());
