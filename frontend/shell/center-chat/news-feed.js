/* News is a center-surface only. Feed data can be supplied later without coupling to live quotes. */
(function () {
  'use strict';
  const main = document.getElementById('mainContent');
  const feed = document.getElementById('gaemiCenterNewsFeed');
  const list = document.getElementById('gaemiCenterNewsList');
  if (!main || !feed || !list) return;

  // 뉴스 페이지(/)는 상단 탭을 Search · News · Plugin 세 개로 보여 준다(민재 2026-12-19).
  //   Search = 지금 Chat 탭(첫 메인 화면), News = 전체 뉴스(검색창 아래 "뉴스" 버튼과 같은 화면),
  //   Plugin = 지금 News 탭(가운데 위젯 칸). 방송 페이지(/broadcast)는 News · Chat 그대로.
  if (window.GaemiGTPPageMode === 'news') {
    // 뉴스 페이지 표시: Plugin 탭에서는 ▶ 플레이 버튼을 숨긴다(news-feed.css, 민재 2026-12-19).
    document.documentElement.classList.add('gaemi-news-page');
    // 검색창 아래 바로가기 중 뉴스·실시간·프로젝트는 뺀다(민재 2026-12-19). 플러그인·관심종목은 그대로.
    // 뉴스는 상단 News 탭이 같은 화면을 연다.
    // 검색창 위 제목: 위 줄 "FM NEWS"(작게, 넓은 글자 간격), 아래 줄 "어떤 뉴스를 듣고 싶으세요?"(민재 2026-12-19).
    // 위 줄은 제목 위에 떠 있어서(news-feed.css) 검색창 자리는 그대로다.
    document.querySelectorAll('#mainHeroView .gaemi-home-heading').forEach(function (heading) {
      const kicker = document.createElement('span');
      kicker.className = 'gaemi-home-kicker';
      kicker.textContent = 'FM NEWS';
      heading.replaceChildren(kicker, document.createTextNode('어떤 뉴스를 듣고 싶으세요?'));
    });
    // 왼쪽 사이드바 첫 화면(일정) 머리줄도 "일정"(민재 2026-12-19). 메뉴 단추의 aria 이름도 같이.
    document.querySelectorAll('#leftSidebarHome .left-sidebar-home__title').forEach(function (title) {
      if (title.textContent.trim() !== 'gaemiGTP') return;
      title.textContent = '일정';
      const toggle = title.closest('[data-left-sidebar-home-menu-toggle]');
      if (toggle) { toggle.setAttribute('aria-label', '일정 메뉴'); toggle.setAttribute('title', '일정 메뉴'); }
    });
    // 왼쪽 위 메뉴 이름: 메인→일정, 실시간→거래대금(민재 2026-12-19). 순서는 원래대로 일정·거래대금·관심종목·플러그인.
    document.querySelectorAll('#leftSidebarHomeMenu > button').forEach(function (button) {
      const label = button.querySelector('span') || button;
      const rename = { '메인': '일정', '실시간': '거래대금' }[label.textContent.trim()];
      if (rename) label.textContent = rename;
    });
    document.querySelectorAll('.gaemi-home-toolbar__center > button').forEach(function (button) {
      const action = button.getAttribute('onclick') || '';
      if (button.id === 'heroNewsButton' || action.includes("openLeftSidebarSection('market')")
          || action.includes("showLeftSidebarHomeSection('home')")) button.remove();
    });
    document.querySelectorAll('.gaemi-center-mode-nav').forEach(function (nav) {
      const plugin = nav.querySelector('[data-center-mode="news"]');
      const chat = nav.querySelector('[data-center-mode="chat"]');
      if (!plugin || !chat) return;
      chat.textContent = 'Search';
      (plugin.querySelector('span') || plugin).textContent = 'Plugin';
      const allNews = document.createElement('button');
      allNews.type = 'button';
      allNews.dataset.centerMode = 'all-news';
      allNews.textContent = 'News';
      allNews.addEventListener('click', showAllNews);
      nav.insertBefore(chat, plugin);
      nav.insertBefore(allNews, plugin);
    });
  }

  function updateTabs(newsMode) { setActiveTab(newsMode ? 'news' : 'chat'); }
  function setActiveTab(mode) {
    document.querySelectorAll('[data-center-mode]').forEach(function (button) {
      const active = button.dataset.centerMode === mode;
      if (active) button.setAttribute('aria-current', 'page');
      else button.removeAttribute('aria-current');
    });
  }

  function showNews() {
    window.GaemiGTPApp?.stopLiveNews?.();
    document.getElementById('mainHeroView')?.classList.add('hidden');
    document.body.classList.add('analysis-mode');
    main.classList.add('is-news-view');
    feed.hidden = false;
    window.GaemiGTPWorkspaceState?.save?.();
    updateTabs(true);
    // Hiding the hero changes which shared header controls must be visible.
    // Reuse the existing shell-state sync; do not manipulate panel buttons here.
    window.GaemiGTPWorkspaceShellState?.apply?.();
    // 뉴스 페이지(/): Plugin 탭을 여는 순간 거래대금 순위를 바로 읽는다(민재 2026-12-19).
    // 원래는 3초마다 도는 확인을 기다려 늦게 떴다. 읽는 주소·횟수 제한(15초·60초)은 그대로라 서버 부담은 같다.
    if (window.GaemiGTPPageMode === 'news') window.GaemiGTPMarketSidebar?.refreshRanking?.();
  }

  function showChat() {
    main.classList.remove('is-news-view');
    feed.hidden = true;
    updateTabs(false);
    window.GaemiGTPApp?.stopLiveNews?.();
    // The home News shortcut still opens the live article feed independently.
    // Return only the center to Chat home. resetToHome() also closes both side
    // panels, so do not use it for switching between News and Chat.
    document.getElementById('mainHeroView')?.classList.remove('hidden');
    document.body.classList.remove('analysis-mode');
    window.GaemiGTPWorkspaceState?.save?.();
    window.GaemiGTPWorkspaceShellState?.apply?.();
  }

  // 뉴스 페이지의 News 탭: 검색창 아래 "뉴스" 버튼이 여는 전체 뉴스를 그대로 연다.
  function showAllNews() {
    main.classList.remove('is-news-view');
    feed.hidden = true;
    window.GaemiGTPApp?.showAllNews?.();
    setActiveTab('all-news');
    window.GaemiGTPWorkspaceState?.save?.();
    window.GaemiGTPWorkspaceShellState?.apply?.();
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

  window.GaemiCenterNews = { showNews: showNews, showChat: showChat, showAllNews: showAllNews, setItems: setItems, restoreScroll: restoreScroll };
}());
