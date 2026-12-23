(function () {
  'use strict';
  const MARKET_KEY = 'gaemiGTP_broadcast_popular_market_v1';
  const markets = {
    kr: { label: '국내', endpoint: '/broadcast-data/popular/kr', sample: 'kr-popular-sample.json' },
    us: { label: '해외', endpoint: '/broadcast-data/popular/us', sample: 'us-popular-sample.json' },
  };
  let market = 'kr';
  try { if (localStorage.getItem(MARKET_KEY) === 'us') market = 'us'; } catch (_) {}
  const preview = new URLSearchParams(location.search).get('kr-rank-demo') === '1' &&
    (['localhost', '127.0.0.1'].includes(location.hostname) ||
      /^pr-\d+\.gaemigtp-main\.pages\.dev$/.test(location.hostname));
  const mountSelector = '[data-kr-popular-target]';
  let generation = 0, active, timer, abort, last, mountVisible = false;
  // Restore only the widget placement; start folded on each page load.
  let folded = !preview;
  let more = false;
  const rowParts = new WeakMap();
  const setText = (node,text) => { if (node.textContent !== text) node.textContent = text; };
  const resize = typeof ResizeObserver === 'function' ? new ResizeObserver(() => sync()) : null;
  function label(cls, str) {
    const node = document.createElement('span');
    node.className = cls;
    node.textContent = str;
    return node;
  }
  const missing = value => typeof value !== 'number' || !Number.isFinite(value);
  const visible = node => Boolean(node?.isConnected && node.getClientRects().length && !document.hidden);
  const exactName = value => String(value || '').normalize('NFKC').replace(/\s+/g,'').trim();
  function approvalKeywords() {
    const found = new Map();
    if (preview || market !== 'kr') return found;
    const rows = window.GaemiGTPUsMacroNews?.rows?.() || [];
    for (const row of rows) {
      if (row?.article_format !== 'kr_popular_published_summary' || !row.stock_name ||
          !Number.isFinite(Date.parse(row.published_at)) || Date.now() - Date.parse(row.published_at) >= 86400000) continue;
      const id = exactName(row.stock_name);
      if (!found.has(id) && typeof row.keyword === 'string' && row.keyword.trim()) found.set(id,row.keyword.trim());
    }
    return found;
  }
  function usKeyword(symbol) {
    return window.GaemiGTPUsNewsAi?.keywordsFor?.(symbol)?.[0] || '';
  }
  function refreshVisibleKeywords() {
    if (!active?.isConnected || preview) return;
    if (market === 'us') {
      active.querySelectorAll('[data-us-popular-keyword-symbol]').forEach(issue => {
        issue.textContent = usKeyword(issue.dataset.usPopularKeywordSymbol);
        issue.title = issue.textContent;
        issue.hidden = !issue.textContent;
      });
      return;
    }
    const keywords = approvalKeywords();
    active.querySelectorAll('[data-kr-popular-keyword-stock]').forEach(issue => {
      issue.textContent = keywords.get(issue.dataset.krPopularKeywordStock) || '';
      issue.title = issue.textContent;
      issue.hidden = !issue.textContent;
    });
  }
  function paint(data, error, animateUpdates = true) {
    if (!active?.isConnected) return;
    const out = active.querySelector('.kr-popular__rows');
    if (!out) return;
    const message = active.querySelector('.kr-popular__message');
    active.querySelector('[data-kr-popular-title]').textContent = '인기순위 ' + markets[market].label;
    active.querySelectorAll('[data-kr-popular-market]').forEach(button => {
      button.setAttribute('aria-pressed', String(button.dataset.krPopularMarket === market));
    });
    // Both broadcast markets: display the ten highest signed changes within the original 20.
    const previous = new Map();
    const sameMarket = out.dataset.popularMarket === market;
    const animate = animateUpdates && sameMarket && !folded && !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    const existing = new Map(sameMarket ? Array.from(out.children).map(row=>[row.dataset.popularStock,row]) : []);
    const scrollTop = out.scrollTop;
    if (animate) {
      for (const [index,node] of Array.from(out.children).entries()) {
        const y = node.getBoundingClientRect?.().top;
        if (node.dataset.popularStock && Number.isFinite(y)) previous.set(node.dataset.popularStock, {y,index,rate:node.dataset.popularRate});
      }
    }
    if (!sameMarket) out.replaceChildren();
    out.dataset.popularMarket = market;
    const used = new Set();
    const allRows = (Array.isArray(data?.items) ? data.items : []).filter(
      r => r && Number.isInteger(r.rank) && r.rank >= 1 && r.rank <= 20 &&
        typeof r.name === 'string' && r.name && !used.has(r.rank) && used.add(r.rank)
    ).sort((a, b) => {
      const ar = missing(a.change_pct) ? -Infinity : a.change_pct;
      const br = missing(b.change_pct) ? -Infinity : b.change_pct;
      if (ar !== br) return ar > br ? -1 : 1;
      return a.rank - b.rank;
    });
    const rows = allRows.slice(0, more ? 20 : 10);
    const moreButton = active.querySelector('[data-kr-popular-more]');
    if (moreButton) {
      moreButton.hidden = folded || allRows.length <= 10;
      moreButton.textContent = more ? '접기' : '더보기';
      moreButton.setAttribute('aria-expanded',String(more));
    }
    const approved = approvalKeywords();
    const ordered = [];
    for (const [index,item] of rows.entries()) {
      const identity = market === 'us' ? (item.symbol || item.name) : item.name;
      const displayName = market === 'us' ? (item.display_name || window.GaemiGTPTradingValueNames?.nameFor?.(item.symbol) || item.name) : item.name;
      let row = existing.get(identity), parts = row && rowParts.get(row);
      if (!parts) {
        row = document.createElement('li');
        row.className = 'market-stock-row kr-popular__row';
        const name = label('market-stock-name','');
        const change = label('kr-popular__rate','');
        const logo = label('market-stock-logo','');
        logo.setAttribute('aria-hidden','true');
        const mark = label('market-stock-logo-fallback','');
        logo.append(mark);
        const content = document.createElement('div');
        content.className = 'market-stock-content market-stock-oneline';
        const quote = document.createElement('span');
        quote.className = 'kr-popular__quote kr-popular__quote--rate';
        quote.append(change);
        const headline = document.createElement('span');
        headline.className = 'kr-popular__headline';
        headline.append(name,quote);
        const issue = label('market-stock-issue kr-popular__issue','');
        const rank = label('market-stock-rank','');
        content.append(headline);
        row.append(rank,logo,content,issue);
        parts = {name,mark,change,quote,headline,issue,rank,sector:null};
        rowParts.set(row,parts);
      }
      row.dataset.popularStock = identity;
      const {name,mark,change,quote,headline,issue,rank} = parts;
      setText(name,displayName);
      name.title = item.name;
      setText(mark,[...displayName.trim()].slice(0,2).join(''));
      const rate = item.change_pct;
      const displayed = missing(rate) ? '—' : (rate > 0 ? '+' : '') + rate.toFixed(2) + '%';
      row.dataset.popularRate = displayed;
      setText(change,displayed);
      change.dataset.direction = missing(rate) ? 'none' : rate > 0 ? 'up' : rate < 0 ? 'down' : 'flat';
      const sectorName = typeof item.sector === 'string' ? item.sector.trim() : '';
      if (sectorName) {
        if (!parts.sector) {
          parts.sector = label('kr-popular__sector','');
          // Insert only if the underlying classification is newly available.
          if (typeof headline.insertBefore === 'function') headline.insertBefore(parts.sector,quote);
          else { headline.replaceChildren(); headline.append(name,parts.sector,quote); }
        }
        setText(parts.sector,sectorName);
        parts.sector.title = sectorName;
        parts.sector.dataset.direction = change.dataset.direction;
        headline.className = 'kr-popular__headline kr-popular__headline--sector';
      } else {
        if (parts.sector) { parts.sector.remove(); parts.sector = null; }
        headline.className = 'kr-popular__headline';
      }
      let issueText = preview && market === 'kr' && item.rank === 1 ? '예시 · 반도체 설비 투자 확대와 차세대 메모리 생산 계획 발표, 주요 협력사 공급 일정과 신규 생산라인 가동 시점도 함께 공개' : (approved.get(exactName(item.name)) || '');
      if (!preview && market === 'us') {
        issue.dataset.usPopularKeywordSymbol = item.symbol || '';
        issueText = usKeyword(item.symbol);
      } else {
        issue.dataset.krPopularKeywordStock = exactName(item.name);
      }
      setText(issue,issueText);
      issue.title = issueText;
      issue.hidden = !issueText;
      const displayedRank = index + 1;
      setText(rank,String(displayedRank).padStart(2,'0'));
      ordered.push(row);
    }
    // Do not clear and rebuild the visible list on every quote refresh.
    // Preserve existing elements and move only nodes whose sorted position changed.
    const keep = new Set(ordered);
    for (const old of Array.from(out.children)) {
      if (!keep.has(old)) {
        if (typeof old.remove === 'function') old.remove();
        else if (typeof out.removeChild === 'function') out.removeChild(old);
      }
    }
    for(const [index,row] of ordered.entries()) {
      if(out.children[index]===row) continue;
      if(out.children[index] && typeof out.insertBefore==='function') out.insertBefore(row,out.children[index]);
      else out.append(row);
    }
    if (animate && Number.isFinite(scrollTop)) out.scrollTop = scrollTop;
    if (previous.size) {
      const moves=[], entrants=[];
      for(const [index,row] of ordered.entries()) {
        if(typeof row.animate!=='function') continue;
        const old=previous.get(row.dataset.popularStock);
        if(!old) { entrants.push({row,index}); continue; }
        const delta=old.y-row.getBoundingClientRect().top;
        const prior=parseFloat(old.rate),next=parseFloat(row.dataset.popularRate);
        if(old.index!==index && Math.abs(delta)>1) moves.push({row,index,old,delta,priceChange:Number.isFinite(prior)&&Number.isFinite(next)?Math.abs(next-prior):0});
      }
      // A single unmistakable move: favor the stock whose own rate changed;
      // a new entrant gets the animation if the others merely shift to make room.
      const changed=moves.filter(m=>m.priceChange>0).sort((a,b)=>Math.abs(b.old.index-b.index)-Math.abs(a.old.index-a.index)||b.priceChange-a.priceChange||a.index-b.index);
      const fallback=moves.sort((a,b)=>Math.abs(b.old.index-b.index)-Math.abs(a.old.index-a.index)||a.index-b.index);
      const focus=changed[0] || (!entrants.length ? fallback[0] : null);
      const neutral={backgroundColor:'transparent',boxShadow:'inset 0 0 0 transparent',zIndex:0};
      const accent=up=>({backgroundColor:up?'#50432b':'#2e3955',boxShadow:'inset 4px 0 0 '+(up?'#cbb067':'#7F9CD6'),zIndex:5});
      if(focus) {
        const flash=accent(focus.index<focus.old.index);
        focus.row.animate([
          {transform:`translateY(${focus.delta}px)`,...flash,offset:0},
          {transform:`translateY(${focus.delta}px)`,...flash,offset:.14},
          {transform:'translateY(0)',...flash,offset:.74},
          {transform:'translateY(0)',...neutral,offset:1}
        ],{duration:1900,easing:'ease-in-out'});
      } else if(entrants.length) {
        const row=entrants[0].row,flash=accent(true);
        row.animate([{opacity:0,transform:'translateX(28px)',...flash},
          {opacity:1,transform:'translateX(0)',...flash,offset:.7},{opacity:1,transform:'translateX(0)',...neutral}],
          {duration:1600,easing:'ease-out'});
      }
    }
    let notice = '';
    if (preview) notice = '예시 데이터';
    else if (!rows.length) notice = error ? '아직 키움 데이터를 받지 못했어요.' : '불러오는 중…';
    message.textContent = notice;
    message.hidden = !notice || active.classList.contains('is-folded');
  }
  async function load(myGeneration, signal) {
    if (myGeneration !== generation || signal.aborted || folded || !visible(active)) return;
    const request = new AbortController();
    const cancel = () => request.abort();
    signal.addEventListener('abort', cancel, { once: true });
    const deadline = setTimeout(cancel, 8_000);
    try {
      const selected = markets[market];
      const url = preview ? '/widgets/kr-popular/' + selected.sample : selected.endpoint;
      const res = await fetch(url, { signal: request.signal, cache: 'no-store' });
      const json = res.ok ? await res.json() : null;
      if (!json?.ok || (!preview && json.market !== market) || !Array.isArray(json.items) || !json.items.length) throw Error('unavailable');
      if (myGeneration !== generation || signal.aborted || request.signal.aborted) return;
      last = json;
      paint(last, json.stale === true);
      if (!preview) void window.GaemiGTPUsMacroNews?.load?.();
    } catch {
      if (myGeneration === generation && !signal.aborted) paint(last, true);
    } finally {
      clearTimeout(deadline);
      signal.removeEventListener('abort', cancel);
    }
  }
  function showMarketMenu(open, focusToggle = false) {
    const menu = active?.querySelector('[data-kr-popular-market-menu]');
    const toggle = active?.querySelector('[data-kr-popular-market-toggle]');
    if (!menu || !toggle) return;
    menu.hidden = !open;
    toggle.setAttribute('aria-expanded', String(open));
    if (focusToggle) toggle.focus();
  }
  function applyFold(widget) {
    const toggle = widget.querySelector('[data-kr-popular-toggle]');
    widget.classList.toggle('is-folded', folded);
    toggle.setAttribute('aria-expanded', String(!folded));
    toggle.setAttribute('aria-label', '개미인기종목 ' + (folded ? '펼치기' : '접기'));
    toggle.title = folded ? '펼치기' : '접기';
    widget.querySelector('.kr-popular__rows').hidden = folded;
    const message = widget.querySelector('.kr-popular__message');
    message.hidden = folded || !message.textContent;
    const moreButton = widget.querySelector('[data-kr-popular-more]');
    if (moreButton) moreButton.hidden = folded || !Array.isArray(last?.items) || last.items.length <= 10;
  }
  function sync(force = false) {
    const next = document.querySelector(mountSelector);
    const nextVisible = visible(next);
    if (force !== true && next === active && mountVisible === nextVisible) return;
    if (next !== active) {
      resize?.disconnect();
      if (next) resize?.observe(next);
    }
    mountVisible = nextVisible;
    generation++;
    clearInterval(timer);
    timer = 0;
    abort?.abort();
    active = next;
    if (!active) return;
    if (!active.querySelector('.kr-popular__rows')) {
      active.className = 'gtv kr-popular';
      active.innerHTML = '<div class="gtv-head" data-widget-drag-handle="kr-popular">' +
        '<span class="gtv-head__title" data-kr-popular-title>인기순위 국내</span>' +
        '<div class="kr-popular__market-control" data-kr-popular-market-control>' +
        '<button type="button" class="gtv-head__button gnw-settings-toggle" data-kr-popular-market-toggle aria-label="국내·해외 선택" title="국내·해외 선택" aria-expanded="false" aria-controls="krPopularMarketMenu"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="5" cy="12" r="1.8"></circle><circle cx="12" cy="12" r="1.8"></circle><circle cx="19" cy="12" r="1.8"></circle></svg></button>' +
        '<div id="krPopularMarketMenu" class="gnw-broadcast-menu kr-popular__market-menu" data-kr-popular-market-menu role="group" aria-label="조회 시장 선택" hidden>' +
        '<button type="button" data-kr-popular-market="kr" aria-pressed="true">국내</button>' +
        '<button type="button" data-kr-popular-market="us" aria-pressed="false">해외</button></div></div>' +
        '<button type="button" class="gtv-head__button" data-kr-popular-toggle aria-expanded="true" aria-controls="krPopularRows" aria-label="개미인기종목 접기" title="접기"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6"></path></svg></button>' +
        '<button type="button" class="gtv-head__button" data-kr-popular-close aria-label="개미인기종목 위젯 닫기" title="닫기"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18 6 6 18"></path><path d="m6 6 12 12"></path></svg></button></div>' +
        '<p class="kr-popular__message" role="status"></p><ol id="krPopularRows" class="kr-popular__rows"></ol>' +
        '<button class="kr-popular__more" type="button" data-kr-popular-more aria-expanded="false" aria-controls="krPopularRows" hidden>더보기</button>';
      active.querySelector('[data-kr-popular-more]').addEventListener('click',()=>{
        if (folded) return;
        more = !more;
        paint(last,false,false);
      });
      active.querySelector('[data-kr-popular-market-toggle]').addEventListener('click', event => {
        showMarketMenu(event.currentTarget.getAttribute('aria-expanded') !== 'true');
      });
      active.querySelector('[data-kr-popular-market-menu]').addEventListener('click', event => {
        const next = event.target.closest('[data-kr-popular-market]')?.dataset.krPopularMarket;
        if (next !== 'kr' && next !== 'us') return;
        showMarketMenu(false, true);
        if (next === market) return;
        market = next;
        more = false;
        last = null;
        try { localStorage.setItem(MARKET_KEY, market); } catch (_) {}
        paint(null, false);
        sync(true);
      });
      active.querySelector('[data-kr-popular-close]').addEventListener('click', () => {
        window.GaemiGTPWidgetDock?.remove?.('kr-popular');
      });
      active.querySelector('[data-kr-popular-toggle]').addEventListener('click', event => {
        folded = !folded;
        applyFold(event.currentTarget.closest(mountSelector));
        sync(true);
      });
      applyFold(active);
      paint(last, false);
    }
    if (folded || !nextVisible) return;
    abort = new AbortController();
    const current = generation;
    const signal = abort.signal;
    void load(current, signal);
    timer = setInterval(() => {
      if (visible(active)) void load(current, signal);
    }, 60_000);
  }
  document.addEventListener('click', event => {
    if (!event.target.closest?.('[data-kr-popular-market-control]')) showMarketMenu(false);
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && active?.querySelector('[data-kr-popular-market-toggle]')?.getAttribute('aria-expanded') === 'true') {
      showMarketMenu(false, true);
    }
  });
  window.addEventListener('gaemi:us-news-ai', refreshVisibleKeywords);
  window.addEventListener('gaemi:widget-change', sync);
  window.addEventListener('gaemi:widget-placement', sync);
  document.addEventListener('visibilitychange', sync);
  function boot() {
    if (preview && window.GaemiGTPPageMode === 'broadcast') {
      // Workspace startup restores the old surface at DOM ready. Preview only:
      // open the broadcast News surface after initialization/restoration.
      let frames = 0;
      const showDemo = () => {
        if (window.workspaceUIReady !== true && ++frames < 120) {
          window.requestAnimationFrame(showDemo);
          return;
        }
        window.GaemiCenterNews?.showNews?.();
        if (!document.body.classList.contains('right-panel-open')) window.toggleRightPanel?.();
        window.GaemiGTPWidgetDock?.add?.('kr-popular');
        window.GaemiGTPWidgetDock?.move?.('kr-popular', 'right', { preserveWorkspace: true });
        sync();
      };
      window.requestAnimationFrame(showDemo);
    }
    sync();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot, { once: true });
  else boot();
}());
