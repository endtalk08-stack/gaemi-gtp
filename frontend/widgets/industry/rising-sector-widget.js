/* Read-only optional rising sector display. Existing official ETF snapshots, no extra quote provider. */
(function(){
  'use strict';
  // The two side panels share one animation clock; data and quote polling stay independent.
  function createSideRoll(){
    const subscribers=new Set(),animations=new WeakMap();let timer=0,transition=0;
    function emit(phase){for(const callback of [...subscribers])callback(phase);}
    function tick(){emit('out');transition=setTimeout(()=>{transition=0;emit('in');},780);}
    return {
      subscribe(callback){subscribers.add(callback);if(!timer)timer=setInterval(tick,10000);
        return ()=>{subscribers.delete(callback);if(!subscribers.size){clearInterval(timer);clearTimeout(transition);timer=transition=0;}};},
      animate(nodes,phase){
        if(window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)return;
        [...nodes].filter(Boolean).forEach((node,i)=>{
          animations.get(node)?.cancel?.();
          const out=phase==='out';
          const frames=out?[{opacity:1,transform:'translateY(0)'},{opacity:0,transform:'translateY(-115%)'}]:[{opacity:0,transform:'translateY(115%)'},{opacity:1,transform:'translateY(0)'}];
          const animation=node.animate?.(frames,{duration:out?550:850,delay:i*(out?35:115),easing:out?'cubic-bezier(.4,0,.7,.3)':'cubic-bezier(.2,.8,.2,1)',fill:'both'});
          if(animation)animations.set(node,animation);
        });
      }
    };
  }
  const sideRoll=window.GaemiGTPPageMode==='broadcast'?(window.GaemiGTPBroadcastSideRoll ||= createSideRoll()):null;
  let unsubscribeRoll=null;
  const stockUnits=name=>String(Math.max(3,[...name].reduce((n,ch)=>n+(/[A-Za-z0-9]/.test(ch)?.65:1),0)));
  const KEY='gaemiGTP_rising_sector_market_v1';
  const SOURCE={kr:'kis:etf-multprice+component-stock-price',us:'kis:regular-etf+registered-cap-holdings'};
  const COUNT={kr:17,us:22};
  const NEW_SOURCE='kis:industry-etf-registered-v1',NEW_COUNT={kr:33,us:36};
  function readMarket(){
    try{const saved=localStorage.getItem(KEY);if(saved==='kr'||saved==='us')return saved;
      return localStorage.getItem('gaemiGTP_broadcast_sector_market_v1')==='kr'?'kr':'us';
    }catch(_){return 'us';}
  }
  function parse(data,market){
    const count=data?.source===NEW_SOURCE?NEW_COUNT[market]:COUNT[market];
    if(!data||data.ok!==true||data.market!==market||![NEW_SOURCE,SOURCE[market]].includes(data.source)||data.sector_count!==count||data.valid_count!==count||!Number.isFinite(Date.parse(data.fetched_at))||!Array.isArray(data.items)||data.items.length<3)return null;
    const rows=data.items.slice(0,3);
    if(rows.some((r,i)=>r.rank!==i+1||typeof r.name!=='string'||!r.name||!Number.isFinite(r.change_pct)||!Array.isArray(r.stocks)||(data.members_partial===true?r.stocks.length>3:r.stocks.length!==3)||r.stocks.some(s=>typeof s.name!=='string'||!s.name||!Number.isFinite(s.change_pct))))return null;
    if(rows.some((r,i)=>i&&r.change_pct>rows[i-1].change_pct))return null;
    const strong=rows.filter(r=>r.change_pct>0).map(r=>({...r,direction:'up',displayRank:r.rank}));
    const weak=Array.isArray(data.weak_items)?data.weak_items.slice(0,3):[];
    const validWeak=weak.every((r,i)=>r.rank===count-i&&typeof r.name==='string'&&r.name&&Number.isFinite(r.change_pct)&&Array.isArray(r.stocks)&&(data.members_partial===true?r.stocks.length<=3:r.stocks.length===3)&&r.stocks.every(s=>typeof s.name==='string'&&s.name&&Number.isFinite(s.change_pct)))&&weak.every((r,i)=>!i||r.change_pct>=weak[i-1].change_pct);
    return [...strong,...(validWeak?weak.filter(r=>r.change_pct<0).map(r=>({...r,direction:'down',displayRank:count-r.rank+1})):[])];
  }
  let card=null,market=readMarket(),cache={},index=0,loadTimer=0,rollTimer=0,pending=null,serial=0,lastAttempt={},resize=null;
  let krRetryAt=0,krRetries=0;
  let unsubscribeNews=null,sectorSourceRows=[];
  const sectorNewsContext=new WeakMap();
  const stockTicker=value=>{
    const ticker=String(value||'').trim().replace(/^\$/,'').replace(/^(?:US|KR):/i,'').replace(/\.(?:O|N|K|KS|KQ)$/i,'').toUpperCase();
    return ticker==='GOOG'?'GOOGL':ticker;
  };
  const stockName=value=>String(value||'').normalize('NFKC').replace(/\s+/g,'').trim().toUpperCase();
  // Show only published own sector direction-matched cause analysis, never a company
  // article that happens to mention a constituent or carry a sector tag.
  function selectSectorNews(context,rows,now=Date.now()){
    const sector=stockName(context.name),code=stockTicker(context.code),entries=[];
    for(const row of Array.isArray(rows)?rows:[]){
      if(row?.source!=='개미지티피')continue;
      const main=String(row.main_category||row.category||'').trim();
      const movement=String(row.sub_category||row.subcategory||row.category||'').replace(/[?？\s]/g,'');
      if(main!=='업종'||!(context.direction==='down'?['왜하락했어','왜떨어졌어','왜하락했을까','왜떨어졌을까']:['왜올랐어','왜올랐을까']).includes(movement))continue;
      const at=Date.parse(row.published_at)||Number(row.sort_timestamp);
      if(!Number.isFinite(at)||at>now||now-at>=86400000)continue;
      const savedCode=stockTicker(row.sector_code||row.industry_code||row.ai?.sector_code||row.ai?.asset);
      const symbols=[...(Array.isArray(row.industries)?row.industries:[]),row.sector_name,row.industry_name,row.ai?.name];
      const subjectMatches=symbols.some(value=>stockName(value)===sector);
      const codeMatches=Boolean(code&&savedCode===code);
      if(savedCode&&code&&!codeMatches)continue;
      if(!subjectMatches&&!codeMatches)continue;
      const region=[row.market,row.country,row.market_country,...(Array.isArray(row.markets)?row.markets:[])].map(stockName);
      const isUs=region.some(value=>['US','USA','미국','미국증시','NYSE','NASDAQ'].includes(value));
      const isKr=region.some(value=>['KR','KOREA','한국','국내','한국증시','국내증시','KOSPI','KOSDAQ'].includes(value));
      if(context.market==='kr'){if(!isKr||isUs||!codeMatches)continue;}else if(!isUs&&!codeMatches)continue;
      const dateParts=Object.fromEntries(new Intl.DateTimeFormat('en-US',{timeZone:context.market==='kr'?'Asia/Seoul':'America/New_York',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date(at)).map(p=>[p.type,p.value]));
      const day=String(row.session_date||row.ai?.session_date||dateParts.year+'-'+dateParts.month+'-'+dateParts.day);
      if(context.sessionDate&&day!==context.sessionDate)continue;
      const keyword=[row.keyword,row.ai?.headline_keyword].find(v=>typeof v==='string'&&v.trim())?.replace(/^#+/,'').trim();
      if(!keyword)continue;
      const key=keyword.replace(/[^0-9A-Za-z가-힣]/g,'').toLocaleLowerCase();
      if(key)entries.push({at,key,text:keyword});
    }
    const seen=new Set();
    return entries.sort((a,b)=>b.at-a.at).filter(entry=>!seen.has(entry.key)&&seen.add(entry.key)).slice(0,1);
  }
  function sectorNewsAge(at,now=Date.now()){
    const minutes=Math.max(0,Math.floor((now-at)/60000));
    if(!minutes)return '방금';
    if(minutes<60)return minutes+'분전';
    const hours=Math.floor(minutes/60);
    return hours<24?hours+'시간전':Math.floor(hours/24)+'일전';
  }
  function paintSectorNews(target=card,rows=sectorSourceRows){
    if(!target?.isConnected)return;
    for(const block of target.querySelectorAll('[data-gswr-sector-news]')){
      const context=sectorNewsContext.get(block);
      if(!context)continue;
      const news=selectSectorNews(context,rows);
      const key=JSON.stringify(news.map(row=>[row.key,row.text,row.at]));
      if(block.dataset.newsKey!==key){
        block.dataset.newsKey=key;
        block.replaceChildren(...news.map(entry=>{
          const line=el('div','gswr-sector-news-line');
          const mark=el('span','gswr-sector-news-check','✓');mark.setAttribute('aria-hidden','true');
          const text=el('span','gswr-sector-news-text',entry.text);text.title=entry.text;
          const age=el('time','gswr-sector-news-age',sectorNewsAge(entry.at));
          age.dateTime=new Date(entry.at).toISOString();age.title=new Date(entry.at).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'});
          text.tabIndex=0;line.append(mark,text,age);return line;
        }));
      }
      if(news.length){const age=block.querySelector('.gswr-sector-news-age');if(age)age.textContent=sectorNewsAge(news[0].at);}
      block.hidden=!news.length;
    }
  }
  function indexSectorNews(rows){
    sectorSourceRows=Array.isArray(rows)?rows:[];
    paintSectorNews();
  }
  function syncSectorNews(){
    const isActive=!!card?.isConnected&&card.dataset.gswrFolded!=='true'&&!document.hidden&&card.getClientRects().length>0;
    if(!isActive){unsubscribeNews?.();unsubscribeNews=null;return;}
    if(unsubscribeNews)return;
    const data=window.GaemiGTPNewsData;
    if(!data?.subscribe)return;
    unsubscribeNews=data.subscribe(indexSectorNews);
    indexSectorNews(data.getItems());
  }
  function el(tag,cls,value){const n=document.createElement(tag);n.className=cls;if(value!==undefined)n.textContent=value;return n;}
  const rateUnits=label=>String(Math.max(3.5,[...label].reduce((n,ch)=>n+(ch==='%'?.9:ch==='.'?.3:.62),0)));
  function paintRate(node,value){
    const label=(value>0?'+':'')+value.toFixed(2)+'%',side=value>0?'up':value<0?'down':'flat';
    if(node.textContent!==label)node.textContent=label;
    node.parentElement?.style.setProperty('--rank-rate-units',rateUnits(label));
    if(node.dataset.direction!==side)node.dataset.direction=side;
  }
  function rateNode(value){
    const n=el('span','gswr-rate');paintRate(n,value);return n;
  }
  function measure(){measureCard(card);}
  function measureCard(target){
    if(!target||!target.isConnected)return;
    const scroll=target.closest('.overflow-y-auto');
    const top=Math.max(0,Math.round(target.getBoundingClientRect().top+(scroll?.scrollTop||0)));
    target.style.setProperty('--gswr-top',top+'px');
  }
  function draw(){
    if(!card?.isConnected)return;
    const box=card.querySelector('[data-gswr-content]'); if(!box)return;
    card.querySelectorAll('[data-gswr-market]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.gswrMarket===market)));
    const data=cache[market],rows=parse(data,market);
    if(!rows||!rows.length){box.replaceChildren(el('div','gswr-empty',rows?'강세·약세 업종 없음':'순위 불러오는 중…'));return;}
    index=((index%rows.length)+rows.length)%rows.length;
    const row=rows[index];
    box.replaceChildren(renderGroup(row,data));paintSectorNews();
    window.dispatchEvent(new CustomEvent('gaemi:industry-rank-direction',{detail:{direction:row.direction,rank:row.displayRank,market}}));
  }
  function renderGroup(row,data){
    const wrap=el('div','gswr-group');wrap.dataset.direction=row.direction;wrap.dataset.market=data.market;
    wrap.title=(data.mode==='close'?'정규장 종가 '+data.session_date+' · ':data.stale?'마지막 확인 시세 · ':'')+row.name+' '+row.change_pct.toFixed(2)+'% · '+row.code+' · '+data.as_of;
    const rank=el('div','gswr-rank',String(row.displayRank));rank.append(el('small','','위'));
    const one=Boolean(window.GaemiGTPIndustryDisplayNames),groupName=data.source===NEW_SOURCE?(row.sector_labels?.[0]||window.GaemiGTPIndustryDisplayNames?.labelFor?.(row.name)||row.name):row.name;
    const sector=el('div','gswr-sector-line');sector.style.setProperty('--gswr-stock-units',stockUnits(groupName));sector.append(el('div','gswr-name',groupName),rateNode(row.change_pct));paintRate(sector.lastElementChild,row.change_pct);
    const names=el('div','gswr-stocks');
    row.stocks.forEach((stock,stockIndex)=>{
      const label=el('div','gswr-stock');
      // Size just the long name, not its actual signed return.
      label.style.setProperty('--gswr-stock-units',stockUnits(stock.name));
      const nameGroup=el('span','gswr-stock-name-group');nameGroup.append(el('span','gswr-stock-rank',String(stockIndex+1)),el('span','gswr-stock-name',stock.name));
      const rate=rateNode(stock.change_pct);label.append(nameGroup,rate);
      const ownSector=typeof stock.own_sector==='string'?stock.own_sector.trim():'';
      const ownThemes=Array.isArray(stock.own_themes)?[...new Set(stock.own_themes.filter(t=>typeof t==='string'&&t.trim()).map(t=>t.trim()))]:[];
      // The registered ETF rank's members already belong to this group.
      // Show that exact group in context, rather than conflicting broad vendor
      // industry names. Retain original own classifications in the tooltip/data.
      const displayedIndustries=data.source===NEW_SOURCE?[groupName]:ownThemes;
      if(ownSector||displayedIndustries.length){
        const taxonomy=el('span','gswr-stock-taxonomy');
        const sectorTag=el('span','gswr-stock-taxonomy-sector',ownSector),themeTag=el('span','gswr-stock-taxonomy-themes',displayedIndustries.join(' · '));
        sectorTag.hidden=one||!ownSector;themeTag.hidden=!displayedIndustries.length;
        taxonomy.title=[ownSector,...ownThemes].filter(Boolean).join(' · ')||groupName;
        taxonomy.append(sectorTag,themeTag);label.append(taxonomy);
      }
      paintRate(rate,stock.change_pct);names.append(label);
    });
    const rankLine=el('div','gswr-rank-line');rankLine.append(rank,el('div','gswr-label',one?'섹터':'업종'));
    wrap.append(el('div','gswr-strong',row.direction==='down'?(one?'약세 섹터':'약세 업종'):(one?'강세 섹터':'강세 업종')),rankLine,sector);
    if(data.market==='us'||data.market==='kr'){
      const news=el('div','gswr-sector-news');news.dataset.gswrSectorNews='true';news.hidden=true;
      news.setAttribute('aria-label',row.direction==='down'?'해당 업종 하락 분석':'해당 업종 상승 분석');
      sectorNewsContext.set(news,{code:row.code,name:row.name,sessionDate:data.session_date,market:data.market,direction:row.direction});
      wrap.append(news);
    }
    wrap.append(names);return wrap;
  }
  // Snapshot uses exactly the broadcast group renderer, without calling mount() or load().
  function renderSnapshot(host,data,selected,page=0,newsRows=[]){
    const rows=parse(data,selected);
    if(!host?.isConnected||!rows?.length)return false;
    const content=host.querySelector('[data-gswr-content]');
    if(!content)return false;
    host.querySelectorAll('[data-gswr-market]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.gswrMarket===selected)));
    measureCard(host);
    content.classList.add('gswr-shared-roll');
    content.replaceChildren(renderGroup(rows[((page%rows.length)+rows.length)%rows.length],data));
    paintSectorNews(host,newsRows);
    return true;
  }
  function adopt(data,selected){
    if(!parse(data,selected))return false;
    const current=cache[selected];if(current&&Date.parse(data.fetched_at)<Date.parse(current.fetched_at))return true;
    const before=parse(current,selected);const after=parse(data,selected);
    cache[selected]=data;
    const signature=rows=>JSON.stringify(rows?.map(r=>[r.rank,r.direction,r.name,r.stocks.map(s=>[s.symbol,s.name,s.own_sector,s.own_themes])]));
    if(selected===market){
      if(signature(before)!==signature(after))draw();
      else if(after?.length&&card?.isConnected){
        const row=after[index%after.length];
        const values=[row.change_pct,...row.stocks.map(s=>s.change_pct)];
        card.querySelectorAll('.gswr-rate').forEach((node,i)=>{if(Number.isFinite(values[i]))paintRate(node,values[i]);});paintSectorNews();
      }
    }
    return true;
  }
  async function load(){
    syncSectorNews();
    if(!card?.isConnected||card.dataset.gswrFolded==='true'||document.hidden||!card.getClientRects().length)return;
    measure();
    const selected=market,adapter=window.GaemiGTPIndustryWidget;
    // Reuse only the exact new rank source, never the existing 11-sector map.
    const shared=adapter?.peekRank?.(selected);
    if(shared?.source===NEW_SOURCE){adopt(shared,selected);if(adapter?.rankPolling?.(selected))return;}
    const now=Date.now(),interval=selected==='kr'?60000:120000;
    if(pending)return;
    const retry=selected==='kr'&&krRetryAt>0;
    if(retry){
      if(now<krRetryAt)return;
      krRetryAt=0;
    }else{
      if(now-(lastAttempt[selected]||0)<interval)return;
      const actual=cache[selected];
      if(actual&&!actual.stale&&now-Date.parse(actual.fetched_at)<interval)return;
      lastAttempt[selected]=now;
      if(selected==='kr')krRetries=0;
    }
    // The server builds a stale/missing KR snapshot asynchronously. Read the
    // shared result up to twice without starting new upstream work (cache lock).
    const retryKr=()=>{
      if(selected==='kr'&&krRetries<2&&selected===market){
        krRetries++;krRetryAt=Date.now()+5000;
      }
    };
    const id=++serial,controller=new AbortController();pending=controller;
    const timeout=setTimeout(()=>controller.abort(),20000);
    try{
      const response=await fetch('/market/us-industries?view='+selected+'-industry-etf-ranks',{cache:'no-store',signal:controller.signal});
      if(!response.ok)throw Error('rank unavailable');
      const data=await response.json();
      if(!controller.signal.aborted&&id===serial&&card?.isConnected){
        if(data.source!==NEW_SOURCE||!adopt(data,selected)||data.stale)retryKr();
      }
    }catch(_){if(!controller.signal.aborted&&id===serial)retryKr();/* keep last valid snapshot */}finally{clearTimeout(timeout);if(pending===controller)pending=null;}
  }
  function stop(){
    unsubscribeRoll?.();unsubscribeRoll=null;
    clearInterval(loadTimer);clearInterval(rollTimer);loadTimer=rollTimer=0;
    pending?.abort();pending=null;++serial;resize?.disconnect();resize=null;unsubscribeNews?.();unsubscribeNews=null;card=null;
  }
  function closeMenu(){
    const menu=card?.querySelector('[data-gswr-menu]'),toggle=card?.querySelector('[data-gswr-menu-toggle]');
    if(menu)menu.hidden=true;
    if(toggle)toggle.setAttribute('aria-expanded','false');
  }
  document.addEventListener('click',e=>{if(card&&!e.target?.closest?.('.gswr-menu-host'))closeMenu();});
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&card?.querySelector('[data-gswr-menu]')?.hidden===false){closeMenu();card.querySelector('[data-gswr-menu-toggle]')?.focus();}});
  function mount(next){
    if(!next||!next.isConnected){stop();return;}
    if(card===next)return;
    stop();card=next;market=readMarket();index=0;
    const menu=next.querySelector('[data-gswr-menu]'),toggle=next.querySelector('[data-gswr-menu-toggle]'),fold=next.querySelector('[data-gswr-fold]'),content=next.querySelector('[data-gswr-content]');
    next.querySelector('.gswr-menu-host')?.addEventListener('pointerdown',e=>e.stopPropagation());
    toggle?.addEventListener('click',e=>{e.stopPropagation();menu.hidden=!menu.hidden;toggle.setAttribute('aria-expanded',String(!menu.hidden));});
    fold?.addEventListener('pointerdown',e=>e.stopPropagation());
    fold?.addEventListener('click',e=>{
      e.stopPropagation();closeMenu();const folded=next.dataset.gswrFolded!=='true';
      next.dataset.gswrFolded=String(folded);content.hidden=folded;
      fold.setAttribute('aria-expanded',String(!folded));fold.setAttribute('aria-label',folded?'상승 섹터 펼치기':'상승 섹터 접기');fold.title=folded?'펼치기':'접기';
      if(folded){pending?.abort();pending=null;++serial;syncSectorNews();}else{measure();draw();void load();}
    });
    next.querySelectorAll('[data-gswr-market]').forEach(b=>b.addEventListener('click',e=>{e.stopPropagation();closeMenu();toggle?.focus();const selected=b.dataset.gswrMarket;if(selected===market)return;market=selected;index=0;try{localStorage.setItem(KEY,selected);}catch(_){}pending?.abort();pending=null;++serial;draw();void load();}));
    if(window.ResizeObserver){resize=new ResizeObserver(measure);resize.observe(next.parentElement);}
    measure();draw();void load();loadTimer=setInterval(load,5000);
    const canRoll=()=>card?.isConnected&&card.dataset.gswrFolded!=='true'&&!document.hidden&&card.getClientRects().length;
    if(sideRoll){
      content?.classList.add('gswr-shared-roll');
      unsubscribeRoll=sideRoll.subscribe(phase=>{
        if(!canRoll())return;
        if(phase==='in'){index++;draw();}
        sideRoll.animate(card.querySelectorAll('.gswr-rank,.gswr-label,.gswr-sector-line,.gswr-sector-news:not([hidden]),.gswr-stock'),phase);
      });
    }else rollTimer=setInterval(()=>{if(canRoll()){index++;draw();}},10000);
  }
  document.addEventListener('visibilitychange',syncSectorNews);
  window.GaemiGTPRisingSectorWidget={mount,parse,renderSnapshot,
    currentDirection:()=>card?.isConnected&&card.dataset.gswrFolded!=='true'&&card.getClientRects().length?card.querySelector('.gswr-group')?.dataset.direction||null:null,
    peekRank:selected=>cache[selected],rankPolling:selected=>Boolean(market===selected&&loadTimer&&card?.isConnected&&card.dataset.gswrFolded!=='true'&&card.getClientRects().length)};
})();