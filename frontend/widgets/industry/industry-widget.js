/* The original sidebar industry map is the one portable DOM node. */
(function () {
  'use strict';

  let industryMap = null;

  function getIndustryMap() {
    if (!industryMap) industryMap = document.getElementById('marketIndustryMap');
    return industryMap;
  }

  function bindHeightHandle(target, map) {
    if (window.GaemiGTPPageMode !== 'broadcast' || target.querySelector('[data-industry-height-handle]')) return;
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.industryHeightHandle = 'true';
    button.title = '끌어서 섹터맵 높이 조절, 두 번 클릭하면 자동 맞춤';
    button.setAttribute('aria-label', '섹터맵 높이 조절: 위아래 화살표, Home 키로 자동 맞춤');
    let drag = null;
    const setHeight = height => window.GaemiGTPMarketSidebar?.setBroadcastIndustryHeight?.(height);
    const boardHeight = () => (target.classList.contains('industry-sector-domestic') ?
      target.querySelector('.kr-sector-panel') : map)?.getBoundingClientRect().height || 0;
    const clear = () => { drag = null; button.style.removeProperty('--industry-height-delta'); };
    // The combined US board has one market row for every two map rows.
    // Convert the user's visible outer-height drag to the map's stored height.
    const heightScale = () => target.classList.contains('industry-sector-us-board') &&
      !target.classList.contains('industry-sector-us-board-separate') ? 2 / 3 : 1;
    button.addEventListener('pointerdown', event => {
      if (event.button !== 0) return;
      drag = { id: event.pointerId, y: event.clientY, height: boardHeight(), scale: heightScale() };
      try { button.setPointerCapture?.(event.pointerId); } catch (_) {}
    });
    button.addEventListener('pointermove', event => {
      if (drag && drag.id === event.pointerId) {
        button.style.setProperty('--industry-height-delta', (event.clientY - drag.y) + 'px');
      }
    });
    button.addEventListener('pointerup', event => {
      if (!drag || drag.id !== event.pointerId) return;
      const delta = event.clientY - drag.y;
      const height = drag.height + delta * drag.scale;
      clear();
      if (Math.abs(delta) >= 3) setHeight(height);
    });
    button.addEventListener('pointercancel', clear);
    button.addEventListener('dblclick', () => setHeight(null));
    button.addEventListener('keydown', event => {
      if (event.key === 'Home') setHeight(null);
      else if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
        setHeight(boardHeight() + (event.key === 'ArrowDown' ? 24 : -24) * heightScale());
      } else return;
      event.preventDefault();
    });
    target.appendChild(button);
  }


  // Broadcast-only selector. The original map remains the same portable DOM
  // node and continues to own the existing height grip and layout.
  const SECTOR_MARKET_KEY = 'gaemiGTP_broadcast_sector_market_v1';
  const NEWS_TOPICS_VIEW_KEY = 'gaemiGTP_broadcast_industry_news_view_v1';
  const KR_STOCK_ONLY_KEY='gaemiGTP_broadcast_kr_stock_only_v1';
  let newsTopicsSelected=false;
  try {newsTopicsSelected=localStorage.getItem(NEWS_TOPICS_VIEW_KEY)==='true';}catch(_){}
  let market = 'us', controller = null, timer = 0, generation = 0, cached = null;
  try {
    const saved=localStorage.getItem(SECTOR_MARKET_KEY);
    if(saved==='kr'||saved==='kr-stocks')market='kr';
    // Retired full boards retain the user's market and existing layout.
    if(saved==='us-board'||saved==='kr-stocks')localStorage.setItem(SECTOR_MARKET_KEY,market);
    if(market==='kr')localStorage.setItem(KR_STOCK_ONLY_KEY,'true');
  } catch (_) {}
  const node = (tag, cls, value) => {
    const el = document.createElement(tag); el.className = cls;
    if (value !== undefined) el.textContent = value; return el;
  };
  function validSnapshot(data) {
    return data?.ok===true && data.market==='kr' &&
      (data.source==='kis:intstock-multprice:UN'||data.fixed_quotes_source==='kis:intstock-multprice:UN') &&
      Number.isFinite(Date.parse(data.fixed_quotes_as_of)) &&
      window.GaemiGTPKrBroadcastDashboard?.readyStocks(data);
  }
  function paintKr(panel,data,error=false,force=false){
    const status=panel.querySelector('[data-kr-sector-status]'),grid=panel.querySelector('[data-kr-sector-grid]');
    if(!data){
      panel.removeAttribute('data-quote-stale');panel.removeAttribute('title');
      status.hidden=false;status.textContent=error?'국내 종목 시세를 확인할 수 없습니다':'국내 종목 시세 조회 중…';
      grid.replaceChildren();return;
    }
    const stale=Boolean(error||data.stale||data.dashboard_stale);
    panel.toggleAttribute('data-quote-stale',stale);
    if(stale)panel.title='마지막 확인 시세 · 기준 '+data.fixed_quotes_as_of;
    else panel.removeAttribute('title');
    status.hidden=true;status.textContent='';
    const dashboard=window.GaemiGTPKrBroadcastDashboard;
    if(force||!dashboard?.updateFixedQuotes?.(grid,data))dashboard?.paint(grid,data,true);
  }
  function stopKr() {
    window.GaemiGTPKrBroadcastDashboard?.stop();
    generation++; clearInterval(timer); timer=0;
    controller?.abort(); controller=null;
  }
  function startKr(target, panel) {
    stopKr();
    if (market !== 'kr' || !target.isConnected) return;
    const current = generation;
    let loaded=false,lastAttempt=0;
    const load=async()=>{
      if(market!=='kr'||current!==generation||controller||!target.isConnected)return;
      if(loaded&&(document.hidden||!target.getClientRects().length))return;
      if(loaded&&cached?.fixed_quotes_mode!=='live'&&Date.now()-lastAttempt<60000)return;
      lastAttempt=Date.now();
      controller=new AbortController();
      const ours=controller,timeout=setTimeout(()=>ours.abort(),12000);
      try{
        const response=await fetch('/market/us-industries?view=kr-etf-ranks&part=stocks',{cache:'no-store',signal:ours.signal});
        if(!response.ok)throw Error('kr_stock_unavailable');
        const data=await response.json();
        if(!validSnapshot(data))throw Error('kr_stock_invalid');
        if(current!==generation||market!=='kr'||!target.isConnected)return;
        cached=data;loaded=true;paintKr(panel,cached);
      }catch(_){
        if(!ours.signal.aborted&&current===generation&&target.isConnected)paintKr(panel,cached,true);
      }finally{clearTimeout(timeout);if(controller===ours)controller=null;}
    };
    paintKr(panel,cached,false,true);void load();timer=setInterval(load,30000);
  }
  // The center's optional news-frequency view reuses the same 24h ranker
  // and normalized news snapshot as the home page. No new provider or quote poll.
  const newsTopicKinds=window.GaemiGTPIndustryDisplayNames?['sector','stock']:['sector','theme','stock'];
  const newsTopicLabels={sector:'섹터',theme:'업종',stock:'종목'};
  const sectorControlShows=new WeakMap();
  let topicView=null;
  const newsTopicsInCenter=target=>Boolean(target?.closest('[data-central-widget-id="industry"]')?.parentElement===document.getElementById('centralWidgetDockBody'));
  const newsTopicsActive=target=>newsTopicsSelected&&newsTopicsInCenter(target);
  function stopNewsTopics(){
    if(!topicView)return;
    topicView.stop();topicView=null;
  }
  function renderNewsTopicPanel(panel,ranked,kind){
    const heading=panel.querySelector('[data-industry-news-question]'),list=panel.querySelector('[data-industry-news-words]');
    const label=newsTopicLabels[kind];
    panel.dataset.topicKind=kind;
    const mask=node('span','industry-news-topic-slot'),noun=node('span','industry-news-topic-noun',label);
    mask.append(noun);heading.replaceChildren(document.createTextNode('어떤 '),mask,document.createTextNode(' 뉴스가 가장 많았나요?'));
    const entries=ranked[kind]||[];
    list.replaceChildren(...entries.map((entry,i)=>{
      const line=node('div','industry-news-topic-line');line.dataset.rank=String(i+1);
      line.style.setProperty('--topic-delay',(-1.3*i)+'s');
      line.title=entry.label+' · 최근 24시간 기사 '+entry.count+'건';
      line.append(node('span','industry-news-topic-rank',String(i+1)),node('span','industry-news-topic-word',entry.label));
      return line;
    }));
    if(!entries.length)list.append(node('span','industry-news-topic-empty','뉴스를 불러오는 중…'));
  }
  function startNewsTopics(panel){
    if(topicView?.panel===panel)return;
    stopNewsTopics();
    let phase=0,ranked={},signature='',transition=0;
    const draw=()=>{
      clearTimeout(transition);transition=0;panel.classList.remove('is-rolling-out');
      const kinds=newsTopicKinds.filter(k=>ranked[k]?.length);
      if(kinds.length&&!kinds.includes(newsTopicKinds[phase]))phase=newsTopicKinds.indexOf(kinds[0]);
      const kind=newsTopicKinds[phase];
      renderNewsTopicPanel(panel,ranked,kind);
    };
    const refresh=rows=>{
      if(!panel.isConnected||panel.hidden)return;
      const ranker=window.GaemiGTPNewsTopicRanking;
      if(!ranker)return;
      ranked=ranker.rank(Array.isArray(rows)?rows:window.GaemiGTPNewsData?.getItems?.()||[],Date.now());
      const next=JSON.stringify(newsTopicKinds.map(k=>ranked[k].map(x=>[x.key,x.label,x.count])));
      if(next===signature)return;signature=next;draw();
    };
    const ready=()=>refresh();
    window.addEventListener('gaemi:topic-ranking-ready',ready);
    const unsubscribe=window.GaemiGTPNewsData?.subscribe?.(refresh);
    const interval=setInterval(()=>{
      if(!panel.isConnected||panel.hidden||document.hidden)return;
      const kinds=newsTopicKinds.filter(k=>ranked[k]?.length);
      if(kinds.length<2)return;
      const advance=()=>{transition=0;if(panel.hidden||!panel.isConnected){panel.classList.remove('is-rolling-out');return;}phase=newsTopicKinds.indexOf(kinds[(kinds.indexOf(newsTopicKinds[phase])+1)%kinds.length]);draw();};
      if(window.matchMedia?.('(prefers-reduced-motion: reduce)').matches){advance();return;}
      panel.classList.add('is-rolling-out');transition=setTimeout(advance,500);
    },7600);
    topicView={panel,stop(){clearInterval(interval);clearTimeout(transition);unsubscribe?.();window.removeEventListener('gaemi:topic-ranking-ready',ready);panel.classList.remove('is-rolling-out');}};
    draw();refresh();
  }
  function createIndustrySectorControl(){
    const header = node('div','industry-sector-control'); header.dataset.sectorControl='true';
    header.dataset.widgetDragHandle='industry';
    const title=node('span','industry-sector-drag-title');title.setAttribute('aria-hidden','true');
    const menuHost=node('div','industry-sector-menu-host');
    const toggle=node('button','gnw-settings-toggle industry-sector-toggle','⋯');
    toggle.type='button'; toggle.setAttribute('aria-label','섹터 위젯 보기 선택'); toggle.setAttribute('aria-expanded','false');
    const menu=node('div','gnw-broadcast-menu industry-sector-menu'); menu.hidden=true;
    menu.setAttribute('role','group'); menu.setAttribute('aria-label','시장 선택');
    const options=[['kr-stocks','국장'],['us','미장'],['news-topics','통계']].map(([id,label])=>{
      const button=node('button','industry-sector-option',label); button.type='button'; button.dataset.sectorMarket=id; menu.append(button); return button;
    });
    const fold=node('button','gtv-head__button industry-sector-fold');
    fold.type='button'; fold.dataset.sectorFold='true';
    const close=node('button','gtv-head__button industry-sector-close');
    close.type='button'; close.dataset.sectorClose='true'; close.title='닫기'; close.setAttribute('aria-label','섹터 위젯 닫기');
    menuHost.append(toggle,menu); header.append(title,menuHost,fold,close);
    return {header,menuHost,toggle,menu,options,fold,close};
  }
  function createIndustryNewsTopicPanel(){
    const topics=node('section','industry-news-topics');topics.hidden=true;topics.setAttribute('aria-label','최근 24시간 뉴스 순위');
    const question=node('h2','industry-news-topic-question');question.dataset.industryNewsQuestion='true';
    const words=node('div','industry-news-topic-words');words.dataset.industryNewsWords='true';topics.append(question,words);
    return topics;
  }
  // Same original control and three-item template, without mounting the map or polling.
  function renderNewsTopicSnapshot(target,ranked,kind){
    if(!target?.isConnected||!newsTopicKinds.includes(kind)||!Array.isArray(ranked?.[kind]))return false;
    let panel=target.querySelector('.industry-news-topics');
    if(!panel){
      const {header,options,fold}=createIndustrySectorControl();
      options.forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.sectorMarket==='news-topics')));
      fold.setAttribute('aria-expanded','true');fold.setAttribute('aria-label','섹터 위젯 접기');fold.title='접기';
      panel=createIndustryNewsTopicPanel();panel.hidden=false;
      target.append(header,panel);
    }
    target.classList.add('industry-sector-news-topics');
    renderNewsTopicPanel(panel,ranked,kind);
    return true;
  }
  function bindSectorControl(target, map) {
    if (window.GaemiGTPPageMode !== 'broadcast' || target.querySelector('[data-sector-control]')) return;
    const {header,menuHost,toggle,menu,options,fold,close}=createIndustrySectorControl();
    let folded=false;
    const panel=node('section','kr-sector-panel'); panel.hidden=true;
    const status=node('div','kr-sector-status'); status.dataset.krSectorStatus='true'; status.setAttribute('role','status');
    const grid=node('div','kr-sector-grid'); grid.dataset.krSectorGrid='true'; panel.append(status,grid);
    const topics=createIndustryNewsTopicPanel();
    target.append(header,panel,topics);
    const closeMenu = () => {menu.hidden=true; toggle.setAttribute('aria-expanded','false');};
    const show = () => {
      const news=newsTopicsActive(target),domestic=!news&&market==='kr';
      const selected=news?'news-topics':market==='kr'?'kr-stocks':market;
      options.forEach(button=>{button.hidden=button.dataset.sectorMarket==='news-topics'&&!newsTopicsInCenter(target);button.setAttribute('aria-pressed',String(button.dataset.sectorMarket===selected));});
      target.classList.toggle('industry-sector-news-topics',news);
      target.classList.toggle('industry-sector-domestic',domestic);
      target.classList.toggle('industry-sector-us-standard',!news&&market==='us');
      target.classList.toggle('industry-sector-folded',folded);
      fold.setAttribute('aria-expanded',String(!folded));
      fold.setAttribute('aria-label',folded?'섹터 위젯 펼치기':'섹터 위젯 접기');
      fold.title=folded?'펼치기':'접기';
      map.inert=domestic||folded||news;
      if(domestic||folded||news) map.setAttribute('aria-hidden','true'); else map.removeAttribute('aria-hidden');
      panel.hidden=!domestic||folded;
      topics.hidden=!news||folded;
      if(domestic&&!folded) startKr(target,panel); else stopKr();
      if(news&&!folded)startNewsTopics(topics);else stopNewsTopics();
    };
    const clearSolo = () => document.getElementById('mainContent')?.classList.remove('gaemi-industry-fullscreen','gaemi-industry-windowed-fill');
    for(const control of [fold,close]) control.addEventListener('pointerdown',event=>event.stopPropagation());
    fold.addEventListener('click',event=>{
      event.stopPropagation(); closeMenu(); folded=!folded;
      if(folded)clearSolo();
      show(); window.GaemiGTPMarketSidebar?.syncIndustryLayout?.();
    });
    close.addEventListener('click',event=>{
      event.stopPropagation(); closeMenu(); stopKr(); stopNewsTopics(); clearSolo();
      window.GaemiGTPWidgetDock?.remove?.('industry');
    });
    menuHost.addEventListener('pointerdown',event=>event.stopPropagation());
    toggle.addEventListener('click',event=>{event.stopPropagation();menu.hidden=!menu.hidden;toggle.setAttribute('aria-expanded',String(!menu.hidden));});
    options.forEach(button=>button.addEventListener('click',event=>{
      event.stopPropagation(); closeMenu();
      const next=button.dataset.sectorMarket;
      if(next==='news-topics'&&!newsTopicsInCenter(target))return;
      if(next===(newsTopicsActive(target)?'news-topics':market==='kr'?'kr-stocks':market))return;
      newsTopicsSelected=next==='news-topics';
      if(!newsTopicsSelected)market=next==='kr-stocks'?'kr':next;
      try{localStorage.setItem(NEWS_TOPICS_VIEW_KEY,String(newsTopicsSelected));if(!newsTopicsSelected){localStorage.setItem(SECTOR_MARKET_KEY,market);localStorage.setItem(KR_STOCK_ONLY_KEY,'true');}}catch(_){}
      if(newsTopicsSelected)clearSolo();
      show(); window.GaemiGTPMarketSidebar?.refreshRanking?.(); toggle.focus();
    }));
    document.addEventListener('click',event=>{if(!menuHost.contains(event.target))closeMenu();});
    document.addEventListener('keydown',event=>{if(event.key==='Escape'&&!menu.hidden){closeMenu();toggle.focus();}});
    sectorControlShows.set(target,show);
    show();
  }

  function syncTopicPlacement(target){
    if(target&&target.classList.contains('industry-sector-news-topics')!==newsTopicsActive(target))sectorControlShows.get(target)?.();
    else if(target){const button=target.querySelector('[data-sector-market="news-topics"]');if(button)button.hidden=!newsTopicsInCenter(target);}
  }
  function mount() {
    const map = getIndustryMap();
    if (!map) return;

    const widgetTarget = document.querySelector('[data-industry-widget-target]');
    const homeSlot = document.getElementById('marketIndustryWidgetSlot');

    if (widgetTarget) {
      if (map.parentElement !== widgetTarget) widgetTarget.prepend(map);
      bindHeightHandle(widgetTarget, map);
      bindSectorControl(widgetTarget, map);
      if(window.GaemiGTPPageMode==='broadcast')syncTopicPlacement(widgetTarget);
    } else if (homeSlot && map.parentElement !== homeSlot) {
      // Removing the plugin returns the same map node to its original sidebar position.
      stopKr();
      map.inert=false;
      map.removeAttribute('aria-hidden');
      homeSlot.appendChild(map);
    }
    if(!widgetTarget)stopNewsTopics();

    window.GaemiGTPMarketSidebar?.syncIndustryLayout?.();
  }

  window.addEventListener('gaemi:widget-placement', event=>{
    if(event.detail?.id==='industry' && window.GaemiGTPPageMode==='broadcast'){
      const target=document.querySelector('[data-industry-widget-target]');syncTopicPlacement(target);
    }
  });
  window.GaemiGTPIndustryWidget = { mount,renderNewsTopicSnapshot,
    // A stock-only map is not an ETF rank source. Dedicated rising-sector widget owns rank reads.
    peekRank: () => null, rankPolling: () => false
  };
  document.addEventListener('DOMContentLoaded', mount);
}());
