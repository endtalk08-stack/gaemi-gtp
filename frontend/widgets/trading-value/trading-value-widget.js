/* 거래대금 widget: the one native ranking node moves into the dock card (like the industry map). */
(function () {
  'use strict';

  // PC only: a keyword wider than its cell slides left to show its end instead of "…".
  // Shown 5 s per keyword when a stock rotates several, so the slide fits inside that time.
  const PC_QUERY = '(min-width: 1024px)';
  const MARQUEE_SPEED = 40; // px per second
  function fitKeyword(text) {
    const pc = window.matchMedia?.(PC_QUERY)?.matches === true;
    const shift = pc ? Math.ceil(text.scrollWidth - text.clientWidth) : 0;
    if (shift <= 1 || !text.clientWidth) {
      if (text.classList.contains('is-marquee')) {
        text.classList.remove('is-marquee');
        text.style.removeProperty('--gtv-marquee-shift');
        text.style.removeProperty('--gtv-marquee-time');
      }
      return;
    }
    const symbol = text.closest('[data-stock-symbol]')?.dataset.stockSymbol || '';
    const rotating = (window.GaemiGTPUsNewsAi?.keywordEntriesFor?.(symbol) || []).length > 1;
    // The slide is the middle 60 % of the cycle; with rotation the whole cycle stays under 5 s.
    let seconds = Math.max(4, shift / MARQUEE_SPEED / 0.6);
    if (rotating) seconds = Math.min(seconds, 4.6);
    const value = -shift + 'px';
    if (text.classList.contains('is-marquee') && text.style.getPropertyValue('--gtv-marquee-shift') === value) return;
    text.style.setProperty('--gtv-marquee-shift', value);
    text.style.setProperty('--gtv-marquee-time', seconds.toFixed(2) + 's');
    text.classList.add('is-marquee');
  }
  let fitFrame = 0;
  function fitKeywords() {
    if (fitFrame) return;
    const later = window.requestAnimationFrame || (callback => window.setTimeout(callback, 16));
    fitFrame = later(() => {
      fitFrame = 0;
      rankingNode?.querySelectorAll('.market-stock-issue .ai-stock-keyword-text').forEach(fitKeyword);
    });
  }
  function watchKeywords(node) {
    if (node.dataset.keywordMarquee === 'true') return;
    node.dataset.keywordMarquee = 'true';
    // New rows, and each 5 s keyword change, replace the keyword elements.
    if (window.MutationObserver) new MutationObserver(fitKeywords).observe(node, { childList: true, subtree: true });
    // Showing rows 21-100, folding, resizing the sidebar, and the web font arriving change the widths.
    if (window.ResizeObserver) new ResizeObserver(fitKeywords).observe(node);
    window.addEventListener('resize', fitKeywords);
    document.fonts?.ready?.then(fitKeywords);
    fitKeywords();
  }

  // Keep the node reference: a removed card detaches it from the document.
  let rankingNode = null;
  function mount() {
    if (!rankingNode) rankingNode = document.getElementById('marketRankingWidget');
    const node = rankingNode;
    if (!node) return;
    watchKeywords(node);
    const target = document.querySelector('[data-trading-value-target]');
    const home = document.getElementById('marketRankingHome');
    if (target) {
      if (node.parentElement !== target) target.appendChild(node);
    } else if (home && node.parentElement !== home) {
      home.appendChild(node);
    }
    window.GaemiGTPMarketSidebar?.refreshRanking?.();
  }

  document.addEventListener('click', event => {
    const button = event.target.closest?.('[data-trading-value-toggle],[data-trading-value-close],[data-trading-value-more]');
    if (!button) return;
    if (button.matches('[data-trading-value-more]')) {
      const widget = button.closest('.gtv');
      const expanded = !widget.classList.contains('is-expanded');
      widget.classList.toggle('is-expanded', expanded);
      button.textContent = expanded ? '접기' : '더보기';
      button.setAttribute('aria-expanded', String(expanded));
      // After folding 100 rows back to 20, keep the widget in view.
      if (!expanded) widget.scrollIntoView?.({ block: 'nearest' });
      fitKeywords();
      return;
    }
    if (button.matches('[data-trading-value-close]')) {
      window.GaemiGTPWidgetDock?.remove?.('trading-value');
      return;
    }
    const open = button.getAttribute('aria-expanded') !== 'false';
    button.setAttribute('aria-expanded', String(!open));
    button.setAttribute('aria-label', '거래대금 ' + (open ? '펼치기' : '접기'));
    button.title = button.getAttribute('aria-label');
    const list = document.getElementById(button.getAttribute('aria-controls'));
    if (list) list.hidden = open;
    fitKeywords();
  });

  window.GaemiGTPTradingValueWidget = { mount };
  document.addEventListener('DOMContentLoaded', mount);
}());
