(function () {
  'use strict';
  const MARKET_KEY = 'gaemiGTP_broadcast_popular_market_v1';
  const markets = {
    kr: { label: '국내', endpoint: '/broadcast-data/popular/kr', sample: 'kr-popular-sample.json' },
    us: { label: '해외', endpoint: '/broadcast-data/popular/us' },
  };
  let market = 'kr';
  try { if (localStorage.getItem(MARKET_KEY) === 'us') market = 'us'; } catch (_) {}
  const preview = new URLSearchParams(location.search).get('kr-rank-demo') === '1' &&
    (['localhost', '127.0.0.1'].includes(location.hostname) ||
      /^pr-\d+\.gaemigtp-main\.pages\.dev$/.test(location.hostname));
  const mountSelector = '[data-kr-popular-target]';
  let generation = 0, active, timer, rollTimer, abort, last, mountVisible = false, mountGrouped = false;
  let groupIndex=0, groupPages=[], unsubscribeRoll=null, unsubscribeNews=null;
  let detailTimer=0, detailPhase='taxonomy', usPage=0, usFallbackTicks=0;
  const GROUP_SIZE=4;
  const US_NEWS_PAGE_SIZE=10;
  const stockUnits=name=>String(Math.max(3,[...name].reduce((n,ch)=>n+(/[A-Za-z0-9]/.test(ch)?.65:1),0)));
  const grouped = node => window.GaemiGTPPageMode==='broadcast' && Boolean(node);
  // Restore only the widget placement; start folded on each page load.
  let folded = !preview;
  let more = false;
  const rowParts = new WeakMap();
  const setText = (node,text) => { if (node.textContent !== text) node.textContent = text; };
  const resize = typeof ResizeObserver === 'function' ? new ResizeObserver(() => {sync();fitUsNewsSpacing(active);}) : null;
  function label(cls, str) {
    const node = document.createElement('span');
    node.className = cls;
    node.textContent = str;
    return node;
  }
  const missing = value => typeof value !== 'number' || !Number.isFinite(value);
  const visible = node => Boolean(node?.isConnected && node.getClientRects().length && !document.hidden);
  const exactName = value => String(value || '').normalize('NFKC').replace(/\s+/g,'').trim();
  // Preserve the original approved domestic source and shared US news loader.
  // Two distinct actual recent keywords; never synthesize a second article.
  function uniqueNews(values){
    const seen=new Set();
    return values.map(v=>String(v||'').trim()).filter(v=>{
      const key=v.replace(/[^0-9A-Za-z가-힣]/g,'').toLowerCase();
      if(!key||seen.has(key))return false;seen.add(key);return true;
    }).slice(0,2);
  }
  function approvalKeywords(selected=market) {
    const found = new Map();
    if (preview || selected !== 'kr') return found;
    const now=Date.now(),rows=(window.GaemiGTPUsMacroNews?.rows?.() || []).slice()
      .sort((a,b)=>Date.parse(b.published_at)-Date.parse(a.published_at));
    for (const row of rows) {
      const at=Date.parse(row?.published_at);
      if (row?.article_format !== 'kr_popular_published_summary' || !row.stock_name ||
          !Number.isFinite(at) || at>now || now-at>=86400000) continue;
      const id=exactName(row.stock_name);
      if(typeof row.keyword==='string'&&row.keyword.trim())found.set(id,uniqueNews([...(found.get(id)||[]),row.keyword]));
    }
    return found;
  }
  function usKeywords(symbol) {
    const loader=window.GaemiGTPUsNewsAi;
    const entries=loader?.keywordEntriesFor?.(symbol);
    return uniqueNews(Array.isArray(entries)?entries.map(e=>e.tag):(loader?.keywordsFor?.(symbol)||[]));
  }
  // Classification has its own row above the stock news; both remain visible.
  function updateDetail(parts) {
    const {issue,issue2,taxonomy}=parts;
    const hasNews=Boolean(issue.textContent),hasSecond=Boolean(issue2?.textContent),hasTags=Boolean(taxonomy?.textContent);
    issue.hidden=!hasNews;
    if(issue2)issue2.hidden=!hasSecond;
    if(taxonomy)taxonomy.hidden=!hasTags;
  }
  function setNews(parts,values){
    const items=uniqueNews(values);
    setText(parts.issue,items[0]||'');parts.issue.title=parts.issue.textContent;parts.issue.hidden=!parts.issue.textContent;
    if(parts.issue2){setText(parts.issue2,items[1]||'');parts.issue2.title=parts.issue2.textContent;parts.issue2.hidden=!parts.issue2.textContent;}
  }
  function updateVisibleDetails() {
    if(!active || !grouped(active))return;
    for(const row of active.querySelectorAll('#krPopularRows > li')){
      const parts=rowParts.get(row);
      if(parts)updateDetail(parts);
    }
  }
  function stopDetailCycle(){clearTimeout(detailTimer);detailTimer=0;detailPhase='taxonomy';}
  function startDetailCycle(){stopDetailCycle();updateVisibleDetails();}
  function refreshVisibleKeywords() {
    if (!active?.isConnected || preview) return;
    if (market==='us'||grouped(active)) {paint(last,false,false);return;}
    const approved=approvalKeywords();
    for(const row of active.querySelectorAll('#krPopularRows > li')){
      const parts=rowParts.get(row);if(!parts)continue;
      setNews(parts,market==='us'?usKeywords(parts.issue.dataset.usPopularKeywordSymbol):(approved.get(parts.issue.dataset.krPopularKeywordStock)||[]));
      if(grouped(active))updateDetail(parts);
    }
  }
  function stripUsAdr(value){
    return String(value||'').replace(/\s*\(\s*ADR\s*\)\s*$/i,'').replace(/\s+ADR\s*$/i,'').trim();
  }
  function usNewsDisplayName(item){
    return item.kind==='market'&&item.name==='국제유가'?'유가':stripUsAdr((!item.kind||item.kind==='stock')?window.GaemiGTPTradingValueNames?.nameFor?.(item.symbol)||item.name:item.name);
  }
  // Match the news page's existing local company logo/color mark.
  // Keep it one name-line tall; never download an image or request a quote.
  function updateUsTicker(node,value,preferredMark,kind='stock'){
    const mark=preferredMark||window.GaemiGTPTickerMarks?.stock?.(value);
    const ticker=mark?.label||String(value||'').trim();
    node.hidden=!ticker;
    node.title=ticker;node.setAttribute('aria-label',ticker);
    const identity=[kind,ticker,mark?.color].join('|');
    if(node.dataset.tickerIdentity===identity)return;
    node.dataset.tickerIdentity=identity;node.dataset.ticker=ticker;
    node.replaceChildren();
    const logo=kind==='stock'?window.GaemiGTPStockMarks?.[ticker]:null;
    const hasLogo=Boolean(logo&&typeof logo.path==='string');
    node.classList.toggle('kr-popular__ticker--logo',hasLogo);
    if(hasLogo){
      const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
      svg.setAttribute('viewBox',logo.viewBox||'0 0 24 24');
      const path=document.createElementNS('http://www.w3.org/2000/svg','path');
      path.setAttribute('d',logo.path);path.setAttribute('fill','#'+logo.color);
      svg.append(path);node.append(svg);
      node.style.removeProperty('background-color');node.style.removeProperty('font-size');
    }else{
      node.textContent=ticker;
      node.style.backgroundColor=mark?.color||'#475569';
      node.style.fontSize=ticker.length<=3?'11px':Math.max(6,Math.min(10,24/ticker.length+2))+'px';
    }
  }
  function articleAgeText(value,now=Date.now()){
    const at=Date.parse(value);
    if(!Number.isFinite(at)||at>now)return '';
    const minutes=Math.floor((now-at)/60000);
    if(minutes===0)return '방금';
    if(minutes<60)return minutes+'분전';
    const hours=Math.floor(minutes/60);
    return hours<24?hours+'시간전':Math.floor(hours/24)+'일전';
  }
  function updateArticleAge(node){
    const age=articleAgeText(node.dataset.usNewsPublishedAt);
    setText(node,age);node.hidden=!age;
  }
  function refreshUsArticleAges(){
    if(folded||!active?.isConnected||!visible(active)||!active.classList.contains('kr-popular--us-popular-rank'))return;
    active.querySelectorAll('[data-us-news-published-at]').forEach(updateArticleAge);
    fitCompactText(active);
  }
  // Fit only the text which has a real one-line overflow. Keep the original
  // quote and timestamp columns and the original line heights untouched.
  function fitCompactText(host){
    if(!host?.classList.contains('kr-popular--us-popular-rank')||host.classList.contains('is-folded'))return;
    const fit=(node,property,min)=>{
      if(!node||node.hidden||!node.textContent||node.clientWidth<=0)return;
      node.style.removeProperty(property);
      const width=node.clientWidth,required=node.scrollWidth;
      const base=parseFloat(window.getComputedStyle(node).fontSize);
      if(width<=0||required<=width+1||!Number.isFinite(base)||base<=min)return;
      let size=Math.max(min,Math.floor(base*width/required*10)/10);
      node.style.setProperty(property,size+'px');
      // Browser font/letter spacing and pixel rounding can still leave a
      // small overflow after proportional fitting. Confirm the actual width.
      for(let i=0;i<12&&node.scrollWidth>node.clientWidth+1&&size>min;i++){
        size=Math.max(min,Math.round((size-.25)*100)/100);
        node.style.setProperty(property,size+'px');
      }
    };
    for(const row of host.querySelectorAll('#krPopularRows > .market-stock-row')){
      fit(row.querySelector('.market-stock-name'),'--popular-name-fit',11);
      fit(row.querySelector('.kr-popular__related-news .kr-popular__issue'),'--popular-article-fit',10);
    }
  }
  // Fill the remaining visible right-sidebar height with spacing, never with
  // larger text or extra stories. Long headlines keep their own two-line height.
  function fitUsNewsSpacing(host){
    const list=host?.querySelector('.kr-popular__rows');
    if(!list)return;
    const clear=()=>list.style.removeProperty('--us-news-fill-height');
    // Actual popularity rows always use their natural spacing. The legacy
    // news-only cards may still fill the right sidebar when used separately.
    if(host.classList.contains('kr-popular--us-popular-rank')){clear();fitCompactText(host);return;}
    const panel=host.closest('#rightPanelContent');
    if(!grouped(host)||!panel||host.classList.contains('kr-popular--us-news-expanded')||!host.classList.contains('kr-popular--us-news')||list.hidden||list.children.length<2){clear();return;}
    const card=host.closest('[data-central-widget-id="kr-popular"]')||host;
    const pr=panel.getBoundingClientRect(),lr=list.getBoundingClientRect(),cr=card.getBoundingClientRect();
    if(pr.height<200||lr.width<=0||lr.top<pr.top-2||lr.top>=pr.bottom){clear();return;}
    // Reserve actual widget/footer space after the list and any cards below it.
    const siblings=Array.from(card.parentElement?.children||[]).map(n=>n.getBoundingClientRect()).filter(r=>r.width>0&&r.height>0);
    const tail=Math.max(0,Math.max(cr.bottom,...siblings.map(r=>r.bottom))-lr.bottom);
    const available=Math.max(0,Math.floor(Math.min(pr.bottom,window.innerHeight||pr.bottom)-lr.top-tail-24));
    const value=available+'px';
    if(list.style.getPropertyValue('--us-news-fill-height')!==value)list.style.setProperty('--us-news-fill-height',value);
  }
  function paintUsNews(host,data,collapsed,animatePage,snapshot) {
    const out=host.querySelector('.kr-popular__rows'),message=host.querySelector('.kr-popular__message');
    host.classList.add('kr-popular--us-news');
    host.classList.toggle('kr-popular--typography',true);
    host.querySelector('[data-kr-popular-title]').textContent=data?.mode==='company_news'?'미국 주요 종목 뉴스':'최신 뉴스';
    host.querySelectorAll('[data-kr-popular-market]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.krPopularMarket==='us')));
    const all=['latest_news','company_news'].includes(data?.mode)&&Array.isArray(data.items)?data.items:[];
    if(!snapshot){groupPages=all.length?[0]:[];groupIndex=0;}
    const expandable=!snapshot&&all.length>US_NEWS_PAGE_SIZE;
    const expanded=expandable&&more;
    host.classList.toggle('kr-popular--us-news-expanded',expanded);
    const rows=all.slice(0,expanded?20:US_NEWS_PAGE_SIZE);
    const groupHead=host.querySelector('[data-kr-popular-group-head]');
    if(groupHead){groupHead.hidden=true;}
    const moreButton=host.querySelector('[data-kr-popular-more]');
    moreButton.hidden=collapsed||!expandable;moreButton.textContent=expanded?'접기':'더보기';moreButton.setAttribute('aria-expanded',String(expanded));
    if(out.dataset.popularMarket!=='us-news')out.replaceChildren();
    out.dataset.popularMarket='us-news';
    const old=new Map(Array.from(out.children).map(r=>[r.dataset.popularStock,r]));
    const ordered=[];
    for(const [i,item] of rows.entries()){
      let row=old.get(item.id),parts=row&&rowParts.get(row);
      if(!parts){
        row=document.createElement('li');row.className='market-stock-row kr-popular__row';
        const content=document.createElement('div');content.className='market-stock-content market-stock-oneline';
        const headline=document.createElement('span');headline.className='kr-popular__headline';
        const left=document.createElement('span');left.className='kr-popular__left-group';
        const nameGroup=document.createElement('span');nameGroup.className='kr-popular__name-group';
        const ticker=label('kr-popular__ticker','');const name=label('market-stock-name','');nameGroup.append(ticker,name);
        const category=label('kr-popular__news-category','');left.append(category,nameGroup);
        const taxonomy=document.createElement('span');taxonomy.className='kr-popular__taxonomy';
        const taxonomySector=label('kr-popular__taxonomy-sector',''),taxonomyThemes=label('kr-popular__taxonomy-themes','');taxonomy.append(taxonomySector,taxonomyThemes);
        const issue=label('market-stock-issue kr-popular__issue','');
        const age=label('kr-popular__article-age','');
        const firstLine=document.createElement('div');firstLine.className='kr-popular__first-line';
        const viewport=document.createElement('span');viewport.className='kr-popular__article-viewport';
        const track=document.createElement('span');track.className='kr-popular__article-track';track.append(issue,taxonomy);viewport.append(track);
        firstLine.append(age,left,viewport);
        headline.append(firstLine);content.append(headline);row.append(content);
        parts={ticker,name,category,age,issue,taxonomy,taxonomySector,taxonomyThemes};rowParts.set(row,parts);
      }
      row.dataset.popularStock=item.id;
      updateUsTicker(parts.ticker,item.symbol,item.mark,item.kind||'stock');
      row.classList.toggle('kr-popular__hero',i===0);
      const displayName=usNewsDisplayName(item);
      row.style.setProperty('--popular-stock-units',stockUnits(displayName));
      setText(parts.name,displayName);parts.name.title=stripUsAdr(item.name);
      parts.age.dataset.usNewsPublishedAt=String(item.published_at||'');
      const published=Date.parse(item.published_at);
      parts.age.title=Number.isFinite(published)?new Date(published).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'}):'';
      updateArticleAge(parts.age);
      setText(parts.category,item.category||'');parts.category.hidden=!parts.category.textContent;
      const projected=Array.isArray(item.sectorLabels)?item.sectorLabels:null;
      setText(parts.taxonomySector,projected?'':(item.relatedSectors||[item.sector]).filter(Boolean).join(' · '));parts.taxonomySector.hidden=!parts.taxonomySector.textContent;
      setText(parts.taxonomyThemes,(projected||item.industries||item.themes||[]).join(' · '));parts.taxonomyThemes.hidden=!parts.taxonomyThemes.textContent;
      parts.taxonomy.title=[parts.taxonomySector.textContent,parts.taxonomyThemes.textContent].filter(Boolean).join(' · ');
      parts.taxonomy.hidden=!parts.taxonomy.title;
      setText(parts.issue,item.title||item.keyword);parts.issue.title=item.title||item.keyword;parts.issue.hidden=false;
      ordered.push(row);
    }
    const keep=new Set(ordered);for(const node of Array.from(out.children))if(!keep.has(node))node.remove();
    for(const [i,row] of ordered.entries())if(out.children[i]!==row)out.insertBefore(row,out.children[i]||null);
    if(animatePage&&!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)ordered.forEach((row,i)=>row.animate?.([{opacity:0,transform:'translateY(30px)'},{opacity:1,transform:'translateY(0)'}],{duration:650,delay:70*i,easing:'cubic-bezier(.2,.75,.25,1)'}));
    message.textContent=rows.length?'':data?.mode==='latest_news'?'최근 뉴스 없음':'뉴스 준비 중…';
    message.hidden=collapsed||!message.textContent;
    if(!snapshot&&!collapsed)fitUsNewsSpacing(host);
  }
  // Display-only short names for actual issuers in the existing rank feed.
  // The full source name remains in the tooltip and the ticker never changes.
  const popularNameAliases=Object.freeze({WNW:'메이우',CDTG:'CDT',JEM:'707케이맨',COPR:'아이다호코퍼',CPOP:'팝컬처',APVO:'앱티보',MU:'마이크론',GOOG:'알파벳',GOOGL:'알파벳'});
  function popularShortName(item){
    const symbol=String(item.symbol||'').toUpperCase(),original=stripUsAdr(item.name);
    // Retain the verified ETF ticker label, not a truncated fund title.
    if(item.display_name===symbol||/\bETF\s*$/i.test(original))return symbol;
    const shared=window.GaemiGTPTradingValueNames?.nameFor?.(symbol);
    if(shared)return shared;
    if(Object.hasOwn(popularNameAliases,symbol))return popularNameAliases[symbol];
    const name=stripUsAdr(item.display_name||original);
    return name.replace(/\s+(?:주식회사|유한회사|인코퍼레이티드|리미티드|Inc\.?|Ltd\.?|Corp\.?)$/i,'').trim()||name;
  }
  // Domestic ranking uses the same compact presentation as overseas. Match
  // Korean articles by the registered ticker; when a historic row has no
  // ticker, only an exact approved Korean issuer name may be used.
  function attachKrPopularStockNews(data){
    if(!Array.isArray(data?.items))return data;
    const shared=window.GaemiGTPNewsData?.attachPopularStockNews?.(data)||data;
    const names=new Map(),now=Date.now();
    for(const r of (window.GaemiGTPUsMacroNews?.rows?.()||[]).slice().sort((a,b)=>Date.parse(b.published_at)-Date.parse(a.published_at))){
      const at=Date.parse(r?.published_at),title=typeof r?.title==='string'?r.title.trim():'';
      if(r?.article_format!=='kr_popular_published_summary'||!r.stock_name||!title||!Number.isFinite(at)||at>now||now-at>=86400000)continue;
      const key=exactName(r.stock_name);if(!names.has(key))names.set(key,{title,published_at:r.published_at,tickers:Array.isArray(r.tickers)?r.tickers:[]});
    }
    return {...shared,items:shared.items.map(r=>{const candidate=names.get(exactName(r.name));const match=candidate&&(!r.symbol||!candidate.tickers.length||candidate.tickers.includes(r.symbol));return {...r,related_article:r.related_article||(match?{title:candidate.title,published_at:candidate.published_at}:null)};})};
  }
  function paintUsPopular(host,data,collapsed,animatePage,snapshot,error=false,selected='us'){
    const out=host.querySelector('.kr-popular__rows'),message=host.querySelector('.kr-popular__message');
    host.classList.add('kr-popular--us-news','kr-popular--typography','kr-popular--us-popular-rank');
    host.classList.remove('kr-popular--us-news-expanded');
    const heading=host.querySelector('[data-kr-popular-title]');
    heading.textContent='인기종목';
    const observed=Date.parse(data?.rank_as_of);
    heading.title=Number.isFinite(observed)?(data.stale?'마지막 확인 순위 · ':'')+new Date(observed).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'}):'';
    host.querySelectorAll('[data-kr-popular-market]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.krPopularMarket===selected)));
    const source=snapshot?data:selected==='kr'?attachKrPopularStockNews(data):(window.GaemiGTPNewsData?.attachPopularStockNews?.(data)||data);
    const used=new Set();
    const all=(Array.isArray(source?.items)?source.items:[]).filter(r=>Number.isInteger(r?.rank)&&r.rank>=1&&r.rank<=20&&typeof r.name==='string'&&r.name.trim()&&(selected==='kr'||(typeof r.symbol==='string'&&r.symbol))&&!used.has(r.rank)&&used.add(r.rank)).sort((a,b)=>a.rank-b.rank);
    const preferredPage=snapshot?Math.min(1,Math.max(0,Number(snapshot.page)||0)):usPage;
    const page=selected==='kr'&&preferredPage===1&&!all.some(r=>r.rank>US_NEWS_PAGE_SIZE)?0:preferredPage;
    const rows=all.filter(r=>r.rank>page*US_NEWS_PAGE_SIZE&&r.rank<=(page+1)*US_NEWS_PAGE_SIZE);
    host.querySelector('[data-kr-popular-group-head]').hidden=true;
    const moreButton=host.querySelector('[data-kr-popular-more]');moreButton.hidden=true;
    const mode=selected+'-popular';
    if(out.dataset.popularMarket!==mode)out.replaceChildren();
    out.dataset.popularMarket=mode;out.dataset.popularPage=String(page+1);
    const old=new Map(Array.from(out.children).map(row=>[row.dataset.popularStock,row]));
    const ordered=[];
    for(const item of rows){
      const identity=item.symbol||exactName(item.name);
      let row=old.get(identity),parts=row&&rowParts.get(row);
      if(!parts){
        row=document.createElement('li');row.className='market-stock-row kr-popular__row';
        const content=document.createElement('div');content.className='market-stock-content market-stock-oneline';
        const headline=elSpan('kr-popular__headline'),line=document.createElement('div');line.className='kr-popular__first-line';
        const left=elSpan('kr-popular__left-group'),nameGroup=elSpan('kr-popular__name-group');
        const rank=label('kr-popular__news-category kr-popular__rank-label',''),ticker=label('kr-popular__ticker',''),name=label('market-stock-name',''),rate=label('kr-popular__rate','');
        nameGroup.append(ticker,name);left.append(rank,nameGroup,rate);
        const taxonomy=elSpan('kr-popular__taxonomy'),taxonomyThemes=label('kr-popular__taxonomy-themes','');
        taxonomy.append(taxonomyThemes);
        const issue=label('market-stock-issue kr-popular__issue',''),age=label('kr-popular__article-age','');
        const viewport=elSpan('kr-popular__article-viewport'),track=elSpan('kr-popular__article-track');
        issue.tabIndex=0;
        const newsLine=elSpan('kr-popular__related-news');newsLine.append(issue,age);
        track.append(taxonomy);viewport.append(track);
        line.append(left,viewport);headline.append(line,newsLine);content.append(headline);row.append(content);
        parts={rank,ticker,name,rate,taxonomy,taxonomyThemes,issue,age,newsLine};rowParts.set(row,parts);
      }
      row.dataset.popularStock=identity;row.dataset.popularRank=String(item.rank);
      row.classList.toggle('kr-popular__hero',item.rank===rows[0]?.rank);
      setText(parts.rank,item.rank+'위');
      updateUsTicker(parts.ticker,item.symbol||'');
      const name=selected==='kr'?String(item.name).trim():popularShortName(item);
      setText(parts.name,name);parts.name.title=item.name;
      const rate=item.change_pct,displayed=missing(rate)?'—':(rate>0?'+':'')+rate.toFixed(2)+'%';
      setText(parts.rate,displayed);parts.rate.dataset.direction=missing(rate)?'none':rate>0?'up':rate<0?'down':'flat';
      row.dataset.popularRate=displayed;
      const original=Array.isArray(item.themes)?[...new Set(item.themes.filter(x=>typeof x==='string'&&x.trim()).map(x=>x.trim()))]:[];
      const projected=Array.isArray(item.sector_labels);
      const sectors=projected?item.sector_labels:(window.GaemiGTPIndustryDisplayNames?.labelsForStock?.(item.symbol,original)||original);
      const known=[...new Set(sectors.filter(x=>typeof x==='string'&&x.trim()))];
      // The compact rank shows the primary sector; all verified memberships
      // remain available in the same sector field and in the tooltip/search.
      const industries=selected==='kr'||projected?(known[0]||''):known.join(' · ');
      setText(parts.taxonomyThemes,industries);
      parts.taxonomyThemes.hidden=!industries;parts.taxonomy.hidden=!industries;
      parts.taxonomy.title=known.join(' · ')||original.join(' · ');
      const article=item.related_article;
      setText(parts.issue,article?.title||'');parts.issue.title=parts.issue.textContent;parts.issue.hidden=!parts.issue.textContent;parts.newsLine.hidden=!parts.issue.textContent;
      parts.age.dataset.usNewsPublishedAt=String(article?.published_at||'');
      const at=Date.parse(article?.published_at);parts.age.title=Number.isFinite(at)?new Date(at).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'}):'';
      updateArticleAge(parts.age);
      ordered.push(row);
    }
    const keep=new Set(ordered);for(const node of Array.from(out.children))if(!keep.has(node))node.remove();
    for(const [i,row] of ordered.entries())if(out.children[i]!==row)out.insertBefore(row,out.children[i]||null);
    if(animatePage&&!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)ordered.forEach((row,i)=>row.animate?.([{opacity:0,transform:'translateY(30px)'},{opacity:1,transform:'translateY(0)'}],{duration:650,delay:35*(ordered.length-1-i),easing:'cubic-bezier(.2,.75,.25,1)'}));
    message.textContent=preview&&selected==='kr'?'예시 데이터':rows.length?'':error?'순위 데이터 없음':'순위 불러오는 중…';message.hidden=collapsed||!message.textContent;
    if(!snapshot&&!collapsed)fitUsNewsSpacing(host);
  }
  const elSpan=cls=>label(cls,'');
  function currentIndustryDirection(){return window.GaemiGTPRisingSectorWidget?.currentDirection?.()||null;}
  function applyUsPage(direction,animate=true){
    if(!active?.isConnected||folded||!visible(active)||!grouped(active)||!['up','down'].includes(direction))return false;
    const next=direction==='down'?1:0;
    if(next===usPage)return true;
    usPage=next;paint(last,false,false,animate);return true;
  }
  function paint(data, error, animateUpdates = true, animatePage = false, snapshot = null) {
    const host=snapshot?.host || active, selected=snapshot?.market || market, collapsed=snapshot ? false : folded;
    if (!host?.isConnected) return;
    if(selected==='us'){if(snapshot&&['latest_news','company_news'].includes(data?.mode)){host.classList.remove('kr-popular--us-popular-rank');paintUsNews(host,data,collapsed,animatePage,snapshot);}else paintUsPopular(host,data,collapsed,animatePage,snapshot,error,selected);return;}
    if(!snapshot&&grouped(host)){paintUsPopular(host,data,collapsed,animatePage,snapshot,error,selected);return;}
    host.classList.remove('kr-popular--us-news','kr-popular--us-news-expanded','kr-popular--us-popular-rank');
    host.querySelector('.kr-popular__rows')?.style.removeProperty('--us-news-fill-height');
    const out = host.querySelector('.kr-popular__rows');
    if (!out) return;
    const message = host.querySelector('.kr-popular__message');
    host.querySelector('[data-kr-popular-title]').textContent = '인기순위 ' + markets[selected].label;
    host.querySelectorAll('[data-kr-popular-market]').forEach(button => {
      button.setAttribute('aria-pressed', String(button.dataset.krPopularMarket === selected));
    });
    // Both broadcast markets: preserve the original popularity ranks from Kiwoom.
    const isGrouped=snapshot ? true : grouped(host);
    host.classList.toggle('kr-popular--typography',isGrouped);
    const previous = new Map();
    const sameMarket = out.dataset.popularMarket === selected;
    const animate = !isGrouped && animateUpdates && sameMarket && !collapsed && !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    const existing = new Map(sameMarket ? Array.from(out.children).map(row=>[row.dataset.popularStock,row]) : []);
    const scrollTop = out.scrollTop;
    if (animate) {
      for (const [index,node] of Array.from(out.children).entries()) {
        const y = node.getBoundingClientRect?.().top;
        if (node.dataset.popularStock && Number.isFinite(y)) previous.set(node.dataset.popularStock, {y,index});
      }
    }
    if (!sameMarket) out.replaceChildren();
    out.dataset.popularMarket = selected;
    const used = new Set();
    const allRows = (Array.isArray(data?.items) ? data.items : []).filter(
      r => r && Number.isInteger(r.rank) && r.rank >= 1 && r.rank <= 20 &&
        typeof r.name === 'string' && r.name && !used.has(r.rank) && used.add(r.rank)
    ).sort((a, b) => a.rank - b.rank);
    const pages=[...new Set(allRows.map(row=>Math.floor((row.rank-1)/GROUP_SIZE)))];
    let page=snapshot?.page??groupIndex;if(!pages.includes(page))page=pages[0]??0;
    if(!snapshot){groupPages=pages;groupIndex=page;}
    const first=page*GROUP_SIZE+1,lastRank=first+GROUP_SIZE-1;
    const rows=isGrouped?allRows.filter(r=>r.rank>=first&&r.rank<=lastRank):allRows.slice(0, more ? 20 : 10);
    const groupHead=host.querySelector('[data-kr-popular-group-head]');
    if(groupHead){
      groupHead.hidden=!isGrouped||collapsed||!rows.length;
      setText(groupHead.querySelector('.kr-popular__group-label'),'인기 종목');
      groupHead.querySelector('[data-kr-popular-group-news-label]').hidden=true;
      setText(groupHead.querySelector('[data-kr-popular-start]'),String(first));
      setText(groupHead.querySelector('[data-kr-popular-end]'),'~ '+lastRank+'위');
    }
    const moreButton = host.querySelector('[data-kr-popular-more]');
    if (moreButton) {
      moreButton.hidden = isGrouped || collapsed || allRows.length <= 10;
      moreButton.textContent = more ? '접기' : '더보기';
      moreButton.setAttribute('aria-expanded',String(more));
    }
    const approved = approvalKeywords(selected);
    const ordered = [];
    for (const item of rows) {
      const identity = selected === 'us' ? (item.symbol || item.name) : item.name;
      const displayName = selected === 'us' ? (item.display_name || window.GaemiGTPTradingValueNames?.nameFor?.(item.symbol) || item.name) : item.name;
      let row = existing.get(identity), parts = row && rowParts.get(row);
      if (!parts) {
        row = document.createElement('li');
        row.className = 'market-stock-row kr-popular__row';
        const name = label('market-stock-name','');
        const change = label('kr-popular__rate','');
        const content = document.createElement('div');
        content.className = 'market-stock-content market-stock-oneline';
        const quote = document.createElement('span');
        quote.className = 'kr-popular__quote kr-popular__quote--rate';
        quote.append(change);
        const headline = document.createElement('span');
        headline.className = 'kr-popular__headline';
        headline.append(name,quote);
        const issue = label('market-stock-issue kr-popular__issue','');
        const rank = label('market-stock-rank','');
        content.append(headline);
        row.append(rank,content,issue);
        parts = {name,change,quote,headline,issue,rank,sector:null,nameGroup:null};
        rowParts.set(row,parts);
      }
      row.dataset.popularStock = identity;
      const {name,change,quote,headline,issue,rank} = parts;
      setText(name,displayName);
      name.title = item.name;
      row.classList.toggle('kr-popular__hero',isGrouped&&item.rank===rows[0]?.rank);
      if(isGrouped){row.style.setProperty('--popular-stock-units',stockUnits(displayName));row.style.setProperty('--popular-rank-digits',String(String(item.rank).length));}
      const rate = item.change_pct;
      const displayed = missing(rate) ? '—' : (rate > 0 ? '+' : '') + rate.toFixed(2) + '%';
      row.dataset.popularRate = displayed;
      if(isGrouped)row.style.setProperty('--rank-rate-units',String(Math.max(3.5,[...displayed].reduce((n,ch)=>n+(ch==='%'?.9:ch==='.'?.3:.62),0))));
      setText(change,displayed);
      change.dataset.direction = missing(rate) ? 'none' : rate > 0 ? 'up' : rate < 0 ? 'down' : 'flat';
      const sectorName = !isGrouped && typeof item.sector === 'string' ? item.sector.trim() : '';
      if (sectorName) {
        if (!parts.sector) {
          parts.sector = label('kr-popular__sector','');
          // Insert only if the underlying classification is newly available.
          if(parts.rightGroup)parts.nameGroup.append(parts.sector);
          else if (typeof headline.insertBefore === 'function') headline.insertBefore(parts.sector,quote);
          else { headline.replaceChildren(); headline.append(name,parts.sector,quote); }
        }
        setText(parts.sector,sectorName);
        parts.sector.title = sectorName;
        parts.sector.dataset.direction = change.dataset.direction;
        headline.className = 'kr-popular__headline kr-popular__headline--sector';
      } else {
        if (parts.sector) { parts.sector.remove(); parts.sector = null; }
        headline.className = 'kr-popular__headline';
      }
      if(isGrouped){
        if(!parts.nameGroup){
          parts.nameGroup=document.createElement('span');parts.nameGroup.className='kr-popular__name-group';
          parts.leftGroup=document.createElement('span');parts.leftGroup.className='kr-popular__left-group';
          parts.rightGroup=document.createElement('span');parts.rightGroup.className='kr-popular__right-group';
          parts.nameGroup.append(rank,name);parts.leftGroup.append(parts.nameGroup);
          parts.rightGroup.append(quote);if(parts.sector)parts.nameGroup.append(parts.sector);
          parts.taxonomy=document.createElement('span');
          parts.taxonomy.className='kr-popular__taxonomy';
          parts.taxonomySector=label('kr-popular__taxonomy-sector','');
          parts.taxonomyThemes=label('kr-popular__taxonomy-themes','');
          parts.taxonomy.append(parts.taxonomySector,parts.taxonomyThemes);
          parts.issue2=label('market-stock-issue kr-popular__issue kr-popular__issue-secondary','');
          headline.replaceChildren(parts.leftGroup,parts.rightGroup,parts.taxonomy,issue,parts.issue2);
        }
      }else if(parts.nameGroup){
        row.insertBefore(rank,row.firstChild);
        headline.replaceChildren(name,...(parts.sector?[parts.sector]:[]),quote);
        row.append(issue);parts.issue2=null;parts.nameGroup=parts.leftGroup=parts.rightGroup=parts.taxonomy=parts.taxonomySector=parts.taxonomyThemes=null;
      }
      let issueTexts = preview && selected === 'kr' && item.rank === 1 ? ['예시 · 반도체 설비 투자 확대와 차세대 메모리 생산 계획 발표, 주요 협력사 공급 일정과 신규 생산라인 가동 시점도 함께 공개'] : (approved.get(exactName(item.name)) || []);
      if (!preview && selected === 'us') {
        issue.dataset.usPopularKeywordSymbol = item.symbol || '';
        issueTexts = usKeywords(item.symbol);
      } else {
        issue.dataset.krPopularKeywordStock = exactName(item.name);
      }
      setNews(parts,issueTexts);
      if(isGrouped){
        const sector=typeof item.sector==='string'?item.sector.trim():'';
        const themes=Array.isArray(item.themes)?[...new Set(item.themes.filter(t=>typeof t==='string'&&t.trim()).map(t=>t.trim()))]:[];
        setText(parts.taxonomySector,sector);
        setText(parts.taxonomyThemes,themes.join(' · '));
        parts.taxonomySector.hidden=!sector;
        parts.taxonomyThemes.hidden=!themes.length;
        parts.taxonomy.title=[sector,...themes].filter(Boolean).join(' · ');
        updateDetail(parts,snapshot?.detailPhase);
      }
      const displayedRank = item.rank;
      setText(rank,isGrouped?String(displayedRank):String(displayedRank).padStart(2,'0'));
      ordered.push(row);
    }
    // Do not clear and rebuild the visible list on every quote refresh.
    // Preserve existing elements and move only nodes whose sorted position changed.
    const keep = new Set(ordered);
    for (const old of Array.from(out.children)) {
      if (!keep.has(old)) {
        if (typeof old.remove === 'function') old.remove();
        else if (typeof out.removeChild === 'function') out.removeChild(old);
      }
    }
    for(const [index,row] of ordered.entries()) {
      if(out.children[index]===row) continue;
      if(out.children[index] && typeof out.insertBefore==='function') out.insertBefore(row,out.children[index]);
      else out.append(row);
    }
    if(!snapshot&&isGrouped&&ordered.length&&!detailTimer&&!collapsed&&visible(host))startDetailCycle();
    if (animate && Number.isFinite(scrollTop)) out.scrollTop = scrollTop;
    if(isGrouped&&animatePage&&!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches){
      ordered.forEach((row,i)=>row.animate?.([{opacity:0,transform:'translateY(30px)'},{opacity:1,transform:'translateY(0)'}],{duration:650,delay:70*i,easing:'cubic-bezier(.2,.75,.25,1)'}));
    }
    if (previous.size) {
      const moves=[], entrants=[];
      for(const [index,row] of ordered.entries()) {
        if(typeof row.animate!=='function') continue;
        const old=previous.get(row.dataset.popularStock);
        if(!old) { entrants.push({row,index}); continue; }
        const delta=old.y-row.getBoundingClientRect().top;
        if(old.index!==index && Math.abs(delta)>1) moves.push({row,index,old,delta});
      }
      // Show a single actual popularity move (largest rank jump), or a new entrant.
      const rankedMoves=moves.sort((a,b)=>Math.abs(b.old.index-b.index)-Math.abs(a.old.index-a.index)||a.index-b.index);
      const focus=!entrants.length ? rankedMoves[0] : null;
      const neutral={backgroundColor:'transparent',boxShadow:'inset 0 0 0 transparent',zIndex:0};
      const accent=up=>({backgroundColor:up?'#50432b':'#2e3955',boxShadow:'inset 4px 0 0 '+(up?'#cbb067':'#7F9CD6'),zIndex:5});
      if(focus) {
        const flash=accent(focus.index<focus.old.index);
        focus.row.animate([
          {transform:`translateY(${focus.delta}px)`,...flash,offset:0},
          {transform:`translateY(${focus.delta}px)`,...flash,offset:.14},
          {transform:'translateY(0)',...flash,offset:.74},
          {transform:'translateY(0)',...neutral,offset:1}
        ],{duration:1900,easing:'ease-in-out'});
      } else if(entrants.length) {
        const row=entrants[0].row,flash=accent(true);
        row.animate([{opacity:0,transform:'translateX(28px)',...flash},
          {opacity:1,transform:'translateX(0)',...flash,offset:.7},{opacity:1,transform:'translateX(0)',...neutral}],
          {duration:1600,easing:'ease-out'});
      }
    }
    let notice = '';
    if (preview) notice = '예시 데이터';
    else if (!rows.length) notice = error ? '데이터 없음' : '불러오는 중…';
    message.textContent = notice;
    message.hidden = !notice || host.classList.contains('is-folded');
  }
  async function load(myGeneration, signal) {
    if (myGeneration !== generation || signal.aborted || folded || !visible(active)) return;
    const request = new AbortController();
    const cancel = () => request.abort();
    signal.addEventListener('abort', cancel, { once: true });
    const deadline = setTimeout(cancel, 8_000);
    try {
      const selected = markets[market];
      const url = preview && market==='kr' ? '/widgets/kr-popular/' + selected.sample : selected.endpoint;
      const res = await fetch(url, { signal: request.signal, cache: 'no-store' });
      const json = res.ok ? await res.json() : null;
      if (!json?.ok || ((!preview||market==='us') && json.market !== market) || !Array.isArray(json.items) || !json.items.length) throw Error('unavailable');
      if (myGeneration !== generation || signal.aborted || request.signal.aborted) return;
      last = json;
      if(market==='us'||grouped(active)){const direction=currentIndustryDirection();if(direction)usPage=direction==='down'?1:0;}
      paint(last, json.stale === true);
      if (!preview && market==='kr') void window.GaemiGTPUsMacroNews?.load?.();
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
    if (moreButton) moreButton.hidden = market==='us' || grouped(widget) || folded || !Array.isArray(last?.items) || last.items.length <= 10;
    const groupHead=widget.querySelector('[data-kr-popular-group-head]');if(groupHead)groupHead.hidden=true;
  }
  function initializeMarkup(host) {
    host.className = 'gtv kr-popular';
    host.innerHTML = '<div class="gtv-head" data-widget-drag-handle="kr-popular">' +
      '<span class="gtv-head__title" data-kr-popular-title>인기순위 국내</span>' +
      '<div class="kr-popular__market-control" data-kr-popular-market-control>' +
      '<button type="button" class="gtv-head__button gnw-settings-toggle" data-kr-popular-market-toggle aria-label="국내·해외 선택" title="국내·해외 선택" aria-expanded="false" aria-controls="krPopularMarketMenu"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="5" cy="12" r="1.8"></circle><circle cx="12" cy="12" r="1.8"></circle><circle cx="19" cy="12" r="1.8"></circle></svg></button>' +
      '<div id="krPopularMarketMenu" class="gnw-broadcast-menu kr-popular__market-menu" data-kr-popular-market-menu role="group" aria-label="조회 시장 선택" hidden>' +
      '<button type="button" data-kr-popular-market="kr" aria-pressed="true">국내</button>' +
      '<button type="button" data-kr-popular-market="us" aria-pressed="false">해외</button></div></div>' +
      '<button type="button" class="gtv-head__button" data-kr-popular-toggle aria-expanded="true" aria-controls="krPopularRows" aria-label="개미인기종목 접기" title="접기"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6"></path></svg></button>' +
      '<button type="button" class="gtv-head__button" data-kr-popular-close aria-label="개미인기종목 위젯 닫기" title="닫기"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18 6 6 18"></path><path d="m6 6 12 12"></path></svg></button></div>' +
      '<p class="kr-popular__message" role="status"></p>'+
      '<div class="kr-popular__group-head" data-kr-popular-group-head hidden><div class="kr-popular__group-title-line"><div class="kr-popular__group-label">인기 종목</div><span class="kr-popular__group-news-label" data-kr-popular-group-news-label hidden>뉴스</span></div><div class="kr-popular__group-rank-line"><div class="kr-popular__group-start"><span data-kr-popular-start>1</span><small>위</small></div><div class="kr-popular__group-end" data-kr-popular-end>~ 4위</div></div></div>'+
      '<ol id="krPopularRows" class="kr-popular__rows"></ol>' +
      '<button class="kr-popular__more" type="button" data-kr-popular-more aria-expanded="false" aria-controls="krPopularRows" hidden>더보기</button>';
  }
  // Offscreen recording-only rendering: no listeners, timers, or network requests.
  function renderSnapshot(host,data,selected,page=0,detailPhase='taxonomy',pageSize=GROUP_SIZE){
    if(!host?.isConnected||!markets[selected]||!Array.isArray(data?.items))return false;
    if(!host.querySelector('.kr-popular__rows'))initializeMarkup(host);
    paint(data,false,false,false,{host,market:selected,page,detailPhase,pageSize});
    return true;
  }
  window.GaemiGTPPopularWidgetSnapshot={render:renderSnapshot};
  function sync(force = false) {
    if(document.documentElement?.hasAttribute?.('data-recording-snapshot'))return;
    const next = document.querySelector(mountSelector);
    const nextVisible = visible(next), nextGrouped=grouped(next);
    if (force !== true && next === active && mountVisible === nextVisible && mountGrouped===nextGrouped) {fitUsNewsSpacing(next);return;}
    if(next!==active||mountGrouped!==nextGrouped){groupIndex=0;}
    mountGrouped=nextGrouped;
    if (next !== active) {
      resize?.disconnect();
      if (next) {
        resize?.observe(next);
        const panel=next.closest('#rightPanelContent'),slot=next.closest('[data-portable-widget-slot]');
        if(panel)resize?.observe(panel);
        if(slot)resize?.observe(slot);
      }
    }
    mountVisible = nextVisible;
    generation++;
    unsubscribeRoll?.();unsubscribeRoll=null;
    unsubscribeNews?.();unsubscribeNews=null;
    clearInterval(timer);clearInterval(rollTimer);stopDetailCycle();
    timer = rollTimer = 0;
    abort?.abort();
    active = next;
    if (!active) return;
    if (!active.querySelector('.kr-popular__rows')) {
      initializeMarkup(active);
      active.querySelector('[data-kr-popular-more]').addEventListener('click',()=>{
        if (folded||market==='us'||grouped(active)) return;
        more = !more;
        paint(last,false,false);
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
        groupIndex=0;groupPages=[];usPage=0;usFallbackTicks=0;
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
    if(market==='us'||grouped(active)){
      const direction=currentIndustryDirection();if(direction)usPage=direction==='down'?1:0;
      paint(last,false,false);
      unsubscribeNews=window.GaemiGTPNewsData?.subscribe?.(()=>refreshVisibleKeywords());
      const shared=window.GaemiGTPBroadcastSideRoll;
      const tick=()=>{
        if(folded||!visible(active))return;
        refreshUsArticleAges();
        if(!grouped(active))return;
        const direction=currentIndustryDirection();
        if(direction){usFallbackTicks=0;applyUsPage(direction);}
        else if(++usFallbackTicks>=3){usFallbackTicks=0;applyUsPage(usPage===0?'down':'up');}
      };
      if(grouped(active)&&shared)unsubscribeRoll=shared.subscribe(phase=>{if(phase==='in')tick();});
      else if(grouped(active))rollTimer=setInterval(tick,10000);
    }
    abort = new AbortController();
    const current = generation;
    const signal = abort.signal;
    void load(current, signal);
    timer = setInterval(() => {
      if (visible(active)) void load(current, signal);
    }, market==='us'?120_000:60_000);
  }
  window.addEventListener('gaemi:industry-rank-direction',e=>applyUsPage(e.detail?.direction));
  document.addEventListener('click', event => {
    if (!event.target.closest?.('[data-kr-popular-market-control]')) showMarketMenu(false);
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && active?.querySelector('[data-kr-popular-market-toggle]')?.getAttribute('aria-expanded') === 'true') {
      showMarketMenu(false, true);
    }
  });
  window.addEventListener('resize',()=>fitUsNewsSpacing(active));
  document.fonts?.ready?.then(()=>fitUsNewsSpacing(active));
  window.addEventListener('gaemi:us-news-ai', refreshVisibleKeywords);
  window.addEventListener('gaemi:news-data-changed', refreshVisibleKeywords);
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
