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
    button.title = '끌어서 업종맵 높이 조절, 두 번 클릭하면 자동 맞춤';
    button.setAttribute('aria-label', '업종맵 높이 조절: 위아래 화살표, Home 키로 자동 맞춤');
    let drag = null;
    const setHeight = height => window.GaemiGTPMarketSidebar?.setBroadcastIndustryHeight?.(height);
    const clear = () => { drag = null; button.style.removeProperty('--industry-height-delta'); };
    button.addEventListener('pointerdown', event => {
      if (event.button !== 0) return;
      drag = { id: event.pointerId, y: event.clientY, height: map.getBoundingClientRect().height };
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
      const height = drag.height + delta;
      clear();
      if (Math.abs(delta) >= 3) setHeight(height);
    });
    button.addEventListener('pointercancel', clear);
    button.addEventListener('dblclick', () => setHeight(null));
    button.addEventListener('keydown', event => {
      if (event.key === 'Home') setHeight(null);
      else if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
        setHeight(map.getBoundingClientRect().height + (event.key === 'ArrowDown' ? 24 : -24));
      } else return;
      event.preventDefault();
    });
    target.appendChild(button);
  }


  // Broadcast-only selector. The original map remains the same portable DOM
  // node and continues to own the existing height grip and layout.
  const SECTOR_MARKET_KEY = 'gaemiGTP_broadcast_sector_market_v1';
  let market = 'us', controller = null, timer = 0, generation = 0, cached = null;
  try { if (localStorage.getItem(SECTOR_MARKET_KEY) === 'kr') market = 'kr'; } catch (_) {}
  const fmt = n => (n > 0 ? '+' : '') + n.toFixed(2) + '%';
  const validNumber = n => typeof n === 'number' && Number.isFinite(n);
  const node = (tag, cls, value) => {
    const el = document.createElement(tag); el.className = cls;
    if (value !== undefined) el.textContent = value; return el;
  };
  const direction = n => n > 0 ? 'up' : n < 0 ? 'down' : 'flat';
  const heat = (n, mid, high) => Math.abs(n)>=high?'3':Math.abs(n)>=mid?'2':'1';
  const BENCHMARKS = {kospi:'코스피',kosdaq:'코스닥',krx300:'KRX300'};
  function validSnapshot(data) {
    if (!(data?.ok === true && data.market === 'kr' && data.source === 'kiwoom:ka20003+ka20002' &&
      Number.isFinite(Date.parse(data.as_of)) && Array.isArray(data.items) && data.items.length <= 5 &&
      data.items.every(row => typeof row.name === 'string' && typeof row.market_name === 'string' &&
        validNumber(row.change_pct) && Array.isArray(row.stocks) && row.stocks.length <= 3 &&
        row.stocks.every(stock => typeof stock.name === 'string' && validNumber(stock.change_pct))))) return false;
    if (data.layout_version !== 2) return data.items.every((row,i)=>row.rank===i+1);
    return data.items.length===4 && data.items.every((row,i)=>row.rank===[1,2,3,44][i] &&
      typeof row.code==='string' && row.stocks.every(stock=>typeof stock.symbol==='string')) &&
      Array.isArray(data.benchmarks) && data.benchmarks.length===3 &&
      new Set(data.benchmarks.map(x=>x.id)).size===3 &&
      data.benchmarks.every(x=>Object.hasOwn(BENCHMARKS,x.id) && (x.change_pct===null || validNumber(x.change_pct)));
  }
  function relativeBox(tile, parent) {
    const a=tile.getBoundingClientRect(),b=parent.getBoundingClientRect();
    return {x:a.left-b.left,y:a.top-b.top,width:a.width,height:a.height};
  }
  function paintKr(panel, data, error = false) {
    const status = panel.querySelector('[data-kr-sector-status]');
    const list = panel.querySelector('[data-kr-sector-grid]');
    if (!data) {
      status.hidden = false;
      status.textContent = error ? '국내 섹터 시세를 확인할 수 없습니다' : '국내 섹터 시세 조회 중…';
      list.replaceChildren(); return;
    }
    const dashboard=window.GaemiGTPKrBroadcastDashboard;
    if(dashboard?.ready(data)){
      status.hidden=!error&&!data.stale&&!data.dashboard_stale;
      status.textContent=status.hidden?'':'시세 갱신 지연';
      dashboard.paint(list,data); return;
    }
    dashboard?.stop();
    const ranked = data.layout_version===2;
    const old = new Map();
    if(ranked && list.dataset.layout==='ranked'){
      for(const group of list.querySelectorAll('[data-kr-sector-code]')){
        const tiles=group.querySelector('.kr-sector-tiles');
        [...tiles.querySelectorAll('[data-stock-symbol]')].forEach((tile,index)=>{
          tile.getAnimations?.().forEach(a=>a.cancel());
          old.set(group.dataset.krSectorCode+'|'+tile.dataset.stockSymbol,{index,box:relativeBox(tile,tiles)});
        });
      }
    }
    if(ranked) list.dataset.layout='ranked'; else delete list.dataset.layout;
    status.hidden = !error && !data.stale && data.items.length > 0;
    status.textContent = (error || data.stale) ? '시세 갱신 지연' : '';
    if (!data.items.length) { status.hidden=false; status.textContent='상승 섹터 없음'; list.replaceChildren(); return; }
    const sections=data.items.map(row => {
      const section = node('section','kr-sector-group');
      if(ranked) section.dataset.krSectorCode=row.code;
      section.dataset.sectorRank=String(row.rank);
      const head = node('header','kr-sector-group-head');
      head.dataset.direction = direction(row.change_pct);
      if(ranked) head.dataset.intensity=heat(row.change_pct,1,3);
      head.title = row.market_name;
      head.append(node('span','kr-sector-rank',String(row.rank)+'위'),node('span','kr-sector-group-name',row.name),
        node('strong','kr-sector-group-rate',fmt(row.change_pct)));
      const tiles = node('div','kr-sector-tiles');
      row.stocks.forEach((stock,i)=>{
        const tile=node('div','kr-sector-tile kr-sector-tile-'+(i+1));
        tile.dataset.direction=direction(stock.change_pct);
        const magnitude=Math.abs(stock.change_pct);
        tile.dataset.intensity=ranked?heat(stock.change_pct,10,20):magnitude>=20?'4':magnitude>=10?'3':magnitude>=5?'2':'1';
        if(ranked) tile.dataset.stockSymbol=stock.symbol;
        tile.append(node('span','kr-sector-stock-name',stock.name),node('strong','kr-sector-stock-rate',fmt(stock.change_pct)));
        tiles.append(tile);
      });
      if (!row.stocks.length) tiles.append(node('div','kr-sector-no-stocks','확인된 종목 없음'));
      section.append(head,tiles); return section;
    });
    if(ranked){
      const indices=node('section','kr-sector-indices');
      const sorted=[...data.benchmarks].sort((a,b)=>(b.change_pct??-Infinity)-(a.change_pct??-Infinity) ||
        Object.keys(BENCHMARKS).indexOf(a.id)-Object.keys(BENCHMARKS).indexOf(b.id));
      for(const bench of sorted){
        const tile=node('div','kr-sector-index');
        tile.dataset.indexId=bench.id;
        tile.dataset.direction=bench.change_pct===null?'flat':direction(bench.change_pct);
        tile.dataset.intensity=heat(bench.change_pct??0,.5,1);
        tile.append(node('span','kr-sector-index-name',BENCHMARKS[bench.id]),
          node('strong','kr-sector-index-rate',bench.change_pct===null?'—':fmt(bench.change_pct)));
        if(bench.change_pct===null) tile.title='확인된 지수 시세 없음';
        indices.append(tile);
      }
      list.replaceChildren(indices,...sections);
      // Move only existing constituents whose position actually changed within
      // the same industry. Do not animate sector groups or the whole page.
      if(!error && !data.stale && !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches){
        for(const group of sections){
          const tiles=group.querySelector('.kr-sector-tiles');
          [...tiles.querySelectorAll('[data-stock-symbol]')].forEach((tile,index)=>{
            const prev=old.get(group.dataset.krSectorCode+'|'+tile.dataset.stockSymbol);
            if(!prev || prev.index===index || !tile.animate) return;
            const box=relativeBox(tile,tiles),before=prev.box;
            if(!(box.width>0&&box.height>0&&before.width>0&&before.height>0))return;
            tile.animate([{transformOrigin:'top left',transform:`translate(${before.x-box.x}px,${before.y-box.y}px) scale(${before.width/box.width},${before.height/box.height})`,zIndex:3},
              {transformOrigin:'top left',transform:'none',zIndex:3}],{duration:900,easing:'cubic-bezier(.2,.75,.25,1)'});
          });
        }
      }
    } else list.replaceChildren(...sections);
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
    const load = async () => {
      if (market !== 'kr' || current !== generation || controller || document.hidden ||
          !target.isConnected || !target.getClientRects().length) return;
      controller = new AbortController();
      const ours = controller;
      try {
        const response = await fetch('/market/us-industries?view=kr-strong', { cache:'no-store', signal:ours.signal });
        if (!response.ok) throw new Error('kr_sector_unavailable');
        const data = await response.json();
        if (!validSnapshot(data)) throw new Error('kr_sector_invalid');
        if (current !== generation || market !== 'kr' || !target.isConnected) return;
        cached = data; paintKr(panel,data);
      } catch (_) {
        if (!ours.signal.aborted && current === generation && target.isConnected) paintKr(panel,cached,true);
      } finally { if (controller === ours) controller=null; }
    };
    paintKr(panel,cached); if(target.getClientRects().length) void load(); else setTimeout(load,500); timer=setInterval(load,60000);
  }
  function bindSectorControl(target, map) {
    if (window.GaemiGTPPageMode !== 'broadcast' || target.querySelector('[data-sector-control]')) return;
    const header = node('div','industry-sector-control'); header.dataset.sectorControl='true';
    header.dataset.widgetDragHandle='industry';
    const menuHost=node('div','industry-sector-menu-host');
    const toggle=node('button','gnw-settings-toggle industry-sector-toggle','⋯');
    toggle.type='button'; toggle.setAttribute('aria-label','국내·미국 섹터 선택'); toggle.setAttribute('aria-expanded','false');
    const menu=node('div','gnw-broadcast-menu industry-sector-menu'); menu.hidden=true;
    menu.setAttribute('role','group'); menu.setAttribute('aria-label','시장 선택');
    const options=[['kr','국내'],['us','미국']].map(([id,label])=>{
      const button=node('button','industry-sector-option',label); button.type='button'; button.dataset.sectorMarket=id; menu.append(button); return button;
    });
    const fold=node('button','gtv-head__button industry-sector-fold');
    fold.type='button'; fold.dataset.sectorFold='true';
    const close=node('button','gtv-head__button industry-sector-close');
    close.type='button'; close.dataset.sectorClose='true'; close.title='닫기'; close.setAttribute('aria-label','섹터 위젯 닫기');
    let folded=false;
    menuHost.append(toggle,menu); header.append(menuHost,fold,close);
    const panel=node('section','kr-sector-panel'); panel.hidden=true;
    const status=node('div','kr-sector-status'); status.dataset.krSectorStatus='true'; status.setAttribute('role','status');
    const grid=node('div','kr-sector-grid'); grid.dataset.krSectorGrid='true'; panel.append(status,grid);
    target.append(header,panel);
    const closeMenu = () => {menu.hidden=true; toggle.setAttribute('aria-expanded','false');};
    const show = () => {
      const domestic=market==='kr';
      options.forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.sectorMarket===market)));
      target.classList.toggle('industry-sector-domestic',domestic);
      target.classList.toggle('industry-sector-folded',folded);
      fold.setAttribute('aria-expanded',String(!folded));
      fold.setAttribute('aria-label',folded?'섹터 위젯 펼치기':'섹터 위젯 접기');
      fold.title=folded?'펼치기':'접기';
      map.inert=domestic||folded;
      if(domestic||folded) map.setAttribute('aria-hidden','true'); else map.removeAttribute('aria-hidden');
      panel.hidden=!domestic||folded;
      if(domestic&&!folded) startKr(target,panel); else stopKr();
    };
    const clearSolo = () => document.getElementById('mainContent')?.classList.remove('gaemi-industry-fullscreen','gaemi-industry-windowed-fill');
    for(const control of [fold,close]) control.addEventListener('pointerdown',event=>event.stopPropagation());
    fold.addEventListener('click',event=>{
      event.stopPropagation(); closeMenu(); folded=!folded;
      if(folded)clearSolo();
      show(); window.GaemiGTPMarketSidebar?.syncIndustryLayout?.();
    });
    close.addEventListener('click',event=>{
      event.stopPropagation(); closeMenu(); stopKr(); clearSolo();
      window.GaemiGTPWidgetDock?.remove?.('industry');
    });
    menuHost.addEventListener('pointerdown',event=>event.stopPropagation());
    toggle.addEventListener('click',event=>{event.stopPropagation();menu.hidden=!menu.hidden;toggle.setAttribute('aria-expanded',String(!menu.hidden));});
    options.forEach(button=>button.addEventListener('click',event=>{
      event.stopPropagation(); closeMenu();
      const next=button.dataset.sectorMarket;
      if(next===market)return; market=next;
      try{localStorage.setItem(SECTOR_MARKET_KEY,market);}catch(_){}
      show(); toggle.focus();
    }));
    document.addEventListener('click',event=>{if(!menuHost.contains(event.target))closeMenu();});
    document.addEventListener('keydown',event=>{if(event.key==='Escape'&&!menu.hidden){closeMenu();toggle.focus();}});
    show();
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
    } else if (homeSlot && map.parentElement !== homeSlot) {
      // Removing the plugin returns the same map node to its original sidebar position.
      stopKr();
      map.inert=false;
      map.removeAttribute('aria-hidden');
      homeSlot.appendChild(map);
    }

    window.GaemiGTPMarketSidebar?.syncIndustryLayout?.();
  }

  window.GaemiGTPIndustryWidget = { mount };
  document.addEventListener('DOMContentLoaded', mount);
}());
