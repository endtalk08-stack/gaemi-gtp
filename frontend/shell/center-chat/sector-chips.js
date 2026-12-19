/* 뉴스 페이지(/) Search 첫 화면: 검색창 위에 #섹터 동그란 칩(민재 2026-12-19).
   최근 24시간 뉴스에 붙은 섹터만, 뉴스 많은 순으로 최대 9개를 가운데 정렬 1·2·3·2·1 줄(마름모)로 놓는다
   (좁은 화면에서 한 줄이 넘치면 그 줄 안에서 줄바꿈). 누르면 그 섹터 이름으로 검색한다(검색창에 친 것과 같음).
   데이터는 페이지가 이미 받는 뉴스(GaemiGTPNewsData, 저장소 파일)만 쓴다. 방송 페이지는 그대로. */
(function () {
  'use strict';
  if (window.GaemiGTPPageMode !== 'news') return;

  // 1·2·3·2·1 마름모, 모두 9개(민재 2026-12-19: 24개는 위아래가 잘리고 휴대폰에선 한 줄에 3~4개뿐이었다).
  // 맨 위가 뉴스가 가장 많은 섹터, 그다음 많은 순으로 아래 줄을 채운다.
  const ROWS = [1, 2, 3, 2, 1];
  const MAX = ROWS.reduce((a, b) => a + b, 0); // 9
  const DAY = 24 * 60 * 60 * 1000;

  function timeOf(item) {
    const sort = Number(item?.sort_timestamp);
    if (Number.isFinite(sort) && sort > 0) return sort;
    return Date.parse(item?.published_at || item?.publishedAt || '') || 0;
  }
  // 섹터별 최근 24시간 뉴스 수 → 많은 순(같으면 최근 뉴스 순).
  function topSectors(items, now = Date.now()) {
    const counts = new Map();
    for (const item of Array.isArray(items) ? items : []) {
      const at = timeOf(item);
      if (!at || now - at > DAY || at - now > 5 * 60 * 1000) continue;
      const labels = new Set((Array.isArray(item.related_sectors) ? item.related_sectors : [])
        .filter(x => typeof x === 'string').map(x => x.trim()).filter(Boolean));
      for (const label of labels) {
        const entry = counts.get(label) || { label, count: 0, latest: 0 };
        entry.count += 1;
        entry.latest = Math.max(entry.latest, at);
        counts.set(label, entry);
      }
    }
    return [...counts.values()].sort((a, b) => b.count - a.count || b.latest - a.latest).slice(0, MAX).map(e => e.label);
  }

  let host = null;
  let lastKey = '';
  function render() {
    const center = document.querySelector('#mainHeroView .gaemi-home-center');
    if (!center) return;
    if (!host) {
      host = document.createElement('nav');
      host.className = 'gaemi-sector-chips';
      host.setAttribute('aria-label', '최근 24시간 뉴스가 나온 섹터');
      center.prepend(host);
    }
    const labels = topSectors(window.GaemiGTPNewsData?.getItems?.() || []);
    const key = labels.join('|');
    if (key === lastKey && host.childElementCount) return;
    lastKey = key;
    host.hidden = labels.length === 0;
    const rows = [];
    let at = 0;
    for (const size of ROWS) {
      if (at >= labels.length) break;
      rows.push(labels.slice(at, at + size));
      at += size;
    }
    host.replaceChildren(...rows.map(row => {
      const line = document.createElement('div');
      line.className = 'gaemi-sector-chips__row';
      line.append(...row.map(label => {
        const chip = document.createElement('button');
        chip.type = 'button';
        chip.className = 'gaemi-sector-chip';
        chip.dataset.sector = label;
        chip.textContent = '#' + label;
        chip.setAttribute('aria-label', label + ' 뉴스 검색');
        return chip;
      }));
      return line;
    }));
  }

  document.addEventListener('click', event => {
    const chip = event.target.closest?.('.gaemi-sector-chip[data-sector]');
    if (!chip) return;
    window.GaemiGTPCenterChatSearch?.submitChatInput?.(chip.dataset.sector, { enterAnalysis: true });
  });

  function start() {
    render();
    // 섹터는 해외 속보·알파카·자체 뉴스(/news/macro/us, 저장소 파일)에 붙어 온다. 처음 한 번 읽어 두고(30초 TTL),
    // 그 뒤엔 다른 화면이 뉴스를 새로 받을 때마다 다시 그린다.
    Promise.resolve(window.GaemiGTPUsMacroNews?.load?.()).then(render, render);
    window.addEventListener('gaemi:us-news-ai', render);
    window.addEventListener('gaemi:news-data-changed', render);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();

  window.GaemiGTPSectorChips = { topSectors, render };
}());
