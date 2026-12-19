/* 뉴스 페이지(/) 첫 화면: 검색창 아래 뉴스 분류 칩(민재 2026-12-19).
   한 줄: 전체·외신·시장·섹터·테마·종목. 분류는 뉴스 위젯 탭과 같은 기준
   (GaemiGTPNewsWidget.categoriesOf). 누르면 가운데에 그 분류 뉴스만 모아 보여 준다(#전체는 전체 뉴스).
   칩은 검색창 아래 빈 공간에 떠 있어 검색창 자리는 그대로다. 방송 페이지는 그대로. */
(function () {
  'use strict';
  if (window.GaemiGTPPageMode !== 'news') return;

  // 한 줄: 뉴스 위젯 큰 탭과 같은 여섯 개(민재 2026-12-19).
  const ROWS = [
    ['전체', '외신', '시장', '섹터', '테마', '종목']
  ];

  function open(label) {
    const app = window.GaemiGTPApp;
    if (label === '전체' || !app?.showNewsCategory) app?.showAllNews?.();
    else app.showNewsCategory(label);
  }

  function render() {
    const center = document.querySelector('#mainHeroView .gaemi-home-center');
    if (!center || center.querySelector('.gaemi-news-categories')) return;
    const nav = document.createElement('nav');
    nav.className = 'gaemi-news-categories';
    nav.setAttribute('aria-label', '뉴스 분류');
    for (const labels of ROWS) {
      const row = document.createElement('div');
      row.className = 'gaemi-news-categories__row';
      for (const label of labels) {
        const chip = document.createElement('button');
        chip.type = 'button';
        chip.className = 'gaemi-sector-chip gaemi-news-category';
        chip.dataset.newsCategory = label;
        chip.textContent = '#' + label;
        chip.addEventListener('click', () => open(label));
        row.appendChild(chip);
      }
      nav.appendChild(row);
    }
    center.appendChild(nav);
  }

  window.GaemiGTPCategoryChips = { render, ROWS };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', render, { once: true });
  else render();
}());
