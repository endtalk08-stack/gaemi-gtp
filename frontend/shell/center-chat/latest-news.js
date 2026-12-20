/* 뉴스 페이지(/) 첫 화면: 검색창 바로 아래 최신 기사 5개(민재 2026-12-21).
   방송 페이지 검색창 아래 추천 질문 3줄(.gaemi-home-prompts)과 같은 모양·자리에, 질문 대신 최신 기사 5개를 왼쪽 정렬로 둔다.
   글은 Chat 기사 목록과 같은 순서·같은 글(display_body → body → summary → title).
   데이터는 페이지가 이미 받는 뉴스(GaemiGTPNewsData)만 쓴다. 서버를 더 부르지 않는다.
   첫 화면 해시태그(섹터 칩·#전체 줄)는 뺐다(민재 2026-12-21). 누르면 전체 뉴스가 열린다(뉴스 단추와 같음). 방송 페이지는 그대로. */
(function () {
  'use strict';
  if (window.GaemiGTPPageMode !== 'news') return;

  const COUNT = 5;

  function textOf(item) {
    return String(item?.display_body || item?.body || item?.summary || item?.title || '').replace(/\s+/g, ' ').trim();
  }

  function latest(items) {
    const out = [];
    const seen = new Set();
    for (const item of Array.isArray(items) ? items : []) {
      const text = textOf(item);
      if (!text || seen.has(text)) continue;
      seen.add(text);
      out.push(text);
      if (out.length >= COUNT) break;
    }
    return out;
  }

  let lastKey = null;
  function render() {
    const box = document.querySelector('#mainHeroView .gaemi-home-prompts');
    if (!box) return;
    const lines = latest(window.GaemiGTPNewsData?.getItems?.() || []);
    const key = lines.join('\n');
    if (key === lastKey) return;
    lastKey = key;
    box.classList.add('is-latest-news');
    box.setAttribute('aria-label', '최신 뉴스');
    box.hidden = lines.length === 0;
    box.replaceChildren(...lines.map(text => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'gaemi-latest-news';
      button.textContent = text;
      button.title = text;
      button.addEventListener('click', () => window.GaemiGTPApp?.showAllNews?.());
      return button;
    }));
  }

  function start() {
    render();
    // 페이지가 쓰는 뉴스 읽기(30초 TTL)를 같이 쓴다. 새 뉴스가 오면 다시 그린다.
    Promise.resolve(window.GaemiGTPUsMacroNews?.load?.()).then(render, render);
    window.addEventListener('gaemi:us-news-ai', render);
    window.addEventListener('gaemi:news-data-changed', render);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();

  window.GaemiGTPLatestNews = { latest, render, COUNT };
}());
