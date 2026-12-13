// gaemiGTP - workspace startup ownership
(function () {
  function initialize() {
    // Sidebar controls stay locked until the saved workspace has been restored.
    window.workspaceUIReady = false;
    const saved = window.GaemiGTPWorkspaceState?.read?.() || null;
    window.GaemiGTPWorkspaceState?.setRestoring?.(true);

    document.body.classList.remove('left-home-open','left-market-open','left-context-open','left-plugin-open','right-panel-open','right-panel-maximized','analysis-mode');
    // All saved center modes now reopen the existing News surface.
    // Preserve the saved panel layout and scroll independently of the retired chat.
    window.GaemiCenterNews?.showNews?.();
    window.GaemiCenterNews?.restoreScroll?.(saved?.newsScrollTop || 0);

    const restoreWorkspace = () => {
      document.body.classList.toggle('right-panel-open', !!saved?.rightPanelOpen);
      document.body.classList.toggle('right-panel-maximized', !!(saved?.rightPanelOpen && saved?.rightPanelMaximized));
      document.body.classList.toggle('left-home-open', !!saved?.leftHomeOpen);
      document.body.classList.toggle('left-market-open', !!saved?.leftMarketOpen);
      document.body.classList.toggle('left-context-open', !!saved?.leftContextOpen);
      document.body.classList.toggle('left-plugin-open', !!saved?.leftPluginOpen);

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
