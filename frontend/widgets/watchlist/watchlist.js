/* 관심종목 (뉴스 페이지 / 만, 민재 2026-12-19).
   왼쪽 사이드바는 오른쪽 위젯과 같은 모양의 "관심종목" 위젯 하나만 둔다(머리줄 이름·접기, 프로젝트·플러그인·최근은 숨김).
   거래대금 줄의 ☆를 누르면 그 종목을 이 브라우저(localStorage)에 저장하고, 관심종목 위젯에
   거래대금과 같은 두 줄(이름 … ★ / 뉴스 키워드)로 보여 준다. ★를 다시 누르면 빠진다.
   서버에 새로 묻는 것은 없다: 이름·로고는 이미 받은 거래대금 줄에서, 키워드는 이미 받은 뉴스(GaemiGTPUsNewsAi)에서 쓴다.
   방송 페이지(/broadcast)는 아무것도 바꾸지 않는다(☆는 모양만). */
(function () {
  'use strict';
  if (window.GaemiGTPPageMode !== 'news') return;

  const KEY = 'gaemiGTP_watchlist_v1';
  const LIMIT = 50;

  function read() {
    try {
      const rows = JSON.parse(localStorage.getItem(KEY) || '[]');
      return Array.isArray(rows)
        ? rows.filter(r => r && typeof r.symbol === 'string' && r.symbol.trim()).slice(0, LIMIT)
        : [];
    } catch (_) { return []; }
  }
  function write(rows) {
    try { localStorage.setItem(KEY, JSON.stringify(rows.slice(0, LIMIT))); } catch (_) { /* storage unavailable */ }
  }
  const has = symbol => read().some(r => r.symbol === symbol);
  function toggle(symbol, name) {
    if (!symbol) return;
    const rows = read();
    const next = rows.some(r => r.symbol === symbol)
      ? rows.filter(r => r.symbol !== symbol)
      : [{ symbol, name: name || symbol }, ...rows];
    write(next);
    paintStars();
    render();
    window.GaemiGTPWatchlist?.refresh?.();  // 왼쪽 "관심종목" 메뉴 목록도 같이
  }

  function starFor(symbol, name) {
    const star = document.createElement('span');
    star.className = 'gwl-star';
    star.dataset.watchStar = symbol;
    star.dataset.watchName = name || symbol;
    star.setAttribute('role', 'button');
    star.tabIndex = 0;
    paintStar(star);
    return star;
  }
  function paintStar(star) {
    const on = has(star.dataset.watchStar);
    star.textContent = on ? '★' : '☆';
    star.classList.toggle('is-on', on);
    star.setAttribute('aria-pressed', String(on));
    star.setAttribute('aria-label', (star.dataset.watchName || '') + (on ? ' 관심종목에서 빼기' : ' 관심종목에 넣기'));
    star.title = on ? '관심종목에서 빼기' : '관심종목에 넣기';
  }
  function paintStars() { document.querySelectorAll('[data-watch-star]').forEach(paintStar); }

  // 거래대금 줄마다 ☆를 붙인다(순위가 새로 오면 줄이 다시 만들어지므로 그때마다).
  function decorateRanking() {
    let added = false;
    document.querySelectorAll('#marketRankingList > .market-stock-row').forEach(row => {
      const symbol = row.dataset.stockSymbol || '';
      if (!symbol || row.querySelector(':scope > [data-watch-star]')) return;
      const name = row.querySelector('.market-stock-name')?.textContent.trim() || row.dataset.stockName || symbol;
      row.appendChild(starFor(symbol, name));
      added = true;
    });
    // 새 순위가 오면 관심종목 줄의 로고도 그 줄에서 다시 가져온다.
    if (added && read().length) render();
  }
  let decorateFrame = 0;
  function scheduleDecorate() {
    if (decorateFrame) return;
    const later = window.requestAnimationFrame || (callback => window.setTimeout(callback, 16));
    decorateFrame = later(() => { decorateFrame = 0; decorateRanking(); });
  }

  function logoFor(symbol) {
    const row = [...document.querySelectorAll('#marketRankingList > .market-stock-row')]
      .find(r => r.dataset.stockSymbol === symbol);
    const logo = row?.querySelector('.market-stock-logo');
    if (logo) return logo.cloneNode(true);
    const mark = document.createElement('span');
    mark.className = 'market-stock-logo';
    const fallback = document.createElement('span');
    fallback.className = 'market-stock-logo-fallback';
    fallback.textContent = symbol.slice(0, 6);
    mark.appendChild(fallback);
    return mark;
  }

  // 오른쪽 위젯(주요일정·거래대금)과 같은 머리줄: 이름 + 접기/펼치기.
  // 자리는 왼쪽 "관심종목" 메뉴(옛 목록 자리)만이다. "일정" 메뉴에는 주요일정만 둔다(민재 2026-12-19).
  function buildCard() {
    const host = document.getElementById('leftContextContent');
    if (!host || document.getElementById('gwlCard')) return;
    const card = document.createElement('section');
    card.id = 'gwlCard';
    card.className = 'gwl-card';
    card.setAttribute('aria-label', '관심종목');
    card.innerHTML = '<div class="gtv-head gwl-head"><span class="gtv-head__title">관심종목</span>'
      + '<button type="button" class="gtv-head__button" data-watchlist-toggle aria-expanded="true" aria-controls="gwlBody"'
      + ' aria-label="관심종목 접기" title="관심종목 접기"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6"></path></svg></button></div>'
      + '<div id="gwlBody"><div class="gwl-list"></div><p class="gwl-empty">거래대금에서 ☆를 누르면 여기에 모여요</p></div>';
    host.replaceChildren(card);
  }
  document.addEventListener('click', event => {
    const button = event.target.closest?.('[data-watchlist-toggle]');
    if (!button) return;
    const open = button.getAttribute('aria-expanded') !== 'false';
    button.setAttribute('aria-expanded', String(!open));
    button.setAttribute('aria-label', '관심종목 ' + (open ? '펼치기' : '접기'));
    button.title = button.getAttribute('aria-label');
    const body = document.getElementById('gwlBody');
    if (body) body.hidden = open;
  });

  function render() {
    const body = document.getElementById('gwlBody');
    if (!body) return;
    const rows = read();
    const list = body.querySelector('.gwl-list');
    const empty = body.querySelector('.gwl-empty');
    if (empty) empty.hidden = rows.length > 0;
    const loader = window.GaemiGTPUsNewsAi;
    list.replaceChildren(...rows.map(item => {
      const row = document.createElement('div');
      row.className = 'gwl-row';
      row.dataset.stockSymbol = item.symbol;
      const name = document.createElement('span');
      name.className = 'gwl-name';
      name.textContent = item.name || item.symbol;
      name.title = item.name || item.symbol;
      const issue = document.createElement('span');
      issue.className = 'gwl-issue';
      loader?.renderKeyword?.(issue, item.symbol);
      row.append(logoFor(item.symbol), name, starFor(item.symbol, item.name), issue);
      return row;
    }));
  }

  function onStar(event) {
    const star = event.target.closest?.('[data-watch-star]');
    if (!star) return false;
    // 줄(종목 열기 버튼) 클릭으로 번지지 않게.
    event.preventDefault();
    event.stopPropagation();
    toggle(star.dataset.watchStar, star.dataset.watchName);
    return true;
  }
  // 거래대금 줄은 버튼이라, 줄의 클릭보다 먼저 잡도록 캡처 단계에서 처리한다.
  document.addEventListener('click', onStar, true);
  document.addEventListener('keydown', event => {
    if (event.key !== 'Enter' && event.key !== ' ') return;
    if (event.target?.matches?.('[data-watch-star]')) onStar(event);
  }, true);

  function start() {
    document.documentElement.classList.add('gaemi-watchlist-on');
    buildCard();
    decorateRanking();
    render();
    // 저장된 관심종목이 있으면 키워드용 뉴스를 읽어 둔다(거래대금과 같은 저장소 파일, 10분 TTL).
    if (read().length) window.GaemiGTPUsNewsAi?.load?.();
    if (window.MutationObserver) {
      new MutationObserver(scheduleDecorate).observe(document.body, { childList: true, subtree: true });
    }
    // 키워드는 뉴스가 새로 오면 다시 그린다(같은 데이터, 추가 요청 없음).
    window.addEventListener('gaemi:us-news-ai', render);
    window.addEventListener('gaemi:news-data-changed', render);
    window.addEventListener('storage', event => { if (event.key === KEY) { paintStars(); render(); } });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();

  // 왼쪽 "관심종목" 메뉴(pages/watchlist)의 GaemiGTPWatchlist와 이름이 겹치지 않게 따로 둔다.
  window.GaemiGTPWatchlistWidget = { read, toggle, has, refresh: () => { paintStars(); render(); } };
}());
