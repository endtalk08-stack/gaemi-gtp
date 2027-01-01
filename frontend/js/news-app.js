// Frontend is served by GitHub Pages; analysis API runs on Render.
const BACKEND_URL = window.location.hostname.endsWith('github.io')
  || window.location.hostname === 'gaemigtp-main.pages.dev'
  ? 'https://gaemi-gtp.onrender.com'
  : window.location.origin;
    let activeStock = '삼성전자';
    let currentAppMode = 'gaemi';

    window.GaemiGTPAppState = {
      getActiveStock: () => activeStock,
      getCurrentAppMode: () => currentAppMode,
      setCurrentAppMode: (mode) => switchChatMode(mode),
      setActiveStock: (stock) => { activeStock = stock; }
    };


    // Keep the original workspace, input, user bubble, and history menu.
    // The retired analysis/model runtime is not loaded in the production page.
    let session = null;
    let nextId = 0;
    let loadingTimer = null;
    let stopNewsPreview = null;
    const CHAT_HISTORY_KEY = 'gaemiGTP_chat_history_v1';
    const MODE_RECENTS_KEY = 'gaemiGTP_mode_last_conversation_v1';
    function readObject(key) {
      try { return JSON.parse(localStorage.getItem(key) || '{}') || {}; }
      catch (_) { return {}; }
    }
    function switchChatMode(mode) {
      if (!['gaemi','info','pro'].includes(mode)) return false;
      currentAppMode = mode;
      window.GaemiGTPSidebarHome?.renderRecent?.();
      return true;
    }
    const newsDateFormatter = new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Asia/Seoul', month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit', hourCycle: 'h23'
    });
    function formatNewsDate(item) {
      // Preserve the existing timestamp policy: Alpaca uses AI completion,
      // never the original publication time when the completion time is absent.
      const candidates = item.ai?.alpaca
        ? [item.ai_analyzed_at]
        : [item.published_at, item.publishedAt, item.pubDate, item.date, item.sort_timestamp];
      for (const value of candidates) {
        if (value == null || value === '') continue;
        const date = new Date(value);
        if (!Number.isFinite(date.getTime())) continue;
        const parts = Object.fromEntries(newsDateFormatter.formatToParts(date).map(p => [p.type, p.value]));
        return { label: parts.month + '/' + parts.day, clock: parts.hour + ':' + parts.minute,
          iso: date.toISOString() };
      }
      // Retain the existing time-only fallback without inventing a date.
      const clock = String(item.display_time || '').match(/\b(?:[01]?\d|2[0-3]):[0-5]\d\b/);
      return clock ? {label: '', clock: clock[0], iso: ''} : null;
    }
    // The approved display groups from the existing industry map take priority
    // over the broader official classifications (e.g. semiconductors and bitcoin).
    const newsSectorGroups = [
      ['반도체','NVDA MU SNDK AMD AVGO INTC TSM MRVL ASML LRCX AMAT SKHY'],
      ['정보기술','ANT AAPL MSFT PANW CRWD ORCL CSCO PLTR'],
      ['커뮤니케이션','SPCX META GOOGL GOOG APP'],
      ['경기소비재','TSLA AMZN HD BKNG'],
      ['비트코인','MSTR COIN HOOD IREN'],
      ['산업재','BE UBER CAT VRT'],
      ['에너지','GEV LNG XOM CVX'],
      ['금융','JPM V BRKB BRK.B MA'],
      ['헬스케어','LLY GILD MRNA UNH'],
      ['필수소비재','WMT COST KO PEP']
    ];
    const newsSectorOverrides = new Map(newsSectorGroups.flatMap(([sector, symbols]) =>
      symbols.split(' ').map(symbol => [symbol, sector])));
    // Reuse the official instrument industry labels; only recognized categories
    // are converted to the heatmap's common sector names.
    const newsSectorAliases = [
      ['반도체', ['반도체','semiconductor','chip equipment']],
      ['정보기술', ['정보기술','IT하드웨어','소프트웨어','정보 기술','컴퓨터','전자장비','IT서비스','기술 하드웨어','software','hardware','information technology','it services','electronic equipment','electronic components']],
      ['커뮤니케이션', ['커뮤니케이션','인터넷플랫폼','인터넷 플랫폼','통신','미디어','엔터테인먼트','communication services','telecommunication','interactive media','internet platform','media','entertainment']],
      ['경기소비재', ['경기소비재','자동차','의류','호텔','레저','전문 소매','외식','consumer discretionary','consumer cyclical','automobile','apparel','restaurants','hotels','leisure','specialty retail']],
      ['비트코인', ['비트코인','bitcoin']],
      ['산업재', ['산업재','기계','항공우주','방산','운송','건설','전기장비','industrials','aerospace','defense','machinery','transportation','electrical equipment','construction']],
      ['에너지', ['에너지','석유','천연가스','energy','oil and gas','oil & gas']],
      ['금융', ['금융','은행','보험','증권','financial','bank','insurance','capital markets']],
      ['헬스케어', ['헬스케어','바이오','제약','의료','생명과학','healthcare','health care','biotech','pharmaceutical','medical devices','life sciences']],
      ['필수소비재', ['필수소비재','식품','음료','담배','생활용품','종합 소매','consumer staples','consumer defensive','food products','beverages','household products','tobacco']],
      ['유틸리티', ['유틸리티','공익사업','전력 유틸리티','utilities']],
      ['부동산', ['부동산','리츠','real estate','reit']],
      ['소재', ['소재','화학','금속','광업','건축자재','materials','chemicals','metals','mining','construction materials']]
    ];
    const sectorNorm = value => String(value || '').toLowerCase().replace(/[^0-9a-z가-힣]+/g,'');
    function normalizeNewsSector(value) {
      const normalized = sectorNorm(value);
      if (!normalized) return '';
      const hits = newsSectorAliases.flatMap(([sector, aliases]) => aliases
        .map(sectorNorm).filter(alias => normalized.includes(alias)).map(alias => [sector, alias.length]));
      const longest = Math.max(0, ...hits.map(hit => hit[1]));
      const winners = [...new Set(hits.filter(hit => hit[1] === longest).map(hit => hit[0]))];
      return winners.length === 1 ? winners[0] : '';
    }
    let newsSectorSnapshot = new Map();
    let newsSectorPending = null;
    let newsSectorReadAt = 0;
    function loadNewsSectorSnapshot() {
      if (newsSectorPending) return newsSectorPending;
      if (newsSectorReadAt && Date.now() - newsSectorReadAt < 300000) return Promise.resolve();
      newsSectorReadAt = Date.now();
      // Read-only existing metadata endpoint, no news/AI/quote calls.
      newsSectorPending = Promise.resolve().then(() => fetch('/stocks/us/instruments.json', {cache:'default'}))
        .then(response => response.ok ? response.json() : null)
        .then(data => {
          if (!Array.isArray(data?.items)) return;
          const next = new Map();
          for (const item of data.items) {
            const symbol = String(item?.symbol || '').toUpperCase().replace(/\.(O|K)$/,'');
            const sector = normalizeNewsSector(item?.industry);
            if (symbol && sector) next.set(symbol, sector);
          }
          newsSectorSnapshot = next;
        }).catch(() => {}).finally(() => {newsSectorPending = null;});
      return newsSectorPending;
    }
    // Not drawn in Chat since hashtags became internal (2026-12-16); kept for the planned Play caption.
    function newsMetadataTags(item, marks) {
      const clean = values => [...new Set(values.filter(v => typeof v === 'string')
        .map(v => v.trim().replace(/^#+\s*/, '').trim()).filter(Boolean))];
      const keywords = clean([item.keyword, item.ai?.headline_keyword]);
      const issues = clean(Array.isArray(item.issues) ? item.issues : []);
      const symbol = String(item.ai?.symbol || '').replace(/^\$/,'').toUpperCase();
      // One primary subject only: explicit AI symbol/asset, otherwise first
      // existing related ticker. All other related symbols remain in the data.
      const mark = marks.find(m => m.label === symbol) || marks[0] || null;
      const isMarket = mark && mark.name !== mark.label;
      const knownName = mark && (isMarket ? mark.name :
        window.GaemiGTPNewsWidget?.relatedStockName?.(mark.label) ||
        (symbol === mark.label && /[가-힣]/.test(item.ai?.name || '') ? item.ai.name : ''));
      const labels = clean([item.ai?.industry, ...(Array.isArray(item.industries) ? item.industries : [])]);
      const sector = mark && (newsSectorOverrides.get(mark.label) ||
        (!isMarket && newsSectorSnapshot.get(mark.label)) ||
        (mark.label === 'SOX' ? '반도체' : mark.label === 'BTC' ? '비트코인' : '') ||
        (marks.length === 1 ? labels.map(normalizeNewsSector).find(Boolean) : '')) || '';
      return { mark, name: knownName && knownName !== mark.label ? knownName : '',
        sector, keyword: keywords[0] || issues[0] || '',
        needsSector: Boolean(mark && !isMarket && !sector) };
    }
    // Hashtags are internal metadata (search, later the Play caption) and are not
    // drawn in Chat (owner 2026-12-16). Only the date stays, at the right end of the icon row.
    function createNewsDate(date) {
      if (!date?.label) return null;
      const time = document.createElement('time');
      time.dataset.chatNewsDate = 'true';
      time.className = 'inline-block whitespace-nowrap text-[#64748b] dark:text-[#a1a1aa]';
      // Same type as the article text (.gtp-chat-copy), set inline so the grey stays.
      Object.assign(time.style, {fontSize:'var(--gtp-type-body)', fontWeight:'var(--gtp-weight-body)',
        lineHeight:'1.65', letterSpacing:'-0.018em', marginInlineStart:'auto', flex:'0 0 auto'});
      time.textContent = date.label;
      if (date.iso) time.dateTime = date.iso;
      return time;
    }

    // FM NEWS only: reuse the saved news snapshot, existing search, marks and stock watchlist.
    // No price, AI, image or additional metadata request originates here.
    const fmNewsMode = () => window.GaemiGTPPageMode === 'news';
    const fmText = value => typeof value === 'string' ? value.trim().replace(/\s+/g,' ') : '';
    const fmLabels = values => [...new Set((Array.isArray(values) ? values : []).map(fmText).map(v=>v.replace(/^#+\s*/, '')).filter(Boolean))];
    const fmComparable = value => fmText(value).normalize('NFKC').replace(/[\s\p{P}\p{S}]+/gu,'').toLowerCase();
    const fmExtraMarkets = [
      {label:'KOSPI',name:'코스피',color:'#475569',aliases:['kospi','코스피','코스피 지수']},
      {label:'KOSDAQ',name:'코스닥',color:'#475569',aliases:['kosdaq','코스닥','코스닥 지수']},
      {label:'USDKRW',name:'원·달러 환율',color:'#16845b',aliases:['usdkrw','달러 환율','원달러','원·달러','달러원','원·달러 환율','달러/원']},
      {label:'DJI',name:'다우존스',color:'#475569',aliases:['dow','다우존스']}
    ];
    function fmMarketMark(value) {
      const key=fmComparable(value);
      if (!key) return null;
      return window.GaemiGTPTickerMarks?.market?.(value) ||
        fmExtraMarkets.find(m=>[m.label,m.name,...m.aliases].some(x=>fmComparable(x)===key)) || null;
    }
    const fmMarketKey='gaemiGTP_market_watchlist_v1';
    function fmMarketRead() {
      try { const rows=JSON.parse(localStorage.getItem(fmMarketKey)||'[]'); return Array.isArray(rows)?rows.filter(x=>x&&typeof x.symbol==='string'&&x.symbol&&typeof x.name==='string'):[]; }
      catch (_) { return []; }
    }
    const fmMarketHas = symbol => fmMarketRead().some(x=>x.symbol===symbol);
    function fmMarketPaint() {
      document.querySelectorAll('[data-chat-news-market-watch]').forEach(button=>{
        const on=fmMarketHas(button.dataset.chatNewsMarketWatch);
        button.setAttribute('aria-pressed', String(on));
        button.title=on?'관심시장 해제':'관심시장 등록';
      });
    }
    function fmMarketToggle(symbol,name) {
      if (!symbol) return;
      const rows=fmMarketRead();
      const next=rows.some(x=>x.symbol===symbol)?rows.filter(x=>x.symbol!==symbol):[{symbol,name},...rows].slice(0,50);
      try { localStorage.setItem(fmMarketKey,JSON.stringify(next)); } catch (_) {}
      fmMarketPaint();
    }
    window.GaemiGTPNewsMarketWatchlist={read:fmMarketRead,has:fmMarketHas,toggle:fmMarketToggle};
    window.addEventListener('storage',event=>{if(event.key===fmMarketKey)fmMarketPaint();});
    function fmNewsTargets(item,marks) {
      const out=[],seen=new Set();
      const add=(kind,mark,name)=>{
        if(!mark?.label||seen.has(kind+':'+mark.label))return;
        seen.add(kind+':'+mark.label);
        out.push({kind,symbol:mark.label,name:fmText(name)||mark.name||mark.label,color:mark.color});
      };
      const marketMain=fmMarketMark(item.ai?.asset);
      if(marketMain)add('market',marketMain,item.ai?.name||marketMain.name);
      const stocks=marks.filter(m=>m.name===m.label);
      for(const mark of stocks) {
        const name=stocks.length===1&&item.stock_name ? item.stock_name :
          window.GaemiGTPNewsWidget?.relatedStockName?.(mark.label) ||
          (fmComparable(item.ai?.symbol)===fmComparable(mark.label)?item.ai?.name:'') || mark.label;
        add('stock',mark,name);
      }
      if(!stocks.length&&fmText(item.stock_name))out.push({kind:'stock-name',symbol:'',name:fmText(item.stock_name),color:'#475569'});
      for(const m of Array.isArray(item.markets)?item.markets:[]) {
        const mark=fmMarketMark(m);
        if(mark)add('market',mark,mark.name);
      }
      return out;
    }
    function fmIssueOf(item) {
      const captionOf=window.GaemiGTPNewsWidget?.captionOf;
      return fmText(typeof captionOf==='function' ? captionOf(item) :
        fmLabels([item.keyword,item.ai?.headline_keyword,...(Array.isArray(item.issues)?item.issues:[])])[0]);
    }
    function fmAnalystShortIssue(item) {
      // A legacy analyst row can have a full numerical issue and a shorter,
      // separately stored keyword. Reuse the saved keyword only; no rewriting.
      if((item.display_category||item.category)!=='투자의견'||!fmText(item.keyword))return '';
      return fmIssueOf({...item,issues:[]});
    }
    function fmNewsArticle(item,body,marks) {
      const targets=fmNewsTargets(item,marks);
      const sectors=fmLabels(item.related_sectors),themes=fmLabels(item.related_themes);
      const categoryName=value=>fmText(value)==='업종'?'섹터':fmText(value)==='속보'?'외신':fmText(value);
      const main=categoryName(item.main_category),sub=categoryName(item.display_category);

      // The saved editorial headline belongs to the article, while the existing
      // issue keyword remains the shared widget/caption label. Some legacy
      // analyses store their first body sentence as title: don't repeat it.
      // Short translated wire articles keep the existing title-free layout.
      const translated = main==='외신' || item.source==='FinancialJuice' ||
        (Boolean(item.source) && item.source!=='개미지티피' && !item.ai && !item.editorial_manual);
      let issue=translated ? '' : fmIssueOf(item);
      const savedTitle=fmText(item.title);
      const isBodyCopy=Boolean(fmComparable(savedTitle) && fmComparable(body).startsWith(fmComparable(savedTitle)));
      const title=translated ? '' : savedTitle && !isBodyCopy ? savedTitle : issue;
      if (sub==='투자의견' && issue && fmComparable(title)===fmComparable(issue)) {
        const short=fmAnalystShortIssue(item);
        issue=short && fmComparable(short)!==fmComparable(title) ? short : '';
      }
      let text=body;
      const stockTargets=targets.filter(t=>t.kind==='stock');
      let intro='';
      // Company intros belong only to the existing why-moved analysis articles.
      const whyMoved = ['kr_popular_published_summary','us_popular_close'].includes(item.article_format);
      if(main==='종목'&&whyMoved&&stockTargets.length===1){
        const symbol=stockTargets[0].symbol;
        intro=fmText(item.company_profiles?.[symbol] || item.company_profiles?.['$'+symbol] ||
          window.GaemiGTPUsNewsAi?.introFor?.(symbol) || '');
      }
      if(!intro&&item.indicator_intro)intro=fmText(item.indicator_intro);
      // Reuse existing saved introductions only; don't append a duplicate already in body.
      if(intro&&!fmComparable(text).includes(fmComparable(intro))) {
        if(!/[.!?。]$/.test(intro))intro+=/(?:다|요|음|함|임)$/.test(intro)?'.':'이다.';
        text=[text,intro].filter(Boolean).join(' ');
      }
      return {title,issue,text,targets,sectors,themes,main,sub:sub!==main?sub:''};
    }
    function fmLink(label,action,className='') {
      const b=document.createElement('button');b.type='button';b.className='fm-news-link '+className;b.textContent=label;
      b.addEventListener('click',action);return b;
    }
    function fmCategoryRow(p) {
      if(!p.main&&!p.sub)return null;
      const row=document.createElement('div');row.className='fm-news-categories';
      if(p.main)row.appendChild(fmLink(p.main,()=>requestNews('뉴스',null,{record:false,all:true,category:p.main}),'fm-news-category-major'));
      if(p.sub)row.appendChild(fmLink(p.sub,()=>requestNews('뉴스',null,{record:false,all:true,category:p.sub}),'fm-news-category-minor'));
      return row;
    }
    function fmLogo(target) {
      const mark=document.createElement('span');mark.className='fm-news-symbol-mark';mark.setAttribute('aria-hidden','true');
      const logo=target.kind==='stock'&&window.GaemiGTPStockMarks?.[target.symbol];
      if(logo&&typeof logo.path==='string'){
        const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
        svg.setAttribute('viewBox',logo.viewBox || '0 0 24 24');
        const p=document.createElementNS('http://www.w3.org/2000/svg','path');
        p.setAttribute('d',logo.path);p.setAttribute('fill','#'+logo.color);
        svg.appendChild(p);mark.appendChild(svg);mark.classList.add('fm-news-local-logo');
      } else {
        mark.style.backgroundColor=target.color||'#475569';
        mark.textContent=(target.symbol||target.name).slice(0,3);
      }
      return mark;
    }
    function fmInterestButton(target) {
      if(!target.symbol||!['market','stock'].includes(target.kind))return null;
      const b=document.createElement('button');b.type='button';b.className='fm-news-interest';b.setAttribute('aria-label',target.name+' 관심등록');
      // Same heart design as the approved preview; article like remains thumbs-up.
      b.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20.8 8.6a4.7 4.7 0 0 0-8-3.3l-.8.8-.8-.8a4.7 4.7 0 0 0-6.6 6.7L12 19.4l7.4-7.4a4.7 4.7 0 0 0 1.4-3.4Z"/></svg>';
      if(target.kind==='market'){
        b.dataset.chatNewsMarketWatch=target.symbol;
        b.setAttribute('aria-pressed',String(fmMarketHas(target.symbol)));
        b.title=fmMarketHas(target.symbol)?'관심시장 해제':'관심시장 등록';
        b.addEventListener('click',()=>fmMarketToggle(target.symbol,target.name));
      }else{
        b.dataset.chatNewsStockWatch=target.symbol;
        const on=Boolean(window.GaemiGTPWatchlistWidget?.has?.(target.symbol));
        b.setAttribute('aria-pressed',String(on));b.title=on?'관심종목 해제':'관심종목 등록';
        b.addEventListener('click',()=>{
          window.GaemiGTPWatchlistWidget?.toggle?.(target.symbol,target.name);
          const active=Boolean(window.GaemiGTPWatchlistWidget?.has?.(target.symbol));
          b.setAttribute('aria-pressed',String(active));b.title=active?'관심종목 해제':'관심종목 등록';
        });
      }
      return b;
    }
    function fmRelatedBlock(p) {
      if(!p.targets.length&&!p.issue&&!p.sectors.length&&!p.themes.length)return null;
      const block=document.createElement('div');block.className='fm-news-related';
      const searchTags=parent=>{
        const tags=document.createElement('div');tags.className='fm-news-tags';

        const seen=new Set();
        for(const [kind,values] of [['sector',p.sectors],['theme',p.themes],['issue',p.issue?[p.issue]:[]]]){
          if(!values.length)continue;
          const group=document.createElement('div');group.className='fm-news-tag-group fm-news-'+kind+'-tags';
          for(const value of values){
            const key=fmComparable(value);
            if(!key||seen.has(key))continue;
            seen.add(key);
            const chip=fmLink(value,()=>requestNews(value,kind==='issue'?null:{newsTag:{kind,value}}),'fm-news-tag');
            chip.title=({issue:'이슈',sector:'섹터',theme:'테마'})[kind]+': '+value;
            group.appendChild(chip);
          }
          if(group.childElementCount)tags.appendChild(group);
        }
        if(tags.childElementCount)parent.appendChild(tags);
      };
      for(const target of p.targets){
        const row=document.createElement('div');row.className='fm-news-related-target';
        const info=document.createElement('div');info.className='fm-news-related-info';
        const first=document.createElement('div');first.className='fm-news-related-first';
        const open=()=>target.kind==='stock'?requestNews(target.name,{name:target.name,symbol:target.symbol,market:/^[0-9][A-Z0-9]{5}$/.test(target.symbol)?'kr':'us'}):
          target.kind==='market'?requestNews(target.name,{name:target.name,newsMarket:target.symbol}):requestNews(target.name);
        first.appendChild(fmLink(target.name,open,'fm-news-target-name'));
        if(target.symbol && !(target.kind==='stock' && /^[0-9][A-Z0-9]{5}$/.test(target.symbol) && fmComparable(target.name)===fmComparable(target.symbol)))first.appendChild(fmLink(target.symbol,open,'fm-news-target-ticker'));
        info.appendChild(first);
        row.append(fmLogo(target),info);
        const button=fmInterestButton(target);if(button)row.appendChild(button);
        block.appendChild(row);
      }
      // The article-level sector/theme labels apply to the whole article, not
      // individually to every stock when multiple targets are listed.
      searchTags(block);
      return block;
    }

    // Search the existing normalized snapshot, never an AI or price endpoint.
    const searchNorm = value => String(value ?? '').normalize('NFKC').trim().toLowerCase().replace(/^[$#]+/, '').replace(/\s+/g, '');
    const companySearchSymbol = value => {
      const symbol = String(value ?? '').normalize('NFKC').trim().replace(/^[$#]+/, '')
        .replace(/\.(?:O|N|K)$/i, '').toUpperCase();
      return ['GOOG','GOOGL','GOOGLE','ALPHABET'].includes(symbol) ? 'ALPHABET' : searchNorm(value);
    };
    function hasNewsTaxonomy(item,kind,value) {
      const key=fmComparable(value);
      const field=kind==='sector'?'related_sectors':kind==='theme'?'related_themes':'';
      return Boolean(field&&key&&fmLabels(item[field]).some(label=>fmComparable(label)===key));
    }
    function findNews(rows, query, selection) {
      const term = searchNorm(query);
      const symbolTerm = companySearchSymbol(query);
      if (!term) return [];
      // A clicked taxonomy tag is an explicit filter, not a ticker, a market
      // alias, or a loose body-text query. This also keeps recent searches exact.
      const newest=items=>items.sort((a,b)=>(Number(b.sort_timestamp)||0)-(Number(a.sort_timestamp)||0));
      if (fmNewsMode() && ['sector','theme'].includes(selection?.newsTag?.kind)) {
        const {kind,value}=selection.newsTag;
        return newest(rows.filter(item=>hasNewsTaxonomy(item,kind,value)));
      }
      // An exact typed sector/theme label should find classified articles even
      // when the same spelling is a stock ticker (such as HBM). Explicit stock
      // or market selections retain their own existing routing.
      if (fmNewsMode() && !selection?.symbol && !selection?.newsMarket) {
        // Literal category names are different from article-level tags. Use
        // exactly the existing news category view (업종 is displayed as 섹터).
        const group=['섹터','섹터분류','업종','업종분류'].includes(term) ? '섹터'
          : ['테마','테마분류'].includes(term) ? '테마' : '';
        if(group)return newest(rows.filter(item=>(window.GaemiGTPNewsWidget?.categoriesOf?.(item)||[]).includes(group)));
        const taxonomyMatches=rows.filter(item=>['sector','theme'].some(kind=>hasNewsTaxonomy(item,kind,query)));
        if(taxonomyMatches.length)return newest(taxonomyMatches);
      }
      if (fmNewsMode() && !selection?.symbol) {
        const market = selection?.newsMarket ? fmMarketMark(selection.newsMarket) : fmMarketMark(query);
        if(market) return rows.filter(item=>[item.ai?.asset,...(item.markets||[])]
          .some(value=>fmMarketMark(value)?.label===market.label))
          .sort((a,b)=>(Number(b.sort_timestamp)||0)-(Number(a.sort_timestamp)||0));
      }
      const ui = window.GaemiGTPTickerMarks;
      const knownName = symbol => window.GaemiGTPNewsWidget?.relatedStockName?.(symbol) || '';
      const symbolsFor = item => [...new Set([
        ...(Array.isArray(item.tickers) ? item.tickers : []),
        item.ai?.symbol, ...(ui?.forNewsList(item) || []).map(mark=>mark.label)
      ].map(companySearchSymbol).filter(Boolean))];
      const symbols = new Set();
      if (selection?.symbol) symbols.add(companySearchSymbol(selection.symbol));
      // Exact ticker/name match avoids NOW, AI and other short symbols matching arbitrary prose.
      if (knownName(query)) symbols.add(symbolTerm);
      for (const item of rows) {
        for (const symbol of symbolsFor(item)) {
          if (symbol === symbolTerm || searchNorm(knownName(symbol)) === term ||
              (companySearchSymbol(item.ai?.symbol) === symbol && searchNorm(item.ai?.name) === term)) symbols.add(symbol);
        }
      }
      const matched = rows.filter(item => {
        if (symbols.size) return symbolsFor(item).some(symbol=>symbols.has(symbol));
        const fields = [item.title, item.body, item.summary, item.display_body,
          item.keyword, item.main_category, item.display_category, item.ai?.name,
          item.source, ...(item.issues || []), ...(item.industries || []), ...(item.related_sectors || []), ...(item.related_themes || []), ...(item.markets || []),
          ...symbolsFor(item).map(knownName)];
        return fields.some(field=>searchNorm(field).includes(term)) ||
          (fmNewsMode() && [fmIssueOf(item),fmAnalystShortIssue(item)].some(value=>searchNorm(value).includes(term)));
      });
      return matched.sort((a,b)=>(Number(b.sort_timestamp)||0)-(Number(a.sort_timestamp)||0));
    }
    function revealSearchArticles(host, id, done) {
      const articles = [...host.children];
      if (window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches) { done(); return; }
      const queue = articles.map(article => {
        const body = article.querySelector('[data-chat-news-body]');
        const chars = Array.from(body.textContent);
        body.textContent = '';
        article.hidden = true;
        return {article, body, chars, tail:[...article.children].slice(1)};
      });
      // Keep the complete set of matching articles; bound animation time for large results.
      const frames = Math.max(1, Math.min(24, Math.floor(220 / Math.max(1, queue.length))));
      let index = 0;
      function next() {
        if (session?.id !== id || !host.isConnected) return;
        if (index >= queue.length) { done(); return; }
        const {article,body,chars,tail} = queue[index++];
        article.hidden = false;
        tail.forEach(node=>{node.hidden=true; node.style.display='none';});
        let pos=0;
        const chunk=Math.max(1,Math.ceil(chars.length/frames));
        function tick() {
          if (session?.id !== id || !host.isConnected) return;
          pos=Math.min(chars.length,pos+chunk);
          body.textContent=chars.slice(0,pos).join('');
          if(pos<chars.length) loadingTimer=setTimeout(tick,24);
          else {tail.forEach(node=>{node.hidden=false; node.style.removeProperty('display');}); next();}
        }
        tick();
      }
      next();
    }
    // Chat Play (news-play.js) reads the same text as each article's own speaker button.
    const chatArticleText = new WeakMap();
    // ...and the news row behind it, for the keyword caption Play shows while reading.
    const chatArticleItem = new WeakMap();
    // The articles Chat shows right now, top to bottom (= newest first), with the text to read.
    // Empty while Chat is not on screen (home screen or the News view).
    function getNewsArticlesForPlay() {
      const main = document.getElementById('mainContent');
      const hero = document.getElementById('mainHeroView');
      if (main?.classList.contains('is-news-view') || (hero && !hero.classList.contains('hidden'))) return [];
      const host = document.querySelector('#chatArea [data-chat-news-preview]');
      if (!host) return [];
      return [...host.querySelectorAll('article[data-chat-news-article]')]
        .map(article => ({ article, text: chatArticleText.get(article) || '', item: chatArticleItem.get(article) || null }))
        .filter(entry => entry.text);
    }
    // Home Play reads the same already-loaded all-news snapshot without leaving
    // the home screen or starting a new news, quote, or AI request.
    function getHomeNewsArticlesForPlay() {
      if (!fmNewsMode()) return [];
      const rows = window.GaemiGTPNewsData?.getItems?.() || [];
      const seen = new Set();
      const items = [];
      for (const item of rows) {
        const body = String(item.display_body || item.body || item.summary || item.title || '').trim();
        if (!body) continue;
        const marks = window.GaemiGTPTickerMarks?.forNewsList(item) || [];
        const fm = fmNewsArticle(item, body, marks);
        const key = JSON.stringify([item.id, item.sort_timestamp, body, formatNewsDate(item), marks, item.keyword, item.issues, item.industries, item.image_url, item.editorial_manual ? item.title : '', fm]);
        if (seen.has(key)) continue;
        seen.add(key);
        items.push({article:null,text:fm.text || body,item});
      }
      return items;
    }
    // Both all-news and search follow the same live snapshot as the news widget.
    function connectNewsPreview(loading, line, id, search = null, category = '') {
      const source = window.GaemiGTPNewsData;
      if (!source?.getItems) return false;
      const host = document.createElement('div');
      host.className = 'flex flex-col gap-6 w-full min-w-0';
      host.dataset.chatNewsPreview = 'true';
      const fmLayout = fmNewsMode();
      if(fmLayout)host.classList.add('fm-news-article-feed');
      const entries = new Map();
      let initialSearch = Boolean(search);
      let animating = false;
      let pendingRows = null;
      const update = rows => {
        if (animating) { pendingRows = rows; return; }
        if (session?.id !== id || (!loading.isConnected && !host.isConnected)) return;
        const seen = new Set();
        const latest = [];
        // 뉴스 페이지 분류 칩: 그 분류 뉴스만(전체는 그대로).
        const pool = category && category !== '전체'
          ? (rows || []).filter(item => (window.GaemiGTPNewsWidget?.categoriesOf?.(item) || []).includes(category))
          : (rows || []);
        for (const item of search ? findNews(pool, search.query, search.selection) : pool) {
          const body = String(item.display_body || item.body || item.summary || item.title || '').trim();
          if (!body) continue;
          const marks = window.GaemiGTPTickerMarks?.forNewsList(item) || [];
          const date = formatNewsDate(item);
          const fm = fmLayout ? fmNewsArticle(item,body,marks) : null;
          // Metadata can arrive later; keep the existing article/actions intact.
          const key = JSON.stringify([item.id, item.sort_timestamp, body, date, marks, item.keyword, item.issues, item.industries, item.image_url, item.editorial_manual ? item.title : '', fm]);
          if (seen.has(key)) continue;
          seen.add(key);
          latest.push({ item, body: fm?.text || body, key, marks, date, fm });

        }
        if (!latest.length) {
          if (host.isConnected) {
            host.replaceWith(loading);
            host.replaceChildren();
            entries.clear();
          }
          line.classList.remove('animate-pulse','is-shimmer');
          loading.classList.remove('fm-news-thinking');
          loading.querySelector('.fm-news-thinking-mascot')?.remove();
          line.textContent = search ? '관련 뉴스가 없습니다' : '표시할 뉴스가 없습니다';
          return;
        }
        clearTimeout(loadingTimer);
        if (!host.isConnected) loading.replaceWith(host);
        for (const [key, node] of entries) {
          if (!seen.has(key)) { node.remove(); entries.delete(key); }
        }
        latest.forEach(({ item, body, key, date, fm }, index) => {
          let article = entries.get(key);
          if (!article) {
            article = document.createElement('article');
            article.dataset.chatNewsArticle = String(item.id || '');
            article.className = 'w-full min-w-0';
            if(fm)article.classList.add('fm-news-article');
            if (!fm && item.editorial_manual && item.title && item.title.trim() !== body) {
              const headline = document.createElement('h3');
              headline.className = 'font-semibold mb-1';
              headline.textContent = item.title;
              article.appendChild(headline);
            }
            // Keep the full-width body flow; the date follows the last line
            // at the right edge, wrapping only when there is insufficient room.
            const copy = document.createElement('div');
            copy.className = 'gtp-chat-copy break-words';
            copy.style.display = 'flow-root';
            copy.style.textAlign = 'justify';
            copy.style.textAlignLast = 'start';
            const heading = fm ? document.createElement('div') : copy;
            if(fm){
              const categories=fmCategoryRow(fm);if(categories)copy.appendChild(categories);
              heading.className='fm-news-heading';copy.appendChild(heading);
            }
            if (date?.clock) {
              const time = document.createElement('time');
              time.dataset.chatNewsTime = 'true';
              time.className = 'inline-block whitespace-nowrap text-[#64748b] dark:text-[#a1a1aa]';
              Object.assign(time.style, {fontFamily:'inherit', fontSize:'inherit', fontWeight:'inherit', lineHeight:'inherit', verticalAlign:'baseline', marginInlineEnd:'8px'});
              time.textContent = date.clock;
              if (date.iso) time.dateTime = date.iso;
              heading.appendChild(time);
            }
            const bodyText = document.createElement('span');
            bodyText.dataset.chatNewsBody = 'true';
            // Use the same compact list layout for every article; preserve the full body for detail and reading.
            bodyText.textContent = body.replace(/\s*[\r\n]+\s*/g, ' ');
            if(fm?.title){
              const title=document.createElement('h3');title.className='fm-news-title';title.textContent=fm.title;
              heading.appendChild(title);bodyText.className='fm-news-body';copy.appendChild(bodyText);
            }else if(fm){
              bodyText.className='fm-news-body fm-news-body--inline';heading.appendChild(bodyText);
            }else copy.appendChild(bodyText);
            article.appendChild(copy);
            if (/^\/news\/editorial-photo\?id=[a-f0-9-]{36}$/.test(item.image_url || '')) {
              const image = document.createElement('img');
              image.src = item.image_url; image.alt = '기사 첨부 사진'; image.loading = 'lazy';
              image.className = 'max-w-full h-auto my-2 rounded-md'; article.appendChild(image);
            }
            // Existing actions retain the original article text, without metadata.
            // Icons are drawn once after the whole list below: drawing them for every article
            // rescanned the page each time and froze the screen for seconds (owner 2026-12-15).
            const actions = window.GaemiGTPFirstReplyActions?.appendFirstReplyActions?.(copy, body, 'news-article', '뉴스', { icons: false, captionItem: item });
            if(fm){
              const related=fmRelatedBlock(fm);
              if(related)article.insertBefore(related,actions||null);
            }
            chatArticleText.set(article, body);
            chatArticleItem.set(article, item);
            const dateNode = createNewsDate(date);
            if (dateNode) (actions || article).appendChild(dateNode);
            entries.set(key, article);
          }
          if (host.children[index] !== article) host.insertBefore(article, host.children[index] || null);
        });
        if (window.lucide) window.lucide.createIcons();
        if (initialSearch) {
          initialSearch = false;
          animating = true;
          revealSearchArticles(host, id, () => {
            animating = false;
            if (pendingRows !== null) {
              const next = pendingRows;
              pendingRows = null;
              update(next);
            }
          });
        }
      };
      const initial = source.getItems();
      let waitingForSearch = Boolean(search);
      stopNewsPreview = source.subscribe?.(rows => {
        if (!waitingForSearch) update(rows);
      }) || null;
      if (search) {
        // Preserve the initial search transition; subsequent updates never reanimate.
        loadingTimer = setTimeout(() => {
          waitingForSearch = false;
          if (session?.id === id && loading.isConnected) update(source.getItems());
        }, 5000);
      } else {
        if (initial.length) update(initial);
        else loadingTimer = setTimeout(() => {
          if (session?.id === id && loading.isConnected) update(source.getItems());
        }, 4000);
      }
      return true;
    }

    function requestNews(query, selection = null, { record = true, all = false, category = '' } = {}) {
      query = String(query || '').trim();
      const area = document.getElementById('chatArea');
      if (!query || !area) return false;
      window.GaemiGTPCenterChatSearch?.enterChatWorkspace?.();
      clearTimeout(loadingTimer);
      stopNewsPreview?.();
      stopNewsPreview = null;
      if (!all) {
        activeStock = selection?.name || query;
        window.GaemiGTPActiveStock = activeStock;
      }
      session = { id: ++nextId, mode: currentAppMode, all, category: all && category ? category : '', stock: all ? null : activeStock, marketSelection: selection, messages: all ? [] : [{role:'user',kind:'search',text:query}] };
      // Do not discard independent calculator/memo/sketch/fortune widgets.
      for (const node of [...area.children]) {
        if (!node.hasAttribute('data-chat-tool-message')) node.remove();
      }
      if (!all) {
        const row = document.createElement('div');
        row.className = 'flex justify-end animate-fade';
        const bubble = document.createElement('div');
        bubble.className = 'bg-[#f1f5f9] dark:bg-[#1e1f24] text-[#0f172a] gtp-dark-text gtp-chat-user px-5 py-3 rounded-2xl border border-[#cbd5e1] dark:border-[#3f3f46]';
        bubble.textContent = query;
        row.appendChild(bubble);
        area.appendChild(row);
      }
      const loading = document.createElement('div');
      loading.className = all ? 'analysis-loading-sequence' : 'analysis-loading-sequence fm-news-thinking';
      loading.setAttribute('role','status');
      const line = document.createElement('div');
      line.className = all ? 'gtp-chat-copy font-semibold animate-pulse' : 'analysis-loading-message is-visible is-shimmer';
      line.setAttribute('aria-live','polite');
      line.textContent = all ? '조회 중입니다' : 'Thinking ...';
      if (!all) {
        const mascot = document.createElement('span');
        mascot.className = 'fm-gaemi-float-body fm-news-thinking-mascot';
        mascot.setAttribute('aria-hidden','true');
        const image = document.createElement('img');
        image.className = 'fm-gaemi-floating-picture';
        image.src = 'assets/gaemi-playing.png?v=20261226-bent';
        image.alt = '';
        image.draggable = false;
        mascot.appendChild(image);
        for (const side of ['left','right']) {
          const lid = document.createElement('span');
          lid.className = 'fm-gaemi-round-lid fm-gaemi-round-lid--' + side;
          mascot.appendChild(lid);
        }
        loading.appendChild(mascot);
      }
      loading.appendChild(line);
      area.appendChild(loading);
      const id = session.id;
      // Both inputs share the existing news source and result renderer.
      // No requests to price, analysis, model, or chart endpoints.
      if (!connectNewsPreview(loading, line, id, all ? null : {query, selection}, session.category)) loadingTimer = setTimeout(() => {
        if (session?.id !== id || !loading.isConnected) return;
        line.classList.remove('animate-pulse','is-shimmer');
          loading.classList.remove('fm-news-thinking');
          loading.querySelector('.fm-news-thinking-mascot')?.remove();
        line.textContent = all ? '뉴스 검색 기능 준비 중' : '뉴스 데이터를 불러올 수 없습니다';
        // Preview the existing article actions below the body, without fabricating an article.
        if (all) window.GaemiGTPFirstReplyActions?.appendFirstReplyActions?.(line, line.textContent, 'news-preview-' + id, '뉴스');
      }, all ? 4000 : 5000);
      if (record) {
        const key = 'news-search:' + Date.now().toString(36) + '-' + id;
        const recentId = window.GaemiGTPSidebarHome?.recordRecent?.('stock', query, key, currentAppMode);
        if (recentId) {
          try {
            const history = readObject(CHAT_HISTORY_KEY);
            history[recentId] = { mode:currentAppMode, stock:activeStock, marketSelection:selection, messages:session.messages };
            localStorage.setItem(CHAT_HISTORY_KEY, JSON.stringify(history));
            const recents = readObject(MODE_RECENTS_KEY);
            recents[currentAppMode] = recentId;
            localStorage.setItem(MODE_RECENTS_KEY, JSON.stringify(recents));
          } catch (_) { /* storage unavailable */ }
        }
      }
      window.GaemiGTPWorkspaceShellState?.apply?.();
      window.GaemiGTPWorkspaceShellState?.save?.();
      window.dispatchEvent(new CustomEvent('gaemi:news-search',{detail:{query, name:all ? null : selection?.name || query, symbol:selection?.symbol || null, market:selection?.market || null, scope:all ? 'all' : 'search'}}));
      return true;
    }
    function stopLiveNews() {
      clearTimeout(loadingTimer);
      stopNewsPreview?.();
      stopNewsPreview = null;
    }
    function showAllNews() { return requestNews('뉴스', null, {record:false, all:true}); }
    function showNewsCategory(category) { return requestNews('뉴스', null, {record:false, all:true, category}); }
    function requestStock(stock, selection = null) { return requestNews(stock,selection); }
    function submitQuestion(query) { return requestNews(query); }
    // Old stored conversations remain intact, but reopening them uses only
    // their search term, never their previous AI replies or analysis data.
    function restoreRecentConversation(recentId) {
      const saved = readObject(CHAT_HISTORY_KEY)[recentId];
      if (!saved) return false;
      const query = saved.stock || saved.messages?.find(m=>m.role==='user')?.text;
      if (!query) return false;
      return requestNews(query, saved.marketSelection || null, {record:false});
    }
    function restoreLastConversation() {
      const recentId = readObject(MODE_RECENTS_KEY)[currentAppMode];
      return recentId ? restoreRecentConversation(recentId) : false;
    }
    function getChatState() { return session; }
window.addEventListener('pagehide', () => {
  // 페이지를 떠나거나 새로고침할 때 마지막 실제 UI 상태를 즉시 저장한다.
  // 다음 로드에서 오른쪽 패널의 열림/최대화/폭 상태가 바뀌지 않도록 한다.
  try { window.GaemiGTPWorkspaceShellState?.save?.(); } catch (e) { /* noop */ }
});

window.addEventListener('resize', () => {
  if (!document.body.classList.contains('right-panel-maximized')) {
    window.GaemiGTPRightPanelShell?.setPanelWidth?.();
  }
  window.GaemiGTPWorkspaceShellState?.apply?.();
});

window.GaemiGTPApp = { showAllNews, showNewsCategory, stopLiveNews, requestStock, submitQuestion, getChatState, restoreRecentConversation, restoreLastConversation, switchChatMode, getNewsArticlesForPlay, getHomeNewsArticlesForPlay };

document.addEventListener("DOMContentLoaded", () => {
  try {
    window.GaemiGTPWorkspaceInitializer?.initialize?.();
  } catch (e) {
    console.warn('[gaemiGTP] workspace initialization warning:', e);
  }
  if (window.lucide) lucide.createIcons();
});
