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

    // Home mascot opens the existing all-news view; it is not a play control.
    // Keep all original header play and voice settings controls unchanged.
    const homeSearch = document.querySelector('#mainHeroView .gaemi-home-search');
    if (homeSearch) {
      const mascot = document.createElement('button');
      mascot.type = 'button';
      mascot.className = 'fm-gaemi-mascot fm-gaemi-mascot--home';
      mascot.setAttribute('aria-label', '전체 뉴스 열기');
      mascot.title = '전체 뉴스';
      mascot.addEventListener('click', () => showAllNews(true));
      mascot.innerHTML = '<svg class="fm-gaemi-drawing" viewBox="0 0 580 440" aria-hidden="true" focusable="false" xmlns="http://www.w3.org/2000/svg"><g fill="none" stroke="currentColor" stroke-width="15" stroke-linecap="round" stroke-linejoin="round"><path d="M58 105 L140 18 L204 151 M376 151 L442 18 L523 103"/><path d="M112 348 A181 181 0 1 1 468 348"/><path d="M9 397 H85 M187 397 H393 M495 397 H571"/><ellipse cx="136" cy="387" rx="45" ry="42"/><ellipse cx="444" cy="387" rx="45" ry="42"/></g><g fill="currentColor"><circle class="fm-gaemi-eye" cx="212" cy="326" r="17"/><circle class="fm-gaemi-eye" cx="368" cy="326" r="17"/></g></svg>';
      const caption = document.createElement('div');
      caption.className = 'fm-home-caption';
      caption.setAttribute('data-home-news-caption','');
      caption.setAttribute('role','status');
      caption.hidden = true;
      homeSearch.prepend(caption, mascot);
      const homeCenter=homeSearch.closest('.gaemi-home-center');
      if(homeCenter&&!homeCenter.querySelector('.gaemi-home-slogan')){
        const slogan=document.createElement('div');
        slogan.className='gaemi-home-slogan';
        slogan.setAttribute('aria-label','시장을 읽고, 섹터를 읽고, 재료를 읽고, 나스닥은 시장이고 코스피는 종목이다. CHARTIST MJ. gaemiGTP NEWS. Global Trading Platform');
        slogan.dataset.layout='poster';
        slogan.innerHTML='<div class="gaemi-home-slogan__row gaemi-home-slogan__row--poster-brand"><strong>gaemi<span class="gaemi-home-gtp-lockup">GTP NEWS<svg class="gaemi-home-gtp-expansion" viewBox="0 0 286 18" preserveAspectRatio="none" aria-hidden="true" focusable="false"><text x="0" y="14" textLength="286" lengthAdjust="spacing" fill="currentColor">GLOBAL TRADING PLATFORM</text></svg></span></strong></div><div class="gaemi-home-slogan__row gaemi-home-slogan__row--poster-motto"><span>시장을 읽고</span></div><div class="gaemi-home-slogan__row gaemi-home-slogan__row--poster-motto"><span>섹터를 읽고</span></div><div class="gaemi-home-slogan__row gaemi-home-slogan__row--poster-motto"><span>재료를 읽고</span></div><div class="gaemi-home-slogan__note"><span class="gaemi-home-slogan__quote">나스닥은 시장이고 코스피는 종목이다</span><span class="gaemi-home-slogan__author">CHARTIST MJ</span></div>';
        homeCenter.prepend(slogan);
        // Reserve the actual visible caption/mascot space, not a fixed viewport
        // estimate. Portrait mobile retains its rules; desktop uses the same measured clearance.
        if (typeof window.ResizeObserver === 'function' && typeof window.requestAnimationFrame === 'function') {
          let pending = false;
          const syncRankSpace = () => {
            if (pending) return;
            pending = true;
            window.requestAnimationFrame(() => {
              pending = false;
              const mobile = window.matchMedia?.('(max-width: 640px) and (orientation: portrait)').matches;
              const desktop = window.matchMedia?.('(min-width: 641px) and (min-height: 541px)').matches;
              if (!mobile && !desktop) return;
              const center = homeCenter.getBoundingClientRect();
              const top = slogan.getBoundingClientRect();
              const peek = mascot.getBoundingClientRect();
              if (!center.height || !top.height || !peek.height) return;
              const captionRect = caption.getBoundingClientRect();
              const speaking = !caption.hidden && captionRect.height > 0;
              const short = window.matchMedia('(max-height: 580px)').matches;
              const limit = speaking
                ? Math.min(captionRect.top - (short ? 8 : 14), peek.top - 4)
                : peek.top - 22;
              const rankTop = Math.max(0, Math.ceil(top.bottom - center.top + 12));
              const rankBottom = Math.max(0, Math.ceil(center.bottom - limit));
              homeCenter.style.setProperty('--gaemi-home-rank-top', rankTop + 'px');
              homeCenter.style.setProperty('--gaemi-home-rank-bottom', rankBottom + 'px');
              if (desktop) {
                const available = Math.max(0, center.height - rankTop - rankBottom);
                homeCenter.style.setProperty('--gaemi-home-rank-space', available + 'px');
                const row = slogan.querySelector('.gaemi-home-slogan__row');
                const font = row && parseFloat(window.getComputedStyle(row).fontSize);
                if (Number.isFinite(font) && font > 0) {
                  homeCenter.style.setProperty('--gaemi-home-desktop-rank-base', font + 'px');
                }
              }
            });
          };
          const observer = new window.ResizeObserver(syncRankSpace);
          for (const target of [homeCenter, slogan, homeSearch, mascot, caption]) observer.observe(target);
          window.addEventListener('resize', syncRankSpace, { passive:true });
          syncRankSpace();
        }
      }
    }
    // 검색창 아래 바로가기 중 뉴스·실시간·프로젝트는 뺀다(민재 2026-12-19). 플러그인·관심종목은 그대로.
    // 뉴스는 상단 News 탭이 같은 화면을 연다.
    // The single home-topics renderer owns the news-home heading.
    // News-site composer hint only; search behavior remains unchanged.
    for (const id of ['heroStockInput', 'bottomStockInput']) {
      const input = document.getElementById(id);
      if (input) input.placeholder = 'gaemiGTP에게 물어보세요';
    }
    // 왼쪽 사이드바 첫 화면(일정) 머리줄도 "일정"(민재 2026-12-19). 메뉴 단추의 aria 이름도 같이.
    document.querySelectorAll('#leftSidebarHome .left-sidebar-home__title').forEach(function (title) {
      if (title.textContent.trim() !== 'gaemiGTP') return;
      title.textContent = 'gaemiGTP';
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
    // News site: remove the home shortcuts and calculator/memo/sketch/fortune menu
    // from the composer; the shared broadcast surface is not changed.
    document.querySelectorAll('#mainHeroView .gaemi-home-toolbar__center').forEach(bar => bar.remove());
    document.getElementById('stockToolsMenu')?.remove();
    // Share the news workspace's exact floating character in the home header.
    // The home opens all news; the workspace returns home.
    document.querySelectorAll('.gaemi-center-mode-nav').forEach(function (nav) {
      const isHome=Boolean(nav.closest('#mainHeroView'));
      const brand = document.createElement('button');
      brand.type = 'button';
      brand.className = 'gaemi-center-brand';
      brand.innerHTML = '<span class="fm-gaemi-float-body"><img src="assets/gaemi-playing.png?v=20261226-bent" class="fm-gaemi-floating-picture" alt="" draggable="false"><span class="fm-gaemi-round-lid fm-gaemi-round-lid--left"></span><span class="fm-gaemi-round-lid fm-gaemi-round-lid--right"></span></span>';
      brand.title = isHome?'전체 뉴스 열기':'개미 FM 첫 화면';
      brand.setAttribute('aria-label',brand.title);
      brand.addEventListener('click',isHome?()=>showAllNews(true):showChat);
      nav.hidden=false;
      nav.removeAttribute('aria-hidden');
      nav.classList.add('is-fm-brand');
      nav.replaceChildren(brand);
      if(isHome)return;
      // The same reader and state are shared by the home and news composers.
      // The workspace button is the original node, moved into the former + slot.
      const player = nav.closest('.gaemi-chat-top')?.querySelector('[data-chat-play]');
      const trigger = document.getElementById('stockToolsTrigger');
      const homeMore = document.querySelector('#mainHeroView .gaemi-home-more');
      if (player && homeMore) {
        const homePlayer = player.cloneNode(true);
        homePlayer.classList.add('fm-news-home-play');
        homePlayer.setAttribute('data-home-chat-play','');
        const makeSkip = (direction, label, drawing) => {
          const button = document.createElement('button');
          button.type = 'button';
          button.className = 'fm-news-home-skip';
          button.setAttribute('data-home-news-skip', direction);
          button.setAttribute('aria-label', label);
          button.title = label;
          button.disabled = true;
          button.innerHTML = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + drawing + '</svg>';
          return button;
        };
        const previous = makeSkip('previous','이전 기사','<path d="M6 5v14M19 5 9 12l10 7Z"/>');
        const next = makeSkip('next','다음 기사','<path d="M18 5v14M5 5l10 7-10 7Z"/>');
        homeMore.replaceWith(previous, homePlayer, next);
      }
      if (player && trigger) {
        player.classList.add('fm-news-bottom-play');
        trigger.replaceWith(player);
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
  function showAllNews(thinking = false) {
    main.classList.remove('is-news-view');
    feed.hidden = true;
    window.GaemiGTPApp?.showAllNews?.({thinking});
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
