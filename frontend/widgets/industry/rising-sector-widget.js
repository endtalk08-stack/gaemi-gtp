/* Read-only optional rising sector display. Existing official ETF snapshots, no extra quote provider. */
(function(){
  'use strict';
  const KEY='gaemiGTP_rising_sector_market_v1';
  const SOURCE={kr:'kis:etf-multprice+component-stock-price',us:'kis:regular-etf+registered-cap-holdings'};
  const COUNT={kr:17,us:22};
  function readMarket(){
    try{const saved=localStorage.getItem(KEY);if(saved==='kr'||saved==='us')return saved;
      return localStorage.getItem('gaemiGTP_broadcast_sector_market_v1')==='kr'?'kr':'us';
    }catch(_){return 'us';}
  }
  function parse(data,market){
    if(!data||data.ok!==true||data.market!==market||data.source!==SOURCE[market]||data.sector_count!==COUNT[market]||data.valid_count!==COUNT[market]||!Number.isFinite(Date.parse(data.fetched_at))||!Array.isArray(data.items)||data.items.length<3)return null;
    const rows=data.items.slice(0,3);
    if(rows.some((r,i)=>r.rank!==i+1||typeof r.name!=='string'||!r.name||!Number.isFinite(r.change_pct)||!Array.isArray(r.stocks)||r.stocks.length!==3||r.stocks.some(s=>typeof s.name!=='string'||!s.name||!Number.isFinite(s.change_pct))))return null;
    if(rows.some((r,i)=>i&&r.change_pct>rows[i-1].change_pct))return null;
    return rows.filter(r=>r.change_pct>0);
  }
  let card=null,market=readMarket(),cache={},index=0,loadTimer=0,rollTimer=0,pending=null,serial=0,lastAttempt={},resize=null;
  function el(tag,cls,value){const n=document.createElement(tag);n.className=cls;if(value!==undefined)n.textContent=value;return n;}
  function measure(){
    if(!card||!card.isConnected)return;
    const scroll=card.closest('.overflow-y-auto');
    const top=Math.max(0,Math.round(card.getBoundingClientRect().top+(scroll?.scrollTop||0)));
    card.style.setProperty('--gswr-top',top+'px');
  }
  function draw(){
    if(!card?.isConnected)return;
    const box=card.querySelector('[data-gswr-content]'); if(!box)return;
    card.querySelectorAll('[data-gswr-market]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.gswrMarket===market)));
    const data=cache[market],rows=parse(data,market);
    if(!rows||!rows.length){box.replaceChildren(el('div','gswr-empty',rows?'상승 섹터 없음':'순위 불러오는 중…'));return;}
    index=((index%rows.length)+rows.length)%rows.length;
    const row=rows[index];
    const wrap=el('div','gswr-group');
    wrap.title=(data.stale?'마지막 확인 시세 · ':'')+row.name+' '+row.change_pct.toFixed(2)+'% · '+data.as_of;
    const rank=el('div','gswr-rank',String(row.rank));rank.append(el('small','','위'));
    const names=el('div','gswr-stocks');row.stocks.forEach(stock=>{const label=el('div','gswr-stock',stock.name);label.title=stock.change_pct.toFixed(2)+'%';names.append(label);});
    wrap.append(rank,el('div','gswr-label','섹터'),el('div','gswr-name',row.name),names);box.replaceChildren(wrap);
  }
  function adopt(data,selected){
    if(!parse(data,selected))return false;
    const current=cache[selected];if(current&&Date.parse(data.fetched_at)<Date.parse(current.fetched_at))return true;
    const before=parse(current,selected);const after=parse(data,selected);
    cache[selected]=data;
    const signature=rows=>JSON.stringify(rows?.map(r=>[r.rank,r.name,r.stocks.map(s=>s.name)]));
    if(selected===market&&signature(before)!==signature(after))draw();
    return true;
  }
  async function load(){
    if(!card?.isConnected||document.hidden||!card.getClientRects().length)return;
    measure();
    const selected=market,adapter=window.GaemiGTPIndustryWidget;
    const shared=adapter?.peekRank?.(selected);
    adopt(shared,selected);
    if(adapter?.rankPolling?.(selected))return; // reuse the actual map subscription
    const now=Date.now();
    if(pending||now-(lastAttempt[selected]||0)<120000)return;
    const actual=cache[selected];
    if(actual&&!actual.stale&&now-Date.parse(actual.fetched_at)<120000)return;
    lastAttempt[selected]=now;
    const id=++serial,controller=new AbortController();pending=controller;
    const timeout=setTimeout(()=>controller.abort(),20000);
    try{
      const response=await fetch('/market/us-industries?view='+selected+'-etf-ranks',{cache:'no-store',signal:controller.signal});
      if(!response.ok)throw Error('rank unavailable');
      const data=await response.json();
      if(!controller.signal.aborted&&id===serial&&card?.isConnected)adopt(data,selected);
    }catch(_){/* retain only last valid, market-specific snapshot */}finally{clearTimeout(timeout);if(pending===controller)pending=null;}
  }
  function stop(){
    clearInterval(loadTimer);clearInterval(rollTimer);loadTimer=rollTimer=0;
    pending?.abort();pending=null;++serial;resize?.disconnect();resize=null;card=null;
  }
  function mount(next){
    if(!next||!next.isConnected){stop();return;}
    if(card===next)return;
    stop();card=next;market=readMarket();index=0;
    next.querySelectorAll('[data-gswr-market]').forEach(b=>b.addEventListener('click',()=>{const selected=b.dataset.gswrMarket;if(selected===market)return;market=selected;index=0;try{localStorage.setItem(KEY,selected);}catch(_){}pending?.abort();pending=null;++serial;draw();void load();}));
    if(window.ResizeObserver){resize=new ResizeObserver(measure);resize.observe(next.parentElement);}
    measure();draw();void load();loadTimer=setInterval(load,5000);
    rollTimer=setInterval(()=>{if(card?.isConnected&&!document.hidden&&card.getClientRects().length){index++;draw();}},10000);
  }
  window.GaemiGTPRisingSectorWidget={mount,parse};
})();