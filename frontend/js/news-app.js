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
      timeZone: 'Asia/Seoul', year: 'numeric', month: '2-digit', day: '2-digit',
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
        return { label: parts.hour + ':' + parts.minute,
          iso: date.toISOString() };
      }
      const clock = String(item.display_time || '').match(/\b(?:[01]?\d|2[0-3]):[0-5]\d\b/);
      return clock ? {label: clock[0], iso: ''} : null;
    }
    function newsMetadataTags(item) {
      // Prefer the existing headline keyword, with existing issue labels as fallback.
      // Never invent a sector or request additional data for the preview.
      const clean = values => [...new Set(values.filter(v => typeof v === 'string')
        .map(v => v.trim().replace(/^#+\s*/, '').trim()).filter(Boolean))];
      const keywords = clean([item.keyword]);
      const issues = clean(Array.isArray(item.issues) ? item.issues : []);
      const sectors = clean(Array.isArray(item.industries) ? item.industries : []);
      return { keywords: keywords.length ? keywords : issues, sectors };
    }
    function createNewsTags(tags) {
      if (!tags.keywords.length && !tags.sectors.length) return null;
      const row = document.createElement('div');
      row.dataset.chatNewsTags = 'true';
      row.className = 'flex flex-wrap items-center gap-2 mt-3 min-w-0';
      for (const [kind, labels] of [['keyword', tags.keywords], ['sector', tags.sectors]]) {
        for (const label of labels) {
          const tag = document.createElement('span');
          tag.dataset.newsTag = kind;
          tag.textContent = label;
          tag.className = 'inline-flex items-center justify-center bg-[#e5e7eb] dark:bg-[#292b30] ' +
            (kind === 'keyword' ? 'text-[#475569] dark:text-[#d1d5db]' : 'text-[#42679c] dark:text-[#8da8ce]');
          Object.assign(tag.style, {
            minHeight: '23px', maxWidth: '100%', padding: '3px 8px',
            boxSizing: 'border-box', borderRadius: '4px', fontSize: '11px',
            fontWeight: '500', lineHeight: '17px', overflowWrap: 'anywhere'
          });
          row.appendChild(tag);
        }
      }
      return row;
    }
    // Temporary UI trial: only the home News shortcut shows the newest three
    // articles. Reuse the shared snapshot and existing per-reply actions.
    function connectNewsPreview(loading, line, id) {
      const source = window.GaemiGTPNewsData;
      if (!source?.getItems) return false;
      const host = document.createElement('div');
      host.className = 'flex flex-col gap-6 w-full min-w-0';
      host.dataset.chatNewsPreview = 'true';
      const entries = new Map();
      const update = rows => {
        if (session?.id !== id || (!loading.isConnected && !host.isConnected)) return;
        const seen = new Set();
        const latest = [];
        for (const item of rows || []) {
          const body = String(item.display_body || item.body || item.summary || item.title || '').trim();
          if (!body) continue;
          const marks = window.GaemiGTPTickerMarks?.forNewsList(item) || [];
          const date = formatNewsDate(item);
          const main = window.GaemiGTPTickerMarks?.forMainCategory(item) || null;
          const category = window.GaemiGTPTickerMarks?.forCategory(item) || null;
          const sub = category?.label !== main?.label ? category : null;
          const tags = newsMetadataTags(item);
          const key = JSON.stringify([item.id, item.sort_timestamp, body, date, marks, main, sub, tags]);
          if (seen.has(key)) continue;
          seen.add(key);
          latest.push({ item, body, key, marks, date, main, sub, tags });
          if (latest.length === 3) break;
        }
        if (!latest.length) {
          if (host.isConnected) {
            host.replaceWith(loading);
            host.replaceChildren();
            entries.clear();
          }
          line.classList.remove('animate-pulse');
          line.textContent = '표시할 뉴스가 없습니다';
          return;
        }
        clearTimeout(loadingTimer);
        if (!host.isConnected) loading.replaceWith(host);
        for (const [key, node] of entries) {
          if (!seen.has(key)) { node.remove(); entries.delete(key); }
        }
        latest.forEach(({ item, body, key, marks, date, main, sub, tags }, index) => {
          let article = entries.get(key);
          if (!article) {
            article = document.createElement('article');
            article.dataset.chatNewsArticle = String(item.id || '');
            article.className = 'w-full min-w-0';
            const header = document.createElement('div');
            header.dataset.chatNewsHeader = 'true';
            header.className = 'flex flex-wrap items-center gap-2 mb-3';
            if (date) {
              const time = document.createElement('time');
              time.className = 'inline-block whitespace-nowrap text-xs text-[#64748b] dark:text-[#a1a1aa]';
              time.textContent = date.label;
              if (date.iso) time.dateTime = date.iso;
              header.appendChild(time);
            }
            const markUi = window.GaemiGTPTickerMarks;
            const badges = [
              ...marks.map(mark => markUi?.create(mark)),
              markUi?.create(main, 'main-category'),
              markUi?.create(sub, 'category')
            ];
            for (const badge of badges) {
              if (!badge) continue;
              badge.style.marginInlineEnd = '0';
              badge.style.flexShrink = '0';
              header.appendChild(badge);
            }
            if (header.childElementCount) article.appendChild(header);
            const copy = document.createElement('div');
            copy.className = 'gtp-chat-copy break-words';
            const bodyText = document.createElement('span');
            bodyText.dataset.chatNewsBody = 'true';
            // Join paragraphs for the Chat list only; stored news and reply actions keep original text.
            bodyText.textContent = body.replace(/\s*[\r\n]+\s*/g, ' ');
            copy.appendChild(bodyText);
            article.appendChild(copy);
            const tagRow = createNewsTags(tags);
            if (tagRow) article.appendChild(tagRow);
            // Existing actions retain the original article text, without metadata.
            window.GaemiGTPFirstReplyActions?.appendFirstReplyActions?.(tagRow || copy, body, 'news-article', '뉴스');
            entries.set(key, article);
          }
          if (host.children[index] !== article) host.insertBefore(article, host.children[index] || null);
        });
        if (window.lucide) window.lucide.createIcons();
      };
      const initial = source.getItems();
      stopNewsPreview = source.subscribe?.(update) || null;
      if (initial.length) update(initial);
      else loadingTimer = setTimeout(() => {
        if (session?.id === id && loading.isConnected) update(source.getItems());
      }, 4000);
      return true;
    }

    function requestNews(query, selection = null, { record = true, all = false } = {}) {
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
      session = { id: ++nextId, mode: currentAppMode, stock: all ? null : activeStock, marketSelection: selection, messages: all ? [] : [{role:'user',kind:'search',text:query}] };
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
      // Temporary transition state until the existing news source is connected.
      // No requests to price, analysis, model, or chart endpoints.
      if (!(all && connectNewsPreview(loading, line, id))) loadingTimer = setTimeout(() => {
        if (session?.id !== id || !loading.isConnected) return;
        line.classList.remove('animate-pulse');
        line.textContent = '뉴스 검색 기능 준비 중';
        // Preview the existing article actions below the body, without fabricating an article.
        window.GaemiGTPFirstReplyActions?.appendFirstReplyActions?.(line, line.textContent, 'news-preview-' + id, all ? '뉴스' : query);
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
    function showAllNews() { return requestNews('뉴스', null, {record:false, all:true}); }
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

window.GaemiGTPApp = { showAllNews, requestStock, submitQuestion, getChatState, restoreRecentConversation, restoreLastConversation, switchChatMode };

document.addEventListener("DOMContentLoaded", () => {
  try {
    window.GaemiGTPWorkspaceInitializer?.initialize?.();
  } catch (e) {
    console.warn('[gaemiGTP] workspace initialization warning:', e);
  }
  if (window.lucide) lucide.createIcons();
});
