/* 관심종목 (뉴스 페이지 / 만, 민재 2026-12-19).
   관심종목 위젯은 왼쪽 "일정" 메뉴에 주요일정·거래대금과 같은 모양으로 놓인다(카드는 widget-dock.js, 몸통은 여기서).
   거래대금 줄의 ☆를 누르면 그 종목을 이 브라우저(localStorage)에 저장하고, 관심종목 위젯에
   거래대금과 같은 두 줄(이름 … ★ / 뉴스 키워드)로 보여 준다. ★를 다시 누르면 빠진다.
   서버에 새로 묻는 것은 없다: 이름·로고는 이미 받은 거래대금 줄에서, 키워드는 이미 받은 뉴스(GaemiGTPUsNewsAi)에서 쓴다.
   방송 페이지(/broadcast)는 아무것도 바꾸지 않는다(☆는 모양만). */
(function () {
  'use strict';
  if (window.GaemiGTPPageMode !== 'news') return;

  const KEY = 'gaemiGTP_watchlist_v1';
  const LIMIT = 50;
  const ALERT_KEY = 'gaemiGTP_watchlist_news_alerts_v1';
  const unread = new Set();
  let seenArticles = null;
  function mutedAlerts() {
    try { const rows=JSON.parse(localStorage.getItem(ALERT_KEY)||'[]'); return Array.isArray(rows)?rows:[]; }
    catch (_) { return []; }
  }
  const alertsOn = symbol => !mutedAlerts().includes(symbol);
  function toggleAlert(symbol) {
    const muted=mutedAlerts();
    try { localStorage.setItem(ALERT_KEY,JSON.stringify(alertsOn(symbol)?[...muted,symbol]:muted.filter(s=>s!==symbol))); }
    catch (_) { return; }
    unread.delete(symbol);
    render();
  }
  const normalizedSymbol = s => String(s||'').trim().replace(/^[$#]+/,'').toUpperCase();
  const articleKey = item => String(item.id || item.article_id || item.url || [item.title,item.published_at,item.sort_timestamp].join('|'));
  function updateNewsAlerts() {
    const items=window.GaemiGTPNewsData?.getItems?.() || [];
    if(!items.length)return;
    const current=new Set(items.map(articleKey));
    if(seenArticles){
      const watched=read();
      for(const item of items) {
        if(seenArticles.has(articleKey(item)))continue;
        const symbols=new Set([...(Array.isArray(item.tickers)?item.tickers:[]),item.ai?.symbol,...(window.GaemiGTPTickerMarks?.forNewsList?.(item)||[]).map(m=>m.label)].map(normalizedSymbol));
        for(const stock of watched)if(alertsOn(stock.symbol)&&symbols.has(normalizedSymbol(stock.symbol)))unread.add(stock.symbol);
      }
    }
    seenArticles=current;
  }
  function alertFor(item) {
    const bell=document.createElement('button');
    bell.type='button';
    bell.className='gwl-alert';
    bell.dataset.watchAlert=item.symbol;
    const on=alertsOn(item.symbol);
    bell.setAttribute('aria-pressed',String(on));
    bell.setAttribute('aria-label',(item.name||item.symbol)+' 뉴스 알림 '+(on?'끄기':'켜기'));
    bell.title=bell.getAttribute('aria-label');
    bell.classList.toggle('is-on',on);
    if(on&&unread.has(item.symbol)){
      bell.classList.add('has-news');
      bell.title=(item.name||item.symbol)+' 새 뉴스 있음';
    }
    bell.innerHTML='<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9"/><path d="M10 21a2 2 0 0 0 4 0"/></svg>';
    bell.addEventListener('click',event=>{event.stopPropagation();toggleAlert(item.symbol);});
    return bell;
  }
  function openNews(item) {
    unread.delete(item.symbol);
    const name=item.name||item.symbol;
    const selection={name,symbol:item.symbol,market:/^[0-9][A-Z0-9]{5}$/.test(item.symbol)?'kr':'us'};
    if(typeof window.openStockInChat==='function')window.openStockInChat(name,selection);
    else window.GaemiGTPApp?.requestStock?.(name,selection);
    render();
  }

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
    // Keep legacy name-only entries from the existing context sidebar intact.
    let rows;
    try { const stored=JSON.parse(localStorage.getItem(KEY)||'[]'); rows=Array.isArray(stored)?stored:[]; }
    catch (_) { rows=[]; }
    const next = rows.some(r => r?.symbol === symbol)
      ? rows.filter(r => r?.symbol !== symbol)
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
  function paintStars() {
    document.querySelectorAll('[data-watch-star]').forEach(paintStar);
    document.querySelectorAll('[data-chat-news-stock-watch]').forEach(button=>{
      const on=has(button.dataset.chatNewsStockWatch);
      button.setAttribute('aria-pressed',String(on));
      button.title=on?'관심종목 해제':'관심종목 등록';
    });
  }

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
    const icon=window.GaemiGTPStockMarks?.[symbol];
    if(icon?.path && icon?.color){
      const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
      svg.setAttribute('class','market-stock-logo-image');
      svg.setAttribute('viewBox',icon.viewBox||'0 0 24 24');
      svg.setAttribute('aria-hidden','true');
      const path=document.createElementNS('http://www.w3.org/2000/svg','path');
      path.setAttribute('d',icon.path);
      path.setAttribute('fill','#'+icon.color);
      svg.appendChild(path);mark.appendChild(svg);return mark;
    }
    const fallback = document.createElement('span');
    fallback.className = 'market-stock-logo-fallback';
    fallback.textContent = symbol.slice(0, 6);
    mark.appendChild(fallback);
    return mark;
  }

  // 카드(머리줄: 이름 · 접기 · 닫기)는 위젯 칸(widget-dock.js)이 다른 위젯과 같은 모양으로 만든다.
  // 왼쪽 "일정" 메뉴에 주요일정·거래대금 다음으로 놓이고, 플러그인 목록에서 빼고 넣을 수 있다(민재 2026-12-19).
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
      const name = document.createElement('button');
      name.type = 'button';
      name.className = 'gwl-name';
      name.textContent = item.name || item.symbol;
      name.title = item.name || item.symbol;
      const issue = document.createElement('span');
      issue.className = 'gwl-issue';
      loader?.renderKeyword?.(issue, item.symbol);
      row.append(logoFor(item.symbol), name, alertFor(item), issue);
      row.addEventListener('click',()=>openNews(item));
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
    decorateRanking();
    render();
    // 저장된 관심종목이 있으면 키워드용 뉴스를 읽어 둔다(거래대금과 같은 저장소 파일, 10분 TTL).
    if (read().length) window.GaemiGTPUsNewsAi?.load?.();
    if (window.MutationObserver) {
      new MutationObserver(scheduleDecorate).observe(document.body, { childList: true, subtree: true });
    }
    // Watch the existing snapshot only; no additional quote or news request.
    updateNewsAlerts();
    const onNewsChanged=()=>{updateNewsAlerts();render();};
    window.addEventListener('gaemi:us-news-ai', onNewsChanged);
    window.addEventListener('gaemi:news-data-changed', onNewsChanged);
    window.addEventListener('storage', event => { if (event.key === KEY || event.key === ALERT_KEY) { paintStars(); render(); } });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();

  // 왼쪽 "관심종목" 메뉴(pages/watchlist)의 GaemiGTPWatchlist와 이름이 겹치지 않게 따로 둔다.
  window.GaemiGTPWatchlistWidget = { read, toggle, has, refresh: () => { paintStars(); render(); } };
}());
