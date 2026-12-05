/* Shared loader for the daily US TOP20 AI move analysis (Pages Function -> R2). */
(function () {
  'use strict';
  const ENDPOINT = '/news/ai/us/top20';
  const TTL = 60000;   // a new article arrives every 5 minutes
  let snapshot = null;
  let fetchedAt = 0;
  let pending = null;

  function load() {
    window.GaemiGTPUsMacroNews?.load?.();
    loadMarket();
    if (snapshot && Date.now() - fetchedAt < TTL) return Promise.resolve(snapshot);
    if (pending) return pending;
    pending = fetch(ENDPOINT, { cache: 'no-store' })
      .then(response => (response.ok ? response.json() : null))
      .then(data => {
        if (data?.ok === true && Array.isArray(data.items)) {
          snapshot = data;
          fetchedAt = Date.now();
          window.dispatchEvent(new CustomEvent('gaemi:us-news-ai', { detail: data }));
        }
        return snapshot;
      })
      .catch(() => snapshot)
      .finally(() => { pending = null; });
    return pending;
  }

  // Market AI (나스닥, 금, 유가 ...): same article shape, shown in 뉴스 and on the market cards.
  const MARKET_ENDPOINT = '/news/ai/us/market';
  let market = [];
  let marketAt = 0;
  let marketPending = null;
  function loadMarket() {
    if (marketAt && Date.now() - marketAt < TTL) return Promise.resolve(market);
    if (marketPending) return marketPending;
    marketPending = fetch(MARKET_ENDPOINT, { cache: 'no-store' })
      .then(response => (response.ok ? response.json() : null))
      .then(data => {
        if (data?.ok === true && Array.isArray(data.items)) {
          const changed = JSON.stringify(data.items) !== JSON.stringify(market);
          market = data.items.filter(row => row && typeof row.asset === 'string' &&
            Array.isArray(row.lines) && row.lines.length && Array.isArray(row.keywords) && row.keywords.length);
          marketAt = Date.now();
          if (changed) window.dispatchEvent(new CustomEvent('gaemi:us-news-ai', { detail: null }));
        }
        return market;
      })
      .catch(() => market)
      .finally(() => { marketPending = null; });
    return marketPending;
  }
  function marketNewsItems() {
    return market.map(item => ({
      id: 'ai:market:' + item.asset, category: '시장', title: item.lines[0] || '',
      summary: item.lines.join('\n'), body: item.lines.join('\n\n'),
      source: '개미지티피', published_at: item.generated_at || '', time: '', url: '',
      tickers: [], markets: [item.name], issues: item.keywords.map(k => '#' + k), industries: [],
      ai: { ...item, story: { type: 'reason', tag: '#' + item.keywords[0], lines: item.lines, sources: item.sources } }
    }));
  }
  // Market card id (or 업종 theme row) -> market AI asset.
  const CARD_ASSET = { qqq: 'nasdaq', spy: 'sp500', dia: 'dow', gold: 'gold', wti: 'wti',
    'us-10y': 'us10y', 'dollar-index': 'dxy', usdkrw: 'usdkrw',
    theme_semiconductors: 'sox', theme_bitcoin: 'btc' };   // 업종 theme rows
  function marketEntriesFor(cardId, now = Date.now()) {
    const asset = CARD_ASSET[cardId];
    const item = asset && market.find(row => row.asset === asset);
    const generated = Date.parse(item?.generated_at);
    if (!item || !Number.isFinite(generated) || generated > now || now - generated >= KEYWORD_WINDOW) return [];
    return item.keywords.map(tag => ({ tag, at: item.generated_at }));
  }

  // One-sentence company intros (관련 종목 in news details), shared by every news item.
  const INTRO_ENDPOINT = '/news/ai/us/profiles';
  const INTRO_TTL = 600000;
  let intros = new Map();
  let introsAt = 0;
  let introsPending = null;
  function loadIntros() {
    if (introsAt && Date.now() - introsAt < INTRO_TTL) return Promise.resolve(intros);
    if (introsPending) return introsPending;
    introsPending = fetch(INTRO_ENDPOINT, { cache: 'no-store' })
      .then(response => (response.ok ? response.json() : null))
      .then(data => {
        if (data?.ok === true && data.items && typeof data.items === 'object') {
          intros = new Map(Object.entries(data.items).filter(([, text]) => typeof text === 'string' && text));
          introsAt = Date.now();
          window.dispatchEvent(new CustomEvent('gaemi:us-company-intros'));
        }
        return intros;
      })
      .catch(() => intros)
      .finally(() => { introsPending = null; });
    return introsPending;
  }
  // "$NVDA" or "NVDA" -> saved intro; an article's own third line covers runs before the file existed.
  function introFor(ticker) {
    const symbol = String(ticker || '').trim().replace(/^\$/, '').toUpperCase();
    if (!symbol) return '';
    if (intros.has(symbol)) return intros.get(symbol);
    const item = (snapshot?.items || []).find(x => x.symbol === symbol && x.status === 'ok');
    return item?.lines?.[2] || '';
  }

  function bySymbol() {
    return new Map((snapshot?.items || []).map(item => [item.symbol, item]));
  }

  // "장기 공급계약 확대로 6.26% 상승" — the keyword is AI, the number is Kiwoom.
  function moveText(item) {
    const pct = item?.change_pct;
    if (typeof pct !== 'number' || !Number.isFinite(pct)) return '';
    if (Math.abs(pct) < 0.005) return '보합';
    return Math.abs(pct).toFixed(2) + '% ' + (pct > 0 ? '상승' : '하락');
  }

  function withParticle(keyword) {
    // 으로 after a final consonant (except ㄹ), 로 otherwise.
    const last = String(keyword || '').trim().slice(-1);
    const code = last.charCodeAt(0) - 0xac00;
    if (code < 0 || code > 11171) return keyword + '로';
    const jong = code % 28;
    return keyword + (jong === 0 || jong === 8 ? '로' : '으로');
  }

  // AI news has no separate headline: its first body sentence is used as the list preview.
  // Keep the representative issue tag and keywords as metadata for other widgets.
  function titleText(item) {
    const lines = Array.isArray(item?.lines) ? item.lines.filter(Boolean) : [];
    return lines[0] || '';
  }

  // Each AI story becomes its own ordinary news item. Its body, not its issue tag, is the display text.
  function asNewsItems(item) {
    const legacy = !Array.isArray(item.stories);
    const stories = Array.isArray(item.stories) ? item.stories : [{
      type: item.type === 'news' ? 'issue' : 'reason',
      tag: item.headline || titleText(item),
      lines: Array.isArray(item.lines) ? item.lines.slice(0, 2) : [],
      hashtags: Array.isArray(item.keywords) ? item.keywords.map(k => '#' + String(k).replace(/^#+/, '')) : []
    }];
    return stories.map((story, index) => {
      const lines = Array.isArray(story.lines) ? story.lines.filter(Boolean) : [];
      const related = [];
      const relatedKeys = new Set();
      // Every keyword the AI gave on the first story (owner 2026-12-05), after its tag.
      const extra = !legacy && index === 0 && Array.isArray(item.keywords) ? item.keywords : [];
      [...(String(story.tag || '').startsWith('#') ? [story.tag] : []), ...(story.hashtags || []), ...extra]
        .filter(Boolean).forEach(value => {
          const label = String(value).trim().replace(/^#?/, '#').replace(/\s+/g, ' ');
          // Compare without whitespace so compact legacy tags and spaced labels are one issue.
          const key = label.replace(/^#/, '').replace(/\s+/g, '').toLocaleLowerCase();
          if (key && !relatedKeys.has(key)) {
            relatedKeys.add(key);
            related.push(label);
          }
        });
      return {
        id: legacy ? 'ai:' + item.symbol : 'ai:' + item.symbol + ':' + story.type + ':' + index,
        category: '움직임', title: lines[0] || '',
        summary: lines.join('\n'), body: lines.join('\n\n'),
        source: '개미지티피', published_at: item.generated_at || snapshot?.generated_at || '', time: '',
        url: '', tickers: ['$' + item.symbol], issues: [...new Set(related)],
        industries: item.industry ? [item.industry] : [], ai: { ...item, story }
      };
    });
  }

  function newsItems() {
    return (snapshot?.items || []).filter(item => item.status === 'ok').flatMap(asNewsItems).concat(marketNewsItems());
  }

  // Own news (투자의견 / 실적) shows ONE hashtag. A change beats a hold:
  // 투자의견상향/하향 > 목표주가상향/하향 > 신규투자의견 > 투자의견유지 > 목표주가유지/제시;
  // 실적: 실적예상치 > EPS예상치 > 매출예상치 > 실적.
  const OWN_TAG_ORDER = {
    투자의견: ['투자의견상향', '투자의견하향', '목표주가상향', '목표주가하향', '신규투자의견',
      '투자의견유지', '목표주가유지', '목표주가제시', '투자의견'],
    실적: [/^실적예상치/, /^EPS예상치/, /^매출예상치/, '실적']
  };
  // Shown with a space: '목표주가상향' -> '목표주가 상향', '신규투자의견' -> '신규 투자의견'.
  const spaceAnalystTag = tag => tag === '신규투자의견' ? '신규 투자의견'
    : String(tag || '').replace(/^(목표주가|투자의견)(상향|하향|유지|제시)$/, '$1 $2');
  function ownTag(category, issues) {
    const tags = (Array.isArray(issues) ? issues : []).map(tag => String(tag || '').replace(/^#+/, '').trim()).filter(Boolean);
    const order = OWN_TAG_ORDER[category];
    if (!order) return '';
    for (const rule of order) {
      const found = tags.find(tag => (rule instanceof RegExp ? rule.test(tag) : tag === rule));
      if (found) return found;
    }
    return tags[0] || '';
  }

  // Own 투자의견 / 실적 news of the last 12 hours (macro loader rows), one tag per article.
  function ownKeywordsFor(symbol, now) {
    const rows = window.GaemiGTPUsMacroNews?.rows?.() || [];
    return rows.filter(row => row && row.source === '개미지티피' && OWN_TAG_ORDER[row.category] &&
      (row.tickers || []).some(ticker => normalizeSymbol(ticker) === symbol)).filter(row => {
      const time = Date.parse(row.published_at);
      return Number.isFinite(time) && time <= now && now - time < KEYWORD_WINDOW;
    }).sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at))
      .map(row => ({ tag: spaceAnalystTag(ownTag(row.category, row.issues)), at: row.published_at }))
      .filter(entry => entry.tag);
  }

  // AI representative keywords plus own-news tags, timed by generation rather than quote/session time.
  const KEYWORD_WINDOW = 12 * 60 * 60 * 1000;   // owner 2026-12-05: hide tags older than 12 hours
  const keywordViews = new Map();
  const normalizeSymbol = value => String(value || '').trim().replace(/^\$/, '').replace(/\.(?:O|N|K)$/, '').toUpperCase();
  // Latest source article time of an AI story; the analysis time when it has no sources.
  function storyTime(story, item) {
    const times = (story?.sources || []).map(source => Date.parse(source?.published_at)).filter(Number.isFinite);
    return times.length ? new Date(Math.max(...times)).toISOString() : item.generated_at;
  }
  function keywordsFor(symbol, now = Date.now()) {
    return keywordEntriesFor(symbol, now).map(entry => entry.tag);
  }
  // [{tag, at}] — each keyword with the time of its news.
  function keywordEntriesFor(symbol, now = Date.now()) {
    const seen = new Set();
    const ai = (snapshot?.items || []).filter(item => item.status === 'ok' &&
      normalizeSymbol(item.symbol) === normalizeSymbol(symbol)).flatMap(item => {
      const generated = Date.parse(item.generated_at);
      if (!Number.isFinite(generated) || generated > now || now - generated >= KEYWORD_WINDOW) return [];
      // Every keyword the AI gave (owner 2026-12-05: one or more, all shown), else the story tags.
      const values = Array.isArray(item.keywords) && item.keywords.length && Array.isArray(item.stories) && item.stories.length
        ? item.keywords.map(tag => ({ tag, at: storyTime(item.stories[0], item) }))
        : Array.isArray(item.stories)
        ? item.stories.map(story => ({ tag: story?.tag, at: storyTime(story, item) }))
        : [{ tag: item.headline_keyword || item.keywords?.[0], at: item.generated_at }];
      return values.filter(entry => typeof entry.tag === 'string')
        .map(entry => ({ tag: entry.tag.replace(/^#+/, '').trim(), at: entry.at }))
        .filter(entry => {
          const key = entry.tag.replace(/\s+/g, '').toLocaleLowerCase();
          if (!key || seen.has(key)) return false;
          seen.add(key);
          return true;
        });
    });
    const own = ownKeywordsFor(normalizeSymbol(symbol), now).filter(entry => {
      const key = entry.tag.replace(/\s+/g, '').toLocaleLowerCase();
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
    return ai.concat(own);
  }

  function paintKeyword(element, view, animate = false) {
    const keywords = view.provider ? view.provider() : keywordEntriesFor(view.symbol);
    const entry = keywords.length ? keywords[Math.floor(Date.now() / 5000) % keywords.length] : null;
    const label = entry ? entry.tag : '';
    if (element.textContent === label && element.firstElementChild) return;
    const previous = element.firstElementChild;
    const line = document.createElement('span');
    line.className = 'ai-stock-keyword-line';
    line.textContent = label;
    element.replaceChildren(line);
    element.title = label;
    // Animate both lines inside the clipped viewport; a single keyword stays still.
    if (animate && keywords.length > 1 && previous &&
        !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches && line.animate) {
      previous.style.position = 'absolute';
      previous.style.inset = '0';
      element.append(previous);
      previous.animate([{ transform: 'translateY(0)' }, { transform: 'translateY(-100%)' }],
        { duration: 280, easing: 'ease-in-out' }).onfinish = () => previous.remove();
      line.animate([{ transform: 'translateY(100%)' }, { transform: 'translateY(0)' }],
        { duration: 280, easing: 'ease-in-out' });
    }
  }

  function renderKeyword(element, symbol) {
    const normalized = normalizeSymbol(symbol);
    let view = keywordViews.get(element);
    if (!view || view.symbol !== normalized) {
      view = { symbol: normalized };
      keywordViews.set(element, view);
    }
    element.classList.add('ai-stock-keyword');
    paintKeyword(element, view);
  }
  // Same rotation for any list of [{tag, at}] (market cards).
  function renderRotating(element, provider) {
    let view = keywordViews.get(element);
    if (!view || view.provider !== provider) {
      view = { provider };
      keywordViews.set(element, view);
    }
    element.classList.add('ai-stock-keyword');
    paintKeyword(element, view);
  }
  window.setInterval(() => {
    keywordViews.forEach((view, element) => {
      if (!element.isConnected) { keywordViews.delete(element); return; }
      if (document.visibilityState === 'hidden') return;
      paintKeyword(element, view, true);
    });
  }, 5000);
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState !== 'hidden') keywordViews.forEach((view, element) => paintKeyword(element, view));
  });

  window.GaemiGTPUsNewsAi = { load, loadMarket, marketEntriesFor, bySymbol, get: () => snapshot, moveText, withParticle, titleText, newsItems,
    loadIntros, introFor, keywordsFor, keywordEntriesFor, renderKeyword, renderRotating, ownTag };
}());
