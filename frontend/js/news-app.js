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
    function requestNews(query, selection = null, { record = true, all = false } = {}) {
      query = String(query || '').trim();
      const area = document.getElementById('chatArea');
      if (!query || !area) return false;
      window.GaemiGTPCenterChatSearch?.enterChatWorkspace?.();
      clearTimeout(loadingTimer);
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
      loadingTimer = setTimeout(() => {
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
