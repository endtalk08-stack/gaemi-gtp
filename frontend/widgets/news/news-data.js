/* Shared read-only news interface. Consumers never own polling or broadcast state. */
(function () {
  'use strict';
  let readSource = () => [];
  let subscribers = 0;
  const eventNames = ['gaemi:us-news-ai', 'gaemi:news-data-changed'];

  function getItems() {
    const rows = readSource();
    // News is JSON data. Return detached records so a consumer cannot mutate
    // the original articles, nested metadata, filters, or broadcast queue.
    return JSON.parse(JSON.stringify(Array.isArray(rows) ? rows : []));
  }

  function getLatest() {
    return getItems()[0] || null;
  }

  function subscribe(listener) {
    if (typeof listener !== 'function') return () => {};
    const onChange = () => listener(getItems());
    eventNames.forEach(name => window.addEventListener(name, onChange));
    subscribers++;
    window.dispatchEvent(new CustomEvent('gaemi:news-consumers-change'));
    let closed = false;
    return () => {
      if (closed) return;
      closed = true;
      eventNames.forEach(name => window.removeEventListener(name, onChange));
      subscribers--;
      window.dispatchEvent(new CustomEvent('gaemi:news-consumers-change'));
    };
  }

  // The existing article owner supplies the current normalized snapshot.
  // A standalone archive/provider can replace it later without changing Chat.
  function registerReader(reader) {
    if (typeof reader !== 'function') return;
    readSource = reader;
    notify();
  }

  function notify() {
    window.dispatchEvent(new CustomEvent('gaemi:news-data-changed'));
  }

  // Read-only projection for the broadcast right cards and recording snapshots.
  // Map membership/caps come only from the existing verified visible heatmap.
  const rosterKey = 'gaemiGTP_us_visible_company_caps_v1';
  const maxAge = 72*60*60*1000;
  const symbolOf = value => {const s=String(value||'').trim().replace(/^\$/,'').replace(/\.(?:O|N|K)$/i,'').toUpperCase();return s==='GOOG'?'GOOGL':s==='BRK.B'||s==='BRK-B'?'BRKB':s;};
  const list = values => [...new Set((Array.isArray(values)?values:[]).filter(v=>typeof v==='string'&&v.trim()).map(v=>v.trim()))];
  let roster = null;
  try { roster=JSON.parse(localStorage.getItem(rosterKey)||'null'); } catch (_) {}
  function setUsMajorCompanyRoster(stocks,at,announce=true) {
    if (!Number.isFinite(at)||at>Date.now()||Date.now()-at>maxAge||!Array.isArray(stocks))return;
    const bySymbol=new Map();
    for(const item of stocks){
      const symbol=symbolOf(item.symbol),cap=item.market_cap_usd;
      if(!/^[A-Z][A-Z0-9.\-]{0,14}$/.test(symbol)||!Number.isFinite(cap)||cap<=0||typeof item.name!=='string'||!item.name.trim())continue;
      const row={symbol,name:item.name.trim(),sector:String(item.sector||''),cap};
      if(!bySymbol.has(symbol)||bySymbol.get(symbol).cap<cap)bySymbol.set(symbol,row);
    }
    if(bySymbol.size<20 || (roster?.at>at))return;
    const items=[...bySymbol.values()].sort((a,b)=>b.cap-a.cap||a.symbol.localeCompare(b.symbol)).slice(0,20);
    const next={at,items};
    if(JSON.stringify(next)===JSON.stringify(roster))return;
    roster=next;
    try{localStorage.setItem(rosterKey,JSON.stringify(roster));}catch(_){}
    if(announce)notify();
  }
  // The same visible approved broadcast roster, excluding CRWD/APP/LNG/IREN
  // as in market-sidebar.js. The raw map may predate the new roster cache.
  // Restrict fallback to actual named/capped rows, never a fabricated ranking.
  const visibleBoardGroups={
    '반도체':'NVDA MU SNDK AMD AVGO INTC TSM MRVL ASML LRCX AMAT SKHY',
    '정보기술':'ANT AAPL MSFT PANW ORCL CSCO PLTR',
    '커뮤니케이션':'SPCX META GOOGL',
    '경기소비재':'TSLA AMZN HD BKNG',
    '비트코인':'MSTR COIN HOOD',
    '산업재':'BE UBER CAT VRT',
    '에너지':'GEV XOM CVX',
    '금융':'JPM V BRKB MA',
    '헬스케어':'LLY GILD MRNA UNH',
    '필수소비재':'WMT COST KO PEP'
  };
  function recoverVisibleRoster(now){
    try{
      const saved=JSON.parse(localStorage.getItem('gaemiGTP_us_heatmap_last_verified_v1')||'null');
      if(!saved||saved.data?.ok!==true||!Array.isArray(saved.data.items)||!Number.isFinite(saved.savedAt)||
        now<saved.savedAt||now-saved.savedAt>maxAge||(roster?.at||0)>=saved.savedAt)return;
      const valid=saved.data.items.flatMap(r=>[...(r?.stocks||[]),...(r?.featured_stocks||[])])
        .filter(r=>typeof r?.symbol==='string'&&typeof r.name==='string'&&Number.isFinite(r.market_cap_usd)&&r.market_cap_usd>0&&Number.isFinite(r.change_pct));
      if(new Set(valid.map(r=>symbolOf(r.symbol))).size<40)return;
      const allowed=new Map(Object.entries(visibleBoardGroups).flatMap(([sector,symbols])=>symbols.split(' ').map(s=>[s,sector])));
      setUsMajorCompanyRoster(valid.filter(r=>allowed.has(symbolOf(r.symbol))).map(r=>({...r,sector:allowed.get(symbolOf(r.symbol))})),saved.savedAt,false);
    }catch(_){}
  }
  function getUsMajorCompanyNews(now=Date.now()) {
    // A recording desk on the same origin can use the last actual verified map.
    try{const saved=JSON.parse(localStorage.getItem(rosterKey)||'null');if(saved?.at>=(roster?.at||0))roster=saved;}catch(_){}
    recoverVisibleRoster(now);
    const valid=roster&&Number.isFinite(roster.at)&&now>=roster.at&&now-roster.at<=maxAge&&Array.isArray(roster.items)&&roster.items.length===20;
    const members=new Map(valid?roster.items.map(r=>[r.symbol,r]):[]);
    const rows=getItems().sort((a,b)=>Date.parse(b.published_at)-Date.parse(a.published_at));
    const seen=new Set(),items=[];
    for(const row of rows){
      const at=Date.parse(row.published_at),id=String(row.id||'');
      if(!id||seen.has(id)||!Number.isFinite(at)||at>now||now-at>=86400000)continue;
      const symbols=list(row.tickers).map(symbolOf);
      // Actual US feature articles are independent of membership; surge-only
      // alerts and KR article formats are not the requested feature analysis.
      const feature=row.source==='개미지티피'&&row.main_category==='종목'&&
        ['왜 올랐어?','왜 떨어졌어?','왜 올랐을까?','왜 하락했을까?'].includes(row.category)&&
        !/^(?:kr_|us_popular_surge)/.test(row.article_format||'')&&
        symbols.some(s=>/^[A-Z][A-Z0-9.\-]{0,14}$/.test(s));
      if(/^(?:kr_|us_popular_surge)/.test(row.article_format||''))continue;
      if(!feature && row.main_category!=='종목' && !window.GaemiGTPNewsWidget?.categoriesOf?.(row)?.includes('종목'))continue;
      const symbol=(feature?symbols.find(s=>/^[A-Z][A-Z0-9.\-]{0,14}$/.test(s)):symbols.find(s=>members.has(s)));
      if(!symbol)continue;
      const member=members.get(symbol);
      const name=String(row.stock_name||member?.name||window.GaemiGTPNewsWidget?.relatedStockName?.(symbol)||'').trim();
      const keyword=String(row.keyword||row.ai?.headline_keyword||list(row.issues)[0]||'').replace(/^#+/,'').trim();
      if(!name||!keyword)continue;
      const sectors=list(row.related_sectors),themes=list(row.related_themes);
      items.push({id,symbol,name,keyword,sector:sectors.join(' · ')||member?.sector||'',themes,published_at:row.published_at});
      seen.add(id);
    }
    return {ok:true,market:'us',mode:'company_news',roster_available:Boolean(valid),as_of:valid?new Date(roster.at).toISOString():null,items};
  }
  window.GaemiGTPNewsData = Object.freeze({ getItems, getLatest, subscribe, registerReader, notify, setUsMajorCompanyRoster, getUsMajorCompanyNews, hasSubscribers: () => subscribers > 0 });
}());
