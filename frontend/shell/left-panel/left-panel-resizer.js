/* Left Sidebar Shell — mirrors the right panel's independent resize behavior. */
(function () {
  'use strict';

  const LEFT_WIDTH_KEY = 'gaemiGTP_left_sidebar_width_v2';
  const DEFAULT_PANEL_WIDTH = 360;
  const MIN_PANEL_WIDTH = 360;
  const RESIZER_WIDTH = 10;

  function getCenterMaximumWidth() {
    return window.GaemiGTPWorkspaceWidthLimits?.getCenterMaximumWidth?.() || 1143;
  }

  function getWorkAreaWidth() { return Math.max(0, window.innerWidth); }
  function isDesktop() { return window.innerWidth >= 1024; }

  function isLeftPanelOpen() {
    const body = document.body;
    return body.classList.contains('left-home-open') ||
      body.classList.contains('left-market-open') ||
      body.classList.contains('left-context-open') ||
      body.classList.contains('left-plugin-open');
  }

  function getMaxLeftWidth() {
    const sharedMax = window.GaemiGTPWorkspaceWidthLimits?.getSharedMaxSidebarWidth?.(getWorkAreaWidth());
    return Math.max(MIN_PANEL_WIDTH, Number.isFinite(sharedMax)
      ? Math.floor(sharedMax)
      : Math.round(getWorkAreaWidth() * 0.25));
  }

  function getRightReservedWidth() {
    const body = document.body;
    if (!body.classList.contains('right-panel-open') ||
        body.classList.contains('right-panel-maximized')) {
      return 0;
    }

    const panel = document.getElementById('rightPanel');
    const resizer = document.getElementById('rightPanelResizer');
    return (panel ? panel.getBoundingClientRect().width : 0) +
      (resizer ? resizer.getBoundingClientRect().width : RESIZER_WIDTH);
  }

  function getSafeMaxLeftWidth() {
    const navRail = document.getElementById('leftNavRail');
    const navWidth = navRail ? navRail.getBoundingClientRect().width : 0;
    const available = getWorkAreaWidth() - navWidth - getRightReservedWidth() -
      RESIZER_WIDTH - getCenterMaximumWidth();
    return Math.max(MIN_PANEL_WIDTH, Math.min(getMaxLeftWidth(), Math.floor(available)));
  }

  function clampWidth(width) {
    const value = Number(width);
    const requested = Number.isFinite(value) ? value : DEFAULT_PANEL_WIDTH;
    return Math.max(MIN_PANEL_WIDTH, Math.min(Math.round(requested), getSafeMaxLeftWidth()));
  }

  function getCurrentLeftWidth() {
    const inlineWidth = parseInt(
      document.documentElement.style.getPropertyValue('--left-sidebar-width') || '', 10
    );
    if (Number.isFinite(inlineWidth) && inlineWidth > 0) return inlineWidth;
    const saved = parseInt(localStorage.getItem(LEFT_WIDTH_KEY) || '', 10);
    return Number.isFinite(saved) ? saved : DEFAULT_PANEL_WIDTH;
  }

  function applyLeftWidth(width = getCurrentLeftWidth(), persist = false) {
    if (!isDesktop()) return null;
    const rounded = clampWidth(width);
    document.documentElement.style.setProperty('--left-sidebar-width', `${rounded}px`);
    if (persist) localStorage.setItem(LEFT_WIDTH_KEY, String(rounded));
    return rounded;
  }

  function restoreLeftWidth() {
    const saved = parseInt(localStorage.getItem(LEFT_WIDTH_KEY) || '', 10);
    return applyLeftWidth(Number.isFinite(saved) ? saved : DEFAULT_PANEL_WIDTH, false);
  }

  function setLeftWidth(width) {
    return applyLeftWidth(width === undefined ? getCurrentLeftWidth() : width, false);
  }

  function initializeLeftPanelResizer() {
    const resizer = document.getElementById('leftPanelResizer');
    if (!resizer || resizer.dataset.leftPanelBound === 'true') return;

    restoreLeftWidth();
    window.addEventListener('resize', restoreLeftWidth);

    if (resizer) {
      resizer.addEventListener('pointerdown', (event) => {
        if (!isDesktop() || !isLeftPanelOpen() ||
            document.body.classList.contains('right-panel-maximized')) return;

        event.preventDefault();
        const startX = event.clientX;
        const startWidth = getCurrentLeftWidth();
        let lastWidth = startWidth;

        const onMove = (moveEvent) => {
          // The panel is anchored to the left edge: dragging the divider right widens it.
          lastWidth = applyLeftWidth(startWidth + moveEvent.clientX - startX, false);
        };
        const onUp = () => {
          window.removeEventListener('pointermove', onMove);
          window.removeEventListener('pointerup', onUp);
          document.body.classList.remove('left-panel-resizing');
          localStorage.setItem(LEFT_WIDTH_KEY, String(lastWidth));
        };

        document.body.classList.add('left-panel-resizing');
        window.addEventListener('pointermove', onMove);
        window.addEventListener('pointerup', onUp);
      });
    }

    if (window.ResizeObserver) {
      const viewportObserver = new window.ResizeObserver(restoreLeftWidth);
      viewportObserver.observe(document.documentElement);
      resizer.__leftPanelViewportObserver = viewportObserver;
    }
    resizer.dataset.leftPanelBound = 'true';
  }

  window.GaemiGTPLeftPanelShell = {
    LEFT_WIDTH_KEY,
    getMaxLeftWidth,
    getCurrentLeftWidth,
    applyLeftWidth,
    restoreLeftWidth,
    setLeftWidth,
    initializeLeftPanelResizer,
  };

  document.addEventListener('DOMContentLoaded', initializeLeftPanelResizer);
}());
