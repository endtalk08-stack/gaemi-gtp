/* Right Panel Shell — independently resizable desktop panel. */
(function () {
  'use strict';

  const RIGHT_WIDTH_KEY = 'gaemiGTP_right_panel_width_v2';
  const DEFAULT_PANEL_WIDTH = 360;
  const MIN_PANEL_WIDTH = 360;
  const RESIZER_WIDTH = 10;

  function getCenterMaximumWidth() {
    return window.GaemiGTPWorkspaceWidthLimits?.getCenterMaximumWidth?.() || 1143;
  }

  function getWorkspace() { return document.getElementById('gaemiWorkspace'); }
  function getWorkAreaWidth() { return Math.max(0, window.innerWidth); }
  function isDesktop() { return window.innerWidth >= 1024; }

  function getMaxPanelWidth() {
    const sharedMax = window.GaemiGTPWorkspaceWidthLimits?.getSharedMaxSidebarWidth?.(getWorkAreaWidth());
    return Math.max(MIN_PANEL_WIDTH, Number.isFinite(sharedMax)
      ? Math.floor(sharedMax)
      : Math.round(getWorkAreaWidth() * 0.25));
  }

  function getLeftReservedWidth() {
    if (!isDesktop()) return 0;
    const body = document.body;
    const leftOpen = body.classList.contains('left-home-open') ||
      body.classList.contains('left-market-open') ||
      body.classList.contains('left-context-open') ||
      body.classList.contains('left-plugin-open');
    if (!leftOpen) return 0;

    const navRail = document.getElementById('leftNavRail');
    const navWidth = navRail ? navRail.getBoundingClientRect().width : 0;
    const leftPanel = [
      ['left-home-open', 'leftSidebarHome'],
      ['left-market-open', 'leftMarketSidebar'],
      ['left-context-open', 'leftContextSidebar'],
      ['left-plugin-open', 'leftPluginSidebar']
    ].map(([className, id]) => body.classList.contains(className) ? document.getElementById(id) : null)
      .find(Boolean);
    const leftWidth = leftPanel ? leftPanel.getBoundingClientRect().width : 0;
    const leftResizer = document.getElementById('leftPanelResizer');
    const leftResizerWidth = leftResizer?.getBoundingClientRect?.().width || RESIZER_WIDTH;
    return navWidth + leftWidth + leftResizerWidth;
  }

  function getSafeMaxPanelWidth() {
    const available = getWorkAreaWidth() - getLeftReservedWidth() -
      RESIZER_WIDTH - getCenterMaximumWidth();
    return Math.max(MIN_PANEL_WIDTH, Math.min(getMaxPanelWidth(), Math.floor(available)));
  }

  function clampWidth(width) {
    const value = Number(width);
    const requested = Number.isFinite(value) ? value : DEFAULT_PANEL_WIDTH;
    return Math.max(MIN_PANEL_WIDTH, Math.min(Math.round(requested), getSafeMaxPanelWidth()));
  }

  function getCurrentPanelWidth() {
    const workspace = getWorkspace();
    const inlineWidth = parseInt(workspace?.style.getPropertyValue('--right-panel-width') || '', 10);
    if (Number.isFinite(inlineWidth) && inlineWidth > 0) return inlineWidth;
    const saved = parseInt(localStorage.getItem(RIGHT_WIDTH_KEY) || '', 10);
    return Number.isFinite(saved) ? saved : DEFAULT_PANEL_WIDTH;
  }

  function applyPanelWidth(width = getCurrentPanelWidth(), persist = false) {
    const workspace = getWorkspace();
    if (!workspace) return null;
    const rounded = clampWidth(width);
    workspace.style.setProperty('--right-panel-width', `${rounded}px`);
    if (persist) localStorage.setItem(RIGHT_WIDTH_KEY, String(rounded));
    return rounded;
  }

  function restorePanelWidth() {
    const saved = parseInt(localStorage.getItem(RIGHT_WIDTH_KEY) || '', 10);
    return applyPanelWidth(Number.isFinite(saved) ? saved : DEFAULT_PANEL_WIDTH, false);
  }

  function setPanelWidth(width) {
    return applyPanelWidth(width === undefined ? getCurrentPanelWidth() : width, false);
  }

  function applyState() { window.GaemiGTPWorkspaceShellState?.apply?.(); }

  function toggle() {
    const isOpen = document.body.classList.contains('right-panel-open');
    if (isOpen) {
      document.body.classList.remove('right-panel-open', 'right-panel-maximized');
    } else {
      if (window.innerWidth < 1024) {
        document.body.classList.remove('left-home-open', 'left-market-open', 'left-context-open', 'left-plugin-open');
      }
      document.body.classList.add('right-panel-open');
    }
    applyState();
    restorePanelWidth();
  }

  function toggleMaximize() {
    if (!document.body.classList.contains('right-panel-open')) {
      if (window.innerWidth < 1024) {
        document.body.classList.remove('left-home-open', 'left-market-open', 'left-context-open', 'left-plugin-open');
      }
      document.body.classList.add('right-panel-open');
    }
    const maximized = document.body.classList.toggle('right-panel-maximized');
    const button = document.querySelector('[data-panel-maximize]');
    if (button) {
      button.setAttribute('aria-label', maximized ? '패널 원래 크기로' : '패널 최대화');
      button.setAttribute('title', maximized ? '패널 원래 크기로' : '패널 최대화');
    }
    if (!maximized) requestAnimationFrame(() => restorePanelWidth());
    applyState();
  }

  function initializeWorkspaceInteractions() {
    const workspace = getWorkspace();
    const panel = document.getElementById('rightPanel');
    const resizer = document.getElementById('rightPanelResizer');
    if (!workspace || !panel || panel.dataset.rightPanelBound === 'true') return;

    restorePanelWidth();
    window.addEventListener('resize', restorePanelWidth);

    if (resizer) {
      resizer.addEventListener('pointerdown', (event) => {
        if (!isDesktop() || !document.body.classList.contains('right-panel-open') ||
            document.body.classList.contains('right-panel-maximized')) return;

        event.preventDefault();
        const startX = event.clientX;
        const startWidth = getCurrentPanelWidth();
        let lastWidth = startWidth;

        const onMove = (moveEvent) => {
          // The panel is anchored to the right edge: dragging the divider left widens it.
          lastWidth = applyPanelWidth(startWidth + startX - moveEvent.clientX, false);
        };
        const onUp = () => {
          window.removeEventListener('pointermove', onMove);
          window.removeEventListener('pointerup', onUp);
          document.body.classList.remove('panel-resizing');
          localStorage.setItem(RIGHT_WIDTH_KEY, String(lastWidth));
        };

        document.body.classList.add('panel-resizing');
        window.addEventListener('pointermove', onMove);
        window.addEventListener('pointerup', onUp);
      });
    }

    panel.dataset.rightPanelBound = 'true';
  }

  window.GaemiGTPRightPanelShell = {
    RIGHT_WIDTH_KEY, getWorkspace, getWorkAreaWidth, getMaxPanelWidth,
    applyPanelWidth, restorePanelWidth, setPanelWidth, toggle, toggleMaximize,
    initializeWorkspaceInteractions
  };
  window.toggleRightPanel = toggle;
  window.toggleRightPanelMaximize = toggleMaximize;
})();