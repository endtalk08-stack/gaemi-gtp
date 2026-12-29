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
  let krStockOnly=false;
  try{krStockOnly=localStorage.getItem(KR_STOCK_ONLY_KEY)==='true';}catch(_){}
  let newsTopicsSelected=false;
  try {newsTopicsSelected=localStorage.getItem(NEWS_TOPICS_VIEW_KEY)==='true';}catch(_){}
  let market = 'us', controller = null, timer = 0, generation = 0, cached = null;
  try { const saved=localStorage.getItem(SECTOR_MARKET_KEY); if (['kr','us-board'].includes(saved)) market=saved; } catch (_) {}
  const fmt = n => (n > 0 ? '+' : '') + n.toFixed(2) + '%';
  const shortSector = name => ({'로봇·자동화':'로봇','자동차·모빌리티':'자동차','전력·전기설비':'전력설비','데이터센터 인프라':'데이터센터','전자부품·디스플레이':'전자부품','지주회사':'지주사','조선·해양':'조선','방위산업':'방산','커뮤니케이션':'통신·미디어','경기소비재':'경기소비','필수소비재':'필수소비'}[name]||name);
  const validNumber = n => typeof n === 'number' && Number.isFinite(n);
  const node = (tag, cls, value) => {
    const el = document.createElement(tag); el.className = cls;
    if (value !== undefined) el.textContent = value; return el;
  };
  const direction = n => n > 0 ? 'up' : n < 0 ? 'down' : 'flat';
  const heat = (n, mid, high) => Math.abs(n)>=high?'3':Math.abs(n)>=mid?'2':'1';
  const BENCHMARKS = {kospi:'코스피',kosdaq:'코스닥',krx300:'KRX300'};
  function validSnapshot(data) {
    if (!(data?.ok === true && data.market === 'kr' && (data.source === 'kiwoom:ka20003+ka20002' || (data.source === 'kis:etf-multprice+component-stock-price' && data.sector_count===17 && data.valid_count===17)) &&
      Number.isFinite(Date.parse(data.as_of)) && Array.isArray(data.items) && data.items.length <= 5 &&
      data.items.every(row => typeof row.name === 'string' && typeof row.market_name === 'string' &&
        validNumber(row.change_pct) && Array.isArray(row.stocks) && row.stocks.length <= 3 &&
        row.stocks.every(stock => typeof stock.name === 'string' && validNumber(stock.change_pct))))) return false;
    if (data.layout_version !== 2) return data.items.every((row,i)=>row.rank===i+1);
    return data.items.length===4 && data.items.every((row,i)=>row.rank===[1,2,3,data.sector_count===17?17:44][i] &&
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
      panel.removeAttribute('data-quote-stale');
      panel.removeAttribute('title');
      status.hidden = false;
      status.textContent = error ? '국내 섹터 시세를 확인할 수 없습니다' : '국내 섹터 시세 조회 중…';
      list.replaceChildren(); return;
    }
    // Keep the last verified board stable without exposing internal status
    // banners on air. Retain stale metadata and observation time for inspection.
    const delayed=!!(error||data.stale||data.dashboard_stale);
    panel.toggleAttribute('data-quote-stale',delayed);
    if(delayed)panel.title='마지막 확인 시세 · 기준 '+data.as_of;
    else panel.removeAttribute('title');
    status.hidden=true;
    status.textContent='';
    const dashboard=window.GaemiGTPKrBroadcastDashboard;
    if(krStockOnly?dashboard?.readyStocks(data):dashboard?.ready(data)){
      dashboard.paint(list,data,krStockOnly); return;
    }
    dashboard?.stop();
    if(krStockOnly){status.hidden=false;status.textContent='국내 종목 시세를 확인할 수 없습니다';list.replaceChildren();return;}
    list.classList.remove('krbd-stocks-only');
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
     if (!data.items.length) { status.hidden=false; status.textContent='상승 섹터 없음'; list.replaceChildren(); return; }
    const sections=data.items.map(row => {
      const section = node('section','kr-sector-group');
      if(ranked) section.dataset.krSectorCode=row.code;
      section.dataset.sectorRank=String(row.rank);
      const head = node('header','kr-sector-group-head');
      head.dataset.direction = direction(row.change_pct);
      if(ranked) head.dataset.intensity=heat(row.change_pct,1,3);
      head.title = row.market_name;
      head.append(node('span','kr-sector-rank',String(row.rank)+'위'),node('span','kr-sector-group-name',shortSector(row.name)),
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
    let lastFull=0;
    const load = async () => {
      if (market !== 'kr' || current !== generation || controller || !target.isConnected) return;
      // A saved KR selection must bootstrap even while the dock is still hidden
      // during a cold reload. Visibility only gates subsequent refreshes.
      if (lastFull!==0 && (document.hidden || !target.getClientRects().length)) return;
      const dashboard=window.GaemiGTPKrBroadcastDashboard, grid=panel.querySelector('[data-kr-sector-grid]');
      const full=lastFull===0 || Date.now()-lastFull>=60000;
      // Keep the old full board/market feeds on their existing schedule.
      if(!full && (cached?.fixed_quotes_mode!=='live' || !(krStockOnly?dashboard?.readyStocks(cached):dashboard?.ready(cached))))return;
      if(full&&!krStockOnly)void dashboard?.prefetch?.(grid);
      controller = new AbortController();
      const ours = controller;
      // A stalled initial response must not hold the single-request guard forever.
      const timeout=setTimeout(()=>ours.abort(),12000);
      try {
        const response = await fetch('/market/us-industries?view=kr-etf-ranks', { cache:'no-store', signal:ours.signal });
        if (!response.ok) throw new Error('kr_sector_unavailable');
        const data = await response.json();
        if (!validSnapshot(data)) throw new Error('kr_sector_invalid');
        if (current !== generation || market !== 'kr' || !target.isConnected) return;
        cached = data;
        if(full || !dashboard?.updateFixedQuotes?.(grid,data)){
          paintKr(panel,data);lastFull=Date.now();
        }
      } catch (_) {
        if (!ours.signal.aborted && current === generation && target.isConnected && full) paintKr(panel,cached,true);
      } finally { clearTimeout(timeout); if (controller === ours) controller=null; }
    };
    paintKr(panel,cached); void load(); timer=setInterval(load,5000);
  }
  // Market strip belongs only to the central US broadcast heatmap.
  // The adapter-owned quote DOM stays intact; heat colours follow the
  // already displayed signed change, never a fabricated price.
  const usMarketLabels={'nasdaq-futures':'나스닥 선물',wti:'유가',gold:'금','dollar-index':'달러인덱스',
    'us-2y':'국채 2년','us-10y':'국채 10년','night-futures':'코스피200 선물','btc-usd':'비트코인'};
  let usMarketMeasure=null;
  // Same size hierarchy as the domestic market tiles: fill the actual cell
  // and fit each text independently, rather than capping all titles at 30px.
  function fitUsMarketStrip(strip) {
    if(strip.hidden || !strip.clientWidth)return;
    try { usMarketMeasure ||= document.createElement('canvas').getContext('2d'); } catch (_) {return;}
    if(!usMarketMeasure)return;
    const fit=(el,text,width,max)=>{
      const style=window.getComputedStyle(el);
      let size=Math.max(8,Math.floor(max));
      while(size>8){
        usMarketMeasure.font='700 '+size+'px '+(style.fontFamily||'sans-serif');
        if(usMarketMeasure.measureText(text).width<=width)break;
        size--;
      }
      return size+'px';
    };
    for(const card of strip.querySelectorAll('[data-central-widget-id],[data-us-board-market-id]')){
      const id=card.dataset.centralWidgetId||card.dataset.usBoardMarketId,title=card.querySelector('.central-widget-card__kospi-title'),
        price=card.querySelector('.central-widget-card__kospi-market strong'),
        rate=card.querySelector('.central-widget-card__kospi-change');
      const w=card.clientWidth-12,h=(card.clientHeight-8)*(id==='nasdaq-futures'?.67:1);
      if(!title||!price||!rate||!usMarketLabels[id]||w<=0||h<=0)continue;
      const rs=parseFloat(fit(rate,rate.textContent,w,Math.min(100,h/2.52)));
      const sizes={'--us-market-rate-size':rs+'px',
        '--us-market-name-size':fit(title,usMarketLabels[id],w,rs*.90),
        '--us-market-price-size':fit(price,price.textContent,w,rs*.43)};
      for(const [key,value] of Object.entries(sizes))if(card.style.getPropertyValue(key)!==value)card.style.setProperty(key,value);
    }
  }
  function paintUsMarketStrip(strip) {
    for (const card of strip.children) {
      const raw = card.querySelector('.central-widget-card__kospi-change')?.textContent?.trim() || '';
      const value = /^[+-]?\d+(?:\.\d+)?%p?$/.test(raw) ? Number(raw.replace(/%p?$/,'')) : NaN;
      const tone = !Number.isFinite(value) || Math.abs(value)<0.005 ? 'flat'
        : (value>0?'up':'down')+'-'+(Math.abs(value)>=3?'high':Math.abs(value)>=1?'mid':'low');
      if(card.dataset.industryMarketHeat!==tone) card.dataset.industryMarketHeat=tone;
    }
    fitUsMarketStrip(strip);
  }
  // Board-only ETF ranks; keep the center map independent.
  let usRankRows=[], usRankData=null, usRankTarget=null, usRankTimer=null, usRankController=null;
  let usSideRollTimer=null,usSideRollIndex=0;
  function stopUsSideRoll(){if(usSideRollTimer!==null)clearInterval(usSideRollTimer);usSideRollTimer=null;}
  function startUsSideRoll(target){
    if(usSideRollTimer!==null||window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)return;
    usSideRollIndex=0;
    usSideRollTimer=setInterval(()=>{
      if(!target.isConnected||document.hidden||!target.classList.contains('industry-sector-us-board')||window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)return;
      for(const side of target.querySelectorAll('[data-us-rank-side]')){
        const group=side.querySelectorAll('.us-board-rank-group')[usSideRollIndex];if(!group)continue;
        const parts=group.querySelectorAll('.us-board-side-heading-text,[data-rank-key] .us-board-rank-name,[data-rank-key] .us-board-rank-rate');
        [...parts].forEach((part,i)=>{if(part.animate)part.animate([{transform:'translateY(0)',opacity:1,offset:0,easing:'cubic-bezier(.4,0,.7,.3)'},{transform:'translateY(-115%)',opacity:0,offset:.40},{transform:'translateY(115%)',opacity:0,offset:.41,easing:'cubic-bezier(.2,.8,.2,1)'},{transform:'translateY(0)',opacity:1,offset:1}],{duration:1400,delay:i*65,easing:'linear',fill:'none'});});
      }
      usSideRollIndex=(usSideRollIndex+1)%3;
    },5000);
  }
  function usSideMask(label){const mask=node('span','us-board-side-roll-mask');mask.append(label);return mask;}
  function validUsRankSnapshot(data){
    if(!(data?.ok===true && data.market==='us' && data.source==='kis:regular-etf+registered-cap-holdings' && data.sector_count===22 && data.valid_count===22 && Number.isFinite(Date.parse(data.fetched_at)) && Array.isArray(data.items) && Array.isArray(data.weak_items) && data.items.length===3 && data.weak_items.length===3))return false;
    const rows=[...data.items,...data.weak_items];
    return new Set(rows.map(r=>r.code)).size===6 && rows.every((r,i)=>r.rank===[1,2,3,22,21,20][i] && typeof r.code==='string' && typeof r.name==='string' && validNumber(r.change_pct) && Array.isArray(r.stocks) && (data.members_partial===true?r.stocks.length<=3:r.stocks.length===3) && r.stocks.every(st=>typeof st.symbol==='string' && typeof st.name==='string' && validNumber(st.change_pct)));
  }
  function stopUsRankings(){
    stopUsSideRoll();
    if(usRankTimer!==null)clearInterval(usRankTimer);usRankTimer=null;
    usRankController?.abort();usRankController=null;usRankTarget=null;
  }
  function startUsRankings(target){
    if(usRankTarget===target && usRankTimer!==null)return;
    stopUsRankings();usRankTarget=target;startUsSideRoll(target);
    const load=async()=>{
      if(usRankTarget!==target||usRankController||document.hidden||!target.isConnected||!target.classList.contains('industry-sector-us-board'))return;
      const ours=new AbortController();usRankController=ours;
      const timeout=setTimeout(()=>ours.abort(),30000);
      try{
        const response=await fetch('/market/us-industries?view=us-etf-ranks',{cache:'no-store',signal:ours.signal});
        if(!response.ok)throw Error('us_rank_unavailable');
        const data=await response.json();if(!validUsRankSnapshot(data))throw Error('us_rank_invalid');
        if(ours.signal.aborted||usRankTarget!==target)return;
        usRankData=data;
        setUsRankings([...data.items,...data.weak_items].map(r=>({key:r.code,name:r.name,rate:r.change_pct,stocks:r.stocks.map(st=>({symbol:st.symbol,name:st.name,rate:st.change_pct}))})));
      }catch(_){if(!ours.signal.aborted && usRankTarget===target && usRankData){usRankData={...usRankData,stale:true};paintUsRankings(target);}}
      finally{clearTimeout(timeout);if(usRankController===ours)usRankController=null;}
    };
    usRankTimer=setInterval(load,120000);void load();
  }
  const boardColor=(value,sector=false)=>{
    if(!validNumber(value)||value===0)return '#343536';
    const a=Math.abs(value),tier=a>=(sector?3:5)?3:a>=2?2:a>=.75?1:0;
    return (value>0?['#35473d','#435b49','#567556','#6e8e65']:['#4c383e','#634047','#814951','#9a555c'])[tier];
  };
  function fitUsRankStocks(root) {
    let canvas;try{canvas=document.createElement('canvas').getContext('2d');}catch(_){return;}
    if(!canvas)return;
    for(const tile of root.querySelectorAll('.us-board-rank-stock')){
      const name=tile.querySelector('.us-board-rank-name'),rate=tile.querySelector('.us-board-rank-rate');
      const compact=tile.clientWidth<90,w=tile.clientWidth-(compact?2:10),h=tile.clientHeight-(compact?3:8);
      if(!name||!rate||w<=0||h<=0)continue;
      const measure=(el,text)=>{canvas.font='700 100px '+(window.getComputedStyle(el).fontFamily||'sans-serif');return canvas.measureText(text).width/100;};
      const label=tile.dataset.stockLabel||name.textContent,letters=[...label],mid=Math.ceil(letters.length/2);
      const split=letters.length>=6?[letters.slice(0,mid).join('').trim(),letters.slice(mid).join('').trim()]:null;
      const candidate=parts=>Math.floor(Math.min(96,w/Math.max(1,measure(rate,rate.textContent),...parts.map(part=>measure(name,part))),(h-3)/(1.05*(parts.length+1))));
      const one=candidate([label]),two=split?candidate(split):0,parts=two>one?split:[label];
      let size=Math.max(compact?6:10,one,two);
      name.textContent=parts.join('\n');
      name.style.fontSize=rate.style.fontSize=size+'px';
      while(size>(compact?6:10)&&(name.getBoundingClientRect().width>tile.clientWidth-4||rate.getBoundingClientRect().width>tile.clientWidth-4)){
        name.style.fontSize=rate.style.fontSize=(--size)+'px';
      }
    }
  }
  function paintUsRankings(target) {
    const left=target?.querySelector('[data-us-rank-side="strong"]'),right=target?.querySelector('[data-us-rank-side="weak"]');
    if(!left||!right)return;
    const sorted=usRankRows.filter(r=>validNumber(r.rate)).slice().sort((a,b)=>b.rate-a.rate||a.key.localeCompare(b.key));
    const strong=sorted.slice(0,Math.min(3,Math.ceil(sorted.length/2)));
    const weak=sorted.slice(strong.length).reverse().slice(0,3);
    for(const [side,rows,descending] of [[left,strong,true],[right,weak,false]]) {
      const groups=[];
      for(let i=0;i<3;i++) {
        const r=rows[i],g=node('section','us-board-rank-group'),head=node('header','us-board-rank-head');
        head.append(usSideMask(node('span','us-board-side-heading-text',r?shortSector(r.name)+' '+fmt(r.rate):'—')));
        // Match the domestic dashboard's official-industry header palette:
        // the signed return, not rank position, determines the color tier.
        const rate=r?.rate,tier=Math.abs(rate)>=3?3:Math.abs(rate)>=2?2:Math.abs(rate)>=.75?1:0;
        head.style.backgroundColor=!validNumber(rate)?'#292a2c':rate===0?'#343536':
          (rate>0?['#35473d','#435b49','#567556','#637f5d']:['#4c383e','#634047','#814951','#8d4d55'])[tier];
        head.style.color=rate<0?'#f3e5e7':'#efe9dc';
        head.title=(r?r.name+' · ':'')+(descending?'상위 ':'하위 ')+(i+1)+'위 · 대표 ETF 22개 등락률 · 등록 편입주 시총 상위'+(usRankData?.stale?' · 마지막 확인값':'')+(usRankData?.fetched_at?' · 조회 '+usRankData.fetched_at:'');g.append(head);
        const tiles=(r?.stocks||[]).filter(st=>validNumber(st.rate)).slice().sort((a,b)=>(descending?b.rate-a.rate:a.rate-b.rate)||a.symbol.localeCompare(b.symbol)).slice(0,3);
        for(let j=0;j<3;j++){
          const st=tiles[j],tile=node('div','us-board-rank-stock');tile.style.backgroundColor=boardColor(st?.rate);
          const rankName=st?.symbol==='COIN'?'코인베이스':st?.name||'—';
          const nameNode=node('span','us-board-rank-name',rankName);
          if(st) nameNode.title=st.name;
          tile.dataset.stockLabel=rankName;
          tile.append(usSideMask(nameNode),usSideMask(node('strong','us-board-rank-rate',st?fmt(st.rate):'—')));
          if(st)tile.dataset.rankKey=r.key+'|'+st.symbol;g.append(tile);
        }groups.push(g);
      }
      side.replaceChildren(...groups);
      fitUsRankStocks(side);
      // Same one-line fit rule as kr-broadcast-dashboard.js; no new data requests.
      for(const head of side.querySelectorAll('.us-board-rank-head')){
        const compact=head.clientWidth<90;
        const width=head.clientWidth-4,height=head.clientHeight-2;if(width<=0||height<=0)continue;
        try{
          const canvas=document.createElement('canvas').getContext('2d');if(!canvas)continue;
          const family=window.getComputedStyle(head).fontFamily||'sans-serif';
          const widthAt=(text,size)=>{canvas.font='700 '+size+'px '+family;return canvas.measureText(text).width;};
          const whole=head.textContent,parts=whole.split(/\s+/),wide=parts.reduce((a,b)=>widthAt(a,12)>widthAt(b,12)?a:b,'');
          let one=Math.max(4,Math.floor(height/1.04));while(one>4&&widthAt(whole,one)>width)one--;
          let two=Math.max(4,Math.floor(height/2.08));while(two>4&&widthAt(wide,two)>width)two--;
          const wrap=compact&&parts.length===2&&two>one;
          head.style.fontSize=(wrap?two:one)+'px';head.style.whiteSpace=wrap?'normal':'nowrap';head.style.overflowWrap='normal';
        }catch(_){}
      }

    }
  }
  function setUsRankings(rows){
    usRankRows=Array.isArray(rows)?rows:[];
    const target=document.querySelector('[data-industry-widget-target].industry-sector-us-board');
    if(target)paintUsRankings(target);
  }
  function syncUsMarketStrip(target) {
    const strip=target?.querySelector('[data-us-industry-market-strip]');
    const visible=Boolean(strip && market==='us-board' && !target.classList.contains('industry-sector-folded') && !target.classList.contains('industry-sector-news-topics') &&
      target.closest('[data-central-widget-id="industry"]')?.parentElement===document.getElementById('centralWidgetDockBody'));
    if(strip) {
      const embedded=visible;
      strip.hidden=!embedded;
      target.classList.toggle('industry-sector-us-board',visible);
      target.classList.remove('industry-sector-us-board-separate');
      for(const side of target.querySelectorAll('[data-us-rank-side]'))side.hidden=!visible;
      if(embedded){
        for(const [id,label] of [['eth','이더리움'],['xrp','리플']]){
          if(strip.querySelector('[data-us-board-placeholder="'+id+'"]'))continue;
          const tile=node('div','us-board-market-placeholder');
          tile.dataset.usBoardPlaceholder=id;tile.title=label+' 시세 미연결';
          tile.setAttribute('aria-label',label+' 시세 미연결');
          tile.append(node('span','us-board-placeholder-value','X'));
          strip.append(tile);
        }
        paintUsMarketStrip(strip);
      }else strip.querySelectorAll('[data-us-board-placeholder]').forEach(tile=>tile.remove());
      if(visible){paintUsRankings(target);startUsRankings(target);}
    }
    if(!visible)stopUsRankings();
    window.GaemiGTPWidgetDock?.setIndustryMarketStrip?.(visible?strip:null);
  }
  // The center's optional news-frequency view reuses the same 24h ranker
  // and normalized news snapshot as the home page. No new provider or quote poll.
  const newsTopicKinds=['sector','theme','stock'];
  const newsTopicLabels={sector:'섹터',theme:'테마',stock:'종목'};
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
    const menuHost=node('div','industry-sector-menu-host');
    const toggle=node('button','gnw-settings-toggle industry-sector-toggle','⋯');
    toggle.type='button'; toggle.setAttribute('aria-label','섹터 위젯 보기 선택'); toggle.setAttribute('aria-expanded','false');
    const menu=node('div','gnw-broadcast-menu industry-sector-menu'); menu.hidden=true;
    menu.setAttribute('role','group'); menu.setAttribute('aria-label','시장 선택');
    const options=[['kr','국내'],['kr-stocks','국내 종목만'],['us','미국'],['us-board','미국 방송형'],['news-topics','뉴스 순위']].map(([id,label])=>{
      const button=node('button','industry-sector-option',label); button.type='button'; button.dataset.sectorMarket=id; menu.append(button); return button;
    });
    const fold=node('button','gtv-head__button industry-sector-fold');
    fold.type='button'; fold.dataset.sectorFold='true';
    const close=node('button','gtv-head__button industry-sector-close');
    close.type='button'; close.dataset.sectorClose='true'; close.title='닫기'; close.setAttribute('aria-label','섹터 위젯 닫기');
    menuHost.append(toggle,menu); header.append(menuHost,fold,close);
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
    const strip=node('section','us-industry-market-strip');
    strip.dataset.usIndustryMarketStrip='true'; strip.hidden=true; strip.setAttribute('aria-label','미국 시장 지표');
    const left=node('aside','us-board-rank-side'),right=node('aside','us-board-rank-side');
    left.dataset.usRankSide='strong';right.dataset.usRankSide='weak';left.hidden=true;right.hidden=true;
    left.setAttribute('aria-label','키움 공식 업종 등락률 상위 3개');right.setAttribute('aria-label','키움 공식 업종 등락률 하위 3개');
    const topics=createIndustryNewsTopicPanel();
    target.append(header,strip,panel,left,right,topics);
    if(window.MutationObserver) {
      const observer=new MutationObserver(()=>paintUsMarketStrip(strip));
      observer.observe(strip,{childList:true,characterData:true,subtree:true});
    }
    if(window.ResizeObserver){new ResizeObserver(()=>fitUsMarketStrip(strip)).observe(strip);const ranksObserver=new ResizeObserver(()=>fitUsRankStocks(target));ranksObserver.observe(left);ranksObserver.observe(right);}
    document.fonts?.ready?.then(()=>{fitUsMarketStrip(strip);fitUsRankStocks(target);});
    const closeMenu = () => {menu.hidden=true; toggle.setAttribute('aria-expanded','false');};
    const show = () => {
      const news=newsTopicsActive(target),domestic=!news&&market==='kr';
      const selected=news?'news-topics':market==='kr'&&krStockOnly?'kr-stocks':market;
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
      syncUsMarketStrip(target);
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
      event.stopPropagation(); closeMenu(); stopKr(); stopUsRankings(); stopNewsTopics(); clearSolo();
      window.GaemiGTPWidgetDock?.remove?.('industry');
    });
    menuHost.addEventListener('pointerdown',event=>event.stopPropagation());
    toggle.addEventListener('click',event=>{event.stopPropagation();menu.hidden=!menu.hidden;toggle.setAttribute('aria-expanded',String(!menu.hidden));});
    options.forEach(button=>button.addEventListener('click',event=>{
      event.stopPropagation(); closeMenu();
      const next=button.dataset.sectorMarket;
      if(next==='news-topics'&&!newsTopicsInCenter(target))return;
      if(next===(newsTopicsActive(target)?'news-topics':market==='kr'&&krStockOnly?'kr-stocks':market))return;
      newsTopicsSelected=next==='news-topics';
      if(!newsTopicsSelected){krStockOnly=next==='kr-stocks';market=krStockOnly?'kr':next;}
      try{localStorage.setItem(NEWS_TOPICS_VIEW_KEY,String(newsTopicsSelected));if(!newsTopicsSelected){localStorage.setItem(SECTOR_MARKET_KEY,market);localStorage.setItem(KR_STOCK_ONLY_KEY,String(krStockOnly));}}catch(_){}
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
      if(window.GaemiGTPPageMode==='broadcast'){syncTopicPlacement(widgetTarget);syncUsMarketStrip(widgetTarget);}
    } else if (homeSlot && map.parentElement !== homeSlot) {
      // Removing the plugin returns the same map node to its original sidebar position.
      stopKr();
      map.inert=false;
      map.removeAttribute('aria-hidden');
      homeSlot.appendChild(map);
    }
    if(!widgetTarget){stopUsRankings();stopNewsTopics();window.GaemiGTPWidgetDock?.setIndustryMarketStrip?.(null);}

    window.GaemiGTPMarketSidebar?.syncIndustryLayout?.();
  }

  window.addEventListener('gaemi:widget-placement', event=>{
    if(event.detail?.id==='industry' && window.GaemiGTPPageMode==='broadcast'){
      const target=document.querySelector('[data-industry-widget-target]');syncTopicPlacement(target);syncUsMarketStrip(target);
    }
  });
  window.GaemiGTPIndustryWidget = { mount,renderNewsTopicSnapshot,
    peekRank: selected => selected === 'kr' ? cached : usRankData,
    rankPolling: selected => selected === 'kr' ? !!timer && market==='kr' : usRankTimer!==null && !!usRankTarget?.isConnected
  };
  document.addEventListener('DOMContentLoaded', mount);
}());
