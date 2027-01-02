/* Upper ticker (시장 헤드라인): FinancialJuice market rows + own market/industry keywords.
   Lower ticker (종목 헤드라인): FinancialJuice stock rows + own stock-news keywords. */
(function () {
  'use strict';
  const DWELL = 5000;          // ms each headline stays
  const REFRESH = 180000;      // new list every 3 minutes
  const MAX_AGE = 24 * 60 * 60 * 1000;
  const MAX_ITEMS = 30;
  // backend/news_rules.py STOCK_RULES: the labels it gives a headline that names a ticker.
  const WIRE_STOCK_CATEGORIES = new Set(['실적', '투자의견', '인수합병', '재무', '법률', '수급', '계약', '제품','섹터','업종','테마']);
  const SECTOR_CATEGORIES=new Set(['섹터','업종','테마']);
  let items = [];
  let wireItems = [];
  let index = -1;
  let loading = null;

  const host = () => document.querySelector('[data-central-widget-id="news-caption"] [data-news-caption-title]');
  function createRoller(host, nextTitle) {
    let timer = null;
    function show() {
      const box = host();
      const title = box && nextTitle();
      if (!title) { schedule(DWELL); return; }
      box.classList.add('hl-roll');
      const next = document.createElement('span');
      next.className = 'hl-item hl-item--enter';
      next.textContent = title;
      box.querySelectorAll('.hl-item').forEach(old => {
        old.classList.add('hl-item--leave');
        setTimeout(() => old.remove(), 600);
      });
      if (!box.querySelector('.hl-item')) box.textContent = '';
      box.appendChild(next);
      requestAnimationFrame(() => requestAnimationFrame(() => next.classList.remove('hl-item--enter')));
      // Too long for one line: after it settles, slide it left to reveal the end.
      let extra = 0;
      let overflow = next.scrollWidth - box.clientWidth;
      if (overflow > 8) {
        // Start a long title at the left edge (centred text would cut its beginning), then slide.
        next.classList.add('hl-item--long');
        overflow = next.scrollWidth - box.clientWidth;
        extra = Math.min(12000, overflow * 18);
        setTimeout(() => {
          next.style.transition = 'transform ' + extra + 'ms linear';
          next.style.transform = 'translateX(' + (-overflow) + 'px)';
        }, 1200);
        extra += 1200;
      }
      schedule(DWELL + extra);
    }

    function schedule(ms) {
      clearTimeout(timer);
      timer = setTimeout(show, ms);
    }
    return show;
  }

  const show = createRoller(host, () => {
    if (!items.length) return '';
    index = (index + 1) % items.length;
    return items[index].title;
  });

  const cleanKeyword = value => typeof value === 'string'
    ? value.replace(/^#+/, '').trim().replace(/\s+/g, ' ') : '';

  // Is the name already in the keyword? A name counts with a comma, particle, bracket or
  // number right after it ("비트코인, …", "비트코인이 …", "나스닥100 …") and anywhere in the
  // keyword, but not inside a longer word ("금" is not in "금리"). Korean stock names keep
  // the plain contains check; English names and tickers must stand as their own word.
  const CAPTION_NAME_AFTER = '(?=$|[^a-z가-힣]|(?:이|가|은|는|의|을|를|과|와|도|로|으로|에|에서|만)(?:$|[^가-힣]))';
  function captionNameIn(keyword, name, koreanAnywhere) {
    const lower = String(keyword || '').toLowerCase();
    const wanted = String(name || '').toLowerCase().replace(/\s+/g, ' ').trim();
    if (!wanted) return false;
    const body = wanted.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/ /g, '\\s*');
    if (koreanAnywhere && /[가-힣]/.test(wanted)) return new RegExp(body).test(lower);
    return new RegExp('(?:^|[^0-9a-z가-힣])' + body + CAPTION_NAME_AFTER).test(lower);
  }
  function captionAlreadyNamed(keyword, subject, marketOrIndustry, row, symbol, stockName) {
    if (marketOrIndustry) {
      return [subject, row?.ai?.name, ...(row?.markets || []), ...(row?.industries || [])]
        .some(name => typeof name === 'string' && captionNameIn(keyword, name, false));
    }
    const ticker = String(symbol || '').toUpperCase();
    const names = [stockName, row?.ai?.name, row?.name, ticker,
      ticker === 'GOOGL' || ticker === 'GOOG' ? '구글' : ''];
    return String(keyword || '').toLowerCase().includes(String(subject || '').toLowerCase())
      || names.some(name => typeof name === 'string' && captionNameIn(keyword, name, true));
  }
  function load() {
    if (loading || typeof fetch !== 'function') return loading;
    const macro = window.GaemiGTPUsMacroNews;
    const ai = window.GaemiGTPUsNewsAi;
    const news = window.GaemiGTPNewsWidget;
    const wire = fetch('/news/headlines', { cache: 'no-store' })
      .then(r => (r.ok ? r.json() : null));
    loading = Promise.allSettled([wire, macro?.load?.(), ai?.load?.(), news?.loadRelatedRankingNames?.()])
      .then(([wireResult]) => {
        if (wireResult.status === 'fulfilled' && Array.isArray(wireResult.value?.items)) {
          wireItems = wireResult.value.items;
        }
        const marketCategories = new Set(['시장', '지수', '지표', '금리', '연준', '정책', '국제', '채권', '원자재', 'ETF']);
        const legacyCategories = {
          '실적 발표': '실적', '실적 전망': '실적', '실적·가이던스': '실적',
          '증권사 평가': '투자의견', '계약·수주': '계약', '계약·제휴': '계약',
          '제품·기술': '제품', '재무·주주환원': '재무', '인수합병·경영': '인수합병',
          '법률·규제': '법률', '수급·내부자': '수급', '지수·마감': '지수',
          '경제지표': '지표', '연준·금리': '연준', '정책·규제': '정책',
          '정책·관세': '정책', '관세': '정책', '국제정세': '국제',
          '채권·환율': '채권', '분석': '움직임', '왜 움직였을까?': '움직임', '코인': 'ETF'
        };
        const ownRows = [...(macro?.newsItems?.() || []), ...(ai?.newsItems?.() || [])]
          .filter(row => row.source === '개미지티피')
          .map(row => {
            const issues = Array.isArray(row.issues) ? row.issues : [];
            // Preserve existing keyword priority: analyst/earnings tag, stored keyword,
            // AI headline keyword, then the first related-issue keyword.
            const keyword = cleanKeyword(ai?.ownTag?.(row.category, issues))
              || cleanKeyword(row.keyword) || cleanKeyword(row.ai?.headline_keyword)
              || issues.map(cleanKeyword).find(Boolean);
            if (!keyword) return null;
            const category = legacyCategories[row.category] || row.category || '';
            const sectorRow=SECTOR_CATEGORIES.has(row.main_category)||SECTOR_CATEGORIES.has(category);
            const marketOrIndustry = !sectorRow && (row.ai?.market === true || marketCategories.has(category) || row.main_category==='시장');
            const symbol = String(row.tickers?.[0] || row.ai?.symbol || '').replace(/^\$/, '');
            // Korean popularity summaries carry the display name even for new/alphanumeric listings.
            const publishedStockName = ['kr_popular_published_summary', 'kr_popular_surge', 'us_popular_surge'].includes(row.article_format)
              ? cleanKeyword(row.stock_name) : '';
            const stockName = marketOrIndustry ? '' : publishedStockName || news?.relatedStockName?.(symbol) || '';
            const subject = sectorRow ? cleanKeyword(row.sector_name || row.ai?.name || row.industries?.[0] || row.related_themes?.[0] || row.related_sectors?.[0]) : marketOrIndustry
              ? row.ai?.name || row.markets?.[0] || row.industries?.[0] || ''
              : stockName || row.ai?.name || row.name || symbol;
            // Stock rows need a resolvable company/ticker; don't misfile unlabelled rows.
            if (!marketOrIndustry && !sectorRow && !subject) return null;
            // Some keywords already contain the company/market name. Never add it twice.
            const hasSubject = subject && captionAlreadyNamed(keyword, subject, marketOrIndustry, row, symbol, stockName);
            const sharedReuters = row.provider === 'Reuters' && row.main_category === '종목'
              ? news?.captionOf?.(row) : '';
            const title = sharedReuters || (subject && !hasSubject ? subject + ' ' + keyword : keyword);
            return {
              title,
              published_at: row.ai_analyzed_at || row.published_at,
              bucket: marketOrIndustry ? 'market-industry' : 'stock'
            };
          }).filter(Boolean);
        const topOwn = ownRows.filter(row => row.bucket === 'market-industry')
          .map(({ bucket, ...row }) => row);
        const stockOwn = ownRows.filter(row => row.bucket === 'stock')
          .map(({ bucket, ...row }) => row);
        const now = Date.now();
        const freshUnique = list => {
          const seen = new Set();
          return list.filter(item => {
            const at = Date.parse(item?.published_at);
            return typeof item?.title === 'string' && item.title.trim()
              && at >= now - MAX_AGE && at <= now + 300000;
          }).sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at))
            .filter(item => {
              const key = item.title.replace(/\s+/g, '').toLowerCase();
              if (seen.has(key)) return false;
              seen.add(key);
              return true;
            }).slice(0, MAX_ITEMS);
        };
        // 외신 rows go by the collector's rule label: a stock label (the headline named a
        // company/ticker) -> 종목 헤드라인; market/ETF labels and unlabelled rows -> 시장 헤드라인.
        const isStockWire = item => WIRE_STOCK_CATEGORIES.has(String(item?.rule_category || '').trim());
        const stockWire = wireItems.filter(isStockWire);
        const marketWire = wireItems.filter(item => !isStockWire(item));
        const currentTitle = items[index]?.title;
        const next = freshUnique([...marketWire, ...topOwn]);
        const first = !items.length;
        items = next;
        index = items.findIndex(item => item.title === currentTitle);
        const currentStockTitle = securities[securitiesIndex]?.title;
        securities = freshUnique([...stockWire, ...stockOwn]);
        securitiesIndex = securities.findIndex(item => item.title === currentStockTitle);
        const securitiesBox = securitiesHost();
        if (securities.length) showSecurities();
        else if (securitiesBox) {
          securitiesBox.querySelectorAll('.hl-item').forEach(item => item.remove());
          securitiesBox.textContent = '최근 종목 헤드라인이 없습니다';
        }
        if (first && items.length) show();
      })
      .catch(() => {})
      .finally(() => { loading = null; });
    return loading;
  }

  const securitiesHost = () => document.querySelector('[data-central-widget-id="securities-caption"] [data-news-caption-title]');
  let securities = [];
  let securitiesIndex = -1;
  const showSecurities = createRoller(securitiesHost, () => {
    if (!securities.length) return '';
    securitiesIndex = (securitiesIndex + 1) % securities.length;
    return securities[securitiesIndex].title;
  });

  function startSecurities() {
    const box = securitiesHost();
    if (box && !box.querySelector('.hl-item')) load();
  }
  window.addEventListener('gaemi:widget-change', startSecurities);
  document.addEventListener('DOMContentLoaded', startSecurities);

  window.GaemiGTPHeadlines = {
    load, hasItems: () => items.length > 0, items: () => items.slice(),
    securitiesItems: () => securities.slice(),
    // The same one-line roller, for other caption widgets (일정 헤드라인).
    createRoller, dwellMs: DWELL
  };
  window.addEventListener('gaemi:widget-change', () => { if (host() && !items.length) load(); });
  setInterval(load, REFRESH);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', load); else load();
}());
