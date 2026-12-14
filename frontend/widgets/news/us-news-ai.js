/* Shared loader for the daily US TOP20 AI move analysis (Pages Function -> R2). */
(function () {
  'use strict';
  const ENDPOINT = '/news/ai/us/top20';
  const TTL = 60000;   // a new article arrives every 5 minutes
  let snapshot = null;
  let fetchedAt = 0;
  let pending = null;

  // Market AI (나스닥, 금, 유가 ...): shown in the news feed like the stock analysis.
  let marketItems = [];
  let marketAt = 0;
  let marketPending = null;
  function loadMarket() {
    if (marketAt && Date.now() - marketAt < TTL) return marketPending || Promise.resolve();
    marketAt = Date.now();
    marketPending = fetch('/news/ai/us/market', { cache: 'no-store' })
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
  const MARKET_NAME = { nasdaq: '나스닥100', sp500: 'S&P500', sox: '필라델피아 반도체', btc: '비트코인', us10y: '미 국채', dxy: '달러', gold: '금', wti: 'WTI 유가' };
  const MARKET_CATEGORY = { gold: '원자재', wti: '원자재', us10y: '채권', sox: 'ETF', btc: '시장' };   // SOX = 업종; BTC = 시장 (no new subcategory)
  function marketNewsItems() {
    const now = Date.now();
    return marketItems.filter(item => item && item.status === 'ok' && Array.isArray(item.lines) && item.lines.length &&
      Number.isFinite(Date.parse(item.generated_at)) && now - Date.parse(item.generated_at) < 24 * 60 * 60 * 1000)
      .map(item => {
        const lines = item.lines.filter(Boolean);
        return {
          id: 'ai:market:' + item.asset, category: MARKET_CATEGORY[item.asset] || '지수',
          title: lines[0] || '', summary: lines.join('\n'), body: lines.join('\n\n'),
          source: '개미지티피', published_at: item.generated_at, time: '', url: '',
          tickers: [], markets: [MARKET_NAME[item.asset] || item.name].filter(Boolean),
          issues: (item.keywords || []).map(k => '#' + String(k).replace(/^#+/, '')),
          industries: [], ai: { market: true, asset: item.asset, name: item.name, story: { type: 'market', lines } }
        };
      });
  }

  // The AI keywords of one market asset ('sox', 'btc') as [{tag, at}] for the rolling tags.
  function marketKeywordEntriesFor(asset, now = Date.now()) {
    const item = marketItems.find(row => row && row.asset === asset && row.status === 'ok');
    const at = Date.parse(item?.generated_at);
    if (!item || !Number.isFinite(at) || now - at > 24 * 60 * 60 * 1000 || at - now > 300000) return [];
    return (Array.isArray(item.keywords) ? item.keywords : [])
      .map(k => String(k || '').replace(/^#+/, '').trim()).filter(Boolean).slice(0, 3)
      .map(tag => ({ tag, at: item.generated_at, timeKind: 'analysis' }));
  }

  // The news list re-renders when this resolves: wait for the market analysis too.
  function load() {
    return Promise.all([loadStocks(), loadMarket()]).then(([data]) => data);
  }
  function loadStocks() {
    window.GaemiGTPUsMacroNews?.load?.();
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
    const symbol = normalizeSymbol(ticker);
    if (!symbol) return '';
    if (intros.has(symbol)) return intros.get(symbol);
    if (symbol === 'GOOGL' && intros.has('GOOG')) return intros.get('GOOG');
    const item = stockAnalysisItems().find(x => normalizeSymbol(x.symbol) === symbol);
    return item?.lines?.[2] || '';
  }

  function bySymbol() {
    const result = new Map();
    for (const item of stockAnalysisItems()) {
      const symbol = normalizeSymbol(item.symbol);
      result.set(symbol, item);
      if (symbol === 'GOOGL') result.set('GOOG', item);
    }
    return result;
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
    const symbol = normalizeSymbol(item.symbol);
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
      // The AI's own keyword comes before the saved tag (the tag lost characters such as · and %).
      [...extra, ...(String(story.tag || '').startsWith('#') ? [story.tag] : []), ...(story.hashtags || [])]
        .filter(Boolean).forEach(value => {
          const label = String(value).trim().replace(/^#?/, '#').replace(/\s+/g, ' ');
          // Compare without whitespace so compact legacy tags and spaced labels are one issue.
          const key = label.replace(/[^0-9A-Za-z가-힣]/g, '').toLocaleLowerCase();
          if (key && !relatedKeys.has(key)) {
            relatedKeys.add(key);
            related.push(label);
          }
        });
      return {
        id: legacy ? 'ai:' + symbol : 'ai:' + symbol + ':' + story.type + ':' + index,
        category: '움직임', title: lines[0] || '',
        summary: lines.join('\n'), body: lines.join('\n\n'),
        source: '개미지티피', published_at: item.generated_at || snapshot?.generated_at || '',
        ai_analyzed_at: item.generated_at || snapshot?.generated_at || '', time: '',
        url: '', tickers: ['$' + symbol], issues: [...new Set(related)],
        industries: item.industry ? [item.industry] : [], ai: { ...item, story }
      };
    });
  }

  function newsItems() {
    return [...stockAnalysisItems().flatMap(asNewsItems), ...marketNewsItems()];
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
  function ownKeywordsFor(symbol, now) {
    const rows = window.GaemiGTPUsMacroNews?.rows?.() || [];
    return rows.filter(row => (isOwnStockRow(row) || isWireWithKeyword(row)) &&
      (row.tickers || []).some(ticker => normalizeSymbol(ticker) === symbol)).filter(row => {
      const time = Date.parse(row.published_at);
      return Number.isFinite(time) && time <= now && now - time < KEYWORD_WINDOW;
    }).sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at))
      .map(row => ({
        tag: OWN_TAG_ORDER[row.category]
          ? spaceAnalystTag(ownTag(row.category, row.issues))
          : (typeof row.keyword === 'string' ? row.keyword.replace(/^#+/, '').trim() : ''),
        at: row.published_at
      }))
      .filter(entry => entry.tag);
  }

  // AI representative keywords plus own-news tags expire 24 hours after their news time.
  const KEYWORD_WINDOW = 24 * 60 * 60 * 1000;
  const keywordViews = new Map();
  const normalizeSymbol = value => {
    const symbol = String(value || '').trim().replace(/^\$/, '')
      .replace(/^US:/i, '').replace(/\.(?:O|N|K)$/i, '').toUpperCase();
    return symbol === 'GOOG' || symbol === 'GOOGL' ? 'GOOGL' : symbol;
  };
  function stockAnalysisItems() {
    const result = [];
    let alphabetPosition = -1;
    for (const item of snapshot?.items || []) {
      if (item?.status !== 'ok') continue;
      if (normalizeSymbol(item.symbol) !== 'GOOGL') {
        result.push(item);
        continue;
      }
      if (alphabetPosition < 0) {
        alphabetPosition = result.length;
        result.push(item);
        continue;
      }
      const previous = result[alphabetPosition];
      const currentTime = Date.parse(item.generated_at) || 0;
      const previousTime = Date.parse(previous?.generated_at) || 0;
      const preferCurrent = currentTime > previousTime
        || (currentTime === previousTime && item.symbol === 'GOOGL' && previous.symbol !== 'GOOGL');
      if (preferCurrent) result[alphabetPosition] = item;
    }
    return result;
  }
  // Latest source article time of an AI story; the analysis time when it has no sources.
  function storyTime(story, item) {
    if (Number.isFinite(Date.parse(story?.published_at))) return story.published_at;
    const times = (story?.sources || []).map(source => Date.parse(source?.published_at)).filter(Number.isFinite);
    return times.length ? new Date(Math.max(...times)).toISOString() : item.generated_at;
  }
  function keywordsFor(symbol, now = Date.now()) {
    return keywordEntriesFor(symbol, now).map(entry => entry.tag);
  }
  // [{tag, at}] — each keyword with the time of its news.
  function keywordEntriesFor(symbol, now = Date.now()) {
    const ai = stockAnalysisItems().filter(item =>
      normalizeSymbol(item.symbol) === normalizeSymbol(symbol)).flatMap(item => {
      const generated = Date.parse(item.generated_at);
      if (!Number.isFinite(generated) || generated > now || now - generated >= KEYWORD_WINDOW) return [];
      // Every keyword the AI gave (owner 2026-12-05: one or more, all shown), else the story tags.
      const values = Array.isArray(item.keywords) && item.keywords.length && Array.isArray(item.stories) && item.stories.length
        ? item.keywords.map(tag => ({ tag, at: storyTime(item.stories[0], item),
          timeKind: Number.isFinite(Date.parse(item.stories[0]?.published_at)) ||
            item.stories[0]?.sources?.some(source => Number.isFinite(Date.parse(source?.published_at))) ? 'news' : 'analysis' }))
        : Array.isArray(item.stories)
        ? item.stories.map(story => ({ tag: story?.tag, at: storyTime(story, item),
          timeKind: Number.isFinite(Date.parse(story?.published_at)) ||
            story?.sources?.some(source => Number.isFinite(Date.parse(source?.published_at))) ? 'news' : 'analysis' }))
        : [{ tag: item.headline_keyword || item.keywords?.[0], at: item.generated_at, timeKind: 'analysis' }];
      return values.filter(entry => typeof entry.tag === 'string')
        .map(entry => ({ ...entry, tag: entry.tag.replace(/^#+/, '').trim() }));
    });
    const seen = new Set();
    return ai.concat(ownKeywordsFor(normalizeSymbol(symbol), now))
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
    const keywords = (view.provider ? view.provider() : keywordEntriesFor(view.symbol))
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

  window.GaemiGTPUsNewsAi = { load, bySymbol, get: () => snapshot, moveText, withParticle, titleText, newsItems,
    loadIntros, introFor, keywordsFor, keywordEntriesFor, renderKeyword, renderRotating, ownTag,
    marketKeywordEntriesFor };
}());
