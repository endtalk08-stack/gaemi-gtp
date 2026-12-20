/* Workspace state — persisted shell layout state only. */
(function () {
  'use strict';

  // Keep the original broadcast key; news must never overwrite it.
  const onNewsPage = () => window.GaemiGTPPageMode === 'news';
  const key = () => document.documentElement.dataset.workspaceKind === 'editorial' ? 'gaemiGTP_workspace_state_editorial_v1' : onNewsPage() ? 'gaemiGTP_workspace_state_news_v1' : 'gaemiGTP_workspace_state_v1';
  let restoring = false;
  let stateNewsScrollTop = 0;

  function read() {
    try {
      const raw = localStorage.getItem(key());
      if (!raw) return null;
      const state = JSON.parse(raw);
      if (state && typeof state === 'object') {
        stateNewsScrollTop = Math.max(0, Number(state.newsScrollTop) || 0);
        return state;
      }
      return null;
    } catch (e) {
      console.warn('[gaemiGTP] workspace state read warning:', e);
      return null;
    }
  }

  // 뉴스 페이지(/)의 News 탭(전체 뉴스)은 새로고침해도 그 탭으로 돌아오게 따로 적어 둔다(민재 2026-12-19).
  // 방송 페이지는 예전처럼 'chat'.
  function chatView() {
    return onNewsPage() && window.GaemiGTPApp?.getChatState?.()?.all === true ? 'all-news' : 'chat';
  }

  function save({ activeStock, currentAppMode } = {}) {
    // Before DOMContentLoaded restoration finishes, layout sync can run from
    // an early resize event. Never let the initial closed DOM overwrite the
    // user's saved workspace before the initializer has reapplied it.
    if (restoring || window.workspaceUIReady !== true) return;
    try {
      const heroView = document.getElementById('mainHeroView');
      const panelOpen = document.body.classList.contains('right-panel-open');
      const state = {
        mode: document.body.classList.contains('analysis-mode') && heroView && heroView.classList.contains('hidden') ? 'analysis' : 'home',
        centerView: document.getElementById('mainContent')?.classList.contains('is-news-view') ? 'news' : (heroView?.classList.contains('hidden') ? chatView() : 'home'),
        newsScrollTop: Number.isFinite(Number(stateNewsScrollTop)) ? Math.max(0, Number(stateNewsScrollTop)) : 0,
        stock: activeStock || '삼성전자',
        leftHomeOpen: document.body.classList.contains('left-home-open'),
        leftMarketOpen: document.body.classList.contains('left-market-open'),
        leftContextOpen: document.body.classList.contains('left-context-open'),
        leftPluginOpen: document.body.classList.contains('left-plugin-open'),
        rightPanelOpen: panelOpen,
        rightPanelMaximized: panelOpen && document.body.classList.contains('right-panel-maximized'),
        appMode: currentAppMode || 'gaemi'
      };
      localStorage.setItem(key(), JSON.stringify(state));
    } catch (e) {
      console.warn('[gaemiGTP] workspace state save warning:', e);
    }
  }

  function setNewsScrollTop(value) {
    stateNewsScrollTop = Math.max(0, Number(value) || 0);
    if (restoring) return;
    const nextTop = stateNewsScrollTop;
    const current = read() || {};
    stateNewsScrollTop = nextTop;
    current.newsScrollTop = nextTop;
    try { localStorage.setItem(key(), JSON.stringify(current)); } catch (e) { /* storage unavailable */ }
  }

  function setRestoring(value) {
    restoring = !!value;
  }

  window.GaemiGTPWorkspaceState = { read, save, setRestoring, setNewsScrollTop };
}());
