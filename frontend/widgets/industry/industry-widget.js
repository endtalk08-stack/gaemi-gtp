/* The original sidebar industry map is the one portable DOM node. */
(function () {
  'use strict';

  let industryMap = null;

  function getIndustryMap() {
    if (!industryMap) industryMap = document.getElementById('marketIndustryMap');
    return industryMap;
  }

  function bindHeightHandle(target, map) {
    if (window.GaemiGTPPageMode !== 'broadcast' || target.querySelector('[data-industry-height-handle]')) return;
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.industryHeightHandle = 'true';
    button.title = '끌어서 업종맵 높이 조절, 두 번 클릭하면 자동 맞춤';
    button.setAttribute('aria-label', '업종맵 높이 조절: 위아래 화살표, Home 키로 자동 맞춤');
    let drag = null;
    const setHeight = height => window.GaemiGTPMarketSidebar?.setBroadcastIndustryHeight?.(height);
    const clear = () => { drag = null; button.style.removeProperty('--industry-height-delta'); };
    button.addEventListener('pointerdown', event => {
      if (event.button !== 0) return;
      drag = { id: event.pointerId, y: event.clientY, height: map.getBoundingClientRect().height };
      try { button.setPointerCapture?.(event.pointerId); } catch (_) {}
    });
    button.addEventListener('pointermove', event => {
      if (drag && drag.id === event.pointerId) {
        button.style.setProperty('--industry-height-delta', (event.clientY - drag.y) + 'px');
      }
    });
    button.addEventListener('pointerup', event => {
      if (!drag || drag.id !== event.pointerId) return;
      const delta = event.clientY - drag.y;
      const height = drag.height + delta;
      clear();
      if (Math.abs(delta) >= 3) setHeight(height);
    });
    button.addEventListener('pointercancel', clear);
    button.addEventListener('dblclick', () => setHeight(null));
    button.addEventListener('keydown', event => {
      if (event.key === 'Home') setHeight(null);
      else if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
        setHeight(map.getBoundingClientRect().height + (event.key === 'ArrowDown' ? 24 : -24));
      } else return;
      event.preventDefault();
    });
    target.appendChild(button);
  }

  function mount() {
    const map = getIndustryMap();
    if (!map) return;

    const widgetTarget = document.querySelector('[data-industry-widget-target]');
    const homeSlot = document.getElementById('marketIndustryWidgetSlot');

    if (widgetTarget) {
      if (map.parentElement !== widgetTarget) widgetTarget.prepend(map);
      bindHeightHandle(widgetTarget, map);
    } else if (homeSlot && map.parentElement !== homeSlot) {
      // Removing the plugin returns the same map node to its original sidebar position.
      homeSlot.appendChild(map);
    }

    window.GaemiGTPMarketSidebar?.syncIndustryLayout?.();
  }

  window.GaemiGTPIndustryWidget = { mount };
  document.addEventListener('DOMContentLoaded', mount);
}());
