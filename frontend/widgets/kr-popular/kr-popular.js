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
  function paint(data, error) {
    if (!active?.isConnected) return;
    const out = active.querySelector('.kr-popular__rows');
    if (!out) return;
    const message = active.querySelector('.kr-popular__message');
    active.querySelector('[data-kr-popular-title]').textContent = '인기순위 ' + markets[market].label;
    active.querySelectorAll('[data-kr-popular-market]').forEach(button => {
      button.setAttribute('aria-pressed', String(button.dataset.krPopularMarket === market));
    });
    // Korean broadcast only: display the ten highest signed changes within the original 20.
    const previous = new Map();
    const animate = market === 'kr' && out.dataset.popularMarket === 'kr' &&
      !folded && !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    const scrollTop = out.scrollTop;
    if (animate) {
      for (const [index,node] of Array.from(out.children).entries()) {
        const y = node.getBoundingClientRect?.().top;
        if (node.dataset.popularStock && Number.isFinite(y)) previous.set(node.dataset.popularStock, {y,index,rate:node.dataset.popularRate});
      }
    }
    out.replaceChildren();
    out.dataset.popularMarket = market;
    const used = new Set();
    const allRows = (Array.isArray(data?.items) ? data.items : []).filter(
      r => r && Number.isInteger(r.rank) && r.rank >= 1 && r.rank <= 20 &&
        typeof r.name === 'string' && r.name && !used.has(r.rank) && used.add(r.rank)
    ).sort((a, b) => {
      if (market === 'kr') {
        const ar = missing(a.change_pct) ? -Infinity : a.change_pct;
        const br = missing(b.change_pct) ? -Infinity : b.change_pct;
        if (ar !== br) return ar > br ? -1 : 1;
      }
      return a.rank - b.rank;
    });
    const rows = allRows.slice(0, market === 'kr' && !more ? 10 : 20);
    const moreButton = active.querySelector('[data-kr-popular-more]');
    if (moreButton) {
      moreButton.hidden = folded || market !== 'kr' || allRows.length <= 10;
      moreButton.textContent = more ? '접기' : '더보기';
      moreButton.setAttribute('aria-expanded',String(more));
    }
    const approved = approvalKeywords();
    for (const [index,item] of rows.entries()) {
      const row = document.createElement('li');
      row.className = 'market-stock-row kr-popular__row';
      if (market === 'kr') row.dataset.popularStock = item.name;
      const name = label('market-stock-name', item.name);
      name.title = item.name;
      const rate = item.change_pct;
      const displayed = missing(rate) ? '—' : (rate > 0 ? '+' : '') + rate.toFixed(2) + '%';
      if (market === 'kr') row.dataset.popularRate = displayed;
      const change = label('kr-popular__rate', displayed);
      change.dataset.direction = missing(rate) ? 'none' : rate > 0 ? 'up' : rate < 0 ? 'down' : 'flat';
      const logo = label('market-stock-logo', '');
      logo.setAttribute('aria-hidden', 'true');
      logo.append(label('market-stock-logo-fallback', [...item.name.trim()].slice(0, 2).join('')));
      const content = document.createElement('div');
      content.className = 'market-stock-content market-stock-oneline';
      const quote = document.createElement('span');
      quote.className = 'kr-popular__quote kr-popular__quote--rate';
      quote.append(change);
      const headline = document.createElement('span');
      headline.className = 'kr-popular__headline';
      headline.append(name);
      if (market === 'kr' && typeof item.sector === 'string' && item.sector.trim()) {
        const sector = label('kr-popular__sector', item.sector.trim());
        sector.dataset.direction = change.dataset.direction;
        sector.title = sector.textContent;
        headline.className += ' kr-popular__headline--sector';
        headline.append(sector);
      }
      headline.append(quote);
      const issue = label('market-stock-issue kr-popular__issue', preview && market === 'kr' && item.rank === 1 ? '예시 · 반도체 설비 투자 확대와 차세대 메모리 생산 계획 발표, 주요 협력사 공급 일정과 신규 생산라인 가동 시점도 함께 공개' : (approved.get(exactName(item.name)) || ''));
      if (!preview && market === 'us') {
        issue.dataset.usPopularKeywordSymbol = item.symbol || '';
        issue.textContent = usKeyword(item.symbol);
      } else {
        issue.dataset.krPopularKeywordStock = exactName(item.name);
      }
      issue.title = issue.textContent;
      issue.hidden = !issue.textContent;
      content.append(headline);
      const displayedRank = market === 'kr' ? index + 1 : item.rank;
      row.append(label('market-stock-rank', String(displayedRank).padStart(2, '0')), logo, content, issue);
      out.append(row);
    }
    if (animate && Number.isFinite(scrollTop)) out.scrollTop = scrollTop;
    if (previous.size) {
      const neutral = {backgroundColor:'transparent',boxShadow:'inset 0 0 0 transparent'};
      const accent = up => ({
        backgroundColor:up?'rgba(203,176,103,.24)':'rgba(127,156,214,.24)',
        boxShadow:'inset 4px 0 0 '+(up?'#cbb067':'#7F9CD6')
      });
      for (const [index,row] of Array.from(out.children).entries()) {
        if (typeof row.animate !== 'function') continue;
        const old = previous.get(row.dataset.popularStock);
        const newY = row.getBoundingClientRect().top;
        if (old && Number.isFinite(newY)) {
          const delta = old.y - newY;
          if (old.index !== index && Math.abs(delta) > 1) {
            const flash = accent(index < old.index);
            row.animate([
              {transform:`translateY(${delta}px)`,...flash,zIndex:2},
              {transform:'translateY(0)',...flash,zIndex:2,offset:.72},
              {transform:'translateY(0)',...neutral,zIndex:0}
            ],{duration:1250,easing:'cubic-bezier(.2,.65,.3,1)'});
          } else if (old.rate !== row.dataset.popularRate) {
            const prior=parseFloat(old.rate),next=parseFloat(row.dataset.popularRate);
            if(Number.isFinite(prior)&&Number.isFinite(next)) {
              const flash=accent(next>prior);
              row.animate([{...flash},{...flash,offset:.5},neutral],{duration:1000,easing:'ease-out'});
            }
          }
        } else if (!old) {
          const flash=accent(true);
          row.animate([{opacity:0,transform:'translateX(25px)',...flash},
            {opacity:1,transform:'translateX(0)',...flash,offset:.7},{opacity:1,transform:'translateX(0)',...neutral}],
            {duration:1150,easing:'ease-out'});
        }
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
    if (moreButton) moreButton.hidden = folded || market !== 'kr' || !Array.isArray(last?.items) || last.items.length <= 10;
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
        if (market !== 'kr' || folded) return;
        more = !more;
        paint(last,false);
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
