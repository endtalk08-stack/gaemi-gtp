/* Shared desktop width budget for the two sidebars and the five-column market dock. */
(function () {
  'use strict';

  const FALLBACK_COLUMNS = 5;
  const FALLBACK_CARD_MIN_WIDTH = 180;
  const FALLBACK_COLUMN_GAP = 8;
  const FALLBACK_INLINE_PADDING = 12;
  const FALLBACK_CENTER_MAX_WIDTH = (FALLBACK_COLUMNS + 1) * FALLBACK_CARD_MIN_WIDTH +
    FALLBACK_COLUMNS * FALLBACK_COLUMN_GAP + FALLBACK_INLINE_PADDING * 2 - 1;
  const RESIZER_WIDTH = 10;

  function positivePx(value, fallback) {
    const parsed = parseFloat(value);
    return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
  }

  function getCenterMinimumWidth() {
    const dock = document.getElementById('centralWidgetDockBody');
    if (!dock) {
      return FALLBACK_COLUMNS * FALLBACK_CARD_MIN_WIDTH +
        (FALLBACK_COLUMNS - 1) * FALLBACK_COLUMN_GAP +
        FALLBACK_INLINE_PADDING * 2;
    }

    const style = window.getComputedStyle(dock);
    const columns = positivePx(style.getPropertyValue('--central-widget-min-columns'), FALLBACK_COLUMNS);
    const cardMinWidth = positivePx(style.getPropertyValue('--central-widget-min-column-width'), FALLBACK_CARD_MIN_WIDTH);
    const gap = positivePx(style.getPropertyValue('--central-widget-column-gap'), positivePx(style.columnGap, FALLBACK_COLUMN_GAP));
    const paddingLeft = positivePx(style.paddingLeft, FALLBACK_INLINE_PADDING);
    const paddingRight = positivePx(style.paddingRight, FALLBACK_INLINE_PADDING);

    return columns * cardMinWidth + (columns - 1) * gap + paddingLeft + paddingRight;
  }

  function getCenterMaximumWidth() {
    const dock = document.getElementById('centralWidgetDockBody');
    if (!dock) return FALLBACK_CENTER_MAX_WIDTH;
    const style = window.getComputedStyle(dock);
    return positivePx(style.getPropertyValue('--central-widget-max-width'), FALLBACK_CENTER_MAX_WIDTH);
  }

  function getSharedMaxSidebarWidth(viewportWidth = window.innerWidth) {
    const navRail = document.getElementById('leftNavRail');
    const navRailWidth = navRail?.getBoundingClientRect?.().width || 0;
    const available = Number(viewportWidth) - navRailWidth - getCenterMaximumWidth() - RESIZER_WIDTH * 2;
    return Math.max(0, Math.floor(available / 2));
  }

  window.GaemiGTPWorkspaceWidthLimits = Object.freeze({
    getCenterMinimumWidth,
    getCenterMaximumWidth,
    getSharedMaxSidebarWidth,
    RESIZER_WIDTH
  });
}());
