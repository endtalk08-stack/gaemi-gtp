// gaemiGTP - workspace startup ownership
(function () {
  function initialize() {
    // Sidebar controls stay locked until the saved workspace has been restored.
    window.workspaceUIReady = false;
    const saved = window.GaemiGTPWorkspaceState?.read?.() || null;
    window.GaemiGTPWorkspaceState?.setRestoring?.(true);

    document.body.classList.remove('left-home-open','left-market-open','left-context-open','left-plugin-open','right-panel-open','right-panel-maximized','analysis-mode');
    document.getElementById('mainHeroView')?.classList.remove('hidden');
    document.getElementById('mainContent')?.classList.remove('is-news-view');
    document.getElementById('gaemiCenterNewsFeed')?.setAttribute('hidden', '');

    const state = window.GaemiGTPAppState;
    if (typeof saved?.stock === 'string' && saved.stock.trim()) state?.setActiveStock?.(saved.stock.trim());
    if (typeof saved?.appMode === 'string' && ['gaemi', 'info', 'pro'].includes(saved.appMode)) state?.setCurrentAppMode?.(saved.appMode);
    window.GaemiGTPCenterChatSearch?.selectAppMode?.(state?.getCurrentAppMode?.() || 'gaemi');

    // Restore the exact center surface without changing the saved sidebar layout.
    // 뉴스 페이지(/)엔 가운데 위젯 화면이 없어서 저장된 'news'는 첫 화면 그대로 둔다.
    if (saved?.centerView === 'news' && window.GaemiGTPPageMode !== 'news') {
      window.GaemiCenterNews?.showNews?.();
      window.GaemiCenterNews?.restoreScroll?.(saved.newsScrollTop || 0);
    } else if (saved?.centerView === 'all-news' && window.GaemiGTPPageMode === 'news' && window.GaemiCenterNews?.showAllNews) {
      // 뉴스 페이지(/): News 탭에서 새로고침하면 News 탭(전체 뉴스)을 다시 연다.
      window.GaemiCenterNews.showAllNews();
    } else if (saved?.centerView === 'chat' || saved?.centerView === 'all-news') {
      window.GaemiGTPCenterChatSearch?.enterChatWorkspace?.();
      window.GaemiGTPApp?.restoreLastConversation?.();
    }

    const restoreWorkspace = () => {
      document.body.classList.toggle('right-panel-open', !!saved?.rightPanelOpen);
      document.body.classList.toggle('right-panel-maximized', !!(saved?.rightPanelOpen && saved?.rightPanelMaximized));
      document.body.classList.toggle('left-home-open', !!saved?.leftHomeOpen);
      document.body.classList.toggle('left-market-open', !!saved?.leftMarketOpen);
      document.body.classList.toggle('left-context-open', !!saved?.leftContextOpen);
      document.body.classList.toggle('left-plugin-open', !!saved?.leftPluginOpen);

      if (window.GaemiGTPPageMode === 'news') {
        // Old menu entries now return to the fixed schedule sidebar. Keep the user's outer panel visibility.
        document.body.classList.toggle('left-home-open', !!(saved?.leftHomeOpen || saved?.leftMarketOpen || saved?.leftContextOpen || saved?.leftPluginOpen));
        document.body.classList.remove('left-market-open','left-context-open','left-plugin-open','right-panel-maximized');
      }
      if (saved?.leftContextOpen || saved?.leftPluginOpen) document.body.classList.remove('left-market-open');
      if (saved?.leftContextOpen) document.body.classList.remove('left-plugin-open');
      if (saved?.leftPluginOpen) document.body.classList.remove('left-context-open');

      if (!document.body.classList.contains('right-panel-maximized')) window.GaemiGTPRightPanelShell?.setPanelWidth?.();
      window.GaemiGTPWorkspaceShellState?.apply?.();
    };

    requestAnimationFrame(() => {
      requestAnimationFrame(() => {
        restoreWorkspace();
        window.GaemiGTPWorkspaceState?.setRestoring?.(false);
        window.workspaceUIReady = true;
        window.GaemiGTPWorkspaceShellState?.save?.();
      });
    });

    window.GaemiGTPRightPanelShell?.initializeWorkspaceInteractions?.();
  }

  window.GaemiGTPWorkspaceInitializer = { initialize };
})();
