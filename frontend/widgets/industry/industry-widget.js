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
  function validSnapshot(data) {
    return data?.ok === true && data.market === 'kr' && data.source === 'kiwoom:ka20003+ka20002' &&
      Number.isFinite(Date.parse(data.as_of)) && Array.isArray(data.items) && data.items.length <= 5 &&
      data.items.every((row, index) => row.rank === index + 1 && typeof row.name === 'string' &&
        typeof row.market_name === 'string' && validNumber(row.change_pct) &&
        Array.isArray(row.stocks) && row.stocks.length <= 3 && row.stocks.every(stock =>
          typeof stock.name === 'string' && validNumber(stock.change_pct)));
  }
  function paintKr(panel, data, error = false) {
    const status = panel.querySelector('[data-kr-sector-status]');
    const list = panel.querySelector('[data-kr-sector-grid]');
    if (!data) {
      status.hidden = false;
      status.textContent = error ? '국내 섹터 시세를 확인할 수 없습니다' : '국내 섹터 시세 조회 중…';
      list.replaceChildren(); return;
    }
    // No normal-update banner in the broadcast. Keep a visible error only
    // when there is no usable data or a cached snapshot is actually stale.
    status.hidden = !error && !data.stale && data.items.length > 0;
    status.textContent = (error || data.stale) ? '시세 갱신 지연' : '';
    if (!data.items.length) { status.hidden=false; status.textContent='상승 섹터 없음'; list.replaceChildren(); return; }
    list.replaceChildren(...data.items.map(row => {
      const section = node('section','kr-sector-group');
      const head = node('header','kr-sector-group-head');
      head.dataset.direction = row.change_pct > 0 ? 'up' : row.change_pct < 0 ? 'down' : 'flat';
      head.title = row.market_name;
      head.append(node('span','kr-sector-rank',String(row.rank)+'위'),node('span','kr-sector-group-name',row.name),
        node('strong','kr-sector-group-rate',fmt(row.change_pct)));
      const tiles = node('div','kr-sector-tiles');
      row.stocks.forEach((stock,i)=>{
        const tile=node('div','kr-sector-tile kr-sector-tile-'+(i+1));
        tile.dataset.direction=stock.change_pct>0?'up':stock.change_pct<0?'down':'flat';
        const magnitude=Math.abs(stock.change_pct);
        tile.dataset.intensity=magnitude>=20?'4':magnitude>=10?'3':magnitude>=5?'2':'1';
        tile.append(node('span','kr-sector-stock-name',stock.name),node('strong','kr-sector-stock-rate',fmt(stock.change_pct)));
        tiles.append(tile);
      });
      if (!row.stocks.length) tiles.append(node('div','kr-sector-no-stocks','확인된 종목 없음'));
      section.append(head,tiles); return section;
    }));
  }
  function stopKr() {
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
    const title=node('span','industry-sector-title');
    const menuHost=node('div','industry-sector-menu-host');
    const toggle=node('button','gnw-settings-toggle industry-sector-toggle','⋯');
    toggle.type='button'; toggle.setAttribute('aria-label','국내·미국 섹터 선택'); toggle.setAttribute('aria-expanded','false');
    const menu=node('div','gnw-broadcast-menu industry-sector-menu'); menu.hidden=true;
    menu.setAttribute('role','group'); menu.setAttribute('aria-label','시장 선택');
    const options=[['kr','국내'],['us','미국']].map(([id,label])=>{
      const button=node('button','industry-sector-option',label); button.type='button'; button.dataset.sectorMarket=id; menu.append(button); return button;
    });
    menuHost.append(toggle,menu); header.append(title,menuHost);
    const panel=node('section','kr-sector-panel'); panel.hidden=true;
    const status=node('div','kr-sector-status'); status.dataset.krSectorStatus='true'; status.setAttribute('role','status');
    const grid=node('div','kr-sector-grid'); grid.dataset.krSectorGrid='true'; panel.append(status,grid);
    target.append(header,panel);
    const closeMenu = () => {menu.hidden=true; toggle.setAttribute('aria-expanded','false');};
    const show = () => {
      const domestic=market==='kr';
      title.textContent='섹터 '+(domestic?'국내':'미국');
      options.forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.sectorMarket===market)));
      target.classList.toggle('industry-sector-domestic',domestic);
      map.inert=domestic;
      if(domestic) map.setAttribute('aria-hidden','true'); else map.removeAttribute('aria-hidden');
      panel.hidden=!domestic;
      if(domestic) startKr(target,panel); else stopKr();
    };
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
