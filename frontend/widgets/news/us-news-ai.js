/* Shared loader for the market AI, own-news keywords and company intros (Pages Function -> R2).
   The 120b TOP20 stock analysis (/news/ai/us/top20) was removed on 2026-12-15 at the owner's request. */
(function () {
  'use strict';
  const TTL = 60000;

  // Market AI (나스닥, 금, 유가 ...): shown in the news feed.
  let marketItems = [];
  let marketAt = 0;
  let marketPending = null;
  function loadMarket() {
    if (marketAt && Date.now() - marketAt < TTL) return marketPending || Promise.resolve();
    marketAt = Date.now();
    marketPending = fetch('/news/ai/us/market?include=kr', { cache: 'no-store' })
      .then(response => (response.ok ? response.json() : null))
      .then(data => {
        if (data?.ok === true && Array.isArray(data.items)) {
          marketItems = data.items;
          window.dispatchEvent(new CustomEvent('gaemi:us-news-ai', { detail: data }));
        }
      }).catch(() => {}).finally(() => { marketPending = null; });
    return marketPending;
  }
  // Names the 관련 시장 rows already know (news-widget MARKET_SYMBOLS) so the symbol badge shows.
  const MARKET_NAME = { dow:'다우존스', nasdaq: '나스닥100', sp500: 'S&P500', sox: '필라델피아 반도체', btc: '비트코인', us10y: '미 국채', dxy: '달러', gold: '금', wti: 'WTI 유가' };
  const MARKET_CATEGORY = { gold: '원자재', wti: '원자재', us10y: '채권', sox: 'ETF', btc: '시장' };   // SOX = 업종; BTC = 시장 (no new subcategory)
  function marketNewsItems() {
    const now = Date.now();
    return marketItems.filter(item => item && item.status === 'ok' && Array.isArray(item.lines) && item.lines.length &&
      Number.isFinite(Date.parse(item.generated_at)) && now - Date.parse(item.generated_at) < 24 * 60 * 60 * 1000)
      .map(item => {
        const lines = item.lines.filter(Boolean);
        return {
          id: 'ai:market:' + item.asset, category: MARKET_CATEGORY[item.asset] || '지수',
          title: item.editorial_edited ? (item.title || lines[0]) : (lines[0] || ''), summary: lines.join('\n'), body: lines.join('\n\n'),
          ...(item.editorial_edited ? { editorial_edited: true } : {}),
          ...(item.article_format === 'market_free_summary' ? { article_format: item.article_format } : {}),
          source: '개미지티피', published_at: item.generated_at, time: '', url: '',
          tickers: [], markets: item.asset === 'krclose' ? ['코스피','코스닥'] : item.asset === 'usclose' ? ['나스닥100','S&P500','다우존스'] : [MARKET_NAME[item.asset] || item.name].filter(Boolean),
          issues: (item.keywords || []).map(k => '#' + String(k).replace(/^#+/, '')),
          ...(item.related_classifications?{related_classifications:item.related_classifications}:{}),
          industries: [], ai: { market: true, asset: item.asset, name: item.name,
            change_pct: item.change_pct, change: item.change, unit: item.unit, market_direction:item.market_direction, story: { type: 'market', lines } }
        };
      });
  }

  // The AI keywords of one market asset ('sox', 'btc') as [{tag, at}] for the rolling tags.
  function marketKeywordEntriesFor(asset, now = Date.now()) {
    const item = marketItems.find(row => row && row.status === 'ok' && (row.asset === asset || (row.asset === 'usclose' && ['nasdaq','sp500','dow'].includes(asset)) || (row.asset === 'krclose' && ['kospi','kosdaq'].includes(asset))));
    const at = Date.parse(item?.generated_at);
    if (!item || !Number.isFinite(at) || now - at > 24 * 60 * 60 * 1000 || at - now > 300000) return [];
    return (Array.isArray(item.keywords) ? item.keywords : [])
      .map(k => String(k || '').replace(/^#+/, '').trim()).filter(Boolean).slice(0, 3)
      .map(tag => ({ tag, at: item.generated_at, timeKind: 'analysis' }));
  }

  // The news list re-renders when this resolves: wait for the market analysis.
  function load() {
    window.GaemiGTPUsMacroNews?.load?.();
    return loadMarket().then(() => null);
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
  // "$NVDA" or "NVDA" -> saved intro.
  function introFor(ticker) {
    const symbol = normalizeSymbol(ticker);
    if (!symbol) return '';
    if (intros.has(symbol)) return intros.get(symbol);
    if (symbol === 'GOOGL' && intros.has('GOOG')) return intros.get('GOOG');
    return '';
  }

  function newsItems() {
    return marketNewsItems();
  }

  // Own news (투자의견 / 실적) shows ONE hashtag. A change beats a hold:
  // 투자의견상향/하향 > 목표주가상향/하향 > 신규투자의견 > 투자의견유지 > 목표주가유지/제시;
  // 실적: EPS 예상치 > 매출 예상치 > 종합 실적 예상치 > 실적 발표.
  const OWN_TAG_ORDER = {
    투자의견: ['투자의견상향', '투자의견하향', '목표주가상향', '목표주가하향', '신규투자의견',
      '투자의견유지', '목표주가유지', '목표주가제시', '투자의견'],
    실적: [/^EPS\s*예상치/, /^매출\s*예상치/, /^실적\s*예상치/, '실적', '실적 발표']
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

  // 외신 (FinancialJuice wire) rows that name a company carry its ticker from the server rules
  // (backend/news_rules.py) and an already generated headline keyword, so no extra AI call is made.
  const isWireWithKeyword = row => Boolean(row) && row.source === 'FinancialJuice'
    && typeof row.keyword === 'string' && row.keyword.replace(/^#+/, '').trim() !== '';
  const isOwnStockRow = row => Boolean(row) && row.source === '개미지티피' && row.category !== '속보';
  // All own stock news with a factual keyword, one tag per article. Preserve analyst/earnings priorities.
  function displayStockKeyword(row, usePremarketIssue) {
    // Reuters stock keywords must retain the article's actual subject for every
    // related ticker. Reuse the same formatter as the news article and caption.
    if (row.provider === 'Reuters' && row.main_category === '종목') {
      const shared = window.GaemiGTPNewsWidget?.captionOf?.(row);
      if (typeof shared === 'string' && shared.trim()) return shared.trim();
    }
    if (OWN_TAG_ORDER[row.category]) return spaceAnalystTag(ownTag(row.category, row.issues));
    if (usePremarketIssue && isOwnStockRow(row) && row.category === '기술적') {
      const issue = (Array.isArray(row.issues) ? row.issues : [])
        .map(value => typeof value === 'string' ? value.replace(/^#+/, '').trim() : '')
        .find(value => value.startsWith('기술적 신호 '));
      if (issue) return issue;
    }
    return typeof row.keyword === 'string' ? row.keyword.replace(/^#+/, '').trim() : '';
  }
  function ownKeywordsFor(symbol, now, usePremarketIssue) {
    const rows = window.GaemiGTPUsMacroNews?.rows?.() || [];
    return rows.filter(row => (isOwnStockRow(row) || isWireWithKeyword(row)) &&
      (row.tickers || []).some(ticker => normalizeSymbol(ticker) === symbol)).filter(row => {
      const time = Date.parse(row.published_at);
      return Number.isFinite(time) && time <= now && now - time < KEYWORD_WINDOW;
    }).sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at))
      .map(row => ({
        tag: displayStockKeyword(row, usePremarketIssue),
        at: row.published_at
      }))
      .filter(entry => entry.tag);
  }

  // Own-news tags expire 24 hours after their news time.
  const KEYWORD_WINDOW = 24 * 60 * 60 * 1000;
  const keywordViews = new Map();
  const normalizeSymbol = value => {
    const symbol = String(value || '').trim().replace(/^\$/, '')
      .replace(/^US:/i, '').replace(/\.(?:O|N|K)$/i, '').toUpperCase();
    return symbol === 'GOOG' || symbol === 'GOOGL' ? 'GOOGL' : symbol;
  };
  function keywordsFor(symbol, now = Date.now()) {
    return keywordEntriesFor(symbol, now).map(entry => entry.tag);
  }
  // [{tag, at}] — each own-news keyword with the time of its news.
  function keywordEntriesFor(symbol, now = Date.now(), usePremarketIssue = false) {
    const seen = new Set();
    return ownKeywordsFor(normalizeSymbol(symbol), now, usePremarketIssue)
      .filter(entry => {
        const at = Date.parse(entry.at);
        return Number.isFinite(at) && at <= now && now - at < KEYWORD_WINDOW;
      }).sort((a, b) => Date.parse(b.at) - Date.parse(a.at)).filter(entry => {
        const key = entry.tag.replace(/[^0-9A-Za-z가-힣]/g, '').toLocaleLowerCase();
        if (!key || seen.has(key)) return false;
        seen.add(key);
        return true;
      });
  }

  function keywordAge(entry, now) {
    if (!entry) return '';
    const at = Date.parse(entry.at);
    if (!Number.isFinite(at)) return '';
    const minutes = Math.floor((now - at) / 60000);
    const elapsed = minutes < 1 ? '방금' : minutes < 60 ? minutes + '분 전'
      : Math.floor(minutes / 60) + '시간 전';
    return elapsed;
  }

  function paintKeyword(element, view, animate = false) {
    const now = Date.now();
    const keywords = (view.provider ? view.provider() : keywordEntriesFor(view.symbol, now, view.usePremarketIssue))
      .filter(entry => {
        const at = Date.parse(entry.at);
        return Number.isFinite(at) && at <= now && now - at < KEYWORD_WINDOW;
      }).sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
    const entry = keywords.length ? keywords[Math.floor(Date.now() / 5000) % keywords.length] : null;
    const age = keywordAge(entry, now);
    const label = entry ? entry.tag + (age ? ' ' + age : '') : '';
    const href = /^https:\/\//i.test(entry?.href || '') ? entry.href : '';
    if (element.textContent === label && element.firstElementChild
        && (element.firstElementChild.querySelector('a')?.getAttribute('href') || '') === href) return;
    const previous = element.firstElementChild;
    const line = document.createElement('span');
    line.className = 'ai-stock-keyword-line';
    if (entry) {
      const text = document.createElement(href ? 'a' : 'span');
      if (href) {
        text.href = href;
        text.target = '_blank';
        text.rel = 'noopener noreferrer';
      }
      text.className = 'ai-stock-keyword-text';
      text.textContent = entry.tag;
      const time = document.createElement('span');
      time.className = 'ai-stock-keyword-age';
      time.textContent = age;
      line.append(text, ' ', time);
    }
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

  function renderKeyword(element, symbol, { usePremarketIssue = false } = {}) {
    const normalized = normalizeSymbol(symbol);
    let view = keywordViews.get(element);
    if (!view || view.symbol !== normalized || view.usePremarketIssue !== usePremarketIssue) {
      view = { symbol: normalized, usePremarketIssue };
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

  window.GaemiGTPUsNewsAi = { load, newsItems,
    loadIntros, introFor, keywordsFor, keywordEntriesFor, renderKeyword, renderRotating, ownTag,
    marketKeywordEntriesFor };
}());
