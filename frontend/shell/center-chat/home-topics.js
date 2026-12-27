/* Home-only topic suggestions from the existing 24-hour news snapshot.
   No new endpoint, polling timer, AI or quote request. */
(function(){
  'use strict';
  if(window.GaemiGTPPageMode!=='news')return;
  const hero=document.getElementById('mainHeroView');
  const heading=hero?.querySelector('.gaemi-home-heading');
  if(!heading)return;
  const area=document.createElement('div');
  area.className='fm-home-topics';
  area.setAttribute('aria-label','최근 24시간 뉴스에 자주 등장한 섹터·종목·테마');
  area.setAttribute('data-home-topics','');
  area.hidden=true;
  heading.after(area);
  const DAY=86400000;
  const clean=v=>typeof v==='string'?v.trim().replace(/\s+/g,' '):'';
  const canonical=v=>{
    const s=clean(v).replace(/^\$/,'').replace(/^US:/i,'').replace(/\.(?:O|N|K)$/i,'').toUpperCase();
    return s==='GOOG'?'GOOGL':s;
  };
  let painted='';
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
      for(const [kind,field] of [['sector','related_sectors'],['theme','related_themes']]){
        const tags=new Map();
        for(const v of Array.isArray(row[field])?row[field]:[]){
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
    return Object.fromEntries(Object.entries(tables).map(([kind,map])=>[kind,[...map.values()].sort((a,b)=>b.count-a.count||b.latest-a.latest||a.order-b.order).slice(0,2)]));
  }
  function refresh(){
    if(hero.classList.contains('hidden'))return;
    const rows=window.GaemiGTPNewsData?.getItems?.()||[];
    const ranked=rank(rows,Date.now());
    const groups=[['sector','stock','theme'],['theme','stock','sector']].map((kinds,i)=>kinds.map(kind=>ranked[kind][i]).filter(Boolean));
    const signature=JSON.stringify(groups.map(group=>group.map(x=>[x.kind,x.key,x.label,x.count])));
    if(signature===painted)return;
    painted=signature;
    area.hidden=!groups.some(group=>group.length);
    area.replaceChildren();
    for(const [i,group] of groups.entries()){
      if(!group.length)continue;
      const row=document.createElement('div');
      row.className='fm-home-topics__row';
      for(const [j,entry] of group.entries()){
        const button=document.createElement('button');
        button.type='button';
        button.className='fm-home-topic fm-home-topic--'+entry.kind;
        button.style.setProperty('--topic-delay',(-0.42*(j+i*3))+'s');
        button.textContent=entry.label;
        button.title=({sector:'섹터',stock:'종목',theme:'테마'})[entry.kind]+' '+(i+1)+'위 · 기사 '+entry.count+'건';
        button.setAttribute('aria-label',entry.label+' '+button.title);
        button.addEventListener('click',()=>{
          const selection=entry.kind==='stock'
            ? {symbol:entry.key,name:entry.label,market:/^[0-9][A-Z0-9]{5}$/.test(entry.key)?'kr':'us'}
            : {newsTag:{kind:entry.kind,value:entry.label}};
          window.GaemiGTPApp?.requestStock?.(entry.label,selection);
        });
        row.appendChild(button);
      }
      area.appendChild(row);
    }
  }
  let wasVisible=false;
  function show(){
    const visible=!hero.classList.contains('hidden');
    if(visible){
      refresh();
      // Reuse the existing deduplicated macro-news loader once on opening home.
      // Existing feed events update the suggestions; no independent polling.
      if(!wasVisible)Promise.resolve(window.GaemiGTPUsMacroNews?.load?.()).then(refresh).catch(()=>{});
    }
    wasVisible=visible;
  }
  window.addEventListener('gaemi:us-news-ai',refresh);
  window.addEventListener('gaemi:news-data-changed',refresh);
  if(window.MutationObserver)new MutationObserver(show).observe(hero,{attributes:true,attributeFilter:['class']});
  show();
}());
