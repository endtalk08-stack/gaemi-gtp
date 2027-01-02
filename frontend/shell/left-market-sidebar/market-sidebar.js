/* Left Market Sidebar — US-only rankings and shell controls. */
(function () {
  'use strict';

  let industryMapNewsResizeBound = false;
  let industryMapNewsResizeObserver = null;
  let industryTreemapResizeObserver = null;
  let industryTreemapSizeKey = '';
  let mobileSemiconductorExpanded = false;
  const INDUSTRY_BROADCAST_HEIGHT_KEY = 'gaemiGTP_broadcast_industry_height_v1';
  let requestedIndustryHeight = 0;
  try { requestedIndustryHeight = Number(window.localStorage.getItem(INDUSTRY_BROADCAST_HEIGHT_KEY)) || 0; } catch (_) {}
  const MOBILE_SEMICONDUCTOR_TILES = 4;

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

  // News (관련 종목, headlines, broadcast caption) uses the same short names.
  function tradingValueShortName(symbol) {
    const ticker = canonicalCompanyTicker(String(symbol || '').trim().replace(/^\$/, ''));
    if (!ticker) return '';
    return TRADING_VALUE_DISPLAY_NAMES[ticker]
      || TRADING_VALUE_DISPLAY_NAMES[ticker.replace('.', '')] || '';
  }
  window.GaemiGTPTradingValueNames = Object.freeze({ nameFor: tradingValueShortName });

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
    const industryMapElement = document.getElementById('marketIndustryMap') || sidebar.querySelector('#marketIndustryMap');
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
      if(industryMapElement?.parentElement?.classList.contains('industry-sector-domestic')){
        syncDomesticIndustryHeight(industryMapElement);
        bindIndustryTreemapResize(industryMapElement);
      }
    };
    // The ranking reads only while the 거래대금 widget is on screen and open.
    const rankingVisible = () => document.visibilityState === 'visible'
      && Boolean(list?.isConnected) && !list.hidden
      && (typeof list.getClientRects !== 'function' || list.getClientRects().length > 0);
    const industryViewActive = () => document.visibilityState === 'visible'
      && Boolean(industryMapElement?.isConnected && !industryMapElement.inert
        && industryMapElement.getAttribute?.('aria-hidden') !== 'true'
        && industryMapElement.getClientRects().length);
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
    let industryMapFetchedAt = 0;
    let industryMapVerifiedAt = 0;
    const INDUSTRY_CACHE_KEY='gaemiGTP_us_heatmap_last_verified_cap30_v2';
    const INDUSTRY_CACHE_MAX_AGE=72*60*60*1000;
    let industryMapFromCache=false;
    let lastIndustryQuoteSignature='';
    const registeredSectorKeys=['information_technology','communication_services','consumer_discretionary','finance','healthcare','industrials','consumer_staples','energy','materials','utilities','real_estate'];
    const registeredSectorNames=['정보기술','커뮤니케이션','경기소비재','금융','헬스케어','산업재','필수소비재','에너지','기초소재','유틸리티','부동산'];
    const excludedMapSymbols = new Set(["RTX","CAT","LIN","WELL","NEE","COP","SCCO","PLD","NEM","SO","EQIX","DUK"]);
    const registeredMapCounts = [3,3,3,3,3,1,3,2,0,0,0];
    const registeredRows=data=>{
      if(data?.broad_sector_version!=='registered-11-sector-v2'||!Array.isArray(data.broad_sectors)||data.broad_sectors.length!==11)return null;
      const seen=new Set(),rows=[];
      for(let i=0;i<11;i++){
        const row=data.broad_sectors[i];
        if(row?.key!==registeredSectorKeys[i]||row.name!==registeredSectorNames[i]||!Array.isArray(row.stocks))return null;
        const stocks=row.stocks.filter(stock=>!excludedMapSymbols.has(canonicalMarkTicker(stock?.symbol)));
        if(stocks.length!==registeredMapCounts[i])return null;
        for(const stock of stocks){
          if(typeof stock?.symbol!=='string'||!stock.name||seen.has(stock.symbol)||!Number.isFinite(stock.market_cap_usd)||stock.market_cap_usd<=0 )return null;
          seen.add(stock.symbol);
        }
        if(stocks.length)rows.push({sector:{key:row.key,name:row.name,hideChange:false},stocks});
      }
      return rows;
    };
    const cap30DisplayRows=data=>{
      if(data?.presentation_version!=='us-cap30-presentation-v1'||!Array.isArray(data.presentation_groups)||data.presentation_groups.length!==10)return null;
      const keys={software:'information_technology',semiconductors:'theme_semiconductors',communication:'communication_services',bitcoin_related:'theme_bitcoin',healthcare:'healthcare',energy:'energy',finance:'finance',consumer_staples:'consumer_staples',industrials:'industrials',consumer_discretionary:'consumer_discretionary'};
      const seen=new Set(),ranks=new Set(),groups=new Map();
      for(const g of data.presentation_groups){if(!keys[g?.key]||groups.has(keys[g.key])||!Array.isArray(g.stocks)||!g.stocks.length)return null;
        const stocks=[];for(const row of g.stocks){const symbol=canonicalMarkTicker(row?.symbol);if(!symbol||seen.has(symbol)||excludedMapSymbols.has(symbol)||symbol==='HOOD'||!row?.name||!Number.isFinite(row.market_cap_usd)||row.market_cap_usd<=0)return null;
          seen.add(symbol);if(g.key!=='bitcoin_related'){if(!Number.isInteger(row.rank)||row.rank<1||row.rank>30||ranks.has(row.rank))return null;ranks.add(row.rank);}stocks.push(row);}
        if(g.key==='bitcoin_related'&&(stocks.length!==3||!['MSTR','COIN','IREN'].every(x=>stocks.some(s=>s.symbol===x))))return null;
        groups.set(keys[g.key],{sector:{key:keys[g.key],name:g.key==='bitcoin_related'?'비트코인':g.name,hideChange:g.key==='bitcoin_related'||g.key==='semiconductors'},stocks});
      }
      if(ranks.size!==30||seen.size!==33||groups.size!==10)return null;
      const order=['information_technology','theme_semiconductors','communication_services','consumer_discretionary','finance','consumer_staples','energy','healthcare','theme_bitcoin','industrials'];
      return order.map(k=>groups.get(k));
    };
    const verifiedHeatmap = data => {
      if(data?.presentation_version==='us-cap30-presentation-v1')return Boolean(cap30DisplayRows(data)?.every(row=>row.stocks.every(stock=>Number.isFinite(stock.change_pct))));
      if (data?.ok !== true || !Array.isArray(data.items)) return false;
      const symbols=new Set(data.items.flatMap(row=>[...(row?.stocks||[]),...(row?.featured_stocks||[])])
        .filter(stock=>typeof stock?.symbol==='string' && Number.isFinite(stock.market_cap_usd) && stock.market_cap_usd>0 && Number.isFinite(stock.change_pct))
        .map(stock=>canonicalCompanyTicker(stock.symbol)));
      return symbols.size>=40;
    };
    try {
      const saved=JSON.parse(localStorage.getItem(INDUSTRY_CACHE_KEY)||'null');
      if (saved && Number.isFinite(saved.savedAt) && Date.now()>=saved.savedAt && Date.now()-saved.savedAt<=INDUSTRY_CACHE_MAX_AGE && verifiedHeatmap(saved.data)) {
        industryMapData=saved.data;industryMapFetchedAt=saved.savedAt;industryMapVerifiedAt=saved.savedAt;industryMapFromCache=true;
      }
    } catch (_) {}
    let industryMapPromise = null;
    let industryWarmupRetryScheduled = false;
    let industryLiveQuotes = [];
    let industryRestQuotes = [];
    const industryLastVerifiedQuotes = new Map();
    const industryEtfSymbols = new Set([
      'XLK', 'XLV', 'XLF', 'XLY', 'XLC', 'XLI', 'XLP',
      'XLE', 'XLU', 'XLRE', 'XLB', 'SOXX', 'XBI', 'IBIT',
      'IGV', 'CIBR', 'IYZ', 'FDN', 'UFO', 'XRT', 'DRIV', 'AWAY', 'VOLT'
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
      // The US board's center shows names only. Its side ETF rankings use
      // their existing separate shared route, so skip this center-only poll.
      if (industryMapElement?.parentElement?.classList?.contains('industry-sector-us-board')) return;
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
        const proxyItems = Array.isArray(data?.proxy_items) ? data.proxy_items : [];
        const etfItems = [...(Array.isArray(data?.items) ? data.items : []), ...proxyItems]
          .filter((quote) => industryEtfSymbols.has(industrySymbol(quote?.symbol)));
        if (data?.ok !== true || !etfItems.length) throw new Error('invalid_industry_etf_rates');
        // Partial responses update only valid ETFs. Keep the last rate for absent ETFs.
        if (!industryViewActive()) return;
        rememberIndustryEtfQuotes(etfItems, 'rest');
        industryRestQuotes = etfItems;
        if (industryMapData) {
          industryMapData = { ...industryMapData, etf_quotes: etfItems, proxy_etf_quotes: [] };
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

    // The one-line note under each sector heading (earnings today, else the sector's own
    // hourly keyword) was removed on 2026-12-15 at the owner's request, together with the
    // hourly sector news. Bring it back from git history (PR 752/754/758) if wanted later.

    // Reuse the exact shared AI-news snapshot already consumed by TOP20.
    const applyIndustryMapAiNews = (list) => {
      const loader = window.GaemiGTPUsNewsAi;
      if (!loader || !list) return;
      // The market-cap treemap has no room for a keyword line (owner 2026-12-16).
      if (list.classList?.contains?.('industry-map-treemap')) return;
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

    // Market-cap treemap (owner 2026-12-16): sector blocks sized by the sum of their
    // stocks' Kiwoom market caps, a header strip per sector, stocks squarified inside.
    // The layout depends only on the caps (fixed for the day) and the map size, so a
    // quote only changes text and colour; the tiles do not move.
    const TREEMAP_MIN_WIDTH = 700;
    const TREEMAP_ASPECT = 662 / 1156;
    const TREEMAP_HEAD = 20;
    const TREEMAP_SECTOR_FLOOR = 0.025;
    const TREEMAP_MIN_CAPS = 40;
    const squarify = (items, x, y, w, h) => {
      const total = items.reduce((sum, item) => sum + item.value, 0);
      if (!(total > 0) || !(w > 0) || !(h > 0)) return [];
      const scale = (w * h) / total;
      let rest = items.map(item => ({ item, area: item.value * scale }));
      const out = [];
      while (rest.length) {
        const side = Math.min(w, h);
        const worst = (row) => {
          const sum = row.reduce((a, n) => a + n.area, 0);
          const max = Math.max(...row.map(n => n.area));
          const min = Math.min(...row.map(n => n.area));
          return Math.max((side * side * max) / (sum * sum), (sum * sum) / (side * side * min));
        };
        const row = [rest[0]];
        let next = 1;
        while (next < rest.length && worst([...row, rest[next]]) <= worst(row)) {
          row.push(rest[next]);
          next += 1;
        }
        const sum = row.reduce((a, n) => a + n.area, 0);
        if (w >= h) {
          const colW = sum / h;
          let cy = y;
          row.forEach(n => { const nh = n.area / colW; out.push({ item: n.item, x, y: cy, w: colW, h: nh }); cy += nh; });
          x += colW; w -= colW;
        } else {
          const rowH = sum / w;
          let cx = x;
          row.forEach(n => { const nw = n.area / rowH; out.push({ item: n.item, x: cx, y, w: nw, h: rowH }); cx += nw; });
          y += rowH; h -= rowH;
        }
        rest = rest.slice(next);
      }
      return out;
    };
    const treemapTextEm = (text) => [...String(text)].reduce((sum, ch) => {
      if (/[\u1100-\u11FF\u3130-\u318F\uAC00-\uD7AF\u3000-\u9FFF]/.test(ch)) return sum + 1;
      if (ch === ' ') return sum + 0.3;
      if (/[A-Z0-9%+\-.]/.test(ch)) return sum + 0.64;
      return sum + 0.56;
    }, 0) * 1.04;
    const treemapLabelLayout = (name, change, w, h, compact = false) => {
      const horizontal = w - (compact ? 4 : 8);
      const byHeight = (h - (compact ? 4 : 6)) / (compact ? 1.90 : 2.15);
      const byName = horizontal / Math.max(1, treemapTextEm(name));
      const byChange = change ? horizontal / (treemapTextEm(change) * 0.85) : Infinity;
      const fullSize = Math.floor(Math.min(40, byHeight, byName, byChange));
      // Owner 2026-12-16: a cell that cannot fit an 11px name and change shows
      // its colour only; tiny squeezed labels look worse than none.
      if (fullSize >= 11) return { mode: 'full', size: fullSize };
      return { mode: 'none', size: 0 };
    };
    // Owner 2026-12-16: squarify lays out the left and right sector columns on their
    // own, so their horizontal boundaries can miss each other by a few px. Snap
    // boundaries closer than 3% of the map height into one line. Two boundaries of
    // the same block are never merged, so no block collapses.
    const TREEMAP_SEAM_SNAP = 0.03;
    const alignTreemapSeams = (boxes, height) => {
      const eps = 0.01;
      const tol = height * TREEMAP_SEAM_SNAP;
      const edges = [];
      boxes.forEach(box => {
        [box.y, box.y + box.h].forEach(value => {
          if (value > eps && value < height - eps
            && !edges.some(edge => Math.abs(edge.value - value) < eps)) edges.push({ value, weight: 0 });
        });
      });
      boxes.forEach(box => edges.forEach(edge => {
        if (Math.abs(edge.value - box.y) < eps || Math.abs(edge.value - box.y - box.h) < eps) edge.weight += box.w;
      }));
      edges.sort((a, b) => a.value - b.value);
      const spans = (low, high) => boxes.some(box =>
        box.y >= low - eps && box.y + box.h <= high + eps);
      const snapTo = new Map();
      let group = [];
      const flush = () => {
        if (group.length > 1) {
          const total = group.reduce((sum, edge) => sum + edge.weight, 0);
          const target = group.reduce((sum, edge) => sum + edge.value * edge.weight, 0) / total;
          group.forEach(edge => snapTo.set(edge, target));
        }
        group = [];
      };
      edges.forEach(edge => {
        if (group.length && (edge.value - group[0].value > tol || spans(group[0].value, edge.value))) flush();
        group.push(edge);
      });
      flush();
      const snap = value => {
        for (const [edge, target] of snapTo) if (Math.abs(edge.value - value) < eps) return target;
        return value;
      };
      return boxes.map(box => {
        const top = snap(box.y);
        const bottom = snap(box.y + box.h);
        return { ...box, y: top, h: bottom - top };
      });
    };
    const placeTreemapBox = (element, left, top, width, height) => {
      element.style.setProperty('left', left + 'px', 'important');
      element.style.setProperty('top', top + 'px', 'important');
      element.style.setProperty('width', Math.max(0, width) + 'px', 'important');
      element.style.setProperty('height', Math.max(0, height) + 'px', 'important');
    };
    const broadcastTreemapPane = (list) => {
      const broadcasting = window.GaemiGTPPageMode
        ? window.GaemiGTPPageMode === 'broadcast'
        : /^\/broadcast(?:\.html)?\/?$/.test(window.location?.pathname || '');
      return broadcasting && list.closest?.('#centralWidgetDockBody')
        ? list.closest?.('#mainContent') : null;
    };
    let industryTreemapHasData = false;
    const isSoloBroadcastTreemap = (list, pane) => {
      const dockBody = list.closest?.('#centralWidgetDockBody');
      const sidebarsOpen = ['left-home-open', 'left-market-open', 'left-context-open', 'left-plugin-open', 'right-panel-open']
        .some(name => document.body?.classList.contains(name));
      return Boolean(window.innerWidth >= 1024 && (industryTreemapHasData || list.parentElement?.classList?.contains('industry-sector-domestic')) &&
        !list.parentElement?.classList?.contains('industry-sector-folded') &&
        pane?.classList?.contains('is-news-view') &&
        dockBody?.children?.length === 1 && dockBody.children[0].dataset?.centralWidgetId === 'industry' &&
        !sidebarsOpen);
    };
    // Phone broadcast only: four vertical bands using the same existing sector
    // memberships and the same market-cap weighted stock tile renderer.
    const useMobileUsBands = (list) => (window.innerWidth <= 767 || list.clientWidth<TREEMAP_MIN_WIDTH) &&
      window.GaemiGTPPageMode === 'broadcast' &&
      list.parentElement?.classList?.contains('industry-sector-us-standard') &&
      Boolean(broadcastTreemapPane(list)||list.closest?.("#leftMarketSidebar")||list.closest?.("#leftSidebarHome")||list.closest?.("#rightSidebar"));
    const mobileUsBandLayout = (width,registered=false,populated=null) => {
      if(registered){
        const blocks=[registeredSectorKeys.slice(0,1),registeredSectorKeys.slice(1,3),registeredSectorKeys.slice(3,6),[...registeredSectorKeys.slice(6),...(populated?.has("theme_bitcoin")?["theme_bitcoin"]:[])]];
        const groups=[];let y=0;
        for(let band=0;band<blocks.length;band++){
          const keys=populated?blocks[band].filter(key=>populated.has(key)):blocks[band];
          if(!keys.length)continue;
          const columns=Math.min(keys.length,width<430?2:3),h=Math.max(210,Math.round(width*.52));
          for(let i=0;i<keys.length;i++){const columnsInRow=Math.min(columns,keys.length-Math.floor(i/columns)*columns);groups.push([keys[i],(i%columns)*width/columnsInRow,y+Math.floor(i/columns)*h,width/columnsInRow,h,band+1]);}
          y+=h*Math.ceil(keys.length/columns);
        }
        return {height:y,groups};
      }
      const first = Math.max(230, Math.round(width * .56));
      const second = Math.max(260, Math.round(width * .61));
      const third = Math.max(230, Math.round(width * .54));
      const lower = Math.max(240, Math.round(width * .56));
      const top3 = first + second, top4 = top3 + third;
      const lowerKeys = ['finance', 'consumer_staples', 'energy', 'healthcare', 'theme_bitcoin', 'industrials'];
      // A narrow phone must not squeeze three multi-stock groups into 125px
      // columns. Keep band four as one cluster, wrapping at two groups per row.
      const columns = width < 430 ? 2 : 3;
      const groups = [
        ['information_technology', 0, 0, width, first, 1],
        ['theme_semiconductors', 0, first, width, second, 2],
        ['communication_services', 0, top3, width * .53, third, 3],
        ['consumer_discretionary', width * .53, top3, width * .47, third, 3],
        ...lowerKeys.map((key,index)=>[key, (index % columns) * width / columns,
          top4 + Math.floor(index / columns) * lower, width / columns, lower, 4])
      ];
      return { height: top4 + lower * Math.ceil(lowerKeys.length / columns), groups };
    };
    const industryTreemapSize = (list) => {
      const pane = broadcastTreemapPane(list);
      const main = document.getElementById('mainContent') || pane;
      const solo = isSoloBroadcastTreemap(list, pane);
      // Never take over the workspace. F11 remains a browser-controlled
      // choice; keep the normal header, dock, and sidebar controls available.
      main?.classList?.toggle('gaemi-industry-fullscreen', false);
      const domestic=list.parentElement?.classList?.contains('industry-sector-domestic');
      const width = Math.round((domestic?list.parentElement.clientWidth:list.clientWidth) || 0);
      if(!domestic && width>0 && list.dataset?.registeredSectorVersion==='registered-11-sector-v2' && (width<TREEMAP_MIN_WIDTH || useMobileUsBands(list))){
        main?.classList?.toggle('gaemi-industry-windowed-fill',false);
        const keys=new Set(registeredSectorKeys.filter((key,i)=>registeredMapCounts[i]>0));
        if(list.dataset.registeredBitcoinCaps==="true")keys.add("theme_bitcoin");
        return {width,height:mobileUsBandLayout(width,true,keys).height};
      }
      if(domestic && width>0 && width<TREEMAP_MIN_WIDTH){
        main?.classList?.toggle('gaemi-industry-windowed-fill',false);
        const viewport=Math.min(window.innerHeight||0,window.visualViewport?.height||Infinity);
        const box=pane?.getBoundingClientRect?.(),top=list.parentElement.getBoundingClientRect?.().top+32;
        const fit=Number.isFinite(top)&&Number.isFinite(box?.bottom)?Math.floor(Math.min(viewport,box.bottom)-Math.max(top,box.top||0))-10:0;
        return {width,height:Math.max(840,Math.round(width*2.08),fit)};
      }
      // In the optional broadcast board the market strip and the two map
      // halves share the same exact row size as the three side groups.
      if(pane && width>0 && list.parentElement?.classList?.contains('industry-sector-us-board')){
        const host=list.parentElement, v=Math.min(window.innerHeight||0,window.visualViewport?.height||Infinity);
        const hb=host.getBoundingClientRect(),pb=pane.getBoundingClientRect();
        const available=Math.floor(Math.min(v,pb.bottom)-Math.max(hb.top,pb.top||0)-32);
        const rows=host.classList.contains('industry-sector-us-board-separate')?2:3;
        // The broadcast layout is the same map even in a narrow viewport.
        // Keep the three bands, allowing vertical scrolling on very short screens.
        const room=Math.max(100,available/rows);
        const manual=window.innerWidth>=1024&&requestedIndustryHeight>0?Math.max(120,requestedIndustryHeight/2):Infinity;
        const row=Math.floor(Math.min(room,manual));
        host.style.setProperty('--us-board-row-height',row+'px');
        return {width,height:row*2};
      }
      if (width > 0 && useMobileUsBands(list)) {
        main?.classList?.toggle('gaemi-industry-windowed-fill', false);
        const {height}=mobileUsBandLayout(width,false);
        return {width,height};
      }
      const compactBroadcast=window.GaemiGTPPageMode==='broadcast' && width>0 && width<TREEMAP_MIN_WIDTH;
      const capLayout=window.GaemiGTPRegisteredSectorLayout;
      const canonical=domestic;
      const normalHeight = canonical&&width<TREEMAP_MIN_WIDTH&&capLayout?Math.max(580,capLayout.compactHeight(width)):compactBroadcast ? Math.max(domestic?540:340,Math.round(width*TREEMAP_ASPECT)) : Math.round(width * TREEMAP_ASPECT);
      const viewport = Math.min(window.innerHeight || 0, window.visualViewport?.height || Infinity);
      const leftRecording=window.innerWidth>=1024 && document.body?.classList.contains('left-home-maximized') &&
        list.closest?.('#leftSidebarHome');
      if(leftRecording && width>=TREEMAP_MIN_WIDTH && viewport>0) {
        const top=list.getBoundingClientRect?.().top;
        if(Number.isFinite(top) && viewport-top>=180)
          return {width,height:Math.max(180,Math.floor(viewport-top)-12)};
      }
      const paneBox = pane?.getBoundingClientRect?.();
      const top = domestic ? list.parentElement.getBoundingClientRect?.().top + 32 : list.getBoundingClientRect?.().top;
      const hasBounds = viewport > 0 && Number.isFinite(top) && Number.isFinite(paneBox?.bottom);
      const available = hasBounds
        ? Math.floor(Math.min(viewport, paneBox.bottom) - Math.max(top, paneBox.top || 0)) : 0;
      // A narrow recording window should use its remaining vertical space, not
      // the old width-derived 340/540px floors. Keep layouts with widgets below
      // the map scrollable; never force the user's other widgets out of view.
      const narrowDock = list.closest?.('#centralWidgetDockBody');
      const narrowCard = list.closest?.('[data-central-widget-id="industry"]');
      if(pane && window.innerWidth<1024 && width>0 && narrowCard &&
        narrowDock?.lastElementChild===narrowCard && available>=180) {
        return {width,height:Math.max(180,available-10)};
      }
      const windowed = solo &&
        width >= TREEMAP_MIN_WIDTH && available >= 180;
      main?.classList?.toggle('gaemi-industry-windowed-fill', windowed);
      // The normal workspace can resize even with only the sector widget.
      const manualLimit = available - 24;
      if (pane && window.innerWidth >= 1024 && requestedIndustryHeight > 0 && manualLimit >= 180) {
        return { width, height: Math.min(manualLimit, Math.max(180, requestedIndustryHeight)) };
      }
      if (windowed) return { width, height: available };
      if (!pane || width < TREEMAP_MIN_WIDTH) return { width, height: normalHeight };
      if (!hasBounds) return { width, height: normalHeight };
      const usable = available - 10;
      // Keep compact/scrollable layouts usable when the user placed other widgets above the map.
      if (usable < 180) return { width, height: normalHeight };
      // The fixed caption lives at the bottom of the broadcast, not inside this widget.
      // Leave a stable lane for its largest one-line text so the map never jumps when it rotates.
      const caption = Math.min(Math.ceil((window.innerWidth || width) * 0.11),
        Math.max(0, usable - 340));
      const roomForMap = usable - caption;
      // For the market-cards-over-map scene, use the remaining vertical area.
      // Preserve the caption lane and bottom drop space, including layouts with widgets below the map.
      const dock = list.closest?.('#centralWidgetDockBody');
      const mapCard = list.closest?.('[data-central-widget-id="industry"]');
      const marketCardsAbove = window.innerWidth >= 1024 && mapCard && dock?.lastElementChild === mapCard &&
        Array.from(dock.children).some(card => card.classList?.contains('central-widget-card--kospi'));
      return { width, height: marketCardsAbove ? roomForMap : Math.min(normalHeight, roomForMap) };
    };
    function syncDomesticIndustryHeight(list){
      const host=list.parentElement;
      if(!host?.classList.contains('industry-sector-domestic') || host.classList.contains('industry-sector-folded'))return;
      const size=industryTreemapSize(list);
      if(!size.width || size.height<180)return;
      const value=size.height+'px';
      if(host.style.getPropertyValue('--industry-kr-board-height')!==value)host.style.setProperty('--industry-kr-board-height',value);
    }
    const treemapSizeKey = ({width, height}) => width + 'x' + height;
    const bindIndustryTreemapResize = (list) => {
      if (industryTreemapResizeObserver) return;
      let scheduled = false;
      const resize = () => {
        if (scheduled) return;
        scheduled = true;
        const run = () => {
          scheduled = false;
          if(list.parentElement?.classList.contains('industry-sector-domestic')){
            syncDomesticIndustryHeight(list);
            return;
          }
          const size = industryTreemapSize(list);
          if (!size.width || treemapSizeKey(size) === industryTreemapSizeKey) return;
          if (industryMapData) renderIndustryMap(industryMapData);
        };
        if (window.requestAnimationFrame) window.requestAnimationFrame(run);
        else run();
      };
      industryTreemapResizeObserver = window.ResizeObserver ? new window.ResizeObserver(resize) : {};
      industryTreemapResizeObserver.observe?.(list);
      if(list.parentElement?.classList?.contains('industry-sector-domestic'))industryTreemapResizeObserver.observe?.(list.parentElement);
      const pane = document.getElementById('mainContent');
      if (pane) industryTreemapResizeObserver.observe?.(pane);
      window.addEventListener('resize', resize);
      window.visualViewport?.addEventListener?.('resize', resize);
      document.addEventListener('fullscreenchange', resize);
      window.addEventListener('gaemi:widget-change', resize);
      window.addEventListener('gaemi:widget-placement', resize);
      window.addEventListener('gaemi:left-panel-maximize',resize);
    };
    const renderIndustryMapFor = (data, list) => {
      const broadcastBoard = Boolean(list.parentElement?.classList?.contains('industry-sector-us-board'));
      const standardUsMap = Boolean(list.parentElement?.classList?.contains('industry-sector-us-standard'));
      const keepBroadcastMap = broadcastBoard || window.GaemiGTPPageMode==='broadcast';
      const items = Array.isArray(data?.items) ? data.items : [];
      const etfQuotes = [...(Array.isArray(data?.etf_quotes) ? data.etf_quotes : []),
        ...(Array.isArray(data?.proxy_etf_quotes) ? data.proxy_etf_quotes : [])];
      if (etfQuotes.length) {
        rememberIndustryEtfQuotes(etfQuotes, 'rest');
        industryRestQuotes = etfQuotes;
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
        ['IREN', '아이렌']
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
          ['VRT', '버티브 홀딩스']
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
      const nextRows=[];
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
      // Keep the pre-existing visible sector and theme group presentation; the 11-sector catalog is classification data only.
      const canonicalRows=null;
      delete list.dataset.registeredSectorVersion;
      const bitcoinRow=byIndustry.has("bitcoin_related")?rowsByKey.get("theme_bitcoin"):null;
      const bitcoinHasCaps=Boolean(bitcoinRow?.stocks?.length&&bitcoinRow.stocks.every(stock=>Number.isFinite(stock.market_cap_usd)&&stock.market_cap_usd>0));
      if(canonicalRows&&bitcoinHasCaps)list.dataset.registeredBitcoinCaps="true";else delete list.dataset.registeredBitcoinCaps;
      const cap30Rows=cap30DisplayRows(data);
      const orderedRows = cap30Rows || (canonicalRows ? [...canonicalRows,...(bitcoinRow?[bitcoinRow]:[])] : sectorOrder.map(key => rowsByKey.get(key)).filter(Boolean));
      // Sector labels follow the existing verified ETF feed in every supported session.
      const sectorQuoteFor = (sector) => industryQuoteFor(sectorEtfs[sector.key]);
      const sectorPctFor = (sector) => {
        if (broadcastBoard) return null;
        const etfQuote = sectorQuoteFor(sector);
        return etfQuote && Number.isFinite(etfQuote.change_pct) ? etfQuote.change_pct : null;
      };
      const makeSectorHeading = (sector, sectorPct, index) => {
        const etf = sectorEtfs[sector.key];
        const headerQuote = broadcastBoard ? null : sectorQuoteFor(sector);
        // Sector and stock tiles share the trading-value charcoal surface.
        // Direction is shown by the percentage text. Tiles do not flash when it changes (owner 2026-12-15).
        const sectorColor = mapTileColor(sectorPct, true);
        const heading = document.createElement('div');
        heading.className = 'industry-map-sector ' + sectorColor.tone
          + (sector.themeTone ? ' industry-map-sector-theme' : '');
        if (index === 0) {
          heading.dataset.widgetDragHandle = 'industry';
          heading.setAttribute('aria-label', `${sector.name} 박스를 끌어 위젯 이동`);
        }
        const label = document.createElement('span');
        label.className = 'industry-map-sector-name';
        const fullName=String(sector.name||'업종');
        const shortNames={'커뮤니케이션':'통신·미디어','경기소비재':'경기소비','필수소비재':'필수소비'};
        label.textContent = keepBroadcastMap?(shortNames[fullName]||fullName):fullName;
        label.title = fullName;
        if (broadcastBoard) {
          // Sector/stock distinction stays readable; ETF returns are already
          // displayed in the two ranked side panels with their own baseline.
          heading.append(label);
          heading.title = label.textContent;
          heading.dataset.industryQuoteMode = 'label-only';
          return heading;
        }
        const change = document.createElement('span');
        change.className = 'industry-map-sector-change';
        const sectorChangeText = formatChange(sectorPct);
        change.textContent = sectorChangeText;
        heading.append(label, change);
        heading.dataset.industryQuoteMode = 'live';
        if (etf) {
          heading.title = etf + ' 대표 ETF 등락률. 공식 업종지수 아님.'
            + (headerQuote?.no_trade ? ' 현재 세션 거래 없음(직전 정규장 종가).' : ' 실시간 시세 기준.');
        }
        if (etf) {
          const etfMark = industryTickerMark(etf);
          etfMark.classList.add('industry-map-sector-logo');
          heading.append(etfMark);
        }
        // Sector headings show ETF quotes only; asset AI tags belong on market cards.
        return heading;
      };
      const stockPctFor = (stock, live = industryQuoteFor(stock.symbol)) =>
        live ? (Number.isFinite(live.change_pct) ? live.change_pct : null)
          : stock.hideChange || closeExpired(stock) ? null : Number.isFinite(stock.change_pct) ? stock.change_pct : null;
      const makeStockTile = (stock, sector) => {
          const live = industryQuoteFor(stock.symbol);
          const pct = stockPctFor(stock, live);
          const color = mapTileColor(pct);
          const stockTile = document.createElement('button');
          stockTile.type = 'button';
          stockTile.className = 'industry-map-stock ' + color.tone
            + (stock.themeTone ? ' industry-map-stock-theme' : '');
          const sourceName = String(stock.source_name || stock.name || '');
          const displayName = cap30Rows ? stock.name : tradingValueDisplayName({
            ...stock,
            name: sourceName || stock.name
          });
          stockTile.title = sourceName + (stock.hideChange ? '' : ' ' + formatChange(pct));
          stockTile.dataset.industrySymbol = industrySymbol(stock.symbol);
          if(broadcastBoard) stockTile.dataset.industryLivePct=Number.isFinite(pct)?String(pct):'';
          const name = document.createElement('span');
          name.className = 'industry-map-stock-name';
          name.textContent = displayName;
          name.title = sourceName || displayName;
          const mark = industryTickerMark(stock.symbol);
          mark.classList.add('industry-map-stock-logo', 'market-stock-logo');
          stockTile.append(name);
          let changeText = '';
          if (stock.hideChange !== true || live) {
            const stockChange = document.createElement('span');
            stockChange.className = 'industry-map-stock-change';
            const stockChangeText = formatChange(pct);
            changeText = stockChangeText;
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
              change_pct: broadcastBoard?(stockTile.dataset.industryLivePct===''?null:Number(stockTile.dataset.industryLivePct)):pct,
              currency: 'USD',
              source: 'kiwoom'
            });
          });
          return { tile: stockTile, displayName, changeText };
      };
      const capOf = stock => {
        const cap = Number(stock?.market_cap_usd);
        return Number.isFinite(cap) && cap > 0 ? cap : 0;
      };
      // On the US broadcast board only, omit the four owner-marked unreadable
      // central tiles. Keep the shared quote roster and side ranking intact.
      const hiddenBoardStocks = new Set(['CRWD', 'APP', 'LNG', 'IREN']);
      const displayRows = orderedRows.map(row => ({...row, stocks:row.stocks.filter(stock => {
        const symbol=industrySymbol(stock.symbol);
        return !excludedMapSymbols.has(symbol) && !(row.sector.key==='bitcoin_related' && symbol==='HOOD') && !(broadcastBoard && !canonicalRows && !cap30Rows && hiddenBoardStocks.has(symbol));
      })})).filter(row=>row.stocks.length);
      if (broadcastBoard && verifiedHeatmap(data)) {
        window.GaemiGTPNewsData?.setUsMajorCompanyRoster?.(displayRows.flatMap(row=>row.stocks.map(stock=>({
          symbol:stock.symbol,name:stock.name,sector:row.sector.name,market_cap_usd:stock.market_cap_usd
        }))),industryMapVerifiedAt);
      }
      industryTreemapHasData = displayRows.reduce((n, row) => n + row.stocks.filter(capOf).length, 0) >= (cap30Rows?33:canonicalRows?21:TREEMAP_MIN_CAPS);
      const size = industryTreemapSize(list);
      if (requestedIndustryHeight && broadcastTreemapPane(list) && window.innerWidth >= 1024) {
        list.style.setProperty('--industry-domestic-height', size.height + 'px');
      } else list.style.removeProperty('--industry-domestic-height');
      const renderTreemap = () => {
        const { width, height } = size;
        // Fall back to the row layout on narrow panels and phones, or when the server
        // has not sent today's market caps yet.
        if (width <= 0 || (!canonicalRows && !keepBroadcastMap && width < TREEMAP_MIN_WIDTH) || !industryTreemapHasData) return false;
        const pendingBitcoin=canonicalRows&&!bitcoinHasCaps?displayRows.find(row=>row.sector.key==="theme_bitcoin"):null;
        const sectors = displayRows.filter(row=>row!==pendingBitcoin).map(row => ({
          ...row,
          stocks: row.stocks.filter(capOf).sort((a, b) => capOf(b) - capOf(a)),
        })).map(row => ({ ...row, total: row.stocks.reduce((sum, stock) => sum + capOf(stock), 0) }))
          .filter(row => row.total > 0);
        const grand = sectors.reduce((sum, row) => sum + row.total, 0);
        // A sector too small for its header strip is drawn at a minimum share.
        sectors.forEach(row => { row.value = cap30Rows ? Math.max(grand*TREEMAP_SECTOR_FLOOR, grand*.45*row.stocks.length/33 + row.total*.55) : Math.max(row.total, grand * TREEMAP_SECTOR_FLOOR); });
        sectors.sort((a, b) => b.value - a.value);
        list.classList.add('industry-map-treemap');
        const compactMap=(keepBroadcastMap||canonicalRows)&&width<TREEMAP_MIN_WIDTH;
        const mobileBands = canonicalRows ? width<TREEMAP_MIN_WIDTH || useMobileUsBands(list) : useMobileUsBands(list);
        list.classList.remove('registered-cap-treemap');
        list.classList.toggle('industry-map-compact-treemap',compactMap);
        list.classList.toggle('industry-map-mobile-bands',mobileBands);
        list.style.setProperty('height', (height+(pendingBitcoin?88:0)) + 'px', 'important');
        // Pack the same map as before fullscreen fitting, then compress Y only.
        // Packing against the fitted height changes which sector and company is above another.
        const board=broadcastBoard;
        const referenceHeight = mobileBands ? height : keepBroadcastMap&&width<TREEMAP_MIN_WIDTH ? Math.max(340,2*Math.round(width*TREEMAP_ASPECT/2)) : Math.round(width * TREEMAP_ASPECT);
        const scaledY = y => Math.round(y * height / referenceHeight);
        // Fixed sector blocks match the approved two halves, not a new
        // market-cap arrangement on each quote. Stock sizing remains by cap.
        const slots={information_technology:[0,0,.5,.5],communication_services:[.5,0,.304,.5],consumer_discretionary:[.804,0,.196,.5],
          theme_semiconductors:[0,.5,.5,.5],finance:[.5,.5,.157,.5],consumer_staples:[.657,.5,.178,.25],healthcare:[.657,.75,.178,.25],
          energy:[.835,.5,.165,.185],theme_bitcoin:[.835,.685,.165,.155],industrials:[.835,.84,.165,.16]};
        const registeredSlots=canonicalRows?Object.fromEntries([
          [registeredSectorKeys.slice(0,3),[.45,.30,.25]],
          [registeredSectorKeys.slice(3,7),[.28,.26,.24,.22]],
          [registeredSectorKeys.slice(7),[.25,.25,.25,.25]]
        ].flatMap(([keys,widths],i)=>keys.map((key,j)=>[key,[widths.slice(0,j).reduce((a,b)=>a+b,0),i/3,widths[j],1/3]]))):slots;
        const boxes=mobileBands ? mobileUsBandLayout(width,Boolean(canonicalRows),canonicalRows?new Set(sectors.map(row=>row.sector.key)):null).groups.flatMap(([key,x,y,w,h,band]) => {
          const item=sectors.find(row=>row.sector.key===key);
          return item ? [{item,x,y,w,h,band}] : [];
        }) : canonicalRows ? alignTreemapSeams(squarify(sectors,0,0,width,referenceHeight),referenceHeight) : board?sectors.map(item=>{const [x,y,w,h]=registeredSlots[item.sector.key];return {item,x:x*width,y:y*referenceHeight,w:w*width,h:h*referenceHeight};})
          :alignTreemapSeams(squarify(sectors,0,0,width,referenceHeight),referenceHeight);
        let fitMeasure=treemapTextEm;
        if(cap30Rows){try{const ctx=document.createElement('canvas').getContext('2d');if(ctx){ctx.font='700 100px '+(window.getComputedStyle(list).fontFamily||'sans-serif');fitMeasure=text=>ctx.measureText(String(text)).width/100;}}catch(_){}}
        boxes.forEach((box, index) => {
          const { sector, stocks: ranked } = box.item;
          const left = Math.round(box.x);
          const naturalTop = Math.round(box.y);
          const right = Math.round(box.x + box.w);
          const naturalBottom = Math.round(box.y + box.h);
          const top = scaledY(naturalTop);
          const bottom = scaledY(naturalBottom);
          // Keep the 3px gutters between sectors, but let the outermost
          // sector touch the exact map edge (no artificial right/bottom margin).
          const blockW = right - left - (right < width ? 3 : 0);
          const blockH = bottom - top - (bottom < height ? 3 : 0);
          const row = document.createElement('div');
          row.className = 'industry-map-row industry-map-treemap-sector';
          row.dataset.industrySectorKey = sector.key;
          if (mobileBands) row.dataset.industryMobileBand = String(box.band);
          placeTreemapBox(row, left, top, blockW, blockH);
          const heading = makeSectorHeading(sector, sectorPctFor(sector), index);
          const stocks = document.createElement('div');
          stocks.className = 'industry-map-stocks';
          // In the US broadcast board the heading follows the domestic
          // 12% header rule. Smaller nested sectors retain enough room for stocks.
          const head = mobileBands ? 26 : board
            ? Math.min(Math.max(width<TREEMAP_MIN_WIDTH?14:24,Math.round(blockH*.12)),Math.floor(blockH*.4))
            : height === referenceHeight ? TREEMAP_HEAD
              : Math.min(TREEMAP_HEAD, Math.max(0, Math.floor(blockH * 0.45)));
          if (head !== TREEMAP_HEAD) row.style.setProperty('--industry-treemap-head', head + 'px');
          if(board||compactMap){
            const name=heading.querySelector('.industry-map-sector-name')?.textContent||'';
            const change=heading.querySelector('.industry-map-sector-change')?.textContent||'';
            const widthFit=(blockW-(width<TREEMAP_MIN_WIDTH?4:14))/Math.max(1,treemapTextEm(name)+treemapTextEm(change));
            const size=mobileBands ? Math.max(9,Math.floor(Math.min(15,(head-4)/1.13,widthFit))) : Math.max(width<TREEMAP_MIN_WIDTH?7:10,Math.floor(Math.min(21,window.innerWidth*.0105,(head-4)/1.13,widthFit)));
            heading.style.setProperty('--us-board-sector-head-font',size+'px');
          }
          const areaH = Math.max(0, blockH - head);
          const readableSemi = sector.key === 'theme_semiconductors' && window.innerWidth >= 1024 &&
            Boolean(broadcastTreemapPane(list));
          if (readableSemi) row.classList.add('industry-map-semi-readable');
          const referenceAreaH = Math.max(0, naturalBottom - naturalTop
            - (naturalBottom < referenceHeight ? 3 : 0) - (mobileBands ? head : TREEMAP_HEAD));
          const scaledTileY = y => referenceAreaH ? Math.round(y * areaH / referenceAreaH) : 0;
          const groupCap=ranked.reduce((sum,stock)=>sum+capOf(stock),0);
          squarify(ranked.map(stock => ({ stock, value: cap30Rows ? groupCap*.45/ranked.length+capOf(stock)*.55 : capOf(stock) })), 0, 0, blockW, referenceAreaH)
            .forEach(cell => {
              const { tile, displayName, changeText } = makeStockTile(cell.item.stock, sector);
              const x0 = Math.round(cell.x);
              const y0 = scaledTileY(Math.round(cell.y));
              const cellRight = Math.round(cell.x + cell.w);
              const cellBottom = scaledTileY(Math.round(cell.y + cell.h));
              // Preserve 1px separators inside a sector without leaving a
              // trailing strip at the sector's right or bottom edge.
              const w = cellRight - x0 - (cellRight < blockW ? 1 : 0);
              const h = cellBottom - y0 - (cellBottom < areaH ? 1 : 0);
              placeTreemapBox(tile, x0, y0, w, h);
              let label = treemapLabelLayout(displayName, changeText, w, h, readableSemi);
              if (!cap30Rows && readableSemi && label.size < 15) {
                const ticker = canonicalMarkTicker(cell.item.stock.symbol);
                const shorter = ticker && treemapTextEm(ticker) < treemapTextEm(displayName)
                  ? treemapLabelLayout(ticker, changeText, w, h, true) : null;
                if (shorter && shorter.size > label.size) {
                  const nameSpan = tile.querySelector('.industry-map-stock-name');
                  if (nameSpan) {
                    nameSpan.textContent = ticker;
                    label = shorter;
                  }
                }
              }
              if(cap30Rows && window.GaemiGTPRegisteredSectorLayout){
                const nameSpan=tile.querySelector('.industry-map-stock-name');
                const fit=window.GaemiGTPRegisteredSectorLayout.fitQuote(displayName,changeText,w,h,fitMeasure,false);
                if(nameSpan)nameSpan.textContent=fit.text;
                tile.classList.add('industry-map-stock-cap-fit');
                tile.style.setProperty('--industry-treemap-font',fit.nameSize+'px');
                tile.style.setProperty('--industry-treemap-rate-font',fit.rateSize+'px');
                label={mode:'full',size:fit.nameSize};
              } else if (board||compactMap) {
                const nameSpan=tile.querySelector('.industry-map-stock-name');
                const ticker=canonicalMarkTicker(cell.item.stock.symbol);
                if(ticker==='COIN'&&nameSpan)nameSpan.textContent='코인베이스';
                const text=nameSpan?.textContent||displayName;
                const space=Math.max(0,w-(mobileBands?8:compactMap?2:8)),height=Math.max(0,h-(compactMap?2:5));
                if(board){
                  // The broadcast stock name and return share one font size.
                  // Wrapping a long name is preferable to a tiny percentage.
                  const chars=[...text],mid=Math.ceil(chars.length/2);
                  const split=chars.length>=6?[chars.slice(0,mid).join('').trim(),chars.slice(mid).join('').trim()]:null;
                  const shared=parts=>Math.floor(Math.min(96,height/((parts.length+(changeText?1:0))*1.15),space/Math.max(1,treemapTextEm(changeText),...parts.map(treemapTextEm))));
                  const one=shared([text]),two=split?shared(split):0;
                  const size=Math.max(one,two),minSize=compactMap?6:8;
                  if(size>=minSize){
                    if(two>one&&nameSpan){nameSpan.textContent=split.join('\n');tile.classList.add('us-board-name-wrapped');}
                    tile.style.setProperty('--industry-treemap-font',size+'px');
                    tile.style.setProperty('--industry-treemap-rate-font',size+'px');
                    label={mode:'full',size};
                  }else if(compactMap&&changeText){
                    const rateSize=Math.floor(Math.min(40,height*.85,space/Math.max(1,treemapTextEm(changeText))));
                    if(rateSize>=minSize){tile.classList.add('industry-map-stock-rate-only');tile.style.setProperty('--industry-treemap-rate-font',rateSize+'px');label={mode:'full',size:rateSize};}
                    else label={mode:'none',size:0};
                  }else label={mode:'none',size:0};
                }else{
                  // Fit the two lines independently: a long name must not shrink its return.
                  const pctSize=changeText?Math.floor(Math.min(40,height*.50,space/Math.max(1,treemapTextEm(changeText)))):0;
                  let nameSize=Math.floor(Math.min(40,height*.43,space/Math.max(1,treemapTextEm(text)*(mobileBands?1.08:1))));
                  const minSize=mobileBands?9:compactMap?6:8;
                  if(mobileBands&&nameSize<minSize&&nameSpan&&ticker){
                    const tickerSize=Math.floor(Math.min(40,height*.43,space/Math.max(1,treemapTextEm(ticker)*1.08)));
                    if(tickerSize>nameSize){nameSpan.textContent=ticker;nameSize=tickerSize;}
                  }
                  if(nameSize>=minSize&&(!changeText||pctSize>=minSize)){
                    tile.style.setProperty('--industry-treemap-font',nameSize+'px');
                    tile.style.setProperty('--industry-treemap-rate-font',pctSize+'px');
                    label={mode:'full',size:nameSize};
                  }else if(compactMap&&changeText&&pctSize>=minSize){
                    const rateSize=Math.floor(Math.min(40,height*.85,space/Math.max(1,treemapTextEm(changeText))));
                    tile.classList.add('industry-map-stock-rate-only');
                    tile.style.setProperty('--industry-treemap-rate-font',rateSize+'px');
                    label={mode:'full',size:rateSize};
                  }
                }
              }
              if (label.mode === 'full') {
                tile.style.setProperty('--industry-treemap-font', label.size + 'px');
              } else {
                tile.classList.add('industry-map-stock-no-text');
              }
              if(board&&label.mode==='full'&&!tile.classList.contains('industry-map-stock-rate-only')&&Number.isFinite(stockPctFor(cell.item.stock))){
                // Same phase for the two labels; keep the colored cell still.
                const phase=[...String(cell.item.stock.symbol)].reduce((a,c)=>a+c.charCodeAt(0),0)%12;
                tile.classList.add('us-board-paired-float');
                tile.style.setProperty('--us-board-float-delay',(-phase*.3)+'s');
                tile.style.setProperty('--us-board-float-low',h<70?'-1.5px':'-3px');
              } else if(standardUsMap&&label.mode==='full'&&!tile.classList.contains('industry-map-stock-rate-only')&&Number.isFinite(stockPctFor(cell.item.stock))){
                // Same visual motion as the US broadcast board, only on the two labels.
                // The standard map may repaint on quotes; absolute phase prevents a restart jump.
                const phase=[...String(cell.item.stock.symbol)].reduce((a,c)=>a+c.charCodeAt(0),0)%12;
                const elapsed=performance.now()/1000;
                tile.classList.add('us-standard-paired-float');
                tile.style.setProperty('--us-board-float-delay',(-((elapsed+phase*.3)%3.6))+'s');
                tile.style.setProperty('--us-board-float-low',h<70?'-1.5px':'-3px');
              }
              tile.setAttribute('aria-label', tile.title);
              stocks.appendChild(tile);
            });
          row.append(heading, stocks);
          nextRows.push(row);
        });
        if(pendingBitcoin){
          // No actual cap yet: preserve the existing quote row, not fictitious cap areas.
          const {sector,stocks:rows}=pendingBitcoin;
          const row=document.createElement('div');
          row.className='industry-map-row industry-map-treemap-sector';
          row.dataset.industrySectorKey=sector.key;
          if(mobileBands)row.dataset.industryMobileBand='4';
          placeTreemapBox(row,0,height,width,88);
          const heading=makeSectorHeading(sector,sectorPctFor(sector),nextRows.length);
          const stocks=document.createElement('div');stocks.className='industry-map-stocks';
          stocks.style.display='grid';stocks.style.gridTemplateColumns='repeat('+rows.length+',minmax(0,1fr))';stocks.style.height='62px';
          rows.forEach(stock=>{const {tile}=makeStockTile(stock,sector);tile.style.position='relative';tile.style.width='100%';tile.style.height='62px';stocks.appendChild(tile);});
          row.append(heading,stocks);nextRows.push(row);
        }
        return true;
      };
      // A live quote changes labels and signed color only, never the geometry or animation phase.
      // Repack only when the viewport or eligible stock roster really changes.
      const boardRoster=displayRows.flatMap(row=>row.stocks.filter(capOf).map(stock=>({
        key:row.sector.key+'|'+industrySymbol(stock.symbol),stock
      })));
      const boardGeometryKey=treemapSizeKey(size)+'|'+boardRoster.map(x=>x.key).sort().join(',');
      const existing=[...list.querySelectorAll('.industry-map-stock[data-industry-symbol]')];
      if(broadcastBoard&&list.classList.contains('industry-map-treemap')&&
        list.dataset.usBoardGeometryKey===boardGeometryKey&&existing.length===boardRoster.length){
        const quotes=new Map(boardRoster.map(x=>[x.key,x.stock]));
        if(existing.every(tile=>quotes.has(tile.parentElement?.parentElement?.dataset.industrySectorKey+'|'+tile.dataset.industrySymbol))){
          for(const tile of existing){
            const stock=quotes.get(tile.parentElement.parentElement.dataset.industrySectorKey+'|'+tile.dataset.industrySymbol);
            const pct=stockPctFor(stock),rate=tile.querySelector('.industry-map-stock-change');
            if(!Number.isFinite(pct))continue; // keep last verified quote during a transient missing frame
            tile.dataset.industryLivePct=String(pct);
            if(rate)rate.textContent=formatChange(pct);
            const title=String(stock.source_name||stock.name||tile.dataset.industrySymbol)+' '+formatChange(pct);
            tile.title=title;tile.setAttribute('aria-label',title);
            tile.classList.remove('is-up','is-down','is-flat','heat-low','heat-mid','heat-high','flash-up','flash-down','flash-flat');
            tile.classList.add(...mapTileColor(pct).tone.split(' '));
            if(rate&&!tile.classList.contains('industry-map-stock-rate-only')&&!tile.classList.contains('industry-map-stock-no-text'))tile.classList.add('us-board-paired-float');
          }
          return;
        }
      }
      delete list.dataset.usBoardGeometryKey;
      industryTreemapSizeKey = treemapSizeKey(size);
      bindIndustryTreemapResize(list);
      if (renderTreemap()) {list.replaceChildren(...nextRows);if(broadcastBoard)list.dataset.usBoardGeometryKey=boardGeometryKey;return;}
      list.classList?.remove?.('industry-map-treemap','industry-map-compact-treemap','industry-map-mobile-bands','registered-cap-treemap');
      list.style?.removeProperty?.('height');
      displayRows.forEach(({ sector, stocks: ranked }, index) => {
        const sectorPct = sectorPctFor(sector);
        const row = document.createElement('div');
        row.className = 'industry-map-row'
          + (featuredSectorKeys.has(sector.key) && ranked.length >= 6 ? ' industry-map-row-featured' : '');
        row.dataset.industrySectorKey = sector.key;
        const heading = makeSectorHeading(sector, sectorPct, index);
        const stocks = document.createElement('div');
        stocks.className = 'industry-map-stocks';
        if (!ranked.length) {
          const empty = document.createElement('div');
          empty.className = 'industry-map-empty';
          empty.textContent = '상위 종목 데이터 없음';
          stocks.appendChild(empty);
        }
        ranked.forEach((stock) => {
          // AI news is attached after the shared TOP20 snapshot loads.
          stocks.appendChild(makeStockTile(stock, sector).tile);
        });
        // The entire industry row expands together when any stock has a news item.
        // Stocks without news keep an empty second line so all tiles stay aligned.
        if (stocks.querySelector('.industry-map-stock-issue')) {
          row.classList.add('industry-map-row-has-news');
        }
        row.append(heading, stocks);
        if (!keepBroadcastMap && sector.key === 'theme_semiconductors') {
          row.classList.add('industry-map-mobile-semiconductors');
          const caps = ranked.slice(0, MOBILE_SEMICONDUCTOR_TILES).map(capOf);
          const maxCap = Math.max(0, ...caps);
          if (maxCap) {
            // Use the same market caps as the desktop map; a readable floor
            // protects the label of a small company. No cap gets the floor only.
            const tracks = caps.map(cap => `minmax(min(18%, 64px), ${((cap / maxCap) * 100).toFixed(4)}fr)`);
            row.style.setProperty('--industry-mobile-semi-columns', tracks.join(' '));
          }
          if (ranked.length > MOBILE_SEMICONDUCTOR_TILES) {
            const more = document.createElement('button');
            more.type = 'button';
            more.className = 'industry-map-mobile-semiconductor-toggle';
            stocks.id = 'industryMobileSemiconductorStocks';
            more.setAttribute('aria-controls', stocks.id);
            const syncMore = () => {
              row.classList.toggle('industry-map-mobile-semiconductors-expanded', mobileSemiconductorExpanded);
              more.setAttribute('aria-expanded', String(mobileSemiconductorExpanded));
              more.textContent = mobileSemiconductorExpanded
                ? '접기' : '더 보기 +' + (ranked.length - MOBILE_SEMICONDUCTOR_TILES);
            };
            more.addEventListener('click', () => {
              mobileSemiconductorExpanded = !mobileSemiconductorExpanded;
              syncMore();
            });
            syncMore();
            row.appendChild(more);
          }
        }
        nextRows.push(row);
      });
      list.replaceChildren(...nextRows);

      applyIndustryMapAiNews(list);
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
      // Paint the last verified map immediately on reload or first placement.
      // The 3-second widget check must not rebuild an unchanged DOM.
      if (industryMapData && id === requestId && !industryMapElement?.children?.length) {
        renderIndustryMap(industryMapData);
        if(industryMapFromCache && industryMapElement)industryMapElement.title='마지막 확인 시세 · '+new Date(industryMapFetchedAt).toLocaleString('ko-KR');
      }
      if (industryMapData && Date.now() - industryMapFetchedAt < mapCacheTtl) return;
      if (industryMapPromise) return;
      if (industryMapElement) industryMapElement.classList?.add?.('industry-map-list');
      industryMapPromise = (async () => {
        // Industry membership and market-cap ranking come from the existing
        // DigitalOcean Kiwoom industry endpoint. Never derive this map from TOP20.
        const response = await fetch('/market/us-industries?include_stocks=1&view=heatmap', {
          cache: 'default'
        });
        if (!response.ok) throw new Error('us_industries_http_' + response.status);
        const data = await response.json();
        if (data?.ok !== true || !Array.isArray(data.items)) {
          throw new Error('invalid_us_industry_marketcap');
        }
        if (verifiedHeatmap(industryMapData) && !verifiedHeatmap(data) && !(cap30DisplayRows(data)&&!cap30DisplayRows(industryMapData))) {
          industryMapFetchedAt=Date.now();
          return industryMapData;
        }
        industryMapData = data;
        industryMapFetchedAt = Date.now();
        industryMapFromCache=false;
        if(verifiedHeatmap(data)){
          industryMapVerifiedAt=industryMapFetchedAt;
          try{localStorage.setItem(INDUSTRY_CACHE_KEY,JSON.stringify({savedAt:industryMapFetchedAt,data}));}catch(_){}
          if(industryMapElement)industryMapElement.title='';
        }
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
          loader.renderKeyword(issue, button.dataset.stockSymbol, { usePremarketIssue: true });
        });
      });
    };
    window.addEventListener('gaemi:us-news-ai', applyAiHeadlines);
    const sidebarIssueTitle = (value) =>
      typeof value === 'string' ? value.split(/…|\.{3,}/, 1)[0].trim() : '';

    const showUsRanking = async () => {
      if (!rankingVisible()) return;
      if (!list) return;
      // 머리줄 이름은 두 페이지 모두 "거래대금"만(민재 2026-12-19). 시각 기준은 붙이지 않는다.
      const titleText = () => '거래대금';
      if (title) title.textContent = titleText();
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
        if (title) title.textContent = titleText();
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
        // Quotes may arrive repeatedly with the same visible return: retain all
        // verified values, but don't recreate the 52 tiles on identical frames.
        const symbols=new Set((industryMapData.broad_sectors||industryMapData.items).flatMap(row=>[...(row.stocks||[]),...(row.featured_stocks||[])])
          .map(stock=>industrySymbol(stock.symbol)).filter(symbol=>!excludedMapSymbols.has(symbol)));
        const board=industryMapElement?.parentElement?.classList?.contains('industry-sector-us-board');
        for(const quote of [...industryLiveQuotes,...industryLastVerifiedQuotes.values()]){
          const symbol=industrySymbol(quote.symbol);if(symbol&&(!board||!industryEtfSymbols.has(symbol)))symbols.add(symbol);
        }
        if(!board)for(const symbol of industryEtfSymbols) symbols.add(symbol);
        const signature=[...symbols].sort().map(symbol=>{
          const q=industryQuoteFor(symbol);
          return symbol+':'+formatChange(q?.change_pct)+':'+(q?.market_session||'')+':'+Boolean(q?.no_trade);
        }).join('|');
        if(signature!==lastIndustryQuoteSignature){
          lastIndustryQuoteSignature=signature;renderIndustryMap(industryMapData);
        }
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
    window.GaemiGTPMarketSidebar.setBroadcastIndustryHeight = (value) => {
      if (!industryMapElement || !broadcastTreemapPane(industryMapElement) || window.innerWidth < 1024) return false;
      requestedIndustryHeight = Number.isFinite(value) ? Math.max(180, Math.min(2400, Math.round(value))) : 0;
      try {
        if (requestedIndustryHeight) window.localStorage.setItem(INDUSTRY_BROADCAST_HEIGHT_KEY, String(requestedIndustryHeight));
        else window.localStorage.removeItem(INDUSTRY_BROADCAST_HEIGHT_KEY);
      } catch (_) {}
      if (requestedIndustryHeight) {
        const height = industryTreemapSize(industryMapElement).height;
        industryMapElement.style.setProperty('--industry-domestic-height', height + 'px');
      } else industryMapElement.style.removeProperty('--industry-domestic-height');
      if (industryMapElement.parentElement?.classList.contains('industry-sector-domestic'))syncDomesticIndustryHeight(industryMapElement);
      else if (industryMapData) renderIndustryMap(industryMapData);
      return true;
    };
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
