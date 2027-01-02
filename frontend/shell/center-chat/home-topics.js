/* Shared 24-hour news topic ranking; the original home display remains news-only.
   No new endpoint, polling timer, AI or quote request. */
(function(){
  'use strict';
  const DAY=86400000;
  const clean=v=>typeof v==='string'?v.trim().replace(/\s+/g,' '):'';
  const canonical=v=>{
    const s=clean(v).replace(/^\$/,'').replace(/^US:/i,'').replace(/\.(?:O|N|K)$/i,'').toUpperCase();
    return s==='GOOG'?'GOOGL':s;
  };
  function rank(rows,now){
    const tables={sector:new Map(),stock:new Map(),theme:new Map()};
    let order=0;
    const seen=new Set();
    const add=(kind,key,label,at)=>{
      if(!key||!label)return;
      const map=tables[kind],prev=map.get(key);
      if(prev){prev.count++;prev.latest=Math.max(prev.latest,at);}
      else map.set(key,{kind,key,label,count:1,latest:at,order:order++});
    };
    for(const row of rows){
      const at=Date.parse(row?.published_at)||Number(row?.sort_timestamp);
      if(!Number.isFinite(at)||at>now+300000||at<=now-DAY)continue;
      const id=String(row.id||[row.title,row.published_at].join('|'));
      if(seen.has(id))continue;
      seen.add(id);
      const one=Boolean(window.GaemiGTPIndustryDisplayNames);
      for(const [kind,field] of (one?[['sector','related_sectors']]:[['sector','related_sectors'],['theme','related_themes']])){
        const tags=new Map();
        const values=one?(window.GaemiGTPNewsWidget?.articleSectorLabels?.(row)??row.related_classifications?.sector_labels??[...(row.related_sectors||[]),...(row.related_themes||[])]):
          (window.GaemiGTPNewsWidget?.articleTaxonomyLabels?.(row,kind==='sector'?'sector':'industry')||(Array.isArray(row[field])?row[field]:[]));
        for(const v of values){
          const label=clean(v),key=label.normalize('NFKC').replace(/\s+/g,'').toLowerCase();
          if(key)tags.set(key,label);
        }
        for(const [key,label] of tags)add(kind,key,label,at);
      }
      const tickers=[...new Set((Array.isArray(row.tickers)?row.tickers:[]).map(canonical).filter(Boolean))];
      for(const ticker of tickers){
        const known=clean(window.GaemiGTPNewsWidget?.relatedStockName?.(ticker));
        const label=known||(tickers.length===1?clean(row.stock_name):'')||(/^[A-Z][A-Z0-9.-]{0,11}$/.test(ticker)?ticker:'');
        if(label)add('stock',ticker,label,at);
      }
    }
    return Object.fromEntries(Object.entries(tables).map(([kind,map])=>[kind,[...map.values()].sort((a,b)=>b.count-a.count||b.latest-a.latest||a.order-b.order).slice(0,3)]));
  }
  window.GaemiGTPNewsTopicRanking=Object.freeze({rank});
  window.dispatchEvent(new CustomEvent('gaemi:topic-ranking-ready'));
  if(window.GaemiGTPPageMode!=='news')return;
  const hero=document.getElementById('mainHeroView');
  const heading=hero?.querySelector('.gaemi-home-heading');
  if(!heading||hero.querySelector('.fm-home-typography'))return;
  const panel=document.createElement('div');
  panel.className='fm-home-typography is-loading';
  const area=document.createElement('div');
  area.className='fm-home-topics';
  area.setAttribute('aria-label',window.GaemiGTPIndustryDisplayNames?'최근 24시간 뉴스에 자주 등장한 섹터·종목':'최근 24시간 뉴스에 자주 등장한 섹터·종목·업종');
  area.setAttribute('data-home-topics','');
  area.hidden=true;
  heading.before(panel);
  panel.append(heading,area);
  const fallbackHeading='어떤 섹터를 듣고 싶으세요?';
  heading.textContent=fallbackHeading;
  const kinds=window.GaemiGTPIndustryDisplayNames?['sector','stock']:['sector','stock','theme'];
  const labels={sector:'섹터',stock:'종목',theme:'업종'};
  const particles={sector:'를',stock:'을',theme:'을'};
  let painted='', ranked={sector:[],stock:[],theme:[]}, phase=0, cycle=0, transition=0;
  function draw(){
    if(transition){clearTimeout(transition);transition=0;}
    panel.classList.remove('is-rolling-out');
    const available=kinds.filter(kind=>ranked[kind].length);
    if(!available.length){
      // Keep even the empty state in the current layout; never reveal the old hero position.
      panel.classList.add('is-active');
      area.hidden=true;
      area.replaceChildren();
      heading.textContent=fallbackHeading;
      return;
    }
    if(!available.includes(kinds[phase]))phase=kinds.indexOf(available[0]);
    const kind=kinds[phase], entries=ranked[kind];
    panel.classList.remove('is-loading');
    panel.classList.add('is-active');
    panel.dataset.topicKind=kind;
    const noun=document.createElement('span');
    noun.className='fm-home-topic-kind';
    const slot=document.createElement('span');
    slot.className='fm-home-topic-slot';
    const emphasis=document.createElement('span');
    emphasis.className='fm-home-topic-noun';
    emphasis.textContent=labels[kind];
    const particle=document.createElement('span');
    particle.className='fm-home-topic-particle';
    particle.textContent=particles[kind];
    noun.append(emphasis);
    slot.append(noun);
    heading.replaceChildren(document.createTextNode('어떤 '),slot,particle,document.createTextNode(' 듣고 싶으세요?'));
    area.hidden=false;
    area.replaceChildren();
    for(const [index,entry] of entries.entries()){
      const button=document.createElement('button');
      button.type='button';
      button.className='fm-home-topic fm-home-topic--'+entry.kind;
      button.style.setProperty('--topic-delay',(-1.3*index)+'s');
      button.dataset.rank=String(index+1);
      const number=document.createElement('span');
      number.className='fm-home-topic-rank';
      number.setAttribute('aria-hidden','true');
      number.textContent=String(index+1);
      const word=document.createElement('span');
      word.className='fm-home-topic-word';
      word.textContent=entry.label;
      button.append(number,word);
      button.title=labels[entry.kind]+' '+(index+1)+'위 · 기사 '+entry.count+'건';
      button.setAttribute('aria-label',entry.label+' '+button.title);
      button.addEventListener('click',()=>{
        const selection=entry.kind==='stock'
          ? {symbol:entry.key,name:entry.label,market:/^[0-9][A-Z0-9]{5}$/.test(entry.key)?'kr':'us'}
          : {newsTag:{kind:entry.kind,value:entry.label}};
        window.GaemiGTPApp?.requestStock?.(entry.label,selection);
      });
      area.appendChild(button);
    }
  }
  function refresh(){
    if(hero.classList.contains('hidden'))return;
    const rows=window.GaemiGTPNewsData?.getItems?.()||[];
    const next=rank(rows,Date.now());
    const signature=JSON.stringify(kinds.map(kind=>next[kind].map(x=>[x.key,x.label,x.count])));
    if(signature===painted)return;
    painted=signature;
    ranked=next;
    draw();
  }
  function updateCycle(){
    if(cycle){clearInterval(cycle);cycle=0;}
    if(transition){clearTimeout(transition);transition=0;}
    panel.classList.remove('is-rolling-out');
    if(hero.classList.contains('hidden')||document.hidden)return;
    // A purely local visual cycle: it never fetches data.
    cycle=setInterval(()=>{
      if(hero.classList.contains('hidden')||document.hidden||!panel.classList.contains('is-active'))return;
      const available=kinds.filter(kind=>ranked[kind].length);
      if(available.length<2)return;
      const advance=()=>{
        transition=0;
        if(hero.classList.contains('hidden')||document.hidden){panel.classList.remove('is-rolling-out');return;}
        const active=available.indexOf(kinds[phase]);
        phase=kinds.indexOf(available[(active+1)%available.length]);
        draw();
      };
      if(window.matchMedia?.('(prefers-reduced-motion: reduce)').matches){advance();return;}
      panel.classList.add('is-rolling-out');
      transition=setTimeout(advance,500);
    },7600);
  }
  let wasVisible=false;
  function show(){
    const visible=!hero.classList.contains('hidden');
    if(visible){
      refresh();
      // Reuse the existing deduplicated macro-news loader once on opening home.
      // Existing feed events update the suggestions; no independent polling.
      if(!wasVisible)Promise.resolve(window.GaemiGTPUsMacroNews?.load?.()).then(refresh).catch(()=>{}).finally(()=>panel.classList.remove('is-loading'));
    }
    if(visible!==wasVisible)updateCycle();
    wasVisible=visible;
  }
  document.addEventListener('visibilitychange',updateCycle);
  window.addEventListener('gaemi:us-news-ai',refresh);
  window.addEventListener('gaemi:news-data-changed',refresh);
  if(window.MutationObserver)new MutationObserver(show).observe(hero,{attributes:true,attributeFilter:['class']});
  show();
}());
