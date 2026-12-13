/* News is a center-surface only. Feed data can be supplied later without coupling to live quotes. */
(function () {
  'use strict';
  const main = document.getElementById('mainContent');
  const feed = document.getElementById('gaemiCenterNewsFeed');
  const list = document.getElementById('gaemiCenterNewsList');
  if (!main || !feed || !list) return;

  // Switch only the center presentation. Never unmount or reinitialize broadcast widgets.
  function showView(articleView, homeView = articleView) {
    const hero = document.getElementById('mainHeroView');
    const home = articleView && homeView && !!hero;
    if (hero) {
      hero.hidden = !home;
      hero.classList.toggle('hidden', !home);
    }
    document.body.classList.toggle('analysis-mode', !home);
    main.classList.toggle('is-news-view', !articleView);
    main.classList.toggle('is-article-view', articleView);
    main.classList.toggle('is-chat-home', home);
    feed.hidden = home;
    document.querySelectorAll('[data-center-mode]').forEach(button => {
      const active = button.dataset.centerMode === (articleView ? 'chat' : 'news');
      if (active) button.setAttribute('aria-current', 'page');
      else button.removeAttribute('aria-current');
    });
    window.GaemiGTPWorkspaceState?.save?.();
    window.GaemiGTPWorkspaceShellState?.apply?.();
  }
  function showNews() { showView(false); }
  function showChat() { showView(true); }

  // Preserve both search fields. The next news-feed phase supplies search results;
  // this route never calls the former analysis or AI chat endpoints.
  function submitSearch(inputId) {
    const query = String(document.getElementById(inputId)?.value || '').trim();
    if (!query) return;
    showView(true, false);
    const bottom = document.getElementById('bottomStockInput');
    if (bottom) bottom.value = query;
    const empty = document.getElementById('gaemiCenterNewsEmpty');
    if (empty) {
      empty.textContent = '뉴스 검색 기능 준비 중';
      empty.hidden = false;
    }
    window.dispatchEvent(new CustomEvent('gaemi:news-search', { detail: { query } }));
  }

  function focusSearch() {
    if (!main.classList.contains('is-article-view')) showChat();
    const id = main.classList.contains('is-chat-home') ? 'heroStockInput' : 'bottomStockInput';
    document.getElementById(id)?.focus();
  }

  let pendingScrollTop = 0;
  function restoreScroll(value) {
    pendingScrollTop = Math.max(0, Number(value) || 0);
    requestAnimationFrame(() => { feed.scrollTop = pendingScrollTop; });
  }
  feed.addEventListener('scroll', function () {
    window.GaemiGTPWorkspaceState?.setNewsScrollTop?.(feed.scrollTop);
  }, { passive: true });

  function safeTime(value) {
    if (typeof value === 'string' && /^\d{2}:\d{2}$/.test(value)) return value;
    const date = new Date(value);
    return Number.isFinite(date.getTime()) ?
      new Intl.DateTimeFormat('ko-KR', {hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'Asia/Seoul'}).format(date) : '';
  }

  function setItems(items) {
    const nearTop = feed.scrollTop < 64;
    const rows = Array.isArray(items) ? items.slice() : [];
    rows.sort(function (a, b) {
      const ta = Date.parse(a?.published_at || a?.publishedAt || '') || 0;
      const tb = Date.parse(b?.published_at || b?.publishedAt || '') || 0;
      return tb - ta;
    });
    list.replaceChildren();
    rows.forEach(function (entry) {
      if (!entry || typeof entry.title !== 'string' || !entry.title.trim()) return;
      const row = document.createElement('article');
      row.className = 'gaemi-center-news-item';
      const time = document.createElement('time');
      time.className = 'gaemi-center-news-time';
      time.textContent = safeTime(entry.published_at || entry.publishedAt || entry.time);
      const copy = document.createElement('div');
      copy.className = 'gaemi-center-news-copy';
      const title = document.createElement('h3');
      title.className = 'gaemi-center-news-title';
      title.textContent = entry.title.trim();
      copy.append(title);
      const bodyText = typeof entry.summary === 'string' ? entry.summary : typeof entry.body === 'string' ? entry.body : '';
      if (bodyText.trim()) {
        const description = document.createElement('p');
        description.className = 'gaemi-center-news-description';
        description.textContent = bodyText.trim();
        copy.append(description);
      }
      row.append(time, copy);
      list.append(row);
    });
    document.getElementById('gaemiCenterNewsEmpty').hidden = list.childElementCount > 0;
    if (pendingScrollTop > 0) {
      feed.scrollTop = pendingScrollTop;
      pendingScrollTop = 0;
    } else if (nearTop) feed.scrollTop = 0;
  }

  window.GaemiCenterNews = { showNews: showNews, showChat: showChat, submitSearch, focusSearch, setItems: setItems, restoreScroll: restoreScroll };
}());
