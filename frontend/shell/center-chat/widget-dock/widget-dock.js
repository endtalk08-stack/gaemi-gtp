/* Central Widget Dock — presentation shell for data-backed analysis widgets only. */
(function () {
  'use strict';

  const LEGACY_STATE_KEY = 'gaemiGTP_central_widget_dock_v1';
  const BROADCAST_STATE_KEY = 'gaemiGTP_central_widget_dock_broadcast_v2';
  const NEWS_STATE_KEY = 'gaemiGTP_central_widget_dock_news_v1';
  const CENTER_MANUAL_KEY = 'gaemiGTP_broadcast_center_manual_v1';
  const PLACEMENT_KEY = 'gaemiGTP_widget_placements_v1';
  const LEFT_TAB_KEY = 'gaemiGTP_widget_left_tabs_v1';
  // The left sidebar has no tabs: left-placed widgets stack in one slot.
  const TRADING_VALUE_MIGRATION_KEY = 'gaemiGTP_trading_value_widget_added_v1';
  const DRAG_THRESHOLD = 8;
  // Keep the other retired TradingView embeds and night futures disabled.
  const RETIRED_WIDGET_IDS = Object.freeze(["market-ticker-tape","nasdaq-chart","treasury-10y-chart","semiconductor-chart","night-futures"]);
  const MINI_CHART_ORDER = Object.freeze(['skhynix-chart']);
  const isMiniChart = id => MINI_CHART_ORDER.includes(id);
  let activeIds = [];
  let dragState = null;
  let dailyResize = null;
  const DAILY_SIZE_KEY = 'gaemiGTP_daily_chart_size_v2';
  const LEGACY_DAILY_SIZE_KEY = 'gaemiGTP_daily_chart_size_v1';
  // 86px gold + 8px gap + 86px dollar + 8px gap + 56px headline.
  const DAILY_DEFAULT_SIZE = { width: 360, height: 244 };
  let dailySize = { ...DAILY_DEFAULT_SIZE };
  const cards = new Map();
  const placements = new Map();
  // The US industry broadcast embeds the same market cards, not copies
  // or a second data subscription. Standalone selections/placements remain
  // untouched so they can return when the market or widget is changed.
  const INDUSTRY_MARKET_IDS = Object.freeze(['nasdaq-futures', 'wti', 'gold', 'dollar-index', 'us-2y', 'us-10y', 'night-futures', 'btc-usd']);
  let industryMarketHost = null, industryMarketQueued = false;
  // Only the broadcast player groups the quotes. The original cards remain the
  // sole adapters, so grouping never creates a second subscription or changes
  // saved positions in the news or recording workspaces.
  const MARKET_GROUPS = Object.freeze({
    'us-10y': ['us-2y','us-10y'],
    qqq: ['qqq','spy','dia'],
    gold: ['gold','copper'],
    usdkrw: ['dollar-index','usdkrw'],
    'kospi-index': ['kospi-index','kosdaq-index','night-futures']
  });
  const MARKET_GROUP_NAMES = Object.freeze({
    'us-10y':'미국 10년물','us-2y':'미국 2년물',qqq:'QQQ',spy:'SPY',dia:'DIA',
    gold:'금 USDT',copper:'구리 USDT','dollar-index':'달러인덱스',usdkrw:'달러/원','kospi-index':'코스피','kosdaq-index':'코스닥','night-futures':'야간'
  });
  function marketGroupingEnabled() {
    return window.GaemiGTPPageMode === 'broadcast' && !onEditorialPage();
  }
  function groupedOwner(id) {
    if (!marketGroupingEnabled() || activeIds.includes(id)) return null;
    return Object.keys(MARKET_GROUPS).find(owner => activeIds.includes(owner) && owner !== id && MARKET_GROUPS[owner].includes(id)) || null;
  }
  function groupedMembers() {
    return marketGroupingEnabled() ? Object.keys(MARKET_GROUPS).filter(owner=>activeIds.includes(owner)).flatMap(owner=>MARKET_GROUPS[owner]) : [];
  }
  const groupObservers = new Map();
  function syncMarketGroups() {
    const dock = root();
    if (!dock) return;
    let sources = dock.querySelector(':scope > [data-market-group-sources]');
    const members=groupedMembers();
    if (members.length && !sources) {
      sources=document.createElement('div');sources.dataset.marketGroupSources='';sources.hidden=true;dock.append(sources);
    }
    for (const [id, card] of cards) {
      const owner = groupedOwner(id);
      if (owner && sources) {
        card.dataset.marketGroupSource=owner;delete card.dataset.industryMarketEmbedded;
        if(card.parentElement!==sources)sources.append(card);
      } else if (card.hasAttribute('data-market-group-source')) {
        delete card.dataset.marketGroupSource;
        if(activeIds.includes(id)) moveWidget(id,placementFor(id),{restoring:true,preserveWorkspace:true});
      }
    }
    for (const [owner, observer] of groupObservers) {
      if (!members.includes(owner) || !cards.get(owner)?.isConnected) {observer.disconnect();groupObservers.delete(owner);}
    }
    for (const [owner, ids] of Object.entries(MARKET_GROUPS)) {
      const card=cards.get(owner);
      if(!card)continue;
      let group=card.querySelector(':scope > [data-market-group-quotes]');
      if(!members.includes(owner)) {group?.remove();delete card.dataset.marketGroup;continue;}
      if(!group) {
        group=document.createElement('div');group.dataset.marketGroupQuotes='';group.setAttribute('aria-label','시장 시세');
        card.append(group);
      }
      card.dataset.marketGroup=String(ids.length);
      const old=groupObservers.get(owner);old?.disconnect();
      const renderGroup=()=>{
        for (const [i,id] of ids.entries()) {
          const source=cards.get(id);
          let cell=group.children[i];
          if(!cell) {
            cell=document.createElement('div');cell.className='gtp-market-group-cell';cell.dataset.marketGroupCell=id;
            cell.innerHTML='<div class="gtp-market-group-title"><span></span><small></small></div><div class="gtp-market-group-values"><strong></strong><span class="central-widget-card__kospi-change"></span></div>';
            group.append(cell);
          }
          const title=cell.querySelector('.gtp-market-group-title span');
          const status=cell.querySelector('.gtp-market-group-title small');
          const price=source?.querySelector(':scope > .central-widget-card__kospi-body strong');
          const change=source?.querySelector(':scope > .central-widget-card__kospi-body .central-widget-card__kospi-change');
          const statusText=source?.querySelector('[data-treasury-close-status]')?.textContent || '';
          const currentPrice=price?.textContent||'—',currentChange=change?.textContent||'—';
          if(title.textContent!==MARKET_GROUP_NAMES[id])title.textContent=MARKET_GROUP_NAMES[id];
          if(status.textContent!==statusText)status.textContent=statusText;
          status.hidden=!statusText;
          const value=cell.querySelector('.gtp-market-group-values strong');
          const delta=cell.querySelector('.gtp-market-group-values span');
          if(value.textContent!==currentPrice)value.textContent=currentPrice;
          if(delta.textContent!==currentChange)delta.textContent=currentChange;
          for(const dir of ['up','down']) {
            const cls='central-widget-card__kospi-change--'+dir;
            if(delta.classList.contains(cls)!==Boolean(change?.classList.contains(cls)))delta.classList.toggle(cls,Boolean(change?.classList.contains(cls)));
          }
          cell.title=source?.title||MARKET_GROUP_NAMES[id];
          if(id==='spy')cell.title='SPY · S&P 500 ETF';
          if(id==='dia')cell.title='DIA · 다우 ETF';
        }
      };
      renderGroup();
      if(window.MutationObserver){
        const observer=new MutationObserver(renderGroup);
        // Observe exactly the real adapter's fields, never the mirrored group.
        for(const id of ids){
          const source=cards.get(id);
          if(!source)continue;
          for(const part of source.querySelectorAll(':scope > .central-widget-card__kospi-title,:scope > .central-widget-card__kospi-body'))observer.observe(part,{subtree:true,childList:true,characterData:true,attributes:true});
          observer.observe(source,{attributes:true,attributeFilter:['title']});
        }
        groupObservers.set(owner,observer);
      }
    }
  }
  function embeddedIndustryMarketHost() {
    return industryMarketHost?.isConnected && !industryMarketHost.hidden &&
      window.GaemiGTPPageMode === 'broadcast' && !onEditorialPage() &&
      activeIds.includes('industry') && placementFor('industry') === 'center'
      ? industryMarketHost : null;
  }
  function isEmbeddedMarket(id) {
    return Boolean(embeddedIndustryMarketHost() && INDUSTRY_MARKET_IDS.includes(id) && !activeIds.includes(id) && !groupedOwner(id));
  }
  function marketWidgetActive(id) { return activeIds.includes(id) || Boolean(groupedOwner(id)) || isEmbeddedMarket(id); }
  // Display-only mirror of an already selected card. There is one canonical quote
  // widget and data subscription; the user's node never leaves its saved slot.
  const industryMarketMirrors = new Map();
  function removeIndustryMarketMirror(id) {
    const entry=industryMarketMirrors.get(id);
    if(!entry)return;
    entry.observer?.disconnect();
    entry.node.remove();
    industryMarketMirrors.delete(id);
  }
  function industryMarketMirror(id, source) {
    let entry=industryMarketMirrors.get(id);
    if(entry?.source!==source){
      removeIndustryMarketMirror(id);
      const node=document.createElement('article');
      node.className=source.className;
      node.dataset.usBoardMarketId=id;
      node.dataset.industryMarketEmbedded='true';
      node.setAttribute('aria-label',(source.getAttribute('aria-label')||id)+' 방송용 시세');
      let signature='';
      const sync=()=>{
        const parts=[...source.children].filter(el=>el.matches('.central-widget-card__kospi-title,.central-widget-card__kospi-body'));
        const next=parts.map(el=>el.outerHTML).join('');
        if(next===signature)return;
        signature=next;
        const copies=parts.map(part=>{
          const copy=part.cloneNode(true);
          // Cloned quote fields are never attached to quote adapters, DOM IDs or input handlers.
          for(const el of [copy,...copy.querySelectorAll('*')]){
            for(const attr of [...el.attributes])if(attr.name==='id'||attr.name.startsWith('data-')||attr.name.startsWith('on'))el.removeAttribute(attr.name);
          }
          return copy;
        });
        node.querySelectorAll(':scope > .central-widget-card__kospi-title,:scope > .central-widget-card__kospi-body').forEach(el=>el.remove());
        node.prepend(...copies);
      };
      const observer=window.MutationObserver ? new window.MutationObserver(sync) : null;
      observer?.observe(source,{subtree:true,childList:true,characterData:true,attributes:true});
      entry={source,node,observer,sync};
      industryMarketMirrors.set(id,entry);
    }
    entry.sync();
    return entry.node;
  }
  function setIndustryMarketStrip(host) {
    if (industryMarketHost === host) return;
    industryMarketHost = host;
    // Sector mount also runs during dock rendering. Reconcile once afterwards
    // instead of recursively rendering or mutating the saved widget state.
    if (industryMarketQueued) return;
    industryMarketQueued = true;
    Promise.resolve().then(() => {
      industryMarketQueued = false;
      if (window.document?.getElementById('centralWidgetDockBody')) render({ preserveWorkspace: true });
    });
  }


  const EDITORIAL_IDS_KEY = 'gaemiGTP_editorial_dock_ids_v1';
  const EDITORIAL_PLACEMENTS_KEY = 'gaemiGTP_editorial_dock_placements_v1';
  const onEditorialPage = () => document.documentElement.dataset.workspaceKind === 'editorial';
  const placementKey = () => onEditorialPage() ? EDITORIAL_PLACEMENTS_KEY : onNewsPage() ? NEWS_PLACEMENT_KEY : PLACEMENT_KEY;

  function readPlacements() {
    try {
      const value = JSON.parse(localStorage.getItem(placementKey()) || '{}');
      if (!value || typeof value !== 'object' || Array.isArray(value)) return {};
      // Replace the two retired broadcast cards without moving their saved slots.
      if (!onNewsPage() && !onEditorialPage()) for (const [id, meta] of Object.entries(catalog())) {
        if (meta.replacedBy && Object.hasOwn(value,id)) {
          if (!Object.hasOwn(value,meta.replacedBy)) value[meta.replacedBy]=value[id];
          delete value[id];
        }
      }
      // Migrate the briefly added duplicate to the original QQQ placement.
      if (!onNewsPage() && !onEditorialPage() && !Object.hasOwn(value,'qqq') && Object.hasOwn(value,'nasdaq-futures')) value.qqq=value['nasdaq-futures'];
      return Object.fromEntries(Object.entries(value).filter(([id, where]) =>
        catalog()[id] && ['left', 'center', 'right'].includes(where)));
    } catch (_) { return {}; }
  }
  function storedJson(key) {
    try { return JSON.parse(localStorage.getItem(key) || 'null'); } catch (_) { return null; }
  }
  // 뉴스 페이지(/)는 위젯 자리를 따로 저장한다(민재 2026-12-19): 주요일정·거래대금 모두 처음엔 왼쪽 메인(관심종목 아래). 가운데 칸은 없다.
  // 끌어서 옮긴 자리는 뉴스 페이지 몫으로만 저장돼서, 같은 브라우저의 방송 페이지(/broadcast) 배치는 그대로다.
  const NEWS_PLACEMENT_KEY = 'gaemiGTP_widget_placements_news_v1';
  const NEWS_PAGE_DEFAULT = Object.freeze({ schedule: 'left', watchlist: 'right' });
  function onNewsPage() { return window.GaemiGTPPageMode === 'news'; }
  // 왼쪽 "일정" 메뉴의 기본 순서(민재 2026-12-19). 나중에 시장정보·섹터테마·인기종목 위젯이 생기면 이 줄에 끼워 넣는다
  // (계획 순서: 주요일정·시장정보·거래대금·섹터테마·인기종목). 바꾼 순서를 한 번 적용하려면 키 끝 번호를 올린다.
  const NEWS_PAGE_ORDER = Object.freeze(['schedule', 'watchlist']);
  const NEWS_LAYOUT_KEY = 'gaemiGTP_news_layout_v2';
  function newsDefault(id) { return onNewsPage() ? NEWS_PAGE_DEFAULT[id] || '' : ''; }
  function placementFor(id) {
    return placements.get(id) || newsDefault(id) || 'center';
  }
  function savePlacements() {
    try {
      if (onEditorialPage() || onNewsPage()) {
        localStorage.setItem(placementKey(), JSON.stringify(Object.fromEntries(placements)));
        return;
      }
      localStorage.setItem(PLACEMENT_KEY, JSON.stringify(Object.fromEntries(placements)));
      localStorage.removeItem(LEFT_TAB_KEY);
    } catch (_) {}
  }

  // Kept for callers: show the left widget slot only when it holds a widget.
  function syncLeftTabs() {
    document.querySelectorAll('#leftMarketSidebar [data-portable-widget-slot="left"], #leftSidebarHomeDefault [data-portable-widget-slot="left"]').forEach(slot => {
      const visible = slot.children.length > 0;
      slot.hidden = !visible;
      slot.style.display = visible ? 'flex' : 'none';
    });
  }

  // 뉴스 페이지 왼쪽 자리 = 왼쪽 사이드바 "일정" 메뉴(옛 메인). 실시간 칸은 쓰지 않는다.
  function ensureNewsLeftSlot() {
    const sections = document.querySelector('#leftSidebarHomeDefault .left-sidebar-home__sections');
    if (!sections) return null;
    let slot = sections.querySelector(':scope > [data-portable-widget-slot="left"]');
    if (!slot) {
      slot = document.createElement('div');
      slot.dataset.portableWidgetSlot = 'left';
      slot.className = 'gaemi-news-left-slot';
      slot.style.cssText = 'display:flex;flex-direction:column;gap:8px;min-width:0;flex-shrink:0';
    }
    // 위젯 칸은 "일정" 메뉴 맨 위(관심종목도 이 칸 안의 위젯이다).
    if (sections.firstElementChild !== slot) sections.prepend(slot);
    return slot;
  }

  function ensurePortableSlot(where, id) {
    if (where === 'left' && onNewsPage()) {
      const newsSlot = ensureNewsLeftSlot();
      if (newsSlot) return newsSlot;
    }
    if (where === 'left' && id === 'industry') {
      const industrySlot = document.getElementById('marketIndustryWidgetSlot');
      if (industrySlot) return industrySlot;
    }
    const host = where === 'left'
      ? document.getElementById('leftMarketSidebar')
      : document.getElementById('rightPanelContent') || document.getElementById('rightPanel');
    if (!host) return null;
    const selector = '[data-portable-widget-slot="' + where + '"]';
    let slot = host.querySelector(selector);
    if (!slot) {
      slot = document.createElement('div');
      slot.dataset.portableWidgetSlot = where;
      slot.style.cssText = where === 'left'
        ? 'display:flex;flex-direction:column;gap:8px;padding:8px 16px;min-width:0;flex-shrink:0'
        : 'display:flex;flex-direction:column;gap:8px;padding:8px;min-width:0;flex-shrink:0;max-height:70vh;overflow:auto';
      if (where === 'left') {
        const scroll = host.querySelector('.flex-1.overflow-y-auto') || host;
        const industrySlot = document.getElementById('marketIndustryWidgetSlot');
        if (industrySlot?.parentElement === scroll) industrySlot.after(slot);
        else scroll.appendChild(slot);
      } else {
        // The legacy dashboard tab occupies a full viewport, even when empty.
        // Keep portable widgets above it in the panel's own scrolling region.
        host.prepend(slot);
      }
    }
    if (where === 'right') {
      slot.style.maxHeight = 'none';
      slot.style.overflow = 'visible';
      if (host.firstElementChild !== slot) host.prepend(slot);
    }
    return slot;
  }

  // The embedded TradingView chart fills this outer card; only the outer card is resized.
  function boundedDailySize(width, height) {
    return {
      width: Math.min(2400, Math.max(180, Math.round(Number(width) || DAILY_DEFAULT_SIZE.width))),
      height: Math.min(1400, Math.max(180, Math.round(Number(height) || DAILY_DEFAULT_SIZE.height)))
    };
  }
  function loadDailySize() {
    try {
      const saved = JSON.parse(localStorage.getItem(DAILY_SIZE_KEY) || 'null');
      const legacy = JSON.parse(localStorage.getItem(LEGACY_DAILY_SIZE_KEY) || 'null');
      if (saved) dailySize = boundedDailySize(saved.width, saved.height);
      else if (legacy) dailySize = boundedDailySize(legacy.width, DAILY_DEFAULT_SIZE.height);
    } catch (_) {}
  }
  function saveDailySize() {
    try { localStorage.setItem(DAILY_SIZE_KEY, JSON.stringify(dailySize)); } catch (_) {}
  }
  function applyDailySize(card = cards.get('daily-chart')) {
    if (!card) return;
    card.style.setProperty('--daily-chart-width', dailySize.width + 'px');
    card.style.setProperty('--daily-chart-height', dailySize.height + 'px');
    const parent = card.parentElement;
    if (parent === body()) {
      // Reserve only the required grid tracks, clamped to the actual available columns.
      const style = window.getComputedStyle(parent);
      const tracks = (style.gridTemplateColumns || '').trim().split(/\s+/).map(v => /^\d+(?:\.\d+)?px$/.test(v) ? parseFloat(v) : 0).filter(v => v > 0);
      const gap = parseFloat(style.columnGap) || 0;
      let span = 2;
      if (tracks.length) {
        const track = Math.min(...tracks);
        span = Math.max(1, Math.min(tracks.length, Math.ceil((dailySize.width + gap) / (track + gap))));
      }
      card.style.setProperty('--daily-chart-span', String(span));
    } else {
      card.style.removeProperty('--daily-chart-span');
    }
  }
  function dailyAvailableWidth(card) {
    const parent = card.parentElement;
    if (!parent || !parent.clientWidth) return 2400;
    const style = window.getComputedStyle(parent);
    return Math.max(180, parent.clientWidth - (parseFloat(style.paddingLeft) || 0) - (parseFloat(style.paddingRight) || 0));
  }
  function resizeDailyBy(card, width, height) {
    dailySize = boundedDailySize(Math.min(width, dailyAvailableWidth(card)), height);
    applyDailySize(card);
  }
  function insertWidgetCard(target, card, before) {
    if (card.parentElement === target && card.nextElementSibling === before) return;
    // Preserve chart iframes when a connected card is moved, if the browser supports it.
    if (card.isConnected && target.isConnected && typeof target.moveBefore === 'function') {
      try { target.moveBefore(card, before); return; } catch (_) { /* fall back */ }
    }
    target.insertBefore(card, before);
  }

  function moveWidget(id, where, { restoring = false, preserveWorkspace = false, beforeId = null } = {}) {
    // News layout is fixed; only initialization can mount these two cards.
    if (onNewsPage() && (!restoring || where !== newsDefault(id))) return false;
    if (!activeIds.includes(id) || !['left', 'center', 'right'].includes(where) || isEmbeddedMarket(id) || groupedOwner(id)) return false;
    if (id === 'daily-chart' && !['left', 'right'].includes(where)) return false;
    const card = cards.get(id);
    if (!card) return false;
    const target = where === 'center' ? body() : ensurePortableSlot(where, id);
    if (!target) return false;

    // Adding a widget from the plugin catalog must not navigate away from the
    // catalog or switch the active center/side panel. Explicit drag-and-drop
    // still uses the normal workspace transitions.
    if (!preserveWorkspace && !restoring) {
      if (where === 'left' && onNewsPage()) {
        document.body.classList.remove('left-market-open', 'left-context-open', 'left-plugin-open');
        document.body.classList.add('left-home-open');
      } else if (where === 'left') {
        // The gaemiGTP menu embeds the market sidebar inside the home shell.
        // Keep that actual parent open instead of hiding it with the widget inside.
        const market = document.getElementById('leftMarketSidebar');
        const embedded = market?.parentElement?.id === 'leftSidebarHomeSectionContent';
        document.body.classList.remove('left-context-open', 'left-plugin-open');
        if (window.innerWidth < 1024) document.body.classList.remove('right-panel-open', 'right-panel-maximized');
        document.body.classList.toggle('left-home-open', embedded);
        document.body.classList.toggle('left-market-open', !embedded);
      } else if (where === 'right') {
        if (window.innerWidth < 1024) {
          document.body.classList.remove('left-market-open', 'left-home-open', 'left-context-open', 'left-plugin-open');
        }
        document.body.classList.add('right-panel-open');
      } else if (window.innerWidth < 1024) {
        document.body.classList.remove(
          'left-market-open', 'left-home-open', 'left-context-open', 'left-plugin-open',
          'right-panel-open', 'right-panel-maximized'
        );
      }
    }

    const miniOrder = MINI_CHART_ORDER;
    const before = isMiniChart(id) && where !== 'center'
      ? Array.from(target.children).find(child => child !== card && (!isMiniChart(child.dataset.centralWidgetId) || miniOrder.indexOf(child.dataset.centralWidgetId) > miniOrder.indexOf(id))) || null
      : id === 'daily-chart' && where === 'right'
      ? Array.from(target.children).find(child => child !== card && !isMiniChart(child.dataset.centralWidgetId)) || null
      : beforeId !== id && cards.get(beforeId)?.parentElement === target
        ? cards.get(beforeId) : null;
    insertWidgetCard(target, card, before);
    placements.set(id, where);
    // Persist DOM order, without mutating the saved order during initial rendering.
    if (!restoring) {
      activeIds = activeIds.filter(widgetId => widgetId !== id);
      if (before) activeIds.splice(Math.max(0, activeIds.indexOf(before.dataset.centralWidgetId)), 0, id);
      else activeIds.push(id);
    }
    if (id === 'daily-chart') applyDailySize(card);
    syncLeftTabs();
    if (!restoring) {
      savePlacements();
      saveState();
    }
    window.GaemiGTPWorkspaceShellState?.apply?.();
    const dock = root();
    if (dock) dock.dataset.count = String(body().children.length);
    window.dispatchEvent(new CustomEvent('gaemi:widget-placement', { detail: { id, where } }));
    return true;
  }

  function addCardActions(card, id) {
    if (id !== 'industry' || card.querySelector('[data-central-widget-remove="industry"]')) return;
    const close = document.createElement('button');
    close.type = 'button';
    close.textContent = '×';
    close.className = 'central-widget-card__close central-widget-card__close--overlay';
    close.dataset.centralWidgetRemove = 'industry';
    close.setAttribute('aria-label', '섹터 위젯 삭제');
    close.addEventListener('click', () => remove(id));
    card.appendChild(close);
  }

  function dropWhereAt(x, y) {
    const point = document.elementFromPoint?.(x, y);
    const zone = point?.closest?.('[data-widget-drop-zone]');
    let where = zone?.dataset.widgetDropZone || '';
    if(!where&&dragState?.id==='industry'&&window.GaemiGTPPageMode==='broadcast'&&containsDropPoint(document.getElementById('mainContent'),x,y))where='center';
    return dragState?.id === 'daily-chart' && !['left', 'right'].includes(where) ? '' : where;
  }

  function containsDropPoint(node, x, y) {
    if (!node?.isConnected) return false;
    const rect = node.getBoundingClientRect();
    return x >= rect.left && x < rect.right && y >= rect.top && y < rect.bottom;
  }

  function placeInCenter(id, x, y, acceptedDrop = false, hoveredId = null) {
    const grid = body();
    if (!grid || onNewsPage()) return false;
    const point = document.elementFromPoint?.(x, y);
    const hit = point?.closest?.('[data-central-widget-id]') || cards.get(hoveredId);
    const dragged = cards.get(id);
    // Ignore drops on the original card or on a different part of the page.
    if (hit === dragged && dragged?.parentElement === grid) return false;
    const main = grid.closest('#mainContent');
    const emptyBoard = !grid.children.length && main?.classList.contains('is-news-view');
    // The empty dock is display:none. When returning the industry map from the
    // left sidebar, accept the visible center workspace, including its blank area.
    const returningIndustry = id === 'industry' && placementFor(id) !== 'center' &&
      window.GaemiGTPPageMode === 'broadcast' && acceptedDrop && containsDropPoint(main,x,y);
    if (hit?.parentElement !== grid && !grid.contains(point) && !emptyBoard && !returningIndustry &&
      !(acceptedDrop && containsDropPoint(grid, x, y))) return false;

    const cardsInGrid = Array.from(grid.children);
    const rectangles = cardsInGrid.map(card => ({ card, rect: card.getBoundingClientRect() }));
    const visible = rectangles.filter(({ rect }) => rect.width > 0 && rect.height > 0);
    const visual = visible.slice().sort((a, b) =>
      Math.abs(a.rect.top - b.rect.top) < 4 ? a.rect.left - b.rect.left : a.rect.top - b.rect.top);
    const initial = !grid.hasAttribute('data-center-manual');
    // Presets can pin some cards out of DOM order. Start from what the user
    // actually sees; keep cards hidden by the preset at the end of this order.
    const order = initial
      ? [...visual.map(item => item.card), ...cardsInGrid.filter(card => !visible.some(item => item.card === card))]
      : cardsInGrid;
    const maxBottom = Math.max(0, ...visible.map(({ rect }) => rect.bottom));
    const nearest = hit?.parentElement === grid ? hit : y <= maxBottom
      ? visible.reduce((best, item) => {
        const rect = item.rect;
        const distance = Math.hypot(Math.max(rect.left - x, x - rect.right, 0),
          Math.max(rect.top - y, y - rect.bottom, 0));
        return !best || distance < best.distance ? { card: item.card, distance } : best;
      }, null)?.card : null;
    if (nearest && nearest === dragged) return false;
    const at = order.indexOf(nearest);
    const from = order.indexOf(dragged);
    const before = at < 0 ? null : order[at + (from >= 0 && from < at ? 1 : 0)] || null;
    if (initial) {
      const ids = order.map(card => card.dataset.centralWidgetId);
      const members = new Set(ids);
      let i = 0;
      activeIds = activeIds.map(widgetId => members.has(widgetId) ? ids[i++] : widgetId);
      order.forEach((card, index) => {
        const anchor = grid.children[index];
        if (anchor !== card) insertWidgetCard(grid, card, anchor || null);
      });
      grid.dataset.centerManual = 'true';
    }
    // A hidden card in the six-card preset only appears if the user moves it here.
    if (id === 'usdkrw') grid.dataset.centerManual = 'usdkrw';
    if (!onEditorialPage()) try { localStorage.setItem(CENTER_MANUAL_KEY, grid.dataset.centerManual); } catch (_) {}
    return moveWidget(id, 'center', { preserveWorkspace: true, beforeId: before?.dataset.centralWidgetId });
  }

  function highlightDropZone(where) {
    document.querySelectorAll('[data-widget-drop-zone]').forEach(node => {
      node.classList.toggle('is-widget-drop-target', Boolean(where) && node.dataset.widgetDropZone === where);
    });
  }

  function dragSource(event) {
    const origin = event.target?.nodeType === 1 ? event.target : event.target?.parentElement;
    if (!origin?.closest || origin.closest('[data-us-industry-market-strip]')) return null;
    const dailyCard = origin.closest('[data-central-widget-id="daily-chart"]');
    if (dailyCard) {
      const handle = origin.closest('[data-daily-chart-drag-handle]');
      return handle && dailyCard.contains(handle) ? { id: 'daily-chart', handle } : null;
    }
    const explicit = origin.closest('[data-widget-drag-handle]');
    if(explicit?.dataset.widgetDragHandle==='industry'&&origin.closest('button,a,input,textarea,select'))return null;
    if (explicit) return { id: explicit.dataset.widgetDragHandle, handle: explicit };

    const card = origin.closest('[data-central-widget-id]');
    if (!card || origin.closest('button,a,input,textarea,select')) return null;
    const bounds = card.getBoundingClientRect();
    if (event.clientY > bounds.top + Math.min(34, bounds.height)) return null;
    return { id: card.dataset.centralWidgetId, handle: card };
  }

  function clearWidgetDrag() {
    dragState = null;
    document.body.classList.remove('gaemi-widget-dragging');
    highlightDropZone('');
  }

  function onWidgetPointerDown(event) {
    if (event.pointerType === 'mouse' && event.button !== 0) return;
    if (onEditorialPage() && !event.target?.closest?.('.gsc-head [data-widget-drag-handle], .central-widget-card__top [data-widget-drag-handle]')) return;
    const grip = event.target?.closest?.('[data-daily-chart-resize]');
    if (grip) {
      const card = cards.get('daily-chart');
      if (!card || !card.contains(grip)) return;
      const rect = card.getBoundingClientRect();
      dailyResize = { card, pointerId: event.pointerId, x: event.clientX, y: event.clientY,
        width: rect.width || dailySize.width, height: rect.height || dailySize.height, previous: { ...dailySize } };
      grip.setPointerCapture?.(event.pointerId);
      document.body.classList.add('gaemi-daily-chart-resizing');
      event.preventDefault();
      return;
    }
    const source = dragSource(event);
    if (!source || !catalog()[source.id]) return;
    // On phones, a vertical swipe on the industry map is scrolling, not widget movement.
    if (source.id === 'industry' && event.pointerType === 'touch' && window.innerWidth <= 767) return;
    if (source.id === 'daily-chart') source.handle.setPointerCapture?.(event.pointerId);
    dragState = {
      id: source.id,
      handle: source.handle,
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      dragging: false
    };
  }

  function onWidgetPointerMove(event) {
    if (dailyResize && dailyResize.pointerId === event.pointerId) {
      const r = dailyResize;
      resizeDailyBy(r.card, r.width + event.clientX - r.x, r.height + event.clientY - r.y);
      event.preventDefault();
      return;
    }
    if (!dragState || dragState.pointerId !== event.pointerId) return;
    const dx = event.clientX - dragState.startX;
    const dy = event.clientY - dragState.startY;
    if (!dragState.dragging && Math.hypot(dx, dy) < DRAG_THRESHOLD) return;
    const desktopBroadcastDrag = window.GaemiGTPPageMode === 'broadcast' && event.pointerType === 'mouse';
    if (!dragState.dragging && desktopBroadcastDrag) {
      // A maximized left panel hides the center drop zone. Restore the normal
      // workspace on a real industry drag, not on a click or a resize.
      if (dragState.id === 'industry' && placementFor('industry') === 'left' &&
          document.body.classList.contains('left-home-maximized')) {
        window.toggleLeftPanelMaximize?.();
      }
      // Keep pointerup in the broadcast document even over an embedded chart or
      // when the source card is repainted. Hit testing still uses screen coordinates.
      try { document.documentElement.setPointerCapture?.(event.pointerId); } catch (_) {}
    }
    dragState.dragging = true;
    document.body.classList.add('gaemi-widget-dragging');
    event.preventDefault();
    const where = dropWhereAt(event.clientX, event.clientY);
    highlightDropZone(where);
    if (desktopBroadcastDrag) {
      const point = where ? document.elementFromPoint?.(event.clientX, event.clientY) : null;
      const node = point?.closest?.('[data-widget-drop-zone]');
      const beforeId = point?.closest?.('[data-central-widget-id]')?.dataset.centralWidgetId;
      dragState.releaseTarget = node ? { node, where, beforeId, x: event.clientX, y: event.clientY } : null;
    }
  }

  function onWidgetPointerUp(event) {
    if (dailyResize && dailyResize.pointerId === event.pointerId) {
      const r = dailyResize;
      if (event.clientX !== r.x || event.clientY !== r.y) resizeDailyBy(r.card, r.width + event.clientX - r.x, r.height + event.clientY - r.y);
      dailyResize = null;
      document.body.classList.remove('gaemi-daily-chart-resizing');
      saveDailySize();
      event.preventDefault();
      return;
    }
    if (!dragState || dragState.pointerId !== event.pointerId) return;
    const current = dragState;
    if (current.dragging) {
      let where = dropWhereAt(event.clientX, event.clientY);
      const previous = current.releaseTarget;
      let recoveredDrop = false;
      if (!where && previous?.node.isConnected && previous.node.classList.contains('is-widget-drop-target') &&
        Math.hypot(event.clientX - previous.x, event.clientY - previous.y) <= 16) {
        if (containsDropPoint(previous.node, event.clientX, event.clientY)) {
          where = previous.where;
          recoveredDrop = true;
        }
      }
      if (where && (where !== 'left' || activeIds.includes(current.id))) {
        if (!activeIds.includes(current.id)) add(current.id);
        if (where === 'center') {
          placeInCenter(current.id, event.clientX, event.clientY,
            window.GaemiGTPPageMode === 'broadcast', recoveredDrop ? previous.beforeId : null);
        } else {
          // Broadcast sidebars may be longer than the viewport. Insert at the
          // visible card under the pointer instead of silently appending below it.
          const hovered = (!onNewsPage() || current.id === 'daily-chart')
            ? document.elementFromPoint?.(event.clientX, event.clientY)?.closest?.('[data-central-widget-id]') : null;
          const beforeId = hovered?.dataset.centralWidgetId || (recoveredDrop ? previous.beforeId : undefined);
          if (beforeId !== current.id) moveWidget(current.id, where, { beforeId });
        }
      }
      event.preventDefault();
    }
    clearWidgetDrag();
  }

  function initializeWidgetDragging() {
    // 뉴스 페이지는 왼쪽 메인(관심종목 칸)에 놓고, 방송 페이지는 예전처럼 실시간 칸에 놓는다.
    document.getElementById(onNewsPage() ? 'leftSidebarHomeDefault' : 'leftMarketSidebar')?.setAttribute('data-widget-drop-zone', 'left');
    if (!onNewsPage()) document.getElementById('mainContent')?.setAttribute('data-widget-drop-zone', 'center');
    document.getElementById('rightPanel')?.setAttribute('data-widget-drop-zone', 'right');
    document.addEventListener('pointerdown', onWidgetPointerDown, true);
    document.addEventListener('pointermove', onWidgetPointerMove, true);
    document.addEventListener('pointerup', onWidgetPointerUp, true);
    document.addEventListener('pointercancel', event => {
      if (dailyResize?.pointerId === event.pointerId) {
        dailySize = dailyResize.previous;
        applyDailySize(dailyResize.card);
        dailyResize = null;
        document.body.classList.remove('gaemi-daily-chart-resizing');
      }
      clearWidgetDrag();
    }, true);
    document.addEventListener('keydown', event => {
      if (!event.target?.closest?.('[data-daily-chart-resize]')) return;
      const card = cards.get('daily-chart');
      if (!card || !['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(event.key)) return;
      const rect = card.getBoundingClientRect();
      const step = event.shiftKey ? 80 : 20;
      resizeDailyBy(card, (rect.width || dailySize.width) + (event.key === 'ArrowRight' ? step : event.key === 'ArrowLeft' ? -step : 0),
        (rect.height || dailySize.height) + (event.key === 'ArrowDown' ? step : event.key === 'ArrowUp' ? -step : 0));
      saveDailySize();
      event.preventDefault();
    });
    window.addEventListener('resize', () => applyDailySize());
    if (window.ResizeObserver && body()) {
      const observer = new window.ResizeObserver(() => applyDailySize());
      observer.observe(body());
    }
  }
  let captionHeadline = '';
  let chartSymbol = '';
  let chartRequest = 0;
  let inlineChart = null;
  let chartRefreshTimer = null;
  let chartController = null;
  const chartDataCache = new Map();
  const CHART_HISTORY_TTL = 300000;
  let chartRetryDelay = 15000;

  function catalog() {
    return (onEditorialPage() ? window.GaemiGTPEditorialWidgets : window.GaemiGTPWidgetCatalog) || {};
  }
  function escapeHtml(value) {
    return String(value || '')
      .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;').replaceAll("'", '&#039;');
  }
  function root() { return document.getElementById('centralWidgetDock'); }
  function body() { return document.getElementById('centralWidgetDockBody'); }

  function stateKey() { return onEditorialPage() ? EDITORIAL_IDS_KEY : onNewsPage() ? NEWS_STATE_KEY : BROADCAST_STATE_KEY; }

  function recoverBroadcastSidebarOrder(saved, positions) {
    // Older news tabs wrote the news list ahead of existing broadcast IDs.
    // Recover only the reported arrangement: each sidebar has its original
    // cards, but both shared widgets have been pushed to the first position.
    // Anything else is an unverified layout; keep it exactly as stored.
    const left = saved.filter(id => positions[id] === 'left');
    const right = saved.filter(id => positions[id] === 'right');
    const exactLeft = left.length === 3 && left[0] === 'schedule' &&
      left.includes('qqq') && (left.includes('nasdaq-cfd-chart') || left.includes('nasdaq-chart'));
    const exactRight = right.length === 5 && right[0] === 'trading-value' &&
      ['dollar-index', 'us-2y', 'us-10y', 'news-feed'].every(id => right.includes(id));
    const firstTwo = saved.filter(id => id !== 'watchlist').slice(0, 2);
    if (!exactLeft || !exactRight || !firstTwo.includes('schedule') || !firstTwo.includes('trading-value')) return saved;
    const recovered = saved.filter(id => id !== 'schedule' && id !== 'trading-value');
    recovered.splice(recovered.indexOf('qqq') + 1, 0, 'schedule');
    recovered.splice(recovered.indexOf('news-feed') + 1, 0, 'trading-value');
    return recovered;
  }

  function readState() {
    const saved = storedJson(stateKey());
    if (onEditorialPage()) {
      const required = Object.keys(catalog()).filter(id => catalog()[id].required === true);
      return [...(Array.isArray(saved) ? saved : ['news-feed']), ...required]
        .filter((id, index, list) => Object.hasOwn(catalog(), id) && list.indexOf(id) === index);
    }
    if (onNewsPage()) return NEWS_PAGE_ORDER.filter(id => catalog()[id]);
    let sourceIds = saved;
    if (!Array.isArray(sourceIds)) {
      const ownPlacements = readPlacements();
      const ownIds = Object.keys(ownPlacements);
      const savedNewsPlaces = onNewsPage() ? storedJson(NEWS_PLACEMENT_KEY) : null;
      if (onNewsPage() && savedNewsPlaces && typeof savedNewsPlaces === 'object' && !Array.isArray(savedNewsPlaces)) {
        // One-time migration: only IDs present in the news placement map belong
        // to news. Use the old list to retain their relative order, never membership.
        const oldIds = storedJson(LEGACY_STATE_KEY);
        sourceIds = [...(Array.isArray(oldIds) ? oldIds.filter(id => ownIds.includes(id)) : []), ...ownIds];
      } else if (onNewsPage()) {
        // Older installs may have only the shared list, without any news placement.
        const oldIds = storedJson(LEGACY_STATE_KEY);
        sourceIds = Array.isArray(oldIds) ? oldIds : NEWS_PAGE_ORDER;
      } else {
        // Copy the old list once. An already-open older news tab can still
        // write that old key, but can no longer affect the broadcast order.
        const oldIds = storedJson(LEGACY_STATE_KEY);
        sourceIds = Array.isArray(oldIds) ? recoverBroadcastSidebarOrder(oldIds, ownPlacements) : ownIds;
      }
    }
    return sourceIds
      .map(id => (id === 'why-up' || id === 'kospi' || id === 'nasdaq-futures') ? 'qqq' : (!onNewsPage() ? (catalog()[id]?.replacedBy || id) : id))
      .filter((id, index, list) => id !== 'chart' && catalog()[id] && list.indexOf(id) === index);
  }
  function saveState() {
    try { localStorage.setItem(stateKey(), JSON.stringify(activeIds)); } catch (_) {}
  }

  // Browser-only chart cache: max 120 authenticated relay snapshots, no API or DB calls.
  const qqqPoints = [];
  let qqqLastReceivedMs = 0;
  let qqqSessionKey = '';
  let qqqCurrent = null;
  const marketEtfs = Object.fromEntries(['SPY', 'DIA'].map(symbol => [symbol, {
    points: [], lastReceivedMs: 0, sessionKey: '', current: null
  }]));
  const nightFutures = { points: [], lastReceivedMs: 0, current: null };
  let marketEtfSnapshotAt = 0;
  const MAX_QQQ_POINTS = 120;
  const QQQ_REASON_REFRESH_MS = 300000;
  let qqqReasons = [];
  let qqqReasonRefreshAt = 0;

  function easternTradingWindow(timestampMs) {
    // These labels describe the US/Eastern clock window, not a verified exchange session.
    const parts = new Intl.DateTimeFormat('en-US', {
      timeZone: 'America/New_York',
      weekday: 'short', year: 'numeric', month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit', hourCycle: 'h23'
    }).formatToParts(new Date(timestampMs));
    const byType = Object.fromEntries(parts.map(part => [part.type, part.value]));
    const minuteOfDay = Number(byType.hour) * 60 + Number(byType.minute);
    const key = [byType.year, byType.month, byType.day].join('-');
    const weekend = byType.weekday === 'Sat' || byType.weekday === 'Sun';
    let period = '장외';
    if (!weekend) {
      if (minuteOfDay >= 4 * 60 && minuteOfDay < 9 * 60 + 30) period = '프리';
      else if (minuteOfDay >= 9 * 60 + 30 && minuteOfDay < 16 * 60) period = '정규';
      else if (minuteOfDay >= 16 * 60 && minuteOfDay < 20 * 60) period = '애프터';
    }
    return { period, key: key + ':' + period };
  }


  function refreshQqqReasons() {
    const reasonUrl = root()?.dataset.qqqReasonUrl;
    if (!reasonUrl || document.hidden || Date.now() < qqqReasonRefreshAt) return;
    qqqReasonRefreshAt = Date.now() + QQQ_REASON_REFRESH_MS;
    fetch(reasonUrl, { signal: AbortSignal.timeout(8000) })
      .then(response => response.ok ? response.json() : null)
      .then(data => { qqqReasons = data?.ok && Array.isArray(data.items) ? data.items : []; })
      .catch(() => { qqqReasons = []; })
      .finally(updateQqqViews);
  }

  function updateQqqReason(card, quote, fresh) {
    const node = card.querySelector('[data-qqq-reason]');
    if (!node) return;
    const session = fresh && Number.isFinite(quote?.change_pct) && quote.change_pct > 0
      ? easternTradingWindow(quote.received_at_ms) : null;
    if (!session || session.period === '장외') {
      node.hidden = true;
      node.textContent = '';
      node.removeAttribute('href');
      node.removeAttribute('title');
      return;
    }
    const reason = qqqReasons.find(item => Number.isFinite(item?.publishedAt)
      && item.publishedAt <= quote.received_at_ms
      && easternTradingWindow(item.publishedAt).key === session.key
      && typeof item.text === 'string' && item.text.trim()
      && typeof item.url === 'string' && item.url.startsWith('https://'));
    node.hidden = !reason;
    if (!reason) {
      node.textContent = '';
      node.removeAttribute('href');
      node.removeAttribute('title');
      refreshQqqReasons();
      return;
    }
    if (node.textContent !== reason.text) node.textContent = reason.text;
    node.href = reason.url;
    node.dataset.publishedAt = new Date(reason.publishedAt).toISOString();
    node.title = reason.text + (typeof reason.source === 'string' && !/^(?:키움(?:증권)?|kiwoom)(?:[:\s].*)?$/i.test(reason.source) ? ' · ' + reason.source : '');
    refreshQqqReasons();
  }

  function drawQqqChart(card, chartPoints = qqqPoints) {
    const line = card.querySelector('[data-kospi-sparkline]');
    const fill = card.querySelector('[data-kospi-sparkline-fill]');
    if (!line || !fill) return;
    if (chartPoints.length < 2) {
      line.setAttribute('points', '');
      fill.setAttribute('points', '');
      return;
    }
    const lows = chartPoints.map(point => point.price);
    const lowest = Math.min(...lows);
    const highest = Math.max(...lows);
    const span = highest - lowest;
    const points = chartPoints.map((point, index) => {
      const x = 1 + (index / (chartPoints.length - 1)) * 70;
      const y = span === 0 ? 14 : 25 - ((point.price - lowest) / span) * 22;
      return x.toFixed(1) + ',' + y.toFixed(1);
    }).join(' ');
    line.setAttribute('points', points);
    fill.setAttribute('points', '1,27 ' + points + ' 71,27');
  }

  function isQqqQuoteFresh(quote) {
    return quote?.stale === false && quote.market_session !== 'after_hours_close'
      && Number.isFinite(quote.received_at_ms)
      && quote.received_at_ms <= Date.now() + 5000;
  }

  function isAfterHoursClose(quote) {
    return quote?.market_session === 'after_hours_close' && Date.now() < quote.close_display_until_ms;
  }

  function isVerifiedMarketCloseQuote(quote) {
    return (isAfterHoursClose(quote)
        || quote?.market_session === 'session_baseline'
        || quote?.source === 'kiwoom:last-verified'
        || quote?.source === 'kiwoom:regular-last-verified'
        || quote?.source === 'kiwoom:regular-close')
      && Number.isFinite(quote.price) && quote.price > 0
      && Number.isFinite(quote.received_at_ms)
      && quote.received_at_ms <= Date.now() + 5000;
  }

  function updateQqqCard() {
    const card = cards.get('qqq');
    if (!card) return;
    const priceNode = card.querySelector('[data-kospi-price]');
    const changeNode = card.querySelector('[data-kospi-change]');
    const chartNode = card.querySelector('.central-widget-card__sparkline');
    const quote = qqqCurrent;
    const valid = quote && Number.isFinite(quote.price) && quote.price > 0
      && (quote.market_session !== 'after_hours_close' || isAfterHoursClose(quote));
    const fresh = valid && isQqqQuoteFresh(quote);
    const change = valid && Number.isFinite(quote.change_pct) ? quote.change_pct : null;
    card.classList.toggle('central-widget-card--qqq-muted', !fresh);
    if (priceNode) priceNode.textContent = valid
      ? quote.price.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
      : '—';
    changeNode.textContent = change === null ? '—' : (change > 0 ? '+' : '') + change.toFixed(2) + '%';
    // Every card colours a known change the same way, live or closed.
    changeNode.classList.toggle('central-widget-card__kospi-change--up', change !== null && change > 0);
    changeNode.classList.toggle('central-widget-card__kospi-change--down', change !== null && change < 0);
    chartNode?.classList.toggle('central-widget-card__sparkline--up', fresh && change !== null && change > 0);
    chartNode?.classList.toggle('central-widget-card__sparkline--down', fresh && change !== null && change < 0);
    drawQqqChart(card);
    updateQqqReason(card, quote, fresh);
  }

  function updateMarketEtfCard(symbol) {
    const card = cards.get(symbol.toLowerCase());
    if (!card) return;
    const state = marketEtfs[symbol];
    const quote = state.current;
    const recentSnapshot = quote?.source === 'kiwoom:rest'
      && quote.stale === false && Number.isFinite(quote.received_at_ms)
      && Date.now() - quote.received_at_ms >= 0
      && Date.now() - quote.received_at_ms < 1800000;
    const retainedClose = isVerifiedMarketCloseQuote(quote);
    const fresh = quote && (recentSnapshot || isQqqQuoteFresh(quote));
    const recentTick = quote && Number.isFinite(quote.price) && quote.price > 0
      && Number.isFinite(quote.received_at_ms) && quote.received_at_ms <= Date.now() + 5000
      && Date.now() - quote.received_at_ms <= 180000;
    // Keep a verified regular-session close visible after live ticks stop.
    const display = quote?.market_session === 'after_hours_close' ? retainedClose
      : fresh || recentTick || retainedClose;
    const change = display && Number.isFinite(quote.change_pct) ? quote.change_pct : null;
    card.classList.toggle('central-widget-card--qqq-muted', !fresh);
    card.querySelector('[data-kospi-price]').textContent = display
      ? quote.price.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '—';
    const changeNode = card.querySelector('[data-kospi-change]');
    changeNode.textContent = change === null ? '—' : (change > 0 ? '+' : '') + change.toFixed(2) + '%';
    changeNode.classList.toggle('central-widget-card__kospi-change--up', change > 0);
    changeNode.classList.toggle('central-widget-card__kospi-change--down', change < 0);
    const chart = card.querySelector('.central-widget-card__sparkline');
    chart.classList.toggle('central-widget-card__sparkline--up', change > 0);
    chart.classList.toggle('central-widget-card__sparkline--down', change < 0);
    drawQqqChart(card, state.points);
  }

  function updateNightFuturesCard() {
    const card = cards.get('night-futures');
    if (!card) return;
    const quote = nightFutures.current;
    const valid = Number.isFinite(quote?.price) && quote.price > 0 && quote.source !== 'kis:rest-day';
    const receivedAt = Number(quote?.received_at_ms);
    const fresh = valid && quote.connected !== false && Number.isFinite(receivedAt)
      && receivedAt <= Date.now() + 5000 && Date.now() - receivedAt <= 30000;
    const priceNode = card.querySelector('[data-night-futures-price]');
    const changeNode = card.querySelector('[data-night-futures-change]');
    const statusNode = card.querySelector('[data-night-futures-status]');
    const chart = card.querySelector('.central-widget-card__sparkline');
    if (priceNode) priceNode.textContent = valid
      ? quote.price.toLocaleString('ko-KR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '—';
    const change = valid && Number.isFinite(quote?.change_pct) ? quote.change_pct : null;
    if (changeNode) {
      changeNode.textContent = change === null ? '—' : (change > 0 ? '+' : '') + change.toFixed(2) + '%';
      // The last price keeps its colour after the close, like any closing quote.
      changeNode.classList.toggle('central-widget-card__kospi-change--up', valid && change > 0);
      changeNode.classList.toggle('central-widget-card__kospi-change--down', valid && change < 0);
    }
    card.classList.toggle('central-widget-card--qqq-muted', !fresh);
    chart?.classList.toggle('central-widget-card__sparkline--up', fresh && change > 0);
    chart?.classList.toggle('central-widget-card__sparkline--down', fresh && change < 0);
    if (statusNode) {
      const missingCredentials = quote?.status === 'credentials_missing';
      const closed = valid && quote.status === 'closed';
      statusNode.textContent = missingCredentials ? 'API 키 미설정'
        : !quote ? '연결 대기'
          : closed ? '마감'
            : quote.connected === false ? '연결 끊김' : fresh ? '실시간' : valid ? '수신 지연' : '시세 대기';
      statusNode.dataset.state = missingCredentials ? 'credentials-missing'
        : !quote || (quote.connected !== false && !valid) ? 'waiting'
          : closed ? 'closed'
            : quote.connected === false ? 'disconnected' : fresh ? 'live' : 'stale';
    }
    drawQqqChart(card, nightFutures.points);
  }

  function onNightFuturesQuote(event) {
    const payload = event.detail?.quote || event.detail || {};
    const price = Number(payload.price ?? payload.last_price);
    const changeRaw = payload.change_pct ?? payload.change_percent;
    const changePct = changeRaw == null || changeRaw === '' ? NaN : Number(changeRaw);
    const receivedAtRaw = payload.received_at_ms ?? payload.timestamp;
    const receivedAt = typeof receivedAtRaw === 'string'
      ? (Number.isFinite(Number(receivedAtRaw)) ? Number(receivedAtRaw) : Date.parse(receivedAtRaw))
      : Number(receivedAtRaw);
    if (Number.isFinite(price) && price > 0) {
      const timestamp = Number.isFinite(receivedAt) && receivedAt > 0
        ? (receivedAt < 1e12 ? receivedAt * 1000 : receivedAt) : Date.now();
      nightFutures.current = {
        ...payload, price,
        change_pct: Number.isFinite(changePct) ? changePct : null,
        received_at_ms: timestamp,
        connected: payload.connected !== false
      };
      if (timestamp > nightFutures.lastReceivedMs) {
        nightFutures.points.push({ price, receivedAt: timestamp });
        if (nightFutures.points.length > MAX_QQQ_POINTS) nightFutures.points.shift();
        nightFutures.lastReceivedMs = timestamp;
      }
    } else {
      nightFutures.current = {
        ...(nightFutures.current || {}), ...payload,
        connected: payload.connected !== false
      };
    }
    updateNightFuturesCard();
  }

  async function refreshMarketEtfSnapshot() {
    if (document.hidden || !Object.keys(marketEtfs).some(symbol => marketWidgetActive(symbol.toLowerCase()))
        || Date.now() - marketEtfSnapshotAt < 120000) return;
    marketEtfSnapshotAt = Date.now();
    try {
      const response = await fetch('/market/us-etf-quotes', {
        signal: AbortSignal.timeout(20000)
      });
      if (!response.ok) return;
      const data = await response.json();
      if (!data?.ok || !Array.isArray(data.items)) return;
      for (const [symbol, state] of Object.entries(marketEtfs)) {
        const quote = data.items.find(item => item.symbol === symbol);
        if (quote && Number.isFinite(quote.price) && quote.price > 0
            && Number.isFinite(quote.received_at_ms)
            && (quote.stale === false || isVerifiedMarketCloseQuote(quote))
            && (!state.current || quote.received_at_ms >= state.current.received_at_ms)) {
          state.current = {
            ...quote,
            stale: quote.stale === true,
            source: quote.source || 'kiwoom:rest'
          };
          updateMarketEtfCard(symbol);
        }
      }
    } catch (_) {}
  }

  function onMarketEtfQuotes(event) {
    const items = Array.isArray(event.detail?.items) ? event.detail.items : [];
    for (const [symbol, state] of Object.entries(marketEtfs)) {
      const quote = items.find(item => item.symbol === symbol);
      if (quote && Number.isFinite(quote.price) && quote.price > 0
          && (isQqqQuoteFresh(quote) || isVerifiedMarketCloseQuote(quote))) {
        state.current = quote;
      }
      if (quote && Number.isFinite(quote.received_at_ms)
          && state.current && quote.received_at_ms > state.lastReceivedMs) {
        const { key } = easternTradingWindow(quote.received_at_ms);
        if (key !== state.sessionKey) {
          state.points.length = 0;
          state.sessionKey = key;
        }
        state.points.push({ receivedAt: quote.received_at_ms, price: quote.price });
        if (state.points.length > MAX_QQQ_POINTS) state.points.shift();
        state.lastReceivedMs = quote.received_at_ms;
      }
      updateMarketEtfCard(symbol);
    }
  }

  function updateMarketQqqReason() {
    const row = document.querySelector('[data-market-qqq]');
    if (!row) return;
    const quote = qqqCurrent;
    const fresh = isQqqQuoteFresh(quote);
    updateQqqReason(row, quote, fresh);
  }

  function updateQqqViews() {
    updateQqqCard();
    updateMarketQqqReason();
  }

  function onQqqQuote(event) {
    const quote = event.detail?.quote;
    if (!quote || quote.symbol !== 'QQQ' || typeof quote.price !== 'number'
      || !Number.isFinite(quote.price) || quote.price <= 0
      || typeof quote.received_at_ms !== 'number'
      || !Number.isFinite(quote.received_at_ms)
      || quote.received_at_ms > Date.now() + 5000
      // Same rule as SPY/DIA: a verified regular-session close stays on the board
      // through weekends and holidays; only unverified ticks expire after a day.
      || (!isVerifiedMarketCloseQuote(quote) && Date.now() - quote.received_at_ms > 86400000)) {
      qqqCurrent = null;
      updateQqqViews();
      return;
    }
    qqqCurrent = quote;
    const fresh = isQqqQuoteFresh(quote);
    if (fresh && quote.received_at_ms > qqqLastReceivedMs) {
      const { key } = easternTradingWindow(quote.received_at_ms);
      if (key !== qqqSessionKey) {
        qqqPoints.length = 0;
        qqqSessionKey = key;
      }
      qqqPoints.push({ receivedAt: quote.received_at_ms, price: quote.price });
      if (qqqPoints.length > MAX_QQQ_POINTS) qqqPoints.shift();
      qqqLastReceivedMs = quote.received_at_ms;
    }
    updateQqqViews();
  }

  // The one-line alert widget keeps the same fixed height and text size as the search bar.
  function setNewsHeadline(value) {
    captionHeadline = typeof value === 'string' ? value.trim().slice(0, 500) : '';
    // The 헤드라인 roller (widgets/headlines) owns the caption once it has Korean top stories.
    if (window.GaemiGTPHeadlines?.hasItems?.()) return;
    const target = cards.get('news-caption')?.querySelector('[data-news-caption-title]');
    if (target) target.textContent = captionHeadline;
  }

  // TradingView's current Advanced Chart Web Component. The data symbol and existing dock controls remain unchanged.
  function mountTvDailyChart(card) {
    const host = card?.querySelector('[data-tv-daily-host]');
    if (!host || host.dataset.tvMounted === 'true') return;
    host.dataset.tvMounted = 'true';
    if (!document.querySelector('script[data-tv-advanced-module]')) {
      const script = document.createElement('script');
      script.type = 'module';
      script.dataset.tvAdvancedModule = '';
      script.src = 'https://widgets.tradingview-widget.com/w/kr/tv-advanced-chart.js';
      document.head.appendChild(script);
    }
    const chart = document.createElement('tv-advanced-chart');
    chart.setAttribute('symbol', 'FOREXCOM:NSXUSD');
    chart.setAttribute('interval', '1D');
    chart.setAttribute('timezone', 'Asia/Seoul');
    chart.setAttribute('chart-type', 'candles');
    chart.setAttribute('theme', 'dark');
    chart.setAttribute('allow-symbol-change', '');
    chart.setAttribute('hide-snapshot-button', '');
    // The official widget exposes only a shared legend toggle: leave the legend visible for change % testing.
    host.replaceChildren(chart);
  }

  // This is the same complete card template for live widgets and recording.
  // No mount, timers or data requests occur when callers request the markup.
  function recordingWidgetCardMarkup(id) {
      if (id === 'rising-sector') {
        return `<article class="central-widget-card central-widget-card--rising-sector" data-central-widget-id="rising-sector" aria-label="${window.GaemiGTPIndustryDisplayNames?'강세·약세 섹터':'강세·약세 업종'} 위젯">
          <div class="gsc-head gswr-head"><span class="gsc-head__title" data-widget-drag-handle="rising-sector" title="끌어서 이동">${window.GaemiGTPIndustryDisplayNames?'강세·약세 섹터':'강세·약세 업종'}</span>
            <div class="gswr-menu-host"><button type="button" class="gsc-head__button gswr-menu-toggle" data-gswr-menu-toggle aria-label="국내·해외 선택" title="시장 선택" aria-expanded="false" aria-controls="gswrMarketMenu">⋯</button><div id="gswrMarketMenu" class="gswr-market-menu" data-gswr-menu role="group" aria-label="시장 선택" hidden><button type="button" class="gswr-market" data-gswr-market="kr" aria-pressed="false">국내</button><button type="button" class="gswr-market" data-gswr-market="us" aria-pressed="false">해외</button></div></div>
            <button type="button" class="gsc-head__button" data-gswr-fold aria-expanded="true" aria-controls="gswrBody" aria-label="${window.GaemiGTPIndustryDisplayNames?'강세·약세 섹터':'강세·약세 업종'} 접기" title="접기"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6"></path></svg></button>
            <button type="button" class="gsc-head__button" data-central-widget-remove="rising-sector" onclick="window.GaemiGTPWidgetDock.remove('rising-sector')" aria-label="${window.GaemiGTPIndustryDisplayNames?'강세·약세 섹터':'강세·약세 업종'} 위젯 닫기" title="닫기"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"></path></svg></button></div>
          <div id="gswrBody" class="gswr-content" data-gswr-content role="region" aria-label="${window.GaemiGTPIndustryDisplayNames?'강세·약세 섹터':'강세·약세 업종'} 순위"><div class="gswr-empty">순위 불러오는 중…</div></div>
        </article>`;
      }
      if (id === 'kr-popular') {
        return '<article class="central-widget-card central-widget-card--kr-popular" data-central-widget-id="kr-popular" aria-label="개미인기종목 위젯"><div data-kr-popular-target class="gtv"><div class="gtv-head" data-widget-drag-handle="kr-popular"><span class="gtv-head__title">개미인기종목</span><button type="button" class="gtv-head__button" onclick="window.GaemiGTPWidgetDock.remove(&quot;kr-popular&quot;)" aria-label="개미인기종목 닫기">×</button></div><p role="status">위젯을 불러오는 중…</p></div></article>';
      }
      if (id === 'schedule') {
        return `<article class="central-widget-card central-widget-card--schedule" data-central-widget-id="schedule" aria-label="주요일정 위젯">
          <div class="gsc-head">
            <span class="gsc-head__title">주요일정</span>
            <button type="button" class="gsc-head__button" data-schedule-toggle aria-expanded="true" aria-controls="scheduleWidgetBody" aria-label="주요일정 접기" title="주요일정 접기"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6"></path></svg></button>
            <button type="button" class="gsc-head__button" data-schedule-close aria-label="주요일정 위젯 닫기" title="닫기">
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"></path></svg>
            </button>
          </div>
          <div id="scheduleWidgetBody" data-schedule-root></div>
        </article>`;
      }
      if (id === 'industry') {
        return '<article class="central-widget-card central-widget-card--industry" data-central-widget-id="industry" aria-label="섹터맵 위젯"><div data-industry-widget-target="center"></div></article>';
      }
    return null;
  }

  function render({ preserveWorkspace = false } = {}) {
    const dock = root();
    const bodyEl = body();
    if (!dock || !bodyEl) return;
    const staging = document.createElement('div');
    const embeddedHost = embeddedIndustryMarketHost();
    const renderIds = [...new Set([...activeIds, ...groupedMembers(), ...(embeddedHost ? INDUSTRY_MARKET_IDS.filter(id => id === 'nasdaq-futures' || catalog()[id]) : [])])];
    staging.innerHTML = renderIds.filter(id => !cards.has(id)).map(id => {
      const meta = catalog()[id];
      if (id === 'rising-sector') return recordingWidgetCardMarkup(id);
      if (id === 'industry') return recordingWidgetCardMarkup(id);
      if (id === 'kr-popular') return recordingWidgetCardMarkup(id);
      if (id === 'trading-value') {
        return '<article class="central-widget-card central-widget-card--trading-value" data-central-widget-id="trading-value" aria-label="거래대금 위젯"><div data-trading-value-target></div></article>';
      }
      if (id === 'news-feed') {
        return `<article class="central-widget-card central-widget-card--news-feed" data-central-widget-id="news-feed" aria-label="뉴스 위젯">
          <div class="gsc-head gnw-head">
            <span class="gsc-head__title" data-widget-drag-handle="news-feed" title="끌어서 이동">뉴스</span>
            <button type="button" class="gsc-head__button" data-news-toggle aria-expanded="true" aria-controls="newsWidgetBody" aria-label="뉴스 접기" title="뉴스 접기"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6"></path></svg></button>
            ${onEditorialPage() ? '' : '<button type="button" class="gsc-head__button" data-news-close aria-label="뉴스 위젯 닫기" title="닫기"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"></path></svg></button>'}
          </div>
          <section id="newsWidgetBody" class="gnw-root" data-gnw-root aria-label="뉴스 검색과 목록"></section>
        </article>`;
      }
      if (onEditorialPage()) {
        return `<article class="central-widget-card" data-central-widget-id="${escapeHtml(id)}"><div class="central-widget-card__top"><span class="central-widget-card__name" data-widget-drag-handle="${escapeHtml(id)}">${escapeHtml(meta.title)}</span></div><div data-editorial-widget-mount></div></article>`;
      }
      if (id === 'watchlist') {
        // 관심종목(뉴스 페이지만): 주요일정과 같은 머리줄(이름 · 접기 · 닫기). 몸통은 widgets/watchlist/watchlist.js가 채운다.
        return `<article class="central-widget-card central-widget-card--watchlist gwl-card" id="gwlCard" data-central-widget-id="watchlist" aria-label="관심종목 위젯">
          <div class="gsc-head">
            <span class="gsc-head__title">관심종목</span>
            <button type="button" class="gsc-head__button" data-watchlist-toggle aria-expanded="true" aria-controls="gwlBody" aria-label="관심종목 접기" title="관심종목 접기"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6"></path></svg></button>
            <button type="button" class="gsc-head__button" data-watchlist-close onclick="window.GaemiGTPWidgetDock.remove('watchlist')" aria-label="관심종목 위젯 닫기" title="닫기"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"></path></svg></button>
          </div>
          <div id="gwlBody"><div class="gwl-list"></div><p class="gwl-empty">뉴스에서 하트를 누르면 여기에 모여요</p></div>
        </article>`;
      }
      if (id === 'schedule') return recordingWidgetCardMarkup(id);
      if (id === 'news-caption' || id === 'securities-caption' || id === 'schedule-caption') {
        const label = meta.title;
        return `<article class="central-widget-card central-widget-card--news-caption" data-central-widget-id="${id}" aria-label="${label} 위젯">
          <button type="button" class="central-widget-card__close central-widget-card__close--overlay" data-central-widget-remove="${id}" onclick="window.GaemiGTPWidgetDock.remove('${id}')" aria-label="${label} 위젯 삭제" title="위젯 삭제"><i data-lucide="x" class="w-3 h-3"></i></button>
          <div class="central-widget-card__news-caption-title" data-news-caption-title>${escapeHtml(id === 'news-caption' ? captionHeadline : id === 'schedule-caption' ? '일정 불러오는 중' : '증권 헤드라인 불러오는 중')}</div>
        </article>`;
      }
      if (id === 'nasdaq-cfd-chart') {
        const label = escapeHtml(meta.title);
        return `<article class="central-widget-card central-widget-card--tv-chart central-widget-card--tv-nasdaq-cfd" data-central-widget-id="nasdaq-cfd-chart" aria-label="${label} 위젯">
          <button type="button" class="central-widget-card__close central-widget-card__close--overlay" data-central-widget-remove="nasdaq-cfd-chart" onclick="window.GaemiGTPWidgetDock.remove('nasdaq-cfd-chart')" aria-label="${label} 위젯 삭제" title="위젯 삭제"><i data-lucide="x" class="w-3 h-3"></i></button>
          <div class="central-widget-card__tv-drag" data-widget-drag-handle="nasdaq-cfd-chart" title="끌어서 이동" aria-hidden="true"></div>
          <div data-perp-widget-host></div>
        </article>`;
      }
      if (id === 'skhynix-chart') {
        const label = escapeHtml(meta.title);
        return `<article class="central-widget-card central-widget-card--tv-chart central-widget-card--tv-mini central-widget-card--perp-mini" data-central-widget-id="skhynix-chart" aria-label="${label} 위젯">
          <button type="button" class="central-widget-card__close central-widget-card__close--overlay" data-central-widget-remove="skhynix-chart" onclick="window.GaemiGTPWidgetDock.remove('skhynix-chart')" aria-label="${label} 위젯 삭제" title="위젯 삭제"><i data-lucide="x" class="w-3 h-3"></i></button>
          <div class="central-widget-card__tv-drag" data-widget-drag-handle="skhynix-chart" title="끌어서 이동" aria-hidden="true"></div>
          <div data-perp-widget-host></div>
        </article>`;
      }
      if (id === 'daily-chart') {
        return `<article class="central-widget-card central-widget-card--tv-chart central-widget-card--tv-daily" data-central-widget-id="daily-chart" aria-label="나스닥100 일봉 차트">
          <div class="tradingview-widget-container" data-tv-daily-host><div class="tradingview-widget-container__widget"></div></div>
          <div data-daily-chart-drag-handle title="사이드바로 이동" aria-hidden="true"></div>
          <button type="button" class="central-widget-card__close central-widget-card__close--overlay" data-central-widget-remove="daily-chart" onclick="window.GaemiGTPWidgetDock.remove('daily-chart')" aria-label="일봉 차트 위젯 삭제" title="위젯 삭제"><i data-lucide="x" class="w-3 h-3"></i></button>
          <button type="button" class="central-widget-card__daily-resize" data-daily-chart-resize aria-label="일봉 차트 크기 조절 (방향키 사용 가능)" title="끌어서 가로·세로 크기 조절"></button>
        </article>`;
      }
      // The formerly retired KOSPI200 night quote is an internal member, not
      // a separate selectable chart. Actual prices come only from the relay.
      if(id==='night-futures') return `<article class="central-widget-card central-widget-card--kospi central-widget-card--qqq-muted" data-central-widget-id="night-futures" data-night-futures-widget><div class="central-widget-card__kospi-title"><span>야간</span></div><div class="central-widget-card__kospi-body"><div class="central-widget-card__kospi-copy"><div class="central-widget-card__kospi-row central-widget-card__kospi-market"><strong data-night-futures-price>—</strong><span class="central-widget-card__kospi-change" data-night-futures-change>—</span></div></div></div></article>`;
      if (['dollar-index', 'wti', 'us-2y', 'us-10y', 'sox', 'btc-usd', 'btc-krw','kospi-index','kosdaq-index'].includes(id)) {
        const meta = catalog()[id];
        const marketNames = { 'dollar-index': 'DXY 달러인덱스', wti: '유가 USDT', sox: '반도체 USDT', 'btc-usd': '비트코인 USD', 'btc-krw': 'BTC/KRW', 'kospi-index':'코스피', 'kosdaq-index':'코스닥', 'us-2y': '미국 2년물', 'us-10y': '미국 10년물' };
        return `
        <article class="central-widget-card central-widget-card--kospi central-widget-card--qqq-muted" data-central-widget-id="${escapeHtml(id)}" data-market-indicator-widget="${escapeHtml(id)}">
          <button type="button" class="central-widget-card__close central-widget-card__close--overlay" data-central-widget-remove="${escapeHtml(id)}" onclick="window.GaemiGTPWidgetDock.remove('${escapeHtml(id)}')" aria-label="${escapeHtml(meta.title)} 위젯 삭제" title="위젯 삭제">
            <i data-lucide="x" class="w-3 h-3"></i>
          </button>
          <div class="central-widget-card__kospi-title"><span>${marketNames[id]}</span><span class="central-widget-card__kospi-market-name" data-market-indicator-source hidden></span></div>
          <div class="central-widget-card__kospi-body" aria-label="${escapeHtml(meta.title)} 시세 흐름">
            <svg class="central-widget-card__sparkline" viewBox="0 0 72 28" preserveAspectRatio="none" aria-hidden="true">
              <defs>
                <linearGradient id="${id}IndicatorGradient" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stop-color="currentColor" stop-opacity="0.28"></stop>
                  <stop offset="100%" stop-color="currentColor" stop-opacity="0"></stop>
                </linearGradient>
              </defs>
              <polygon data-market-indicator-fill points=""></polygon>
              <polyline data-market-indicator-line points=""></polyline>
            </svg>
            <div class="central-widget-card__kospi-copy">
              <div class="central-widget-card__kospi-row central-widget-card__kospi-market">
                <strong data-market-indicator-value>—</strong>
                <span class="central-widget-card__kospi-change" data-market-indicator-change>—</span>
              </div>
            </div>
          </div>
        </article>`;
      }
      // A board-only cell, never a selectable or saved plugin. The separate QQQ ETF remains unchanged.
      if (id === 'nasdaq-futures') {
        return `<article class="central-widget-card central-widget-card--kospi central-widget-card--qqq-muted" data-central-widget-id="nasdaq-futures" data-nasdaq-futures-widget aria-label="나스닥100 USDT 무기한 선물">
          <div class="central-widget-card__kospi-title"><span>나스닥 선물</span></div>
          <div class="central-widget-card__kospi-body"><div class="central-widget-card__kospi-copy"><div class="central-widget-card__kospi-row central-widget-card__kospi-market"><strong data-kospi-price data-nasdaq-futures-price>—</strong><span class="central-widget-card__kospi-change" data-kospi-change data-nasdaq-futures-change>—</span></div></div></div>
        </article>`;
      }
      if (id === 'qqq' || id === 'spy' || id === 'dia' || id === 'gold' || id === 'copper' || id === 'usdkrw') {
        const isQuoteWidget = ['gold','copper','usdkrw'].includes(id);
        const isEtf = id !== 'qqq';
        const symbol = id === 'gold' ? '금 USDT' : id === 'copper' ? '구리 USDT' : id === 'usdkrw' ? '달러/원' : id.toUpperCase();
        const marketName = id === 'gold' ? 'XAUUSDT' : id === 'copper' ? 'COPPERUSDT' : id === 'usdkrw' ? 'USD/KRW' : id === 'spy' ? 'S&P 500' : id === 'dia' ? '다우' : '나스닥';
        return `
        <article class="central-widget-card central-widget-card--kospi central-widget-card--qqq-muted" data-central-widget-id="${escapeHtml(id)}" ${isQuoteWidget ? 'data-market-quote-widget="' + id + '"' : ''}>
          <button type="button" class="central-widget-card__close central-widget-card__close--overlay" data-central-widget-remove="${escapeHtml(id)}" onclick="window.GaemiGTPWidgetDock.remove('${escapeHtml(id)}')" aria-label="${symbol} 위젯 삭제" title="위젯 삭제">
            <i data-lucide="x" class="w-3 h-3"></i>
          </button>
          <div class="central-widget-card__kospi-title"><span>${symbol}</span><span class="central-widget-card__kospi-market-name">${marketName}</span></div>
          <div class="central-widget-card__kospi-body" aria-label="${symbol} ${isQuoteWidget ? '시세 흐름' : '실시간 체결가 차트'}">
            <svg class="central-widget-card__sparkline" viewBox="0 0 72 28" preserveAspectRatio="none" aria-hidden="true">
              <defs>
                <linearGradient id="${isEtf ? id : 'kospi'}SparklineGradient" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stop-color="currentColor" stop-opacity="0.28"></stop>
                  <stop offset="100%" stop-color="currentColor" stop-opacity="0"></stop>
                </linearGradient>
              </defs>
              <polygon data-kospi-sparkline-fill ${isQuoteWidget ? 'data-market-quote-fill' : ''} points=""></polygon>
              <polyline data-kospi-sparkline ${isQuoteWidget ? 'data-market-quote-line' : ''} points=""></polyline>
            </svg>
            <div class="central-widget-card__kospi-copy">
              <div class="central-widget-card__kospi-row central-widget-card__kospi-market"><strong data-kospi-price ${isQuoteWidget ? 'data-market-quote-value' : ''}>—</strong><span class="central-widget-card__kospi-change" data-kospi-change ${isQuoteWidget ? 'data-market-quote-percent' : ''}>—</span></div>
            </div>
          </div>
          ${isEtf ? '' : '<a class="central-widget-card__kospi-reason" data-qqq-reason target="_blank" rel="noopener noreferrer" hidden></a>'}
        </article>`;
      }

      return `<article class="central-widget-card" data-central-widget-id="${escapeHtml(id)}">
        <div class="central-widget-card__top">
          <div class="central-widget-card__name">${escapeHtml(meta.title)}</div>
          <button type="button" class="central-widget-card__close" data-central-widget-remove="${escapeHtml(id)}" onclick="window.GaemiGTPWidgetDock.remove('${escapeHtml(id)}')" aria-label="${escapeHtml(meta.title)} 위젯 삭제" title="위젯 삭제"><i data-lucide="x" class="w-3 h-3"></i></button>
        </div>
        <div class="central-widget-card__desc" data-central-widget-mount="${escapeHtml(id)}">${escapeHtml(meta.description)} · 데이터 준비 중</div>
      </article>`;
    }).join('');
    for (const [id, card] of cards) {
      if (!renderIds.includes(id)) { card.remove(); cards.delete(id); placements.delete(id); }
    }
    for (const card of Array.from(staging.children)) {
      const id = card.dataset.centralWidgetId;
      cards.set(id, card);
      if (onEditorialPage()) catalog()[id]?.mount?.(card.querySelector('[data-editorial-widget-mount]'));
      if (onNewsPage()) card.querySelectorAll('[data-schedule-close],[data-watchlist-close]').forEach(control => control.remove());
      addCardActions(card, id);
      if (groupedOwner(id)) { bodyEl.appendChild(card); }
      else if (embeddedHost && isEmbeddedMarket(id)) {
        card.dataset.industryMarketEmbedded = 'true';
        embeddedHost.appendChild(card);
      } else {
        bodyEl.appendChild(card);
        moveWidget(id, placementFor(id), { restoring: true, preserveWorkspace });
      }
    }
    syncMarketGroups();
    // Move the real nodes in their fixed broadcast order, and return selected
    // nodes to their saved standalone placements on the KR tab, fold or close.
    for (const id of activeIds) {
      const card = cards.get(id);
      if (card?.dataset.industryMarketEmbedded !== 'true' || isEmbeddedMarket(id)) continue;
      delete card.dataset.industryMarketEmbedded;
      const where = placementFor(id);
      const target = where === 'center' ? bodyEl : ensurePortableSlot(where, id);
      const beforeId = activeIds.slice(activeIds.indexOf(id)+1).find(next => cards.get(next)?.parentElement === target);
      moveWidget(id, where, { restoring: true, preserveWorkspace: true, beforeId });
    }
    for(const id of [...industryMarketMirrors.keys()]){
      if(!embeddedHost||(!activeIds.includes(id)&&!groupedOwner(id))||!cards.has(id))removeIndustryMarketMirror(id);
    }
    if (embeddedHost) {
      for (const [index,id] of INDUSTRY_MARKET_IDS.entries()) {
        const card=cards.get(id);
        if(!card)continue;
        const display=activeIds.includes(id)||groupedOwner(id)?industryMarketMirror(id,card):card;
        if(display===card)card.dataset.industryMarketEmbedded='true';
        const before=embeddedHost.children[index]||null;
        if(before!==display)insertWidgetCard(embeddedHost,display,before);
      }
    }
    syncLeftTabs();
    dock.dataset.count = String(bodyEl.children.length);
    if (onEditorialPage()) {
      window.dispatchEvent(new CustomEvent('gaemi:widget-change'));
      return;
    }
    document.querySelectorAll('[data-central-widget-mount]').forEach(node => {
      window.GaemiGTPAnalysisWidgets?.mount?.(node.dataset.centralWidgetMount, node);
    });
    if (staging.querySelector('[data-gnw-root]') || cards.get('news-feed')?.dataset.newsMounted !== 'true') {
      window.GaemiGTPNewsWidget?.mount?.();
      if (cards.has('news-feed')) cards.get('news-feed').dataset.newsMounted = 'true';
    }
    window.GaemiGTPPerpetualWidgets?.mount?.(cards.get('nasdaq-cfd-chart'));
    window.GaemiGTPPerpetualWidgets?.mount?.(cards.get('skhynix-chart'));
    mountTvDailyChart(cards.get('daily-chart'));
    window.GaemiGTPIndustryWidget?.mount?.();
    window.GaemiGTPRisingSectorWidget?.mount?.(cards.get('rising-sector'));
    if (!onNewsPage()) window.GaemiGTPTradingValueWidget?.mount?.();
    if (marketWidgetActive('spy') || marketWidgetActive('dia')) void refreshMarketEtfSnapshot();
    if (activeIds.includes('schedule')) window.GaemiGTPSchedule?.render?.();
    if (activeIds.includes('watchlist')) window.GaemiGTPWatchlistWidget?.refresh?.();
    window.dispatchEvent(new CustomEvent('gaemi:widget-change'));
    if (window.lucide) window.lucide.createIcons();
    if (marketWidgetActive('qqq')) updateQqqCard();
    if (marketWidgetActive('night-futures')) updateNightFuturesCard();
    if (marketWidgetActive('gold') || marketWidgetActive('copper') || marketWidgetActive('usdkrw')) {
      window.GaemiGTPMarketQuoteWidgets?.mount?.();
    }
    if (['us-2y', 'us-10y', 'dollar-index', 'vix', 'wti', 'sox', 'btc-usd', 'btc-krw','kospi-index','kosdaq-index'].some(marketWidgetActive)) {
      window.GaemiGTPMarketIndicators?.mount?.();
    }
    for (const symbol of Object.keys(marketEtfs)) {
      if (marketWidgetActive(symbol.toLowerCase())) updateMarketEtfCard(symbol);
    }

  }
  function setChartSelection(symbol) {
    chartSymbol = /^[A-Z0-9.\\-]{1,20}$/.test(String(symbol || '')) ? String(symbol) : '';
  }

  function renderInlineChart(target, symbol, initialChangePct = null) {
    clearTimeout(chartRefreshTimer);
    chartController?.abort();
    setChartSelection(symbol);
    if (!chartSymbol || !target) return;
    const selected = chartSymbol;
    inlineChart = { target, symbol: selected, updateLive: null };
    chartRetryDelay = 15000;
    return loadChart(target, selected, initialChangePct);
  }

  function isInlineChartActive() {
    return Boolean(inlineChart?.target?.isConnected);
  }

  function onUsLiveQuotes(event) {
    const active = inlineChart;
    if (!active?.target?.isConnected || typeof active.updateLive !== 'function') return;
    const items = event.detail?.items;
    const quote = Array.isArray(items)
      ? items.find(row => row && row.symbol === active.symbol) : null;
    active.updateLive(quote || null);
  }

  async function loadChart(target, symbol, initialChangePct) {
    if (!target || !symbol || document.hidden) return;
    clearTimeout(chartRefreshTimer);
    chartController?.abort();
    const controller = new AbortController();
    chartController = controller;
    const requestTimeout = setTimeout(() => controller.abort(), 15000);
    const current = ++chartRequest;
    let historyReady = false;
    const previous = target.querySelector('canvas');
    const status = document.createElement('div');
    status.className = 'us-daily-chart__live';
    status.setAttribute('role', 'status');
    status.style.textAlign = 'right';
    const showPercentage = (change) => {
      if (!Number.isFinite(change)) return;
      status.textContent = (change > 0 ? '+' : '') + change.toFixed(2) + '%';
      status.style.color = change > 0 ? '#ff8da1' : change < 0 ? '#38bdf8' : '#a5abb5';
    };
    showPercentage(initialChangePct);
    const updateLive = (quote) => {
      const now = Date.now();
      const fresh = quote && quote.symbol === symbol && quote.stale === false
        && Number.isFinite(quote.price) && quote.price > 0
        && Number.isFinite(quote.received_at_ms)
        && quote.received_at_ms <= now + 5000;
      if (fresh) showPercentage(quote.change_pct);
    };
    if (inlineChart?.target === target && inlineChart.symbol === symbol) {
      inlineChart.updateLive = updateLive;
    }
    const loading = document.createElement('div');
    loading.textContent = '';
    if (!previous) target.replaceChildren(loading);
    try {
      const cached = chartDataCache.get(symbol);
      let data;
      let responseOk = true;
      if (cached && Date.now() - cached.at < CHART_HISTORY_TTL) {
        data = cached.data;
      } else {
        // Only the new Pages site reads chart history from R2; Render remains unchanged.
        const chartOrigin = window.location.hostname === 'gaemigtp-main.pages.dev'
          ? window.location.origin : BACKEND_URL;
        const response = await fetch(chartOrigin + '/market/us-daily-chart?symbol=' +
          encodeURIComponent(symbol), { cache: 'default', signal: controller.signal });
        data = await response.json();
        responseOk = response.ok;
        if (responseOk && data.ok && Array.isArray(data.rows) && data.rows.length) {
          if (chartDataCache.size >= 20) chartDataCache.delete(chartDataCache.keys().next().value);
          chartDataCache.set(symbol, { at: Date.now(), data });
        }
      }
      if (current !== chartRequest || !target.isConnected) return;
      if (!responseOk || !data.ok || !Array.isArray(data.rows) || !data.rows.length) {
        if (!previous) loading.textContent = '일봉 데이터를 준비 중이야. 자동으로 다시 확인할게.';
        return;
      }
      historyReady = true;
      chartRetryDelay = 15000;
      loading.remove();
      const plot = document.createElement('div');
      plot.className = 'us-daily-chart__plot';
      const canvas = document.createElement('canvas');
      canvas.height = 272;
      canvas.tabIndex = 0;
      canvas.setAttribute('aria-label', data.name + ' 일봉. 마우스나 터치로 개별 봉 정보 확인');
      const tooltip = document.createElement('div');
      tooltip.className = 'us-daily-chart__tooltip';
      tooltip.hidden = true;
      tooltip.setAttribute('role', 'status');
      plot.append(canvas);
      target.replaceChildren(status, plot, tooltip);
      drawCandles(canvas, data.rows, tooltip);
    } catch (_) {
      if (current === chartRequest && target.isConnected && !previous)
        loading.textContent = '일봉 연결을 다시 확인 중이야.';
    } finally {
      clearTimeout(requestTimeout);
      if (current === chartRequest && inlineChart?.target === target && target.isConnected) {
        const nextRead = historyReady ? CHART_HISTORY_TTL : chartRetryDelay;
        if (!historyReady) chartRetryDelay = Math.min(60000, chartRetryDelay * 2);
        chartRefreshTimer = setTimeout(() => {
          if (inlineChart?.target !== target || !target.isConnected) return;
          if (document.hidden) return;
          return loadChart(target, symbol, initialChangePct);
        }, nextRead);
      }
    }
  }


  function drawCandles(canvas, input, tooltip) {
    const valid = input.filter(row =>
      ['open', 'high', 'low', 'close'].every(key => Number.isFinite(Number(row[key])) && Number(row[key]) > 0));
    const rows = valid.slice(-65);
    if (!rows.length) return;
    const width = Math.max(320, canvas.getBoundingClientRect().width || 560);
    const height = 272;
    const ratio = window.devicePixelRatio || 1;
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    canvas.style.height = height + 'px';
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.scale(ratio, ratio);
    const left = 8, right = 8, top = 10, priceBottom = 205, volumeTop = 222, volumeBottom = 262;
    const chartWidth = width - left - right;
    const highs = rows.map(row => Number(row.high));
    const lows = rows.map(row => Number(row.low));
    const hi = Math.max(...highs), lo = Math.min(...lows);
    const padding = Math.max((hi - lo) *0.08, 0.01);
    const min = lo - padding, max = hi + padding;
    const y = value => top + (max - value) / (max - min) * (priceBottom - top);
    const step = chartWidth / rows.length, candleWidth = Math.max(2, Math.min(10, step * 0.65));
    const volMax = Math.max(1, ...rows.map(row => Number(row.volume) || 0));
    rows.forEach((row, index) => {
      const x = left + step * (index + 0.5);
      const open = Number(row.open), close = Number(row.close);
      ctx.strokeStyle = ctx.fillStyle = close >= open ? '#e44f64' : '#3987e4';
      ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(x, y(Number(row.high))); ctx.lineTo(x, y(Number(row.low))); ctx.stroke();
      const a = y(open), b = y(close);
      ctx.fillRect(x - candleWidth / 2, Math.min(a,b), candleWidth, Math.max(1.5, Math.abs(a-b)));
      const volHeight = (Number(row.volume) || 0) / volMax * (volumeBottom - volumeTop);
      ctx.fillStyle = '#50545c';
      ctx.fillRect(x - candleWidth / 2, volumeBottom - volHeight, candleWidth, volHeight);
    });

    const price = value => '$' + Number(value).toLocaleString('en-US', {
      minimumFractionDigits: 2, maximumFractionDigits: 2
    });
    function showCandle(index) {
      if (index < 0 || index >= rows.length || !canvas.isConnected) return;
      const row = rows[index];
      const fields = [
        ['시가', price(row.open)], ['고가', price(row.high)],
        ['저가', price(row.low)], ['종가', price(row.close)],
        ['거래량', row.volume == null ? '—' : Number(row.volume).toLocaleString('ko-KR') + '주']
      ];
      tooltip.replaceChildren();
      const dateEl = document.createElement('div');
      dateEl.className = 'us-daily-chart__tooltip-date';
      dateEl.textContent = row.date;
      const grid = document.createElement('div');
      grid.className = 'us-daily-chart__tooltip-grid';
      fields.forEach(([name, value]) => {
        const item = document.createElement('div');
        const key = document.createElement('span');
        key.textContent = name;
        const val = document.createElement('strong');
        val.textContent = value;
        item.append(key, val);
        grid.appendChild(item);
      });
      tooltip.append(dateEl, grid);
      tooltip.hidden = false;
      const hostWidth = canvas.parentElement?.clientWidth || width;
      const centerX = left + step * (index + 0.5);
      const desiredLeft = centerX - tooltip.offsetWidth / 2;
      tooltip.style.left = Math.round(Math.min(Math.max(0, desiredLeft), Math.max(0, hostWidth - tooltip.offsetWidth))) + 'px';
    }
    function candleIndex(event) {
      const bounds = canvas.getBoundingClientRect();
      const x = (event.clientX - bounds.left) * (width / bounds.width);
      if (x < left || x > width - right) return -1;
      return Math.min(rows.length - 1, Math.max(0, Math.floor((x - left) / step)));
    }
    canvas.addEventListener('pointermove', event => {
      if (event.pointerType === 'mouse' || event.pointerType === 'pen') {
        const index = candleIndex(event);
        if (index >= 0) showCandle(index);
        else tooltip.hidden = true;
      }
    });
    canvas.addEventListener('pointerleave', event => {
      if (event.pointerType !== 'touch') tooltip.hidden = true;
    });
    // Touch devices: tap a candle to pin its details until the next tap.
    canvas.addEventListener('pointerdown', event => {
      if (event.pointerType !== 'mouse') {
        const index = candleIndex(event);
        if (index >= 0) showCandle(index);
      }
    });
    canvas.addEventListener('keydown', event => {
      if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
      event.preventDefault();
      const active = Number(canvas.dataset.selectedIndex);
      const index = Number.isFinite(active)
        ? Math.min(rows.length - 1, Math.max(0, active + (event.key === 'ArrowRight' ? 1 : -1)))
        : rows.length - 1;
      canvas.dataset.selectedIndex = String(index);
      showCandle(index);
    });
    canvas.addEventListener('blur', () => { tooltip.hidden = true; });
    return { width, left, right, top, priceBottom, min, max };
  }

  function add(id) {
    if (onNewsPage()) return false;
    const meta = catalog()[id];
    if (id === 'chart' || !meta || activeIds.includes(id)) return false;
    activeIds.push(id);
    // Catalog metadata defines only the first placement. A saved/manual move always wins.
    if (id === 'daily-chart') {
      placements.set(id, 'right');
    } else if (!placements.has(id)) {
      const initial = newsDefault(id) || (['left', 'center', 'right'].includes(meta.defaultPlacement)
        ? meta.defaultPlacement : (id === 'schedule' ? 'right' : 'center'));
      placements.set(id, initial);
    }
    savePlacements();
    saveState();
    if (id === 'qqq') window.dispatchEvent(new CustomEvent('gaemi:qqq-placement'));
    if (id === 'spy' || id === 'dia') {
      window.dispatchEvent(new CustomEvent('gaemi:market-widget-placement'));
      void refreshMarketEtfSnapshot();
    }
    // Keep the plugin catalog and the user's current workspace visible.
    // The widget is still placed in its configured slot, but adding it is not
    // a request to navigate to that slot.
    render({ preserveWorkspace: true });
    window.GaemiGTPPluginSidebar?.render?.();
    return true;
  }
  // 뉴스 페이지(/): 처음 열 때나 새로고침할 때 "일정" 메뉴 위젯은 늘 접힌 모양(머리줄만)으로 시작한다
  // (방송 페이지 오른쪽 사이드바처럼, 민재 2026-12-19). 펼치고 접는 건 그 뒤로 머리줄 단추로 한다.
  // 방송 페이지(/broadcast): 주요일정·뉴스·거래대금도 새로고침할 때마다 접힌 채로 시작한다(민재 2026-12-19, "방송시스템").
  const FOLD_TOGGLES = Object.freeze({ '[data-schedule-toggle]': '주요일정', '[data-trading-value-toggle]': '거래대금', '[data-watchlist-toggle]': '관심종목' });
  const BROADCAST_FOLD_TOGGLES = Object.freeze({ '[data-schedule-toggle]': '주요일정', '[data-news-toggle]': '뉴스', '[data-trading-value-toggle]': '거래대금' });
  function foldNewsWidgets(toggles = FOLD_TOGGLES) {
    for (const [selector, name] of Object.entries(toggles)) {
      document.querySelectorAll('[data-central-widget-id] ' + selector).forEach(button => {
        if (button.getAttribute('aria-expanded') === 'false') return;
        button.setAttribute('aria-expanded', 'false');
        button.setAttribute('aria-label', name + ' 펼치기');
        button.title = name + ' 펼치기';
        const target = document.getElementById(button.getAttribute('aria-controls'));
        if (target) target.hidden = true;
      });
    }
  }
  function remove(id) {
    if (onNewsPage()) return false;
    const next = activeIds.filter(item => item !== id);
    const changed = next.length !== activeIds.length;
    activeIds = next;
    if (changed) {
      placements.delete(id);
      savePlacements();
      saveState();
      render();
      if (id === 'qqq') window.dispatchEvent(new CustomEvent('gaemi:qqq-placement'));
      if (id === 'spy' || id === 'dia') window.dispatchEvent(new CustomEvent('gaemi:market-widget-placement'));
      window.GaemiGTPPluginSidebar?.render?.();
    }
    return changed;
  }
  function purgeRetiredWidgets() {
    // Delete only retired IDs from legacy/current saved layout, preserving all
    // other widget rows, positions and order even on a different page.
    for (const key of [LEGACY_STATE_KEY, BROADCAST_STATE_KEY, NEWS_STATE_KEY, PLACEMENT_KEY, NEWS_PLACEMENT_KEY, EDITORIAL_IDS_KEY, EDITORIAL_PLACEMENTS_KEY]) {
      const value = storedJson(key);
      try {
        if (Array.isArray(value)) {
          const next=value.filter(id=>!RETIRED_WIDGET_IDS.includes(id));
          if (next.length!==value.length) localStorage.setItem(key,JSON.stringify(next));
        } else if (value && typeof value==='object') {
          let removed=false;
          for (const id of RETIRED_WIDGET_IDS) {
            if (Object.hasOwn(value,id)) {delete value[id];removed=true;}
          }
          if (removed) localStorage.setItem(key,JSON.stringify(value));
        }
      } catch (_) {}
    }
  }
  function initialize() {
    const dock = root();
    if (!dock || dock.dataset.bound === 'true') return;
    dock.dataset.bound = 'true';
    purgeRetiredWidgets();
    if (onEditorialPage()) {
      initializeWidgetDragging();
      Object.entries(readPlacements()).forEach(([id, where]) => placements.set(id, where));
      activeIds = readState();
      render();
      return; // No broadcast migrations, quote listeners, subscriptions, or timers.
    }
    if (!onNewsPage() && body()) {
      try {
        const manual = localStorage.getItem(CENTER_MANUAL_KEY);
        if (manual === 'true' || manual === 'usdkrw') body().dataset.centerManual = manual;
      } catch (_) {}
    }
    loadDailySize();
    if (!onNewsPage()) initializeWidgetDragging();
    window.addEventListener('pagehide', () => {
      if (!onNewsPage() && activeIds.includes('daily-chart')) saveDailySize();
    });
    Object.entries(readPlacements()).forEach(([id, where]) => placements.set(id, where));
    activeIds = readState();
    if (!onNewsPage()) {
      const savedIds=storedJson(stateKey()), savedPlaces=storedJson(placementKey());
      if ((Array.isArray(savedIds)&&savedIds.some(id=>catalog()[id]?.replacedBy)) ||
          (savedPlaces&&Object.keys(savedPlaces).some(id=>catalog()[id]?.replacedBy))) {
        savePlacements();saveState();
      }
    }
    // One time, when the 시장/업종/거래대금 tabs went away: quote widgets saved on the
    // left move to the center news area, and 거래대금 becomes a left widget.
    try {
      if (!onNewsPage() && localStorage.getItem(TRADING_VALUE_MIGRATION_KEY) !== 'true') {
        for (const [id, where] of placements) {
          if (where === 'left' && !['industry', 'trading-value', 'daily-chart'].includes(id)) placements.set(id, 'center');
        }
        if (!activeIds.includes('trading-value')) {
          activeIds.push('trading-value');
          placements.set('trading-value', newsDefault('trading-value') || 'left');
        }
        localStorage.setItem(TRADING_VALUE_MIGRATION_KEY, 'true');
        savePlacements();
        saveState();
      }
    } catch (_) {}
    // News retains its own storage keys, but placement and membership are fixed.
    if (onNewsPage()) {
      placements.clear();
      for (const id of activeIds) placements.set(id, NEWS_PAGE_DEFAULT[id]);
      savePlacements();
      saveState();
    }
    render();
    if (!Array.isArray(storedJson(stateKey()))) {
      if (onNewsPage()) savePlacements();
      saveState();
    }
    if (!onNewsPage()) foldNewsWidgets(BROADCAST_FOLD_TOGGLES);
    // The plugin sidebar can initialize before the dock restores its saved widgets.
    // Re-sync its add/remove labels after the dock state is ready.
    window.GaemiGTPPluginSidebar?.render?.();
    document.addEventListener('visibilitychange', () => {
      const active = inlineChart;
      if (!document.hidden && active?.target?.isConnected)
        loadChart(active.target, active.symbol, null);
    });
    window.addEventListener('gaemi:qqq-quote', onQqqQuote);
    window.addEventListener('gaemi:market-etf-quotes', onMarketEtfQuotes);
    window.addEventListener('gaemi:night-futures-quote', onNightFuturesQuote);
    document.addEventListener('visibilitychange', refreshMarketEtfSnapshot);
    setInterval(refreshMarketEtfSnapshot, 120000);
    void refreshMarketEtfSnapshot();
    window.addEventListener('gaemi:us-live-quotes', onUsLiveQuotes);
    // Each card X button calls the same remove() action directly.
  }
  // Editorial waits for the protected article API (or explicit fixture preview).
  document.addEventListener('DOMContentLoaded', () => { if (!onEditorialPage()) initialize(); });
  window.GaemiGTPWidgetDock = {
    initialize, add, remove, move: moveWidget, syncLeftTabs, setIndustryMarketStrip,
    recordingWidgetCardMarkup,
    getActiveIds: () => [...activeIds],
    getPlacement: placementFor,
    setNewsHeadline, isActive: marketWidgetActive,
    setNightFuturesQuote: quote => onNightFuturesQuote({ detail: quote }),
    setChartSelection, renderInlineChart, isInlineChartActive, updateMarketQqqReason
  };
}());


