/* 거래대금 widget: the one native ranking node moves into the dock card (like the industry map). */
(function () {
  'use strict';

  // Keep the node reference: a removed card detaches it from the document.
  let rankingNode = null;
  function mount() {
    if (!rankingNode) rankingNode = document.getElementById('marketRankingWidget');
    const node = rankingNode;
    if (!node) return;
    const target = document.querySelector('[data-trading-value-target]');
    const home = document.getElementById('marketRankingHome');
    if (target) {
      if (node.parentElement !== target) target.appendChild(node);
    } else if (home && node.parentElement !== home) {
      home.appendChild(node);
    }
    window.GaemiGTPMarketSidebar?.refreshRanking?.();
    fit();
  }

  // In the left sidebar the list fills down to the sidebar's bottom and scrolls inside.
  // Elsewhere it keeps the industry widget's height (CSS variable).
  function fit() {
    const list = document.getElementById('marketRankingList');
    if (!list) return;
    const sidebar = list.closest('#leftMarketSidebar');
    if (!sidebar) { list.style.maxHeight = ''; return; }
    const box = list.closest('.overflow-y-auto') || sidebar;
    const bottom = box.getBoundingClientRect().bottom;
    const top = list.getBoundingClientRect().top + box.scrollTop;
    const more = list.parentElement?.querySelector('.gtv-more');
    const height = Math.floor(bottom - top - 12 - (more ? more.offsetHeight + 12 : 0));
    list.style.maxHeight = height >= 160 ? height + 'px' : '';
  }

  window.addEventListener('resize', fit);
  window.addEventListener('gaemi:widget-placement', () => requestAnimationFrame(fit));
  window.addEventListener('gaemi:widget-change', () => requestAnimationFrame(fit));
  document.addEventListener('DOMContentLoaded', () => {
    const sidebar = document.getElementById('leftMarketSidebar');
    if (sidebar && window.ResizeObserver) new window.ResizeObserver(() => fit()).observe(sidebar);
  });

  document.addEventListener('click', event => {
    const button = event.target.closest?.('[data-trading-value-toggle],[data-trading-value-close],[data-trading-value-more]');
    if (!button) return;
    if (button.matches('[data-trading-value-more]')) {
      const widget = button.closest('.gtv');
      const expanded = !widget.classList.contains('is-expanded');
      widget.classList.toggle('is-expanded', expanded);
      button.textContent = expanded ? '접기' : '더보기';
      button.setAttribute('aria-expanded', String(expanded));
      if (!expanded) document.getElementById('marketRankingList')?.scrollTo?.(0, 0);
      fit();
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
  });

  window.GaemiGTPTradingValueWidget = { mount, fit };
  document.addEventListener('DOMContentLoaded', mount);
}());
