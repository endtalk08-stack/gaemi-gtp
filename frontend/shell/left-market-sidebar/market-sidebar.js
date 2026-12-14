/* Left Market Sidebar — US-only rankings and shell controls. */
(function () {
  'use strict';

  let industryMapNewsResizeBound = false;
  let industryMapNewsResizeObserver = null;

  // The ranking API already registers source ticker/name pairs into Neon.
  // Key the mark only by the returned ticker, never by a handwritten name map.
  function canonicalMarkTicker(symbol) {
    const ticker = String(symbol || '').trim().toUpperCase()
      .replace(/^US:/, '').replace(/\.(?:O|N|K)$/, '');
    return /^[A-Z0-9]+(?:\.[A-Z])?$/.test(ticker) ? ticker : '';
  }

  // Alphabet is one company in industry/news labels, while its listed share
  // class remains untouched for quotes, charts, and stock selection.
  function canonicalCompanyTicker(symbol) {
    const ticker = canonicalMarkTicker(symbol);
    return ticker === 'GOOG' || ticker === 'GOOGL' ? 'GOOGL' : ticker;
  }
  function canonicalCompanyName(name, symbol) {
    return canonicalCompanyTicker(symbol) === 'GOOGL' ? '알파벳' : String(name || '');
  }

  // Trading-value TOP100 display aliases: short, consistent Korean company names.
  // These labels affect only the visible name; source name/ticker remain intact
  // for quote subscriptions, chart selection, news lookup, and stock search.
  const TRADING_VALUE_DISPLAY_NAMES = Object.freeze({
    SPCX: '스페이스X', NVDA: '엔비디아', MU: '마이크론', AVGO: '브로드컴',
    ANT: '앤트로픽', SHOP: '쇼피파이', AAPL: '애플', META: '메타',
    MSFT: '마이크로소프트', GOOGL: '알파벳', TSLA: '테슬라', AMD: 'AMD',
    AMZN: '아마존', SNDK: '샌디스크', GOOG: '알파벳', INTC: '인텔',
    PANW: '팔로알토', DDOG: '데이터독', NXPI: 'NXP', NFLX: '넷플릭스',
    PLTR: '팔란티어', SNOW: '스노우플레이크', CSCO: '시스코', TSM: 'TSMC',
    DELL: '델', NET: '클라우드플레어', HONA: '하니웰', LITE: '루멘텀',
    MRNA: '모더나', MRVL: '마벨', COST: '코스트코', CRWD: '크라우드스트라이크',
    LLY: '일라이 릴리', GEV: 'GE버노바', FROG: '제이프로그', LRCX: '램리서치',
    FER: '페로비알', AMAT: '어플라이드', BTSG: '브라이트스프링', APP: '앱러빈',
    WMT: '월마트', SKHY: 'SK하이닉스', TXN: '텍사스인스트.', KYMR: '키메라',
    CRWV: '코어위브', NBIS: '네비우스', ORCL: '오라클', UNH: '유나이티드헬스',
    NOW: '서비스나우', ASML: 'ASML', MPC: '마라톤정유', XOM: '엑슨모빌',
    MSTR: '스트래티지', ADBE: '어도비', ADI: '아나로그디바이스',
    CEG: '컨스텔레이션', TMUS: 'T모바일', BKNG: '부킹홀딩스',
    WDC: '웨스턴디지털', GKOS: '글라우코스', PEP: '펩시코', JPM: 'JP모건',
    TWST: '트위스트바이오', BAC: '뱅크오브아메리카', VSAT: '비아샛',
    UMBF: 'UMB파이낸셜', IBM: 'IBM', COHR: '코히런트', STX: '씨게이트',
    V: '비자', KLAC: 'KLA', BRKB: '버크셔', TEVA: '테바', CVX: '셰브론',
    JNJ: '존슨앤드존슨', ISRG: '인튜이티브', BE: '블룸에너지',
    GE: 'GE에어로', WCN: '웨이스트커넥션스', QCOM: '퀄컴',
    RCL: '로열캐리비안', GILD: '길리어드', CRM: '세일즈포스',
    FTNT: '포티넷', GS: '골드만삭스', CIEN: '시에나', HOOD: '로빈후드',
    SNPS: '시놉시스', AAL: '아메리칸항공', PDD: '핀둬둬', MOD: '모딘',
    MPWR: '모놀리식파워', CAT: '캐터필러', UBER: '우버',
    HBAN: '헌팅턴', INTU: '인튜이트', MA: '마스터카드', MAR: '메리어트',
    LIN: '린데', IREN: '아이렌'
  });

  function tradingValueDisplayName(item) {
    const sourceTicker = canonicalMarkTicker(item?.symbol);
    const displayTicker = canonicalMarkTicker(item?.display_ticker) || sourceTicker;
    const companyTicker = canonicalCompanyTicker(displayTicker) || displayTicker;
    return TRADING_VALUE_DISPLAY_NAMES[companyTicker]
      || TRADING_VALUE_DISPLAY_NAMES[sourceTicker]
      || String(item?.name || '');
  }

  function collapseAlphabetShareClasses(rows) {
    const output = [];
    const positions = new Map();
    (Array.isArray(rows) ? rows : []).forEach((row, index) => {
      const ticker = canonicalMarkTicker(row?.symbol);
      if (ticker !== 'GOOG' && ticker !== 'GOOGL') {
        output.push(row);
        return;
      }
      const key = 'US:ALPHABET';
      const rank = Number.isFinite(Number(row.rank)) && Number(row.rank) > 0 ? Number(row.rank) : index + 1;
      const position = positions.get(key);
      if (position === undefined) {
        positions.set(key, output.length);
        output.push({
          ...row, name: '알파벳',
          source_names: [String(row.name || '알파벳')],
          company_key: key, display_ticker: 'GOOGL', rank
        });
        return;
      }
      const previous = output[position];
      const previousRank = Number.isFinite(Number(previous.rank)) && Number(previous.rank) > 0
        ? Number(previous.rank) : rank;
      const representative = rank < previousRank ? row : previous;
      const sourceNames = [...new Set([
        ...(previous.source_names || [previous.name]),
        row.name
      ].map(value => String(value || '').trim()).filter(Boolean))];
      output[position] = {
        ...representative, name: '알파벳', source_names: sourceNames,
        company_key: key, display_ticker: 'GOOGL',
        rank: Math.min(previousRank, rank)
      };
    });
    return output;
  }

  function stockMark(item) {
    const ticker = canonicalMarkTicker(item.symbol);
    const mark = document.createElement('span');
    mark.className = 'market-stock-logo';
    mark.title = ticker ? ticker + ' 종목 마크' : '종목 마크';
    const fallback = document.createElement('span');
    fallback.className = 'market-stock-logo-fallback';
    fallback.textContent = ticker ? (ticker.length <= 6 ? ticker : ticker.slice(0, 6) + '…')
      : String(item.name || '?').slice(0, 2);
    if (ticker.length > 4) fallback.style.fontSize = '8px';
    mark.appendChild(fallback);

    // Previously bundled vector artwork is reused automatically by ticker.
    // Every other registered or newly observed ticker gets its own badge,
    // instead of accidentally displaying another company's logo.
    const verified = item.identity_status === 'verified'
      && canonicalMarkTicker(item.mark_ticker) === ticker
      && Boolean(ticker);
    const icon = verified && window.GaemiGTPStockMarks?.[ticker];
    if (icon && icon.path && icon.color) {
      const ns = 'http://www.w3.org/2000/svg';
      const svg = document.createElementNS(ns, 'svg');
      svg.setAttribute('class', 'market-stock-logo-image');
      svg.setAttribute('viewBox', icon.viewBox || '0 0 24 24');
      svg.setAttribute('aria-hidden', 'true');
      const path = document.createElementNS(ns, 'path');
      path.setAttribute('d', icon.path);
      path.setAttribute('fill', '#' + icon.color);
      svg.appendChild(path);
      mark.replaceChildren(svg);
    }

    // Logo lookup is separate from verified *news* matching. The API provides
    // a source-symbol logo candidate even for a newly listed, still-pending
    // company, but never for a conflicting known ticker/name combination.
    // The returned candidate must match the row's own normalized symbol.
    const logoTicker = canonicalMarkTicker(item.logo_lookup_ticker);
    const canLookupLogo = verified || (
      item.identity_status === 'pending' && Boolean(ticker) && logoTicker === ticker
    );
    // Keep the bundled vector or ticker badge while the request is in flight.
    if (canLookupLogo) {
      const logo = document.createElement('img');
      logo.className = 'market-stock-logo-image';
      logo.alt = '';
      logo.decoding = 'async';
      // Detached lazy images may never load. Only active ranking rows create one.
      logo.loading = 'eager';
      logo.referrerPolicy = 'no-referrer';
      logo.addEventListener('load', () => {
        if (logo.naturalWidth > 0) mark.replaceChildren(logo);
      });
      // A 404, rate limit, or network failure leaves the local/ticker mark.
      logo.addEventListener('error', () => {});
      logo.src = 'https://img.anylogo.dev/ticker/'
        + encodeURIComponent(ticker) + '?size=64&variant=icon';
    }
    return mark;
  }

  // Industry cards use a consistent text badge without requesting company artwork.
  function industryTickerMark(symbol) {
    const ticker = canonicalCompanyTicker(symbol);
    const mark = document.createElement('span');
    mark.className = 'industry-ticker-mark';
    mark.textContent = ticker || '—';
    mark.title = ticker;
    if (ticker.length > 4) mark.classList.add('industry-ticker-mark-long');
    return mark;
  }

  function applyState() {
    window.GaemiGTPWorkspaceShellState?.apply?.();
  }

  function toggle() {
    if (typeof window.workspaceUIReady !== 'undefined' && !window.workspaceUIReady) return;

    const isOpen = document.body.classList.contains('left-market-open');
    if (!isOpen) {
      document.body.classList.remove('left-home-open', 'left-context-open', 'left-plugin-open');
      if (window.innerWidth < 1024) {
        document.body.classList.remove('right-panel-open', 'right-panel-maximized');
      }
    }

    document.body.classList.toggle('left-market-open', !isOpen);
    applyState();
    // A newly opened panel must show the latest quote immediately.
    if (!isOpen) window.GaemiGTPMarketSidebar?.refreshLiveQuotes?.();
  }


  function bindMarketControls() {
    const sidebar = document.getElementById('leftMarketSidebar');
    if (!sidebar || sidebar.dataset.marketControlsBound === 'true') return;

    // Only US market data is requested; static sample rows have been removed.
    // The 거래대금 widget node may already sit in a dock card, so look it up in the document.
    const list = document.getElementById('marketRankingList');
    // Ranking rows and the portable industry map are separate; only the map node moves between panels.
    const industryMapElement = sidebar.querySelector('#marketIndustryMap');
    const industrySlot = sidebar.querySelector('#marketIndustryWidgetSlot');
    const title = document.getElementById('rightListTitle');
    const backendUrl = window.location.hostname.endsWith('github.io')
      || window.location.hostname === 'gaemigtp-main.pages.dev'
      ? 'https://gaemi-gtp.onrender.com' : window.location.origin;
    const market = 'us';
    // No more 시장/업종/거래대금 tabs: the ranking is the 거래대금 widget, the map is the 업종 widget.
    const tab = 'value';
    const syncIndustryTabLayout = () => {
      window.GaemiGTPWidgetDock?.syncLeftTabs?.();
      const mapInLeftSlot = Boolean(industrySlot && industryMapElement
        && industrySlot.contains(industryMapElement));
      const industryOnLeft = window.GaemiGTPWidgetDock?.isActive?.('industry') === true
        && window.GaemiGTPWidgetDock?.getPlacement?.('industry') === 'left';
      if (industrySlot) industrySlot.hidden = !mapInLeftSlot || !industryOnLeft;
    };
    // The ranking reads only while the 거래대금 widget is on screen and open.
    const rankingVisible = () => document.visibilityState === 'visible'
      && Boolean(list?.isConnected) && !list.hidden
      && (typeof list.getClientRects !== 'function' || list.getClientRects().length > 0);
    const industryViewActive = () => document.visibilityState === 'visible'
      && Boolean(industryMapElement?.isConnected && industryMapElement.getClientRects().length);
    let requestId = 0;
    let rankingRequestId = 0;
    let changeSorted = false;
    let draggedRow = null;
    let lastRankingSignature = '';
    let cachedRankingRows = [];
    let marketQqqQuote = null;
    const industryBySymbol = new Map();
    const rankingIndustryBySymbol = new Map();
    let industryPromise = null;
    let nextIndustryReadAt = 0;
    const industryFor = (symbol, exchange, fallback = '') => {
      const suffix = exchange === 'ND' ? '.O' : exchange === 'NY' ? '.K' : '';
      return industryBySymbol.get(symbol)
        || (suffix && !symbol.includes('.') && industryBySymbol.get(symbol + suffix))
        || fallback || rankingIndustryBySymbol.get(symbol) || '';
    };
    const applyIndustryLabels = () => {
      list?.querySelectorAll(':scope > button[data-original-index]')?.forEach((button) => {
        const label = button.querySelector('[data-market-industry]');
        if (!label) return;
        const industry = industryFor(button.dataset.stockSymbol, button.dataset.stockExchange, label.textContent);
        if (industry) label.textContent = industry;
      });
    };
    const loadIndustryLabels = () => {
      if (industryPromise || Date.now() < nextIndustryReadAt) return industryPromise;
      nextIndustryReadAt = Date.now() + 300000;
      industryPromise = fetch('/stocks/us/instruments.json', { cache: 'default' })
        .then((response) => {
          if (!response.ok) throw new Error('industry R2 unavailable');
          return response.json();
        })
        .then((data) => {
          if (!Array.isArray(data?.items)) throw new Error('invalid industry metadata');
          for (const item of data.items) {
            if (typeof item?.symbol === 'string' && typeof item?.industry === 'string' && item.industry.trim()) {
              industryBySymbol.set(item.symbol, item.industry.trim());
            }
          }
          applyIndustryLabels();
        })
        .catch(() => { nextIndustryReadAt = Date.now() + 60000; })
        .finally(() => { industryPromise = null; });
      return industryPromise;
    };
    const mapCacheTtl = 60000;
    let industryMapData = null;
    const industryPulseSnapshots = new WeakMap();
    let industryMapFetchedAt = 0;
    let industryMapPromise = null;
    let industryWarmupRetryScheduled = false;
    let industryLiveQuotes = [];
    let industryRestQuotes = [];
    const industryLastVerifiedQuotes = new Map();
    const industryEtfSymbols = new Set([
      'XLK', 'XLV', 'XLF', 'XLY', 'XLC', 'XLI', 'XLP',
      'XLE', 'XLU', 'XLRE', 'XLB', 'SOXX', 'XBI', 'IBIT'
    ]);
    const industrySymbol = (symbol) => String(symbol || '').trim().toUpperCase().replace(/\.(?:O|N|K)$/, '');
    // Keep one last valid quote per ETF, including quiet/stale WebSocket
    // snapshots. A subscribed ticker may have no new trade for hours.
    const isAfterHoursClose = (quote, now = Date.now()) =>
      quote?.market_session === 'after_hours_close' && now < quote.close_display_until_ms;
    const closeExpired = (quote, now = Date.now()) =>
      quote?.market_session === 'after_hours_close' && !isAfterHoursClose(quote, now);
    const rememberIndustryEtfQuotes = (items, source) => {
      if (!Array.isArray(items)) return;
      const now = Date.now();
      items.forEach((quote) => {
        const symbol = industrySymbol(quote?.symbol);
        // A stale-only first packet is not a verified last-good value.
        // If a prior value exists, leave it untouched when the feed marks it stale.
        if (quote?.stale === true || closeExpired(quote, now)) return;
        if (!industryEtfSymbols.has(symbol)
            || !Number.isFinite(quote?.price) || quote.price <= 0
            || !Number.isFinite(quote?.change_pct)
            || !Number.isFinite(quote?.received_at_ms)
            || quote.received_at_ms > now + 5000
            || now - quote.received_at_ms > 72 * 60 * 60 * 1000) return;
        const previous = industryLastVerifiedQuotes.get(symbol);
        const fromWebSocket = source === 'websocket';
        // A fresh REST snapshot must not override a confirmed live FE rate.
        // After a day, allow a newer REST close to replace an older session.
        if (previous?.fromWebSocket && !fromWebSocket
            && quote.market_session !== 'after_hours_close'
            && now - previous.received_at_ms < 24 * 60 * 60 * 1000) return;
        if (previous?.fromWebSocket === fromWebSocket
            && previous.received_at_ms > quote.received_at_ms) return;
        industryLastVerifiedQuotes.set(symbol, { ...quote, fromWebSocket });
      });
    };
    const industryQuoteFor = (symbol) => {
      const now = Date.now();
      const key = industrySymbol(symbol);
      const live = industryLiveQuotes.find((quote) =>
        industrySymbol(quote.symbol) === key && freshQuote(quote, now)
        && (Number.isFinite(quote.change_pct) || quote.market_session === 'after_hours_close'));
      if (live) return live;
      // A quiet ETF/stock keeps its last verified return for the rest of this
      // close session -- no 30-minute expiry. The Kiwoom feed is genuinely
      // subscribed (confirmed: all 14 sector ETFs register successfully on
      // startup); a thin pre-market sector just not trading again for a
      // while doesn't mean its last known move stopped being true. Only a
      // new tick (live, above) or a new session (reference_close_date
      // changing) should replace it -- never just the clock running out.
      const retained = industryLastVerifiedQuotes.get(key);
      const referenceDate = marketQqqQuote?.reference_close_date;
      if (retained && !closeExpired(retained, now) && (!referenceDate || !retained.reference_close_date || retained.reference_close_date === referenceDate)) return retained;
      return industryRestQuotes.find((quote) =>
        industrySymbol(quote.symbol) === key && !closeExpired(quote, now)
        && (!referenceDate || !quote.reference_close_date || quote.reference_close_date === referenceDate)
        && Number.isFinite(quote.change_pct)
        && Number.isFinite(quote.received_at_ms)
        && quote.received_at_ms <= now + 5000
        && now - quote.received_at_ms <= 72 * 60 * 60 * 1000);
    };
    // Refresh ETF percentages without reloading the slow stock/industry membership map.
    let nextEtfRateRefreshAt = 0;
    let etfRateRefreshInFlight = false;
    const refreshIndustryEtfRates = async () => {
      if (!industryViewActive()
          || etfRateRefreshInFlight || Date.now() < nextEtfRateRefreshAt) return;
      nextEtfRateRefreshAt = Date.now() + 20000;
      etfRateRefreshInFlight = true;
      try {
        const response = await fetch('/market/us-industry-etf-quotes', {
          cache: 'no-store'
        });
        if (!response.ok) throw new Error('industry_etf_rates_unavailable');
        const data = await response.json();
        const etfItems = Array.isArray(data?.items)
          ? data.items.filter((quote) => industryEtfSymbols.has(industrySymbol(quote?.symbol))) : [];
        if (data?.ok !== true || !etfItems.length) throw new Error('invalid_industry_etf_rates');
        // Partial responses update only valid ETFs. Keep the last rate for absent ETFs.
        if (!industryViewActive()) return;
        rememberIndustryEtfQuotes(etfItems, 'rest');
        industryRestQuotes = etfItems;
        if (industryMapData) {
          industryMapData = { ...industryMapData, etf_quotes: etfItems };
          renderIndustryMap(industryMapData);
        }
      } catch (_) {
        nextEtfRateRefreshAt = Date.now() + 10000;
      } finally {
        etfRateRefreshInFlight = false;
      }
    };
    const formatChange = (value) => Number.isFinite(value)
      ? (value > 0 ? '+' : '') + value.toFixed(2) + '%' : '—';
    // One fixed shade per direction -- not scaled by how big the move is --
    // so every up tile matches every other up tile, every down tile matches
    // every other down tile, and the only other difference is the sector
    // boost applied separately below.
    const mapTileColor = (value, sector = false) => {
      if (!Number.isFinite(value) || Math.abs(value) < 0.005) return { tone: 'is-flat' };
      const direction = value > 0 ? 'is-up' : 'is-down';
      // Sector ETFs usually move less: use 0.5% / 1% for sectors, 1% / 3% for stocks.
      const magnitude = Math.round(Math.abs(value) * 100) / 100;
      const high = sector ? 1 : 3;
      const mid = sector ? 0.5 : 1;
      const intensity = magnitude >= high ? 'heat-high' : magnitude >= mid ? 'heat-mid' : 'heat-low';
      return { tone: direction + ' ' + intensity };
    };
    const applyIndustryMapNewsLineLayout = (list) => {
      const columns = (list.getBoundingClientRect?.().width || 0) >= 700 ? 4 : 3;
      list.querySelectorAll('.industry-map-row').forEach((row) => {
        const stocks = row.querySelector('.industry-map-stocks');
        if (!stocks) return;
        const cells = [...stocks.children];
        // Featured sectors fill down each column in trading-value order.
        const vertical = ['theme_semiconductors', 'information_technology'].includes(row.dataset.industrySectorKey);
        const rows = Math.max(1, Math.ceil(cells.length / columns));
        const visualRow = index => vertical ? index % rows : Math.floor(index / columns);
        const newsLines = new Set(cells.map((cell, index) =>
          cell.classList.contains('industry-map-stock-cell-with-issue') ? visualRow(index) : -1));
        cells.forEach((cell, index) => cell.classList.toggle('industry-map-stock-news-line',
          newsLines.has(visualRow(index)) && cell.classList.contains('industry-map-stock')));
      });
    };

    // One rule-based line under each sector heading (no AI call). Owner 2026-12-14:
    // 1) a stock in the sector reports earnings today/tonight (주요일정 calendar);
    // 2) otherwise the sector's own hourly news keyword (/news/sectors/us);
    // nothing when neither exists. Stock keywords and the strongest-stock line are not used here.
    let industryEarnings = [];
    let industryEarningsNextAt = 0;
    let industryEarningsPending = null;
    const earningsTicker = (value) => {
      const ticker = String(value || '').trim().toUpperCase().replace(/^[A-Z]+:/, '')
        .replace(/\.(?:O|N|K)$/, '').replace(/[.\-/]/g, '');
      return ticker === 'GOOG' ? 'GOOGL' : ticker;
    };
    const loadIndustryEarnings = (list) => {
      if (industryEarningsPending || Date.now() < industryEarningsNextAt) return industryEarningsPending;
      industryEarningsNextAt = Date.now() + 300000;
      // Same read-only R2 calendar the 주요일정 widget shows.
      industryEarningsPending = fetch('/news/calendar/us', { cache: 'no-store' })
        .then((response) => (response.ok ? response.json() : null))
        .then((data) => {
          if (data?.ok !== true || !Array.isArray(data.items)) return;
          industryEarnings = data.items.filter((item) => item?.kind === 'earnings')
            .map((item) => ({
              ticker: earningsTicker(String(item.id || '').match(/^er:([^:]+):/)?.[1]),
              at: Date.parse(item.time),
              timeTbd: item.time_tbd === true,
              session: item.session,
              epsActual: parseFloat(item.eps_actual),
              epsForecast: parseFloat(item.eps_forecast)
            }))
            .filter((item) => item.ticker && Number.isFinite(item.at));
          applyIndustrySectorNotes(list);
        })
        .catch(() => { industryEarningsNextAt = Date.now() + 60000; })
        .finally(() => { industryEarningsPending = null; });
      return industryEarningsPending;
    };
    let industrySectorKeywords = { at: 0, byKey: new Map() };
    let industryKeywordsNextAt = 0;
    let industryKeywordsPending = null;
    const SECTOR_KEYWORD_MAX_AGE = 2 * 3600000;
    const loadIndustrySectorKeywords = (list) => {
      if (industryKeywordsPending || Date.now() < industryKeywordsNextAt) return industryKeywordsPending;
      industryKeywordsNextAt = Date.now() + 300000;
      industryKeywordsPending = fetch('/news/sectors/us', { cache: 'no-store' })
        .then((response) => (response.ok ? response.json() : null))
        .then((data) => {
          if (data?.ok !== true || !Array.isArray(data.items)) return;
          const at = Date.parse(data.at);
          industrySectorKeywords = {
            at: Number.isFinite(at) ? at : 0,
            byKey: new Map(data.items
              .filter((item) => typeof item?.key === 'string' && typeof item.keyword === 'string')
              .map((item) => [item.key, item]))
          };
          applyIndustrySectorNotes(list);
        })
        .catch(() => { industryKeywordsNextAt = Date.now() + 60000; })
        .finally(() => { industryKeywordsPending = null; });
      return industryKeywordsPending;
    };
    // The sector heading already shows its name, so "반도체 업종 1위" reads "업종 1위" here.
    const sectorKeywordLine = (row, now) => {
      const { at, byKey } = industrySectorKeywords;
      if (!at || now - at > SECTOR_KEYWORD_MAX_AGE) return '';
      const item = byKey.get(row.dataset.industrySectorKey);
      if (!item) return '';
      const keyword = item.keyword.trim();
      const name = String(item.name || '').trim();
      return (name && keyword.startsWith(name + ' ') ? keyword.slice(name.length + 1) : keyword).trim();
    };
    const kstParts = (ms) => {
      const date = new Date(ms + 9 * 3600000);
      return { day: Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate()), hour: date.getUTCHours() };
    };
    const earningsWhen = (at, now) => {
      const event = kstParts(at);
      const days = Math.round((event.day - kstParts(now).day) / 86400000);
      const dayWord = days === 0 ? '오늘' : days === 1 ? '내일' : '';
      if (!dayWord) return '';
      if (event.hour >= 18) return dayWord + '밤';
      if (event.hour < 9) return dayWord + ' 새벽';
      return dayWord;
    };
    // TradingView gave only the date (time_tbd): its clock is a stand-in, so use the US
    // session instead -- after the close is the next Korean dawn, before the open is tonight.
    const tbdEarningsWhen = (item, now) => {
      const days = Math.round((kstParts(item.at).day - kstParts(now).day) / 86400000)
        + (item.session === 'after' ? 1 : 0);
      const dayWord = days === 0 ? '오늘' : days === 1 ? '내일' : '';
      if (!dayWord) return '';
      return item.session === 'after' ? dayWord + ' 새벽' : item.session === 'before' ? dayWord + '밤' : dayWord;
    };
    const earningsReported = (item) => Number.isFinite(item.epsActual);
    const sectorEarningsLine = (tiles, now) => {
      const names = new Map(tiles.map((tile) => [earningsTicker(tile.dataset.industrySymbol), tile.dataset.industryName]));
      const recent = [];
      const upcoming = [];
      industryEarnings.forEach((item) => {
        const name = names.get(item.ticker);
        if (!name) return;
        // A stand-in clock that has passed is still upcoming until the report arrives.
        const pending = item.timeTbd && !earningsReported(item) && now - item.at <= 12 * 3600000;
        if (item.at <= now && !pending && now - item.at <= 12 * 3600000) recent.push({ ...item, name });
        else if ((item.at > now || pending) && item.at - now <= 24 * 3600000) upcoming.push({ ...item, name });
      });
      recent.sort((a, b) => b.at - a.at);
      upcoming.sort((a, b) => a.at - b.at);
      const all = [...recent, ...upcoming];
      const unique = [...new Map(all.map((item) => [item.ticker, item])).values()];
      if (!unique.length) return '';
      const first = unique[0];
      let text;
      if (first.at <= now && !(first.timeTbd && !earningsReported(first))) {
        const { epsActual: actual, epsForecast: forecast } = first;
        text = first.name + ' 실적 ' + (Number.isFinite(actual) && Number.isFinite(forecast)
          ? (actual > forecast ? '예상 상회' : actual < forecast ? '예상 하회' : '예상 부합') : '발표');
      } else {
        const when = first.timeTbd ? tbdEarningsWhen(first, now) : earningsWhen(first.at, now);
        text = first.name + (when ? ' ' + when : '') + ' 실적발표';
      }
      return unique.length > 1 ? text + ' 외 ' + (unique.length - 1) : text;
    };
    const applyIndustrySectorNotes = (list) => {
      if (!list) return;
      const now = Date.now();
      list.querySelectorAll('.industry-map-row').forEach((row) => {
        const heading = row.querySelector('.industry-map-sector');
        if (!heading) return;
        const tiles = [...row.querySelectorAll('.industry-map-stock[data-industry-symbol]')];
        const earningsLine = sectorEarningsLine(tiles, now);
        const line = earningsLine || sectorKeywordLine(row, now);
        let note = heading.querySelector('.industry-map-sector-note');
        if (!line) {
          note?.replaceWith();
          heading.classList.remove('industry-map-sector-with-note');
          return;
        }
        if (!note) {
          note = document.createElement('span');
          heading.append(note);
        }
        // Owner 2026-12-14: keywords take the sector's up/down colour; earnings lines are brighter.
        const noteClass = 'industry-map-sector-note '
          + (earningsLine ? 'industry-map-sector-note-earnings' : 'industry-map-sector-note-keyword');
        if (note.className !== noteClass) note.className = noteClass;
        if (note.textContent !== line) note.textContent = line;
        note.title = line;
        heading.classList.add('industry-map-sector-with-note');
      });
    };

    // Reuse the exact shared AI-news snapshot already consumed by TOP20.
    const applyIndustryMapAiNews = (list) => {
      const loader = window.GaemiGTPUsNewsAi;
      if (!loader || !list) return;
      const applySnapshot = () => {
        list.querySelectorAll('.industry-map-row').forEach((row) => {
          const stocks = row.querySelector('.industry-map-stocks');
          if (!stocks) return;
          stocks.querySelectorAll('.industry-map-stock-cell-with-issue').forEach((cell) => {
            const tile = cell.querySelector('.industry-map-stock');
            if (tile) cell.replaceWith(tile);
          });
          stocks.querySelectorAll('.industry-map-stock[data-industry-symbol]').forEach((tile) => {
            const symbol = tile.dataset.industrySymbol;
            const newsSymbol = canonicalCompanyTicker(symbol) || symbol;
            if (!loader.keywordsFor(newsSymbol).length) return;
            const cell = document.createElement('div');
            cell.className = 'industry-map-stock-cell industry-map-stock-cell-with-issue ' +
              (['is-up', 'is-down', 'is-flat'].find((tone) => tile.classList.contains(tone)) || 'is-flat');
            const intensity = ['heat-low', 'heat-mid', 'heat-high']
              .find(tone => tile.classList.contains(tone));
            if (intensity) cell.classList.add(intensity);
            cell.dataset.industrySymbol = symbol;
            cell.dataset.industryNewsSymbol = newsSymbol;
            const pulse = ['flash-up', 'flash-down', 'flash-flat']
              .find((className) => tile.classList.contains(className));
            if (pulse) {
              cell.classList.add(pulse);
              tile.classList.remove(pulse);
            }
            const issue = document.createElement('div');
            issue.className = 'industry-map-stock-issue';
            issue.dataset.industryStockNote = newsSymbol;
            loader.renderKeyword(issue, newsSymbol);
            tile.replaceWith(cell);
            cell.append(tile, issue);
          });
          row.classList.toggle('industry-map-row-has-news',
            Boolean(stocks.querySelector('.industry-map-stock-issue')));
        });
        // Recompute once after every stock tile has been wrapped.
        applyIndustryMapNewsLineLayout(list);
        applyIndustrySectorNotes(list);
      };
      applySnapshot();
      if (window.ResizeObserver && !industryMapNewsResizeObserver) {
        industryMapNewsResizeObserver = new window.ResizeObserver(() => applyIndustryMapNewsLineLayout(list));
        industryMapNewsResizeObserver.observe(list);
      } else if (!window.ResizeObserver && !industryMapNewsResizeBound) {
        window.addEventListener?.('resize', () => {
          const currentList = document.getElementById('marketIndustryMap');
          if (currentList) applyIndustryMapNewsLineLayout(currentList);
        }, { passive: true });
        industryMapNewsResizeBound = true;
      }
      loader.load().then(applySnapshot);
    };

    const renderIndustryMapFor = (data, list) => {
      const previousChanges = industryPulseSnapshots.get(list) || new Map();
      const currentChanges = new Map();
      const changedTiles = [];
      const trackChange = (key, value, tile) => {
        const displayed = Number.isFinite(value) ? formatChange(value) : null;
        currentChanges.set(key, displayed);
        if (displayed !== null && previousChanges.get(key) != null
            && previousChanges.get(key) !== displayed) changedTiles.push(tile);
      };
      const items = Array.isArray(data?.items) ? data.items : [];
      if (Array.isArray(data?.etf_quotes) && data.etf_quotes.length) {
        rememberIndustryEtfQuotes(data.etf_quotes, 'rest');
        industryRestQuotes = data.etf_quotes;
      }
      const featuredSectorKeys = new Set(['theme_semiconductors', 'information_technology']);
      // Owner-approved display membership and trading-value order.
      const approvedSemiconductors = [
        ['NVDA', '엔비디아'], ['MU', '마이크론 테크놀로지'],
        ['SNDK', '샌디스크'], ['AMD', 'AMD'], ['AVGO', '브로드컴'],
        ['INTC', '인텔'], ['TSM', 'TSMC(ADR)'],
        ['MRVL', '마벨 테크놀로지'], ['ASML', 'ASML 홀딩(ADR)'],
        ['LRCX', '램 리서치'], ['AMAT', '어플라이드 머티어리얼즈'],
        ['SKHY', 'SK하이닉스(ADR)']
      ];
      // Fixed display order from the owner's approved TOP100 snapshot.
      const approvedTechnology = [
        ['ANT', '앤트로픽'], ['AAPL', '애플'], ['MSFT', '마이크로소프트'],
        ['PANW', '팔로 알토 네트웍스'], ['CRWD', '크라우드스트라이크 홀딩스'],
        ['ORCL', '오라클'], ['CSCO', '시스코 시스템즈'], ['PLTR', '팔란티어 테크']
      ];
      const approvedHealthcare = [
        ['LLY', '일라이 릴리'], ['GILD', '길리어드 사이언스'],
        ['MRNA', '모더나'], ['UNH', '유나이티드헬스 그룹']
      ];
      const approvedBitcoin = [
        ['MSTR', '스트래티지'], ['COIN', '코인베이스 글로벌'],
        ['HOOD', '로빈후드'], ['IREN', '아이렌']
      ];
      // Approved 2026-12-08 TOP100 snapshot; all quotes use the verified shared feed.
      const approvedSectors = {
        information_technology: approvedTechnology,
        healthcare: approvedHealthcare,
        energy: [
          ['GEV', 'GE 버노바'], ['LNG', '셰니어 에너지'],
          ['XOM', '엑슨 모빌 홀딩스'], ['CVX', '셰브론']
        ],
        communication_services: [
          ['SPCX', '스페이스X'], ['META', '메타 플랫폼스(페이스북)'],
          ['GOOGL', '알파벳'], ['APP', '앱러빈']
        ],
        finance: [
          ['JPM', '제이피모간 체이스'], ['V', '비자'],
          ['BRKB', '버크셔 해서웨이 B'], ['MA', '마스타카드']
        ],
        consumer_staples: [
          ['WMT', '월마트'], ['COST', '코스트코 홀세일'],
          ['KO', '코카콜라'], ['PEP', '펩시코']
        ],
        industrials: [
          ['BE', '블룸 에너지'], ['UBER', '우버 테크놀로지스'],
          ['CAT', '캐터필러'], ['VRT', '버티브 홀딩스']
        ],
        consumer_discretionary: [
          ['TSLA', '테슬라'], ['AMZN', '아마존닷컴'],
          ['HD', '홈 디포'], ['BKNG', '부킹 홀딩스']
        ]
      };
      const selectApprovedRoster = (roster, candidates) => {
        const bySymbol = new Map();
        candidates.filter(stock => stock && typeof stock.name === 'string' && stock.name.trim())
          .forEach(stock => {
            const key = canonicalCompanyTicker(stock.symbol) || industrySymbol(stock.symbol);
            const previous = bySymbol.get(key);
            const cap = Number(stock.market_cap_usd);
            const previousCap = Number(previous?.market_cap_usd);
            // If both Alphabet classes are present, keep the larger listed
            // company-cap row, but still expose one approved company slot.
            if (!previous || (Number.isFinite(cap) && cap > 0
                && (!Number.isFinite(previousCap) || cap > previousCap))) bySymbol.set(key, stock);
          });
        return roster.map(([symbol, name]) => {
          const companyTicker = canonicalCompanyTicker(symbol) || industrySymbol(symbol);
          const selected = bySymbol.get(companyTicker) || { symbol, name };
          const sourceName = String(selected.source_name || selected.name || name);
          return {
            ...selected,
            source_name: sourceName,
            name: companyTicker === 'GOOGL' ? '알파벳' : selected.name
          };
        });
      };
      const sectorEtfs = {
        information_technology: 'XLK', healthcare: 'XLV', finance: 'XLF',
        consumer_discretionary: 'XLY', communication_services: 'XLC',
        industrials: 'XLI', consumer_staples: 'XLP', energy: 'XLE',
        utilities: 'XLU', real_estate: 'XLRE', materials: 'XLB',
        theme_semiconductors: 'SOXX', theme_bitcoin: 'IBIT'
      };
      list.classList?.add?.('industry-map-list');
      list.replaceChildren();
      // Present the agreed 11 GICS sectors. Merge existing Kiwoom subgroups
      // into Information Technology and Communication Services without changing the API.
      const expectedIndustries = [
        { key: 'information_technology', name: '정보기술', sourceKeys: ['software', 'it_hardware', 'semiconductors'] },
        { key: 'healthcare', name: '헬스케어', sourceKeys: ['healthcare', 'biotech'] },
        { key: 'finance', name: '금융', sourceKeys: ['finance'] },
        { key: 'consumer_discretionary', name: '경기소비재', sourceKeys: ['consumer_discretionary'] },
        { key: 'communication_services', name: '커뮤니케이션', sourceKeys: ['communication', 'internet_platforms'] },
        { key: 'industrials', name: '산업재', sourceKeys: ['industrials'] },
        { key: 'consumer_staples', name: '필수소비재', sourceKeys: ['consumer_staples'] },
        { key: 'energy', name: '에너지', sourceKeys: ['energy'] }
        // 유틸리티·부동산·소재: removed (no stock in the trading-value TOP100).
      ];
      const byIndustry = new Map(items
        .filter((sector) => sector && typeof sector.key === 'string')
        .map((sector) => [sector.key, sector]));
      const visibleSectors = expectedIndustries.map(({ key, name, sourceKeys, themeTone }) => {
        const sources = sourceKeys.map((sourceKey) => byIndustry.get(sourceKey)).filter(Boolean);
        const sourceStocks = sources.flatMap((source) =>
          Array.isArray(source.stocks) ? source.stocks : []);
        const stocks = selectApprovedRoster(approvedSectors[key], [
          ...sourceStocks,
          ...sources.flatMap(source => Array.isArray(source.featured_stocks) ? source.featured_stocks : [])
        ]);
        const changes = sources.map((source) => source.change_pct).filter(Number.isFinite);
        const changePct = changes.length
          ? changes.reduce((total, value) => total + value, 0) / changes.length : null;
        return {
          sector: {
            key, name, change_pct: changePct,
            hideChange: changes.length === 0,
            ...(themeTone ? { themeTone } : {})
          },
          stocks
        };
      });
      const supplementalThemes = [
        {
          sector: { key: 'theme_semiconductors', name: '반도체', themeTone: 'semiconductor', hideChange: true },
          stocks: selectApprovedRoster(approvedSemiconductors, [
            ...(byIndustry.get('semiconductors')?.stocks || []),
            ...(byIndustry.get('semiconductors')?.featured_stocks || [])
          ])
        },
        {
          sector: { key: 'theme_bitcoin', name: '비트코인', themeTone: 'bitcoin', hideChange: true },
          stocks: selectApprovedRoster(approvedBitcoin, [
            ...(byIndustry.get('bitcoin_related')?.stocks || []),
            ...(byIndustry.get('bitcoin_related')?.featured_stocks || [])
          ])
        }
      ];
      // Fixed owner-approved sector order. Quotes change only text and color.
      const sectorOrder = [
        'theme_semiconductors', 'information_technology', 'communication_services',
        'consumer_discretionary', 'theme_bitcoin', 'industrials', 'energy',
        'finance', 'healthcare', 'consumer_staples'
      ];
      const rowsByKey = new Map([...visibleSectors, ...supplementalThemes]
        .map(row => [row.sector.key, row]));
      sectorOrder.map(key => rowsByKey.get(key)).filter(Boolean).forEach(({ sector, stocks: ranked }, index) => {
        const etf = sectorEtfs[sector.key];
        const etfQuote = industryQuoteFor(etf);
        const sectorPct = etfQuote && Number.isFinite(etfQuote.change_pct) ? etfQuote.change_pct : null;
        // Sector and stock tiles share the trading-value charcoal surface.
        // Direction is shown by the percentage text; only actual changes flash.
        const sectorColor = mapTileColor(sectorPct, true);
        const row = document.createElement('div');
        row.className = 'industry-map-row'
          + (featuredSectorKeys.has(sector.key) && ranked.length >= 6 ? ' industry-map-row-featured' : '');
        row.dataset.industrySectorKey = sector.key;
        const heading = document.createElement('div');
        heading.className = 'industry-map-sector ' + sectorColor.tone
          + (sector.themeTone ? ' industry-map-sector-theme' : '');
        if (index === 0) {
          heading.dataset.widgetDragHandle = 'industry';
          heading.setAttribute('aria-label', `${sector.name} 박스를 끌어 위젯 이동`);
        }
        const label = document.createElement('span');
        label.className = 'industry-map-sector-name';
        label.textContent = String(sector.name || '업종');
        label.title = label.textContent;
        const change = document.createElement('span');
        change.className = 'industry-map-sector-change';
        const sectorChangeText = formatChange(sectorPct);
        change.textContent = sectorChangeText;
        trackChange('sector:' + sector.key, sectorPct, heading);
        heading.append(label, change);
        const etfMark = industryTickerMark(etf);
        etfMark.classList.add('industry-map-sector-logo');
        heading.append(etfMark);
        // Sector headings show ETF quotes only; asset AI tags belong on market cards.
        const stocks = document.createElement('div');
        stocks.className = 'industry-map-stocks';
        if (!ranked.length) {
          const empty = document.createElement('div');
          empty.className = 'industry-map-empty';
          empty.textContent = '상위 종목 데이터 없음';
          stocks.appendChild(empty);
        }
        ranked.forEach((stock) => {
          const live = industryQuoteFor(stock.symbol);
          const pct = live ? (Number.isFinite(live.change_pct) ? live.change_pct : null)
            : stock.hideChange || closeExpired(stock) ? null : Number.isFinite(stock.change_pct) ? stock.change_pct : null;
          const color = mapTileColor(pct);
          const stockTile = document.createElement('button');
          stockTile.type = 'button';
          stockTile.className = 'industry-map-stock ' + color.tone
            + (stock.themeTone ? ' industry-map-stock-theme' : '');
          const sourceName = String(stock.source_name || stock.name || '');
          const displayName = tradingValueDisplayName({
            ...stock,
            name: sourceName || stock.name
          });
          stockTile.title = sourceName + (stock.hideChange ? '' : ' ' + formatChange(pct));
          stockTile.dataset.industrySymbol = industrySymbol(stock.symbol);
          // Read by the sector info line (earnings).
          stockTile.dataset.industryName = displayName;
          trackChange('stock:' + sector.key + ':' + industrySymbol(stock.symbol), pct, stockTile);
          const name = document.createElement('span');
          name.className = 'industry-map-stock-name';
          name.textContent = displayName;
          name.title = sourceName || displayName;
          const mark = industryTickerMark(stock.symbol);
          mark.classList.add('industry-map-stock-logo', 'market-stock-logo');
          stockTile.append(name);
          if (stock.hideChange !== true || live) {
            const stockChange = document.createElement('span');
            stockChange.className = 'industry-map-stock-change';
            const stockChangeText = formatChange(pct);
            stockChange.textContent = stockChangeText;
            stockTile.append(stockChange);
          }
          // The mark goes last in the DOM (name, change keep their places) and is drawn first.
          stockTile.append(mark);
          stockTile.addEventListener('click', () => {
            window.openStockInChat?.(displayName, {
              market: 'us',
              menu: 'industry',
              name: displayName,
              symbol: stock.symbol,
              rank: stock.rank,
              industry: sector.name,
              change_pct: pct,
              currency: 'USD',
              source: 'kiwoom'
            });
          });
          // AI news is attached after the shared TOP20 snapshot loads.
          stocks.appendChild(stockTile);
        });
        // The entire industry row expands together when any stock has a news item.
        // Stocks without news keep an empty second line so all tiles stay aligned.
        if (stocks.querySelector('.industry-map-stock-issue')) {
          row.classList.add('industry-map-row-has-news');
        }
        row.append(heading, stocks);
        list.appendChild(row);
      });

      industryPulseSnapshots.set(list, currentChanges);
      applyIndustryMapAiNews(list);
      applyIndustrySectorNotes(list);
      void loadIndustryEarnings(list);
      void loadIndustrySectorKeywords(list);
      // Animate only the background of changed cards, without dimming text/marks.
      if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches !== true) {
        changedTiles.forEach(tile => {
          tile.animate?.([
            { backgroundColor: 'var(--industry-tile-bg)' },
            { backgroundColor: 'color-mix(in srgb, var(--industry-tile-bg) 72%, black)', offset: 0.18 },
            { backgroundColor: 'var(--industry-tile-bg)' }
          ], { duration: 600, easing: 'ease-out' });
        });
      }
      if (!list.dataset.aiNewsListenerBound) {
        window.addEventListener('gaemi:us-news-ai', () => applyIndustryMapAiNews(list));
        list.dataset.aiNewsListenerBound = 'true';
      }
    };
    const renderIndustryMap = (data) => {
      if (industryMapElement) renderIndustryMapFor(data, industryMapElement);
      syncIndustryTabLayout();
    };
    const loadIndustryMap = async (id) => {
      if (industryMapData && id === requestId) renderIndustryMap(industryMapData);
      if (industryMapData && Date.now() - industryMapFetchedAt < mapCacheTtl) return;
      if (industryMapPromise) {
        try {
          const data = await industryMapPromise;
          if (id === requestId && data) renderIndustryMap(data);
        } catch (_) {}
        return;
      }
      if (industryMapElement) industryMapElement.classList?.add?.('industry-map-list');
      industryMapPromise = (async () => {
        // Industry membership and market-cap ranking come from the existing
        // DigitalOcean Kiwoom industry endpoint. Never derive this map from TOP20.
        const response = await fetch('/market/us-industries?include_stocks=1&view=heatmap', {
          cache: 'no-store'
        });
        if (!response.ok) throw new Error('us_industries_http_' + response.status);
        const data = await response.json();
        if (data?.ok !== true || !Array.isArray(data.items)) {
          throw new Error('invalid_us_industry_marketcap');
        }
        industryMapData = data;
        industryMapFetchedAt = Date.now();
        return data;
      })();
      try {
        const data = await industryMapPromise;
        if (id === requestId) renderIndustryMap(data);
        // The Kiwoom prices arrive with the map; only the once-a-day close
        // lookups may still be finishing. Reuse the same map endpoint once.
        if (!industryWarmupRetryScheduled && data?.items?.some(sector =>
            sector?.stocks?.some(stock => !Number.isFinite(stock?.change_pct)))) {
          industryWarmupRetryScheduled = true;
          window.setTimeout(() => {
            if (!industryViewActive()) return;
            industryMapFetchedAt = 0;
            void loadIndustryMap(requestId);
          }, 10000);
        }
      } catch (_) {
        // Keep the sidebar free of transient loading/error copy.
      } finally {
        industryMapPromise = null;
      }
    };
    let nextRankingReadAt = 0;
    let rankingBasis = '';
    let rankingRequestInFlight = false;
    let rankingFailureCount = 0;
    const orderKey = () => 'gaemiGTP_market_sidebar_order_us_' + tab + '_v1';
    const readOrder = () => {
      try {
        const value = JSON.parse(localStorage.getItem(orderKey()) || '[]');
        return Array.isArray(value) ? value.filter((item) => typeof item === 'string').slice(0, 100) : [];
      } catch (_) { return []; }
    };
    let customOrder = []; // Trading-value ranking starts in current source order.
    const saveOrder = () => {
      customOrder = [...list.querySelectorAll(':scope > button[data-original-index]')]
        .map((row) => row.dataset.rowId);
      try { localStorage.setItem(orderKey(), JSON.stringify(customOrder)); } catch (_) { /* local storage unavailable */ }
    };
    const applyChangeSort = () => {
      if (!list) return;
      const rows = [...list.querySelectorAll(':scope > button[data-original-index]')];
      const positions = new Map(customOrder.map((key, index) => [key, index]));
      const sourceIndex = (row) => Number(row.dataset.originalIndex);
      rows.sort((a, b) => {
        if (changeSorted) {
          return (Number(b.dataset.changePct) - Number(a.dataset.changePct)) || (sourceIndex(a) - sourceIndex(b));
        }
        if (customOrder.length) {
          const ai = positions.has(a.dataset.rowId) ? positions.get(a.dataset.rowId) : Infinity;
          const bi = positions.has(b.dataset.rowId) ? positions.get(b.dataset.rowId) : Infinity;
          return (ai - bi) || (sourceIndex(a) - sourceIndex(b));
        }
        return sourceIndex(a) - sourceIndex(b);
      });
      rows.forEach((row, index) => {
        const rank = row.querySelector('[data-market-rank]');
        // A manually arranged list still shows the original market rank.
        if (rank) rank.textContent = String(changeSorted ? index + 1 : row.dataset.originalRank).padStart(2, '0');
        list.appendChild(row);
      });
    };
    const finishReorder = () => {
      changeSorted = false;
      saveOrder();
      applyChangeSort();
    };
    // Native drag and drop: the grip is the only draggable element.
    list?.addEventListener('dragover', (event) => {
      if (!draggedRow) return;
      const target = event.target.closest('button[data-original-index]');
      if (!target || target === draggedRow) return;
      event.preventDefault();
      if (event.dataTransfer) event.dataTransfer.dropEffect = 'move';
    });
    list?.addEventListener('drop', (event) => {
      if (!draggedRow) return;
      const target = event.target.closest('button[data-original-index]');
      if (!target || target === draggedRow) return;
      event.preventDefault();
      const bounds = target.getBoundingClientRect();
      const after = event.clientY > bounds.top + bounds.height / 2;
      list.insertBefore(draggedRow, after ? target.nextSibling : target);
      finishReorder();
    });
    list?.addEventListener('dragend', () => {
      draggedRow?.classList.remove('market-stock-dragging');
      draggedRow = null;
    });

    // Share the same 24-hour AI keyword rotation with the portable industry map.
    const applyAiHeadlines = () => {
      const loader = window.GaemiGTPUsNewsAi;
      if (!loader || !list || market !== 'us' || tab !== 'value') return;
      loader.load().then(() => {
        list.querySelectorAll(':scope > button[data-original-index]').forEach((button) => {
          const issue = button.querySelector('[data-stock-issue]');
          if (!issue) return;
          loader.renderKeyword(issue, button.dataset.stockSymbol);
        });
      });
    };
    window.addEventListener('gaemi:us-news-ai', applyAiHeadlines);
    const sidebarIssueTitle = (value) =>
      typeof value === 'string' ? value.split(/…|\.{3,}/, 1)[0].trim() : '';

    const showUsRanking = async () => {
      if (!rankingVisible()) return;
      if (!list) return;
      const titles = { value: '거래대금 TOP 100' };
      if (title) title.textContent = titles.value + rankingBasis;
      if (!list.querySelectorAll(':scope > button[data-original-index]').length && cachedRankingRows.length) {
        list.replaceChildren(...cachedRankingRows);
        applyChangeSort();
      }
      if (rankingRequestInFlight || Date.now() < nextRankingReadAt) return;
      // Own counter: the industry map and the ranking now load side by side.
      const id = ++rankingRequestId;
      rankingRequestInFlight = true;
      const controller = new AbortController();
      const timeout = window.setTimeout(() => controller.abort(), 10000);
      nextRankingReadAt = Date.now() + 15000;
      try {
        // No-price TOP100 ranking copied to R2 by the news server (never the quote server).
        const response = await fetch('/market/us-top100', { cache: 'no-store', signal: controller.signal });
        if (!response.ok) throw new Error(`TOP100 HTTP ${response.status}`);
        const result = await response.json();
        if (id !== rankingRequestId) return;
        if (result.ok !== true || !Array.isArray(result.items) || !result.items.length)
          throw new Error('empty market ranking');
        rankingFailureCount = 0;
        nextRankingReadAt = Date.now() + 60000;
        customOrder = []; // A refreshed ranking supersedes a manually saved layout.
        const capturedAt = new Date(result.captured_at || '');
        rankingBasis = Number.isFinite(capturedAt.getTime())
          ? ' · ' + capturedAt.toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit', hour12: false }) + ' 기준' : '';
        if (title) title.textContent = titles.value + rankingBasis;
        const displayItems = collapseAlphabetShareClasses(result.items);
        const signature = JSON.stringify(displayItems.map((row) => [
          row.company_key || row.symbol, row.symbol, row.name, row.exchange, row.rank
        ]));
        if (signature === lastRankingSignature &&
            list.querySelector('button[data-original-index]')) {
          applyChangeSort();
          void loadIndustryLabels();
          paintLiveQuotes();
          return;
        }
        lastRankingSignature = signature;
        list.replaceChildren();
        displayItems.forEach((item, index) => {
          const button = document.createElement('button');
          button.dataset.stockName = String(item.name || '');
          button.dataset.stockSymbol = String(item.symbol || '');
          button.dataset.stockExchange = String(item.exchange || '');
          button.dataset.originalIndex = String(index);
          button.dataset.rowId = String(item.company_key || item.symbol || item.name || index);
          if (item.company_key) button.dataset.companyKey = String(item.company_key);
          if (item.display_ticker) button.dataset.displayTicker = String(item.display_ticker);
          button.dataset.originalRank = String(item.rank || index + 1);
          button.dataset.changePct = typeof item.change_pct === 'number' && Number.isFinite(item.change_pct)
            ? String(item.change_pct) : '-Infinity';
          button.dataset.currentPrice = typeof item.price === 'number' ? String(item.price) : '';
          button.dataset.currentChangePct = typeof item.change_pct === 'number' ? String(item.change_pct) : '';
          button.type = 'button';
          button.className = 'market-stock-row market-stock-row--oneline';
          button.setAttribute('aria-label', String(item.name || '') + ' 종목 열기. Alt + 위아래 방향키로 순서 변경');
          button.addEventListener('keydown', (event) => {
            if (!event.altKey || !['ArrowUp', 'ArrowDown'].includes(event.key)) return;
            const rows = [...list.querySelectorAll(':scope > button[data-original-index]')];
            const position = rows.indexOf(button);
            const next = rows[position + (event.key === 'ArrowUp' ? -1 : 1)];
            if (!next) return;
            event.preventDefault();
            list.insertBefore(button, event.key === 'ArrowUp' ? next : next.nextSibling);
            finishReorder();
            button.focus();
          });
          const grip = document.createElement('span');
          grip.className = 'market-stock-grip';
          grip.draggable = true;
          grip.title = '끌어서 종목 순서 이동';
          grip.textContent = '⠿';
          grip.setAttribute('aria-hidden', 'true');
          grip.addEventListener('dragstart', (event) => {
            draggedRow = button;
            button.classList.add('market-stock-dragging');
            if (event.dataTransfer) {
              event.dataTransfer.effectAllowed = 'move';
              event.dataTransfer.setData('text/plain', button.dataset.rowId);
            }
          });
          grip.addEventListener('dragend', () => {
            button.classList.remove('market-stock-dragging');
            draggedRow = null;
          });
          button.addEventListener('click', () => {
            if (market === 'us' && tab === 'value') window.GaemiGTPWidgetDock?.setChartSelection?.(String(item.symbol || ''));
            window.openStockInChat?.(item.name, {
            market, menu: tab, name: item.name, symbol: item.symbol,
            rank: item.rank || index + 1,
            display_rank: Number(rank.textContent) || item.rank || index + 1,
            sort: changeSorted ? 'change_pct' : 'source',
            industry: item.industry,
            price: button.dataset.currentPrice !== '' ? Number(button.dataset.currentPrice) : item.price,
            change_pct: button.dataset.currentChangePct !== ''
              ? Number(button.dataset.currentChangePct) : item.change_pct,
            trading_value: item.trading_value, trading_value_text: item.trading_value_text,
            currency: 'USD', source: result.source === 'kiwoom' ? 'kiwoom' : 'unknown'
          });
          });

          // One line, no price: 01 [mark] 엔비디아 ........ AI keyword.
          const content = document.createElement('div');
          content.className = 'market-stock-content market-stock-oneline';
          const rank = document.createElement('span');
          rank.className = 'market-stock-rank';
          rank.dataset.marketRank = 'true';
          rank.textContent = String(item.rank || index + 1).padStart(2, '0');
          const name = document.createElement('span');
          name.className = 'market-stock-name';
          const displayName = tradingValueDisplayName(item);
          const sourceName = Array.isArray(item.source_names)
            ? item.source_names.filter(Boolean).join(' / ')
            : String(item.name || displayName);
          name.textContent = displayName;
          name.title = sourceName;
          const issue = document.createElement('span');
          issue.dataset.stockIssue = 'true';
          issue.className = 'market-stock-issue';
          content.append(name, issue);
          const markItem = item.display_ticker
            ? { ...item, symbol: item.display_ticker, identity_status: 'verified', mark_ticker: item.display_ticker }
            : item.identity_status ? item
              // Kiwoom ranking symbol is the listed ticker itself.
              : { ...item, identity_status: 'verified', mark_ticker: item.symbol };
          button.append(rank, stockMark(markItem), content);
          list.appendChild(button);
        });
        applyChangeSort();
        void loadIndustryLabels();
        applyAiHeadlines();
        paintLiveQuotes();
        syncQqqSocket();
      } catch (error) {
        console.warn('TOP20 request failed:', error);
        rankingFailureCount += 1;
        nextRankingReadAt = Date.now() + Math.min(300000, 15000 * 2 ** (rankingFailureCount - 1));
        // Keep the sidebar free of transient loading/error copy.
      } finally {
        window.clearTimeout(timeout);
        rankingRequestInFlight = false;
      }
    };

    // Share one DigitalOcean socket between QQQ, the visible ranking, and the chart.
    const qqqWidgetActive = () => window.GaemiGTPWidgetDock?.isActive?.('qqq') === true;
    const marketEtfWidgetActive = () => ['spy', 'dia'].some(id => window.GaemiGTPWidgetDock?.isActive?.(id) === true);
    const nightFuturesWidgetActive = () => window.GaemiGTPWidgetDock?.isActive?.('night-futures') === true;
    const quoteConsumersActive = () =>
      window.GaemiGTPWidgetDock?.isInlineChartActive?.() === true;
    let qqqSocket = null;
    let qqqSocketGeneration = 0;
    let qqqReconnectTimer = null;
    let qqqReconnectDelay = 1000;
    const qqqSocketWanted = () =>
      document.visibilityState === 'visible'
      && (qqqWidgetActive() || marketEtfWidgetActive() || nightFuturesWidgetActive() || industryViewActive() || quoteConsumersActive());
    const dispatchQqqQuote = (quote) => {
      if (quote?.symbol === 'QQQ') marketQqqQuote = quote;
      // Keep the last valid QQQ reference session until the server publishes
      // the next session baseline; elapsed time alone must not clear it.
      window.dispatchEvent(new CustomEvent('gaemi:qqq-quote', {
        detail: { quote: marketQqqQuote || null }
      }));
    };
    const stopQqqSocket = () => {
      qqqSocketGeneration += 1;
      if (qqqReconnectTimer !== null) {
        window.clearTimeout(qqqReconnectTimer);
        qqqReconnectTimer = null;
      }
      const socket = qqqSocket;
      qqqSocket = null;
      if (socket && socket.readyState < window.WebSocket.CLOSING) {
        try { socket.close(1000, 'QQQ widget inactive'); } catch (_) {}
      }
      dispatchQqqQuote(null);
      publishLiveQuotes([]);
      publishIndustryQuotes([]);
      publishMarketEtfQuotes([]);
      if (nightFuturesWidgetActive()) {
        window.dispatchEvent(new CustomEvent('gaemi:night-futures-quote', {
          detail: { connected: false, status: 'disconnected' }
        }));
      }
    };
    const scheduleQqqReconnect = (generation) => {
      if (!qqqSocketWanted() || generation !== qqqSocketGeneration || qqqReconnectTimer !== null) return;
      const delay = qqqReconnectDelay;
      qqqReconnectDelay = Math.min(30000, qqqReconnectDelay * 2);
      qqqReconnectTimer = window.setTimeout(() => {
        qqqReconnectTimer = null;
        if (generation === qqqSocketGeneration) openQqqSocket();
      }, delay);
    };
    const openQqqSocket = () => {
      if (!qqqSocketWanted() || !window.WebSocket) return;
      if (qqqSocket && qqqSocket.readyState < window.WebSocket.CLOSING) return;
      const generation = ++qqqSocketGeneration;
      let socket;
      try {
        socket = new window.WebSocket(window.location.origin.replace(/^http/, 'ws') + '/ws/us-live-quotes');
      } catch (_) {
        scheduleQqqReconnect(generation);
        return;
      }
      qqqSocket = socket;
      socket.onopen = () => {
        if (generation !== qqqSocketGeneration || !qqqSocketWanted()) {
          try { socket.close(1000, 'QQQ widget inactive'); } catch (_) {}
          return;
        }
        qqqReconnectDelay = 1000;
      };
      socket.onmessage = (event) => {
        if (generation !== qqqSocketGeneration) return;
        try {
          const message = JSON.parse(event.data);
          if (message?.type === 'quote') dispatchQqqQuote(message.quote || null);
          if (message?.type === 'quotes' && Array.isArray(message.items)) publishLiveQuotes(message.items);
          if (message?.type === 'industry-quotes' && Array.isArray(message.items)) publishIndustryQuotes(message.items);
          if (message?.type === 'market-etf-quotes' && Array.isArray(message.items)) publishMarketEtfQuotes(message.items);
          if (message?.type === 'night-futures-quote') {
            window.dispatchEvent(new CustomEvent('gaemi:night-futures-quote', {
              detail: message.quote || { connected: false, status: 'disconnected' }
            }));
          }
        } catch (_) {
          // Ignore malformed frames; the next valid quote will refresh the card.
        }
      };
      socket.onerror = () => {
        try { socket.close(); } catch (_) {}
      };
      socket.onclose = () => {
        if (qqqSocket === socket) qqqSocket = null;
        if (generation !== qqqSocketGeneration) return;
        // A socket interruption is not a zero-price event. Keep the last
        // verified values on screen while the reconnect loop restores the feed.
        dispatchQqqQuote(null);
        if (nightFuturesWidgetActive()) {
          window.dispatchEvent(new CustomEvent('gaemi:night-futures-quote', {
            detail: { connected: false, status: 'disconnected' }
          }));
        }
        scheduleQqqReconnect(generation);
      };
    };
    const syncQqqSocket = () => {
      if (qqqSocketWanted()) {
        if (!qqqSocket && qqqReconnectTimer === null) openQqqSocket();
      } else if (qqqSocket || qqqReconnectTimer !== null) {
        stopQqqSocket();
      }
    };
    window.setTimeout(syncQqqSocket, 50);
    let liveQuotes = [];
    const freshQuote = (quote, now) => quote && quote.stale === false
      && typeof quote.symbol === 'string' && Number.isFinite(quote.price) && quote.price > 0
      && Number.isFinite(quote.received_at_ms) && quote.received_at_ms <= now + 5000
      && (quote.market_session === 'after_hours_close'
        ? isAfterHoursClose(quote, now) : true);
    const paintLiveQuotes = () => {
      if (!rankingVisible()) return;
      const now = Date.now();
      const bySymbol = new Map([...list.querySelectorAll(':scope > button[data-original-index]')]
        .map((button) => [button.dataset.stockSymbol, button]));
      let updated = 0;
      liveQuotes.forEach((quote) => {
        if (!freshQuote(quote, now)) return;
        const button = bySymbol.get(String(quote.symbol || ''));
        if (!button) return;
        const price = button.querySelector('[data-market-price]');
        if (price) price.textContent = '$' + quote.price.toLocaleString('en-US', { maximumFractionDigits: 2 });
        button.dataset.currentPrice = String(quote.price);
        if (typeof quote.change_pct === 'number' && Number.isFinite(quote.change_pct)) {
          const change = button.querySelector('[data-market-change]');
          if (change) {
            change.textContent = (quote.change_pct > 0 ? '+' : '') + quote.change_pct.toFixed(2) + '%';
            change.className = 'market-stock-change' +
              (quote.change_pct > 0 ? ' text-rose-500' : quote.change_pct < 0
                ? ' text-sky-500' : ' text-[#64748b] dark:text-[#a1a1aa]');
          }
          button.dataset.changePct = String(quote.change_pct);
          button.dataset.currentChangePct = String(quote.change_pct);
          if (quote.reference_close_date) button.dataset.referenceCloseDate = quote.reference_close_date;
        } else if (button.dataset.referenceCloseDate && marketQqqQuote?.reference_close_date
                   && button.dataset.referenceCloseDate !== marketQqqQuote.reference_close_date) {
          // Only clear a rate when the reference closing session really changed.
          const change = button.querySelector('[data-market-change]');
          if (change) change.textContent = '—';
          button.dataset.changePct = '-Infinity';
          button.dataset.currentChangePct = '';
          button.dataset.referenceCloseDate = '';
        }
        updated++;
      });
      if (updated && changeSorted && !draggedRow) applyChangeSort();
    };
    const publishLiveQuotes = items => {
      const now = Date.now();
      liveQuotes = items.filter(quote => freshQuote(quote, now));
      window.dispatchEvent(new CustomEvent('gaemi:us-live-quotes', {
        detail: { items: liveQuotes }
      }));
      paintLiveQuotes();
    };
    const publishIndustryQuotes = items => {
      const now = Date.now();
      industryLiveQuotes = items.filter(quote => freshQuote(quote, now));
      rememberIndustryEtfQuotes(items, 'websocket');
      // A confirmed close-based percentage is still useful when an individual
      // stock has not traded again in the past 25 seconds.
      items.forEach(quote => {
        if (industryEtfSymbols.has(industrySymbol(quote?.symbol))) return;
        if (Number.isFinite(quote?.change_pct) && quote.reference_close_date
            && Number.isFinite(quote.received_at_ms)
            && quote.received_at_ms <= now + 5000) {
          industryLastVerifiedQuotes.set(industrySymbol(quote.symbol), quote);
        }
      });
      if (industryViewActive() && industryMapData) {
        renderIndustryMap(industryMapData);
        void refreshIndustryEtfRates();
      }
    };
    const publishMarketEtfQuotes = items => {
      const now = Date.now();
      window.dispatchEvent(new CustomEvent('gaemi:market-etf-quotes', {
        detail: { items: items.filter(quote => freshQuote(quote, now) &&
          (quote.symbol === 'SPY' || quote.symbol === 'DIA')) }
      }));
    };

    // Also refresh when the user returns to this tab after it was backgrounded.
    // Keep background reads off to avoid unnecessary database usage.
    const refreshOnReturn = () => {
      syncQqqSocket();
      if (document.visibilityState !== 'visible') return;
      void showUsRanking();
      paintLiveQuotes();
    };
    window.addEventListener('gaemi:qqq-placement', syncQqqSocket);
    window.addEventListener('gaemi:market-widget-placement', syncQqqSocket);
    window.addEventListener('gaemi:widget-change', syncQqqSocket);
    document.addEventListener('visibilitychange', refreshOnReturn);
    window.addEventListener('focus', refreshOnReturn);

    // Only refresh the analyzed stock's existing DB-backed issue title.
    // Never recollect news, rerank stocks, or replace the displayed list.
    const refreshAnalyzedIssue = async (event) => {
      const detail = event.detail || {};
      const name = String(detail.name || '').trim();
      if (!name || tab !== 'value') return;
      if (market === 'us') { applyAiHeadlines(); return; }
      if (detail.market && detail.market !== market) return;
      const button = [...list.querySelectorAll(':scope > button[data-original-index]')]
        .find((row) => row.dataset.stockName === name &&
          (!detail.symbol || row.dataset.stockSymbol === String(detail.symbol)));
      if (!button) return;
      const currentRequestId = rankingRequestId;
      try {
        const response = await fetch(backendUrl + '/market/issue-headlines', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ market, items: [{ name, symbol: button.dataset.stockSymbol }] })
        });
        if (!response.ok) return;
        const data = await response.json();
        if (currentRequestId !== rankingRequestId || !list.contains(button)) return;
        const updated = data.ok === true && Array.isArray(data.items) ? data.items[0] : null;
        if (!updated || updated.name !== name || updated.symbol !== button.dataset.stockSymbol) return;
        const issue = button.querySelector('[data-stock-issue]');
        if (issue) issue.textContent = sidebarIssueTitle(updated.headline);
      } catch (_) {
        // Keep the previous headline on transient read failures.
      }
    };
    window.addEventListener('gaemi:analysis-issues-ready', (event) => {
      void refreshAnalyzedIssue(event);
    });

    sidebar.dataset.marketControlsBound = 'true';
    // Old callers asked for a tab; the sidebar has none now.
    const selectTab = () => false;
    window.GaemiGTPMarketSidebar.refreshLiveQuotes = refreshOnReturn;
    window.GaemiGTPMarketSidebar.syncIndustryLayout = syncIndustryTabLayout;
    window.GaemiGTPMarketSidebar.selectTab = selectTab;
    window.GaemiGTPMarketSidebar.selectIndustryTab = () => selectTab('industry');
    window.GaemiGTPMarketSidebar.refreshRanking = () => refreshWidgets();
    // A widget added, removed or moved: show the industry map and ranking right away.
    const refreshWidgets = () => {
      syncIndustryTabLayout();
      syncQqqSocket();
      if (industryViewActive()) {
        void loadIndustryMap(requestId);
        void refreshIndustryEtfRates();
      }
      void showUsRanking();
    };
    window.addEventListener('gaemi:widget-placement', refreshWidgets);
    window.addEventListener('gaemi:widget-change', refreshWidgets);
    syncIndustryTabLayout();
    // Closed panels and background tabs consume no ranking or quote reads.
    void showUsRanking();
    if (industryViewActive()) void loadIndustryMap(requestId);
    window.setInterval(() => {
      if (document.visibilityState !== 'visible') return;
      syncQqqSocket();
      if (industryViewActive()) {
        void loadIndustryMap(requestId);
        void refreshIndustryEtfRates();
      }
      if (draggedRow) return;
      void showUsRanking();
    }, 3000);
  }

  document.addEventListener('DOMContentLoaded', bindMarketControls);

  window.toggleLeftSidebar = toggle;
  window.GaemiGTPMarketSidebar = { toggle, bindMarketControls };
}());
