/* News is a center-surface only. Feed data can be supplied later without coupling to live quotes. */
(function () {
  'use strict';
  const main = document.getElementById('mainContent');
  const feed = document.getElementById('gaemiCenterNewsFeed');
  const list = document.getElementById('gaemiCenterNewsList');
  if (!main || !feed || !list) return;

  // Broadcast header only: keep the existing two controls and their behavior.
  if (window.GaemiGTPPageMode === 'broadcast') {
    document.documentElement.classList.add('gaemi-broadcast-page');
    document.querySelectorAll('[data-center-mode]').forEach(button=>{
      const label=button.dataset.centerMode==='news'?'A':'B';
      const target=button.querySelector('span')||button;
      target.textContent=label;
      button.setAttribute('aria-label',label+(label==='A'?' 뉴스':' 챗'));
    });
    // Keep the original A/B mode controls for compatibility, but expose only
    // the small blinking gaemi switch. The existing showNews/showChat paths
    // remain the single source of truth for the selected center view.
    document.querySelectorAll('.gaemi-center-mode-nav').forEach(nav=>{
      nav.classList.add('is-broadcast-gaemi');
      nav.querySelectorAll('[data-center-mode]').forEach(button=>{ button.hidden=true; });
      const mascot=document.createElement('button');
      mascot.type='button';
      mascot.className='fm-broadcast-gaemi';
      mascot.setAttribute('data-broadcast-gaemi','');
      mascot.innerHTML='<svg class="fm-broadcast-gaemi-drawing" viewBox="0 0 580 440" aria-hidden="true" focusable="false" xmlns="http://www.w3.org/2000/svg"><g fill="none" stroke="currentColor" stroke-width="25" stroke-linecap="round" stroke-linejoin="round"><path d="M58 105 L140 18 L204 151 M376 151 L442 18 L523 103"/><path d="M112 348 A181 181 0 1 1 468 348"/><path d="M9 397 H85 M187 397 H393 M495 397 H571"/><ellipse cx="136" cy="387" rx="45" ry="42"/><ellipse cx="444" cy="387" rx="45" ry="42"/></g><g fill="currentColor"><circle class="fm-broadcast-gaemi-eye" cx="212" cy="326" r="19"/><circle class="fm-broadcast-gaemi-eye" cx="368" cy="326" r="19"/></g></svg>';
      mascot.addEventListener('click',()=>{ if(main.classList.contains('is-news-view'))showChat();else showNews(); });
      nav.append(mascot);
    });
    syncBroadcastGaemi(main.classList.contains('is-news-view'));
  }
  // 뉴스 페이지(/)는 가운데 위 탭 대신 "FM NEWS"만 둔다.
  if (window.GaemiGTPPageMode === 'news') {
    // 뉴스 페이지 표시: Plugin 탭에서는 ▶ 플레이 버튼을 숨긴다(news-feed.css, 민재 2026-12-19).
    document.documentElement.classList.add('gaemi-news-page');
    // The news input does not expose the shared analysis-mode chooser.
    // Keep the hidden shared DOM IDs for legacy mode initialization and broadcast.
    for (const id of ['bottomModeBtn','bottomModeMenu']) {
      const control = document.getElementById(id);
      if (control) { control.hidden = true; control.setAttribute('aria-hidden','true'); }
    }

    // Home and news each have a decorative mascot; neither is a play control.
    // Keep all original header play and voice settings controls unchanged.
    const homeSearch = document.querySelector('#mainHeroView .gaemi-home-search');
    if (homeSearch) {
      const mascot = document.createElement('span');
      mascot.className = 'fm-gaemi-mascot fm-gaemi-mascot--home';
      mascot.setAttribute('aria-hidden', 'true');
      mascot.innerHTML = '<svg class="fm-gaemi-drawing" viewBox="0 0 580 440" aria-hidden="true" focusable="false" xmlns="http://www.w3.org/2000/svg"><g fill="none" stroke="currentColor" stroke-width="15" stroke-linecap="round" stroke-linejoin="round"><path d="M58 105 L140 18 L204 151 M376 151 L442 18 L523 103"/><path d="M112 348 A181 181 0 1 1 468 348"/><path d="M9 397 H85 M187 397 H393 M495 397 H571"/><ellipse cx="136" cy="387" rx="45" ry="42"/><ellipse cx="444" cy="387" rx="45" ry="42"/></g><g fill="currentColor"><circle class="fm-gaemi-eye" cx="212" cy="326" r="17"/><circle class="fm-gaemi-eye" cx="368" cy="326" r="17"/></g></svg>';
      homeSearch.prepend(mascot);
    }
    // 검색창 아래 바로가기 중 뉴스·실시간·프로젝트는 뺀다(민재 2026-12-19). 플러그인·관심종목은 그대로.
    // 뉴스는 상단 News 탭이 같은 화면을 연다.
    // 검색창 위 제목: "어떤 뉴스를 듣고 싶으세요?" 한 줄. FM NEWS는 가운데 위 탭 자리로 올라갔다(민재 2026-12-19).
    document.querySelectorAll('#mainHeroView .gaemi-home-heading').forEach(function (heading) {
      heading.textContent = '어떤 뉴스를 듣고 싶으세요?';
    });
    // 검색창 안 안내 문구 "뉴스를 검색하세요"는 뺀다(민재 2026-12-21). 검색창과 검색 기능은 그대로.
    const heroInput = document.getElementById('heroStockInput');
    if (heroInput) heroInput.placeholder = '';
    // 왼쪽 사이드바 첫 화면(일정) 머리줄도 "일정"(민재 2026-12-19). 메뉴 단추의 aria 이름도 같이.
    document.querySelectorAll('#leftSidebarHome .left-sidebar-home__title').forEach(function (title) {
      if (title.textContent.trim() !== 'gaemiGTP') return;
      title.textContent = 'gaemiFM';
      title.classList.add('is-gaemifm-brand');
      const toggle = title.closest('[data-left-sidebar-home-menu-toggle]');
      if (toggle) { toggle.setAttribute('aria-label', '일정 메뉴'); toggle.setAttribute('title', '일정 메뉴'); }
    });
    // 왼쪽 위 메뉴 이름: 메인→일정, 실시간→거래대금(민재 2026-12-19). 순서는 원래대로 일정·거래대금·관심종목·플러그인.
    document.querySelectorAll('#leftSidebarHomeMenu > button').forEach(function (button) {
      const label = button.querySelector('span') || button;
      const rename = { '메인': '일정', '실시간': '거래대금' }[label.textContent.trim()];
      if (rename) label.textContent = rename;
    });
    // 검색창 아래 바로가기: 일정 · 뉴스 · 플러그인 3개만(민재 2026-12-21). 거래대금·관심종목 단추는 뺀다(왼쪽 위 메뉴엔 그대로).
    // 일정 = 옛 프로젝트 단추(왼쪽 첫 화면), 뉴스 = 전체 뉴스(#heroNewsButton), 플러그인 = 왼쪽 플러그인 메뉴.
    document.querySelectorAll('.gaemi-home-toolbar__center').forEach(function (bar) {
      const find = function (text) {
        return Array.from(bar.children).find(function (b) { return (b.getAttribute('onclick') || '').includes(text); });
      };
      const relabel = function (button, label, icon) {
        if (!button) return null;
        const span = button.querySelector('span');
        if (span) span.textContent = label;
        const mark = button.querySelector('[data-lucide]');
        if (mark) mark.setAttribute('data-lucide', icon);
        return button;
      };
      find("openLeftSidebarSection('market')")?.remove();
      find("openLeftSidebarSection('context')")?.remove();
      const order = [
        relabel(find("showLeftSidebarHomeSection('home')"), '일정', 'calendar'),
        bar.querySelector('#heroNewsButton'),
        find("openLeftSidebarSection('plugin')")
      ].filter(Boolean);
      order.forEach(function (button) { bar.appendChild(button); });
    });
    // Two small top tabs: the original gaemi logo returns home, FM opens the
    // existing all-news feed. Each of the two existing headers knows its view.
    document.querySelectorAll('.gaemi-center-mode-nav').forEach(function (nav) {
      const brand = document.createElement('button');
      brand.type = 'button';
      brand.className = 'gaemi-center-brand';
      brand.innerHTML = '<span class="fm-gaemi-float-body"><img src="assets/gaemi-playing.png?v=20261226-bent" class="fm-gaemi-floating-picture" alt="" draggable="false"><span class="fm-gaemi-round-lid fm-gaemi-round-lid--left"></span><span class="fm-gaemi-round-lid fm-gaemi-round-lid--right"></span></span>';
      brand.title = '개미 FM 첫 화면';
      brand.setAttribute('aria-label', '개미 FM 첫 화면');
      brand.addEventListener('click', showChat);
      const fm = document.createElement('button');
      fm.type = 'button';
      fm.className = 'fm-gaemi-wordmark';
      fm.textContent = 'FM';
      fm.title = '전체 뉴스';
      fm.setAttribute('aria-label', '전체 뉴스');
      fm.addEventListener('click', showAllNews);
      (nav.closest('#mainHeroView') ? brand : fm).setAttribute('aria-current','page');
      nav.classList.add('is-fm-brand');
      nav.replaceChildren(brand, fm);
      // Relocate the existing workspace player (not a new player).
      const player = nav.closest('.gaemi-chat-top')?.querySelector('[data-chat-play]');
      if (player) {
        player.classList.add('fm-news-top-play');
        nav.append(player);
      }
    });
  }

  function syncBroadcastGaemi(newsMode) {
    document.querySelectorAll('[data-broadcast-gaemi]').forEach(button=>{
      const label=newsMode?'채팅 화면으로 전환':'방송 위젯 화면으로 전환';
      button.setAttribute('aria-label',label);
      button.title=label;
    });
  }
  function updateTabs(newsMode) { setActiveTab(newsMode ? 'news' : 'chat'); }
  function setActiveTab(mode) {
    document.querySelectorAll('[data-center-mode]').forEach(function (button) {
      const active = button.dataset.centerMode === mode;
      if (active) button.setAttribute('aria-current', 'page');
      else button.removeAttribute('aria-current');
    });
    syncBroadcastGaemi(mode === 'news');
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
