/* 뉴스 페이지(/) 첫 화면: 검색창 아래 뉴스 분류 칩(민재 2026-12-19).
   첫 줄 큰 분류(전체·외신·시장·종목), 둘째 줄 시장 소분류, 셋째 줄 종목 소분류. 분류는 뉴스 위젯 탭과 같은 기준
   (GaemiGTPNewsWidget.categoriesOf). 누르면 가운데에 그 분류 뉴스만 모아 보여 준다(#전체는 전체 뉴스).
   칩은 검색창 아래 빈 공간에 떠 있어 검색창 자리는 그대로다. 방송 페이지는 그대로. */
(function () {
  'use strict';
  if (window.GaemiGTPPageMode !== 'news') return;

  const ROWS = [
    ['전체', '외신', '시장', '종목'],
    ['지수', '지표', '금리', '정책', '국제', '원자재', '비트코인'],
    ['실적', '투자의견', '움직임', '일정', '수급', '계약', '제품', '인수합병']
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
