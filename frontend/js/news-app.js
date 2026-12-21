// Frontend is served by GitHub Pages; analysis API runs on Render.
const BACKEND_URL = window.location.hostname.endsWith('github.io')
  || window.location.hostname === 'gaemigtp-main.pages.dev'
  ? 'https://gaemi-gtp.onrender.com'
  : window.location.origin;
    let activeStock = '삼성전자';
    let currentAppMode = 'gaemi';

    window.GaemiGTPAppState = {
      getActiveStock: () => activeStock,
      getCurrentAppMode: () => currentAppMode,
      setCurrentAppMode: (mode) => switchChatMode(mode),
      setActiveStock: (stock) => { activeStock = stock; }
    };


    // Keep the original workspace, input, user bubble, and history menu.
    // The retired analysis/model runtime is not loaded in the production page.
    let session = null;
    let nextId = 0;
    let loadingTimer = null;
    let stopNewsPreview = null;
    const CHAT_HISTORY_KEY = 'gaemiGTP_chat_history_v1';
    const MODE_RECENTS_KEY = 'gaemiGTP_mode_last_conversation_v1';
    function readObject(key) {
      try { return JSON.parse(localStorage.getItem(key) || '{}') || {}; }
      catch (_) { return {}; }
    }
    function switchChatMode(mode) {
      if (!['gaemi','info','pro'].includes(mode)) return false;
      currentAppMode = mode;
      window.GaemiGTPSidebarHome?.renderRecent?.();
      return true;
    }
    const newsDateFormatter = new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Asia/Seoul', month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit', hourCycle: 'h23'
    });
    function formatNewsDate(item) {
      // Preserve the existing timestamp policy: Alpaca uses AI completion,
      // never the original publication time when the completion time is absent.
      const candidates = item.ai?.alpaca
        ? [item.ai_analyzed_at]
        : [item.published_at, item.publishedAt, item.pubDate, item.date, item.sort_timestamp];
      for (const value of candidates) {
        if (value == null || value === '') continue;
        const date = new Date(value);
        if (!Number.isFinite(date.getTime())) continue;
        const parts = Object.fromEntries(newsDateFormatter.formatToParts(date).map(p => [p.type, p.value]));
        return { label: parts.month + '/' + parts.day, clock: parts.hour + ':' + parts.minute,
          iso: date.toISOString() };
      }
      // Retain the existing time-only fallback without inventing a date.
      const clock = String(item.display_time || '').match(/\b(?:[01]?\d|2[0-3]):[0-5]\d\b/);
      return clock ? {label: '', clock: clock[0], iso: ''} : null;
    }
    // The approved display groups from the existing industry map take priority
    // over the broader official classifications (e.g. semiconductors and bitcoin).
    const newsSectorGroups = [
      ['반도체','NVDA MU SNDK AMD AVGO INTC TSM MRVL ASML LRCX AMAT SKHY'],
      ['정보기술','ANT AAPL MSFT PANW CRWD ORCL CSCO PLTR'],
      ['커뮤니케이션','SPCX META GOOGL GOOG APP'],
      ['경기소비재','TSLA AMZN HD BKNG'],
      ['비트코인','MSTR COIN HOOD IREN'],
      ['산업재','BE UBER CAT VRT'],
      ['에너지','GEV LNG XOM CVX'],
      ['금융','JPM V BRKB BRK.B MA'],
      ['헬스케어','LLY GILD MRNA UNH'],
      ['필수소비재','WMT COST KO PEP']
    ];
    const newsSectorOverrides = new Map(newsSectorGroups.flatMap(([sector, symbols]) =>
      symbols.split(' ').map(symbol => [symbol, sector])));
    // Reuse the official instrument industry labels; only recognized categories
    // are converted to the heatmap's common sector names.
    const newsSectorAliases = [
      ['반도체', ['반도체','semiconductor','chip equipment']],
      ['정보기술', ['정보기술','IT하드웨어','소프트웨어','정보 기술','컴퓨터','전자장비','IT서비스','기술 하드웨어','software','hardware','information technology','it services','electronic equipment','electronic components']],
      ['커뮤니케이션', ['커뮤니케이션','인터넷플랫폼','인터넷 플랫폼','통신','미디어','엔터테인먼트','communication services','telecommunication','interactive media','internet platform','media','entertainment']],
      ['경기소비재', ['경기소비재','자동차','의류','호텔','레저','전문 소매','외식','consumer discretionary','consumer cyclical','automobile','apparel','restaurants','hotels','leisure','specialty retail']],
      ['비트코인', ['비트코인','bitcoin']],
      ['산업재', ['산업재','기계','항공우주','방산','운송','건설','전기장비','industrials','aerospace','defense','machinery','transportation','electrical equipment','construction']],
      ['에너지', ['에너지','석유','천연가스','energy','oil and gas','oil & gas']],
      ['금융', ['금융','은행','보험','증권','financial','bank','insurance','capital markets']],
      ['헬스케어', ['헬스케어','바이오','제약','의료','생명과학','healthcare','health care','biotech','pharmaceutical','medical devices','life sciences']],
      ['필수소비재', ['필수소비재','식품','음료','담배','생활용품','종합 소매','consumer staples','consumer defensive','food products','beverages','household products','tobacco']],
      ['유틸리티', ['유틸리티','공익사업','전력 유틸리티','utilities']],
      ['부동산', ['부동산','리츠','real estate','reit']],
      ['소재', ['소재','화학','금속','광업','건축자재','materials','chemicals','metals','mining','construction materials']]
    ];
    const sectorNorm = value => String(value || '').toLowerCase().replace(/[^0-9a-z가-힣]+/g,'');
    function normalizeNewsSector(value) {
      const normalized = sectorNorm(value);
      if (!normalized) return '';
      const hits = newsSectorAliases.flatMap(([sector, aliases]) => aliases
        .map(sectorNorm).filter(alias => normalized.includes(alias)).map(alias => [sector, alias.length]));
      const longest = Math.max(0, ...hits.map(hit => hit[1]));
      const winners = [...new Set(hits.filter(hit => hit[1] === longest).map(hit => hit[0]))];
      return winners.length === 1 ? winners[0] : '';
    }
    let newsSectorSnapshot = new Map();
    let newsSectorPending = null;
    let newsSectorReadAt = 0;
    function loadNewsSectorSnapshot() {
      if (newsSectorPending) return newsSectorPending;
      if (newsSectorReadAt && Date.now() - newsSectorReadAt < 300000) return Promise.resolve();
      newsSectorReadAt = Date.now();
      // Read-only existing metadata endpoint, no news/AI/quote calls.
      newsSectorPending = Promise.resolve().then(() => fetch('/stocks/us/instruments.json', {cache:'default'}))
        .then(response => response.ok ? response.json() : null)
        .then(data => {
          if (!Array.isArray(data?.items)) return;
          const next = new Map();
          for (const item of data.items) {
            const symbol = String(item?.symbol || '').toUpperCase().replace(/\.(O|K)$/,'');
            const sector = normalizeNewsSector(item?.industry);
            if (symbol && sector) next.set(symbol, sector);
          }
          newsSectorSnapshot = next;
        }).catch(() => {}).finally(() => {newsSectorPending = null;});
      return newsSectorPending;
    }
    // Not drawn in Chat since hashtags became internal (2026-12-16); kept for the planned Play caption.
    function newsMetadataTags(item, marks) {
      const clean = values => [...new Set(values.filter(v => typeof v === 'string')
        .map(v => v.trim().replace(/^#+\s*/, '').trim()).filter(Boolean))];
      const keywords = clean([item.keyword, item.ai?.headline_keyword]);
      const issues = clean(Array.isArray(item.issues) ? item.issues : []);
      const symbol = String(item.ai?.symbol || '').replace(/^\$/,'').toUpperCase();
      // One primary subject only: explicit AI symbol/asset, otherwise first
      // existing related ticker. All other related symbols remain in the data.
      const mark = marks.find(m => m.label === symbol) || marks[0] || null;
      const isMarket = mark && mark.name !== mark.label;
      const knownName = mark && (isMarket ? mark.name :
        window.GaemiGTPNewsWidget?.relatedStockName?.(mark.label) ||
        (symbol === mark.label && /[가-힣]/.test(item.ai?.name || '') ? item.ai.name : ''));
      const labels = clean([item.ai?.industry, ...(Array.isArray(item.industries) ? item.industries : [])]);
      const sector = mark && (newsSectorOverrides.get(mark.label) ||
        (!isMarket && newsSectorSnapshot.get(mark.label)) ||
        (mark.label === 'SOX' ? '반도체' : mark.label === 'BTC' ? '비트코인' : '') ||
        (marks.length === 1 ? labels.map(normalizeNewsSector).find(Boolean) : '')) || '';
      return { mark, name: knownName && knownName !== mark.label ? knownName : '',
        sector, keyword: keywords[0] || issues[0] || '',
        needsSector: Boolean(mark && !isMarket && !sector) };
    }
    // Hashtags are internal metadata (search, later the Play caption) and are not
    // drawn in Chat (owner 2026-12-16). Only the date stays, at the right end of the icon row.
    function createNewsDate(date) {
      if (!date?.label) return null;
      const time = document.createElement('time');
      time.dataset.chatNewsDate = 'true';
      time.className = 'inline-block whitespace-nowrap text-[#64748b] dark:text-[#a1a1aa]';
      // Same type as the article text (.gtp-chat-copy), set inline so the grey stays.
      Object.assign(time.style, {fontSize:'var(--gtp-type-body)', fontWeight:'var(--gtp-weight-body)',
        lineHeight:'1.65', letterSpacing:'-0.018em', marginInlineStart:'auto', flex:'0 0 auto'});
      time.textContent = date.label;
      if (date.iso) time.dateTime = date.iso;
      return time;
    }
    // Search the existing normalized snapshot, never an AI or price endpoint.
    const searchNorm = value => String(value ?? '').normalize('NFKC').trim().toLowerCase().replace(/^[$#]+/, '').replace(/\s+/g, '');
    const companySearchSymbol = value => {
      const symbol = String(value ?? '').normalize('NFKC').trim().replace(/^[$#]+/, '')
        .replace(/\.(?:O|N|K)$/i, '').toUpperCase();
      return ['GOOG','GOOGL','GOOGLE','ALPHABET'].includes(symbol) ? 'ALPHABET' : searchNorm(value);
    };
    function findNews(rows, query, selection) {
      const term = searchNorm(query);
      const symbolTerm = companySearchSymbol(query);
      if (!term) return [];
      const ui = window.GaemiGTPTickerMarks;
      const knownName = symbol => window.GaemiGTPNewsWidget?.relatedStockName?.(symbol) || '';
      const symbolsFor = item => [...new Set([
        ...(Array.isArray(item.tickers) ? item.tickers : []),
        item.ai?.symbol, ...(ui?.forNewsList(item) || []).map(mark=>mark.label)
      ].map(companySearchSymbol).filter(Boolean))];
      const symbols = new Set();
      if (selection?.symbol) symbols.add(companySearchSymbol(selection.symbol));
      // Exact ticker/name match avoids NOW, AI and other short symbols matching arbitrary prose.
      if (knownName(query)) symbols.add(symbolTerm);
      for (const item of rows) {
        for (const symbol of symbolsFor(item)) {
          if (symbol === symbolTerm || searchNorm(knownName(symbol)) === term ||
              (companySearchSymbol(item.ai?.symbol) === symbol && searchNorm(item.ai?.name) === term)) symbols.add(symbol);
        }
      }
      const matched = rows.filter(item => {
        if (symbols.size) return symbolsFor(item).some(symbol=>symbols.has(symbol));
        const fields = [item.title, item.body, item.summary, item.display_body,
          item.keyword, item.main_category, item.display_category, item.ai?.name,
          item.source, ...(item.issues || []), ...(item.industries || []), ...(item.related_sectors || []), ...(item.related_themes || []), ...(item.markets || []),
          ...symbolsFor(item).map(knownName)];
        return fields.some(field=>searchNorm(field).includes(term));
      });
      return matched.sort((a,b)=>(Number(b.sort_timestamp)||0)-(Number(a.sort_timestamp)||0));
    }
    function revealSearchArticles(host, id, done) {
      const articles = [...host.children];
      if (window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches) { done(); return; }
      const queue = articles.map(article => {
        const body = article.querySelector('[data-chat-news-body]');
        const chars = Array.from(body.textContent);
        body.textContent = '';
        article.hidden = true;
        return {article, body, chars, tail:[...article.children].slice(1)};
      });
      // Keep the complete set of matching articles; bound animation time for large results.
      const frames = Math.max(1, Math.min(24, Math.floor(220 / Math.max(1, queue.length))));
      let index = 0;
      function next() {
        if (session?.id !== id || !host.isConnected) return;
        if (index >= queue.length) { done(); return; }
        const {article,body,chars,tail} = queue[index++];
        article.hidden = false;
        tail.forEach(node=>{node.hidden=true; node.style.display='none';});
        let pos=0;
        const chunk=Math.max(1,Math.ceil(chars.length/frames));
        function tick() {
          if (session?.id !== id || !host.isConnected) return;
          pos=Math.min(chars.length,pos+chunk);
          body.textContent=chars.slice(0,pos).join('');
          if(pos<chars.length) loadingTimer=setTimeout(tick,24);
          else {tail.forEach(node=>{node.hidden=false; node.style.removeProperty('display');}); next();}
        }
        tick();
      }
      next();
    }
    // Chat Play (news-play.js) reads the same text as each article's own speaker button.
    const chatArticleText = new WeakMap();
    // ...and the news row behind it, for the keyword caption Play shows while reading.
    const chatArticleItem = new WeakMap();
    // The articles Chat shows right now, top to bottom (= newest first), with the text to read.
    // Empty while Chat is not on screen (home screen or the News view).
    function getNewsArticlesForPlay() {
      const main = document.getElementById('mainContent');
      const hero = document.getElementById('mainHeroView');
      if (main?.classList.contains('is-news-view') || (hero && !hero.classList.contains('hidden'))) return [];
      const host = document.querySelector('#chatArea [data-chat-news-preview]');
      if (!host) return [];
      return [...host.querySelectorAll('article[data-chat-news-article]')]
        .map(article => ({ article, text: chatArticleText.get(article) || '', item: chatArticleItem.get(article) || null }))
        .filter(entry => entry.text);
    }
    // Both all-news and search follow the same live snapshot as the news widget.
    function connectNewsPreview(loading, line, id, search = null, category = '') {
      const source = window.GaemiGTPNewsData;
      if (!source?.getItems) return false;
      const host = document.createElement('div');
      host.className = 'flex flex-col gap-6 w-full min-w-0';
      host.dataset.chatNewsPreview = 'true';
      const entries = new Map();
      let initialSearch = Boolean(search);
      let animating = false;
      let pendingRows = null;
      const update = rows => {
        if (animating) { pendingRows = rows; return; }
        if (session?.id !== id || (!loading.isConnected && !host.isConnected)) return;
        const seen = new Set();
        const latest = [];
        // 뉴스 페이지 분류 칩: 그 분류 뉴스만(전체는 그대로).
        const pool = category && category !== '전체'
          ? (rows || []).filter(item => (window.GaemiGTPNewsWidget?.categoriesOf?.(item) || []).includes(category))
          : (rows || []);
        for (const item of search ? findNews(pool, search.query, search.selection) : pool) {
          const body = String(item.display_body || item.body || item.summary || item.title || '').trim();
          if (!body) continue;
          const marks = window.GaemiGTPTickerMarks?.forNewsList(item) || [];
          const date = formatNewsDate(item);
          // Metadata can arrive later; keep the existing article/actions intact.
          const key = JSON.stringify([item.id, item.sort_timestamp, body, date, marks, item.keyword, item.issues, item.industries, item.image_url, item.editorial_manual ? item.title : '']);
          if (seen.has(key)) continue;
          seen.add(key);
          latest.push({ item, body, key, marks, date });

        }
        if (!latest.length) {
          if (host.isConnected) {
            host.replaceWith(loading);
            host.replaceChildren();
            entries.clear();
          }
          line.classList.remove('animate-pulse');
          line.textContent = search ? '관련 뉴스가 없습니다' : '표시할 뉴스가 없습니다';
          return;
        }
        clearTimeout(loadingTimer);
        if (!host.isConnected) loading.replaceWith(host);
        for (const [key, node] of entries) {
          if (!seen.has(key)) { node.remove(); entries.delete(key); }
        }
        latest.forEach(({ item, body, key, date }, index) => {
          let article = entries.get(key);
          if (!article) {
            article = document.createElement('article');
            article.dataset.chatNewsArticle = String(item.id || '');
            article.className = 'w-full min-w-0';
            if (item.editorial_manual && item.title && item.title.trim() !== body) {
              const headline = document.createElement('h3');
              headline.className = 'font-semibold mb-1';
              headline.textContent = item.title;
              article.appendChild(headline);
            }
            // Keep the full-width body flow; the date follows the last line
            // at the right edge, wrapping only when there is insufficient room.
            const copy = document.createElement('div');
            copy.className = 'gtp-chat-copy break-words';
            copy.style.display = 'flow-root';
            copy.style.textAlign = 'justify';
            copy.style.textAlignLast = 'start';
            if (date?.clock) {
              const time = document.createElement('time');
              time.dataset.chatNewsTime = 'true';
              time.className = 'inline-block whitespace-nowrap text-[#64748b] dark:text-[#a1a1aa]';
              Object.assign(time.style, {fontFamily:'inherit', fontSize:'inherit', fontWeight:'inherit', lineHeight:'inherit', verticalAlign:'baseline', marginInlineEnd:'8px'});
              time.textContent = date.clock;
              if (date.iso) time.dateTime = date.iso;
              copy.appendChild(time);
            }
            const bodyText = document.createElement('span');
            bodyText.dataset.chatNewsBody = 'true';
            // Keep both approved paragraphs visible for domestic popularity analysis only.
            const keepParagraphs = item.article_format === 'kr_popular_published_summary';
            bodyText.textContent = keepParagraphs ? body : body.replace(/\s*[\r\n]+\s*/g, ' ');
            if (keepParagraphs) bodyText.style.whiteSpace = 'pre-wrap';
            copy.appendChild(bodyText);
            article.appendChild(copy);
            if (/^\/news\/editorial-photo\?id=[a-f0-9-]{36}$/.test(item.image_url || '')) {
              const image = document.createElement('img');
              image.src = item.image_url; image.alt = '기사 첨부 사진'; image.loading = 'lazy';
              image.className = 'max-w-full h-auto my-2 rounded-md'; article.appendChild(image);
            }
            // Existing actions retain the original article text, without metadata.
            // Icons are drawn once after the whole list below: drawing them for every article
            // rescanned the page each time and froze the screen for seconds (owner 2026-12-15).
            const actions = window.GaemiGTPFirstReplyActions?.appendFirstReplyActions?.(copy, body, 'news-article', '뉴스', { icons: false, captionItem: item });
            chatArticleText.set(article, body);
            chatArticleItem.set(article, item);
            const dateNode = createNewsDate(date);
            if (dateNode) (actions || article).appendChild(dateNode);
            entries.set(key, article);
          }
          if (host.children[index] !== article) host.insertBefore(article, host.children[index] || null);
        });
        if (window.lucide) window.lucide.createIcons();
        if (initialSearch) {
          initialSearch = false;
          animating = true;
          revealSearchArticles(host, id, () => {
            animating = false;
            if (pendingRows !== null) {
              const next = pendingRows;
              pendingRows = null;
              update(next);
            }
          });
        }
      };
      const initial = source.getItems();
      let waitingForSearch = Boolean(search);
      stopNewsPreview = source.subscribe?.(rows => {
        if (!waitingForSearch) update(rows);
      }) || null;
      if (search) {
        // Preserve the initial search transition; subsequent updates never reanimate.
        loadingTimer = setTimeout(() => {
          waitingForSearch = false;
          if (session?.id === id && loading.isConnected) update(source.getItems());
        }, initial.length ? 350 : 4000);
      } else {
        if (initial.length) update(initial);
        else loadingTimer = setTimeout(() => {
          if (session?.id === id && loading.isConnected) update(source.getItems());
        }, 4000);
      }
      return true;
    }

    function requestNews(query, selection = null, { record = true, all = false, category = '' } = {}) {
      query = String(query || '').trim();
      const area = document.getElementById('chatArea');
      if (!query || !area) return false;
      window.GaemiGTPCenterChatSearch?.enterChatWorkspace?.();
      clearTimeout(loadingTimer);
      stopNewsPreview?.();
      stopNewsPreview = null;
      if (!all) {
        activeStock = selection?.name || query;
        window.GaemiGTPActiveStock = activeStock;
      }
      session = { id: ++nextId, mode: currentAppMode, all, category: all && category ? category : '', stock: all ? null : activeStock, marketSelection: selection, messages: all ? [] : [{role:'user',kind:'search',text:query}] };
      // Do not discard independent calculator/memo/sketch/fortune widgets.
      for (const node of [...area.children]) {
        if (!node.hasAttribute('data-chat-tool-message')) node.remove();
      }
      if (!all) {
        const row = document.createElement('div');
        row.className = 'flex justify-end animate-fade';
        const bubble = document.createElement('div');
        bubble.className = 'bg-[#f1f5f9] dark:bg-[#1e1f24] text-[#0f172a] gtp-dark-text gtp-chat-user px-5 py-3 rounded-2xl border border-[#cbd5e1] dark:border-[#3f3f46]';
        bubble.textContent = query;
        row.appendChild(bubble);
        area.appendChild(row);
      }
      const loading = document.createElement('div');
      loading.className = 'analysis-loading-sequence';
      loading.setAttribute('role','status');
      const line = document.createElement('div');
      line.className = 'gtp-chat-copy font-semibold animate-pulse';
      line.setAttribute('aria-live','polite');
      line.textContent = '조회 중입니다';
      loading.appendChild(line);
      area.appendChild(loading);
      const id = session.id;
      // Both inputs share the existing news source and result renderer.
      // No requests to price, analysis, model, or chart endpoints.
      if (!connectNewsPreview(loading, line, id, all ? null : {query, selection}, session.category)) loadingTimer = setTimeout(() => {
        if (session?.id !== id || !loading.isConnected) return;
        line.classList.remove('animate-pulse');
        line.textContent = all ? '뉴스 검색 기능 준비 중' : '뉴스 데이터를 불러올 수 없습니다';
        // Preview the existing article actions below the body, without fabricating an article.
        if (all) window.GaemiGTPFirstReplyActions?.appendFirstReplyActions?.(line, line.textContent, 'news-preview-' + id, '뉴스');
      }, 4000);
      if (record) {
        const key = 'news-search:' + Date.now().toString(36) + '-' + id;
        const recentId = window.GaemiGTPSidebarHome?.recordRecent?.('stock', query, key, currentAppMode);
        if (recentId) {
          try {
            const history = readObject(CHAT_HISTORY_KEY);
            history[recentId] = { mode:currentAppMode, stock:activeStock, marketSelection:selection, messages:session.messages };
            localStorage.setItem(CHAT_HISTORY_KEY, JSON.stringify(history));
            const recents = readObject(MODE_RECENTS_KEY);
            recents[currentAppMode] = recentId;
            localStorage.setItem(MODE_RECENTS_KEY, JSON.stringify(recents));
          } catch (_) { /* storage unavailable */ }
        }
      }
      window.GaemiGTPWorkspaceShellState?.apply?.();
      window.GaemiGTPWorkspaceShellState?.save?.();
      window.dispatchEvent(new CustomEvent('gaemi:news-search',{detail:{query, name:all ? null : selection?.name || query, symbol:selection?.symbol || null, market:selection?.market || null, scope:all ? 'all' : 'search'}}));
      return true;
    }
    function stopLiveNews() {
      clearTimeout(loadingTimer);
      stopNewsPreview?.();
      stopNewsPreview = null;
    }
    function showAllNews() { return requestNews('뉴스', null, {record:false, all:true}); }
    function showNewsCategory(category) { return requestNews('뉴스', null, {record:false, all:true, category}); }
    function requestStock(stock, selection = null) { return requestNews(stock,selection); }
    function submitQuestion(query) { return requestNews(query); }
    // Old stored conversations remain intact, but reopening them uses only
    // their search term, never their previous AI replies or analysis data.
    function restoreRecentConversation(recentId) {
      const saved = readObject(CHAT_HISTORY_KEY)[recentId];
      if (!saved) return false;
      const query = saved.stock || saved.messages?.find(m=>m.role==='user')?.text;
      if (!query) return false;
      return requestNews(query, saved.marketSelection || null, {record:false});
    }
    function restoreLastConversation() {
      const recentId = readObject(MODE_RECENTS_KEY)[currentAppMode];
      return recentId ? restoreRecentConversation(recentId) : false;
    }
    function getChatState() { return session; }
window.addEventListener('pagehide', () => {
  // 페이지를 떠나거나 새로고침할 때 마지막 실제 UI 상태를 즉시 저장한다.
  // 다음 로드에서 오른쪽 패널의 열림/최대화/폭 상태가 바뀌지 않도록 한다.
  try { window.GaemiGTPWorkspaceShellState?.save?.(); } catch (e) { /* noop */ }
});

window.addEventListener('resize', () => {
  if (!document.body.classList.contains('right-panel-maximized')) {
    window.GaemiGTPRightPanelShell?.setPanelWidth?.();
  }
  window.GaemiGTPWorkspaceShellState?.apply?.();
});

window.GaemiGTPApp = { showAllNews, showNewsCategory, stopLiveNews, requestStock, submitQuestion, getChatState, restoreRecentConversation, restoreLastConversation, switchChatMode, getNewsArticlesForPlay };

document.addEventListener("DOMContentLoaded", () => {
  try {
    window.GaemiGTPWorkspaceInitializer?.initialize?.();
  } catch (e) {
    console.warn('[gaemiGTP] workspace initialization warning:', e);
  }
  if (window.lucide) lucide.createIcons();
});
