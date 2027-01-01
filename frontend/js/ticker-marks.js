/* Colored text marks: no image downloads, no quote requests, stable colors. */
(function () {
  'use strict';
  const stockColors = Object.freeze({
    NVDA:'#548b16', TSLA:'#d8212c', AAPL:'#55565b', MSFT:'#0078d4',
    AMZN:'#c47700', META:'#0866ff', PLTR:'#222222', AMD:'#b91c1c',
    MU:'#284a91', AVGO:'#cc092f', GOOGL:'#2563eb', GOOG:'#2563eb',
    INTC:'#0071c5', SPCX:'#374151'
  });
  const palette = ['#475569','#315c94','#176b60','#7550a2','#9b3955','#a15c23','#41643d','#3d5780'];
  const markets = [
    ['NDX','#2563eb','나스닥100',['nasdaq','NDX','나스닥','나스닥100','나스닥 100','나스닥100선물','NQ']],
    ['SPX','#dc2626','S&P500',['sp500','SPX','S&P500','S&P 500','ES']],
    ['DJI','#475569','다우존스',['DJI','다우존스','다우','Dow Jones','dow']],
    ['SOX','#475569','필라델피아 반도체',['sox','SOX','필라델피아 반도체','필라델피아 반도체 지수']],
    ['BTC','#e77d12','비트코인',['btc','BTC','비트코인','BTCUSD','BTC-USD']],
    ['DXY','#16845b','달러인덱스',['dxy','DXY','달러','달러인덱스']],
    ['WTI','#374151','국제유가',['wti','WTI','WTI 유가','국제유가','유가']],
    ['XAU','#a67c20','금',['gold','GOLD','XAU','XAUUSD','금']],
    ['US10Y','#475569','미국 10년 국채',['us10y','US10Y','미 국채','미국 국채','미국 10년 국채','미국 10년물','미국10년물']],
    ['US02Y','#475569','미국 2년 국채',['us02y','US02Y','US2Y','미국 2년 국채','미국 2년물','미국2년물']],
    ['NG','#41643d','천연가스',['NG','천연가스']],
    ['RUT','#7550a2','러셀2000',['RUT','러셀2000','러셀 2000']],
    ['KOSPI','#475569','코스피',['kospi','코스피','코스피 지수']],
    ['KOSDAQ','#475569','코스닥',['kosdaq','코스닥','코스닥 지수']],
    ['USDKRW','#16845b','원·달러 환율',['usdkrw','달러 환율','원달러','원·달러','달러원','원·달러 환율','달러/원']]
  ];
  const normalized = value => String(value || '').trim().toUpperCase();
  function stock(symbol) {
    const ticker = normalized(symbol).replace(/^\$/, '').replace(/^US:/,'');
    if (!/^[A-Z0-9]{1,10}(?:[.-][A-Z0-9]{1,3})?$/.test(ticker)) return null;
    let hash = 0;
    for (const char of ticker) hash = (hash * 31 + char.charCodeAt(0)) >>> 0;
    return { label:ticker, color:stockColors[ticker] || palette[hash % palette.length], name:ticker };
  }
  function newsTicker(value) {
    const ticker = normalized(value).replace(/^\$/, '').replace(/^US:/, '').replace(/\.(?:O|N|K)$/, '');
    return ticker === 'GOOG' || ticker === 'GOOGL' ? 'GOOGL' : ticker;
  }
  function market(value) {
    const key = normalized(value);
    const match = markets.find(row => row[3].some(alias => normalized(alias) === key));
    return match ? { label:match[0], color:match[1], name:match[2] } : null;
  }
  function forNews(item) {
    const group = item.main_category || '';
    const generic = {
      '속보':{label:'외신',color:'#b91c1c',name:'외신'},
      '시장':{label:'시장',color:'#315c94',name:'시장'},
      '업종':{label:'섹터',color:'#176b60',name:'섹터'},
      '종목':{label:'종목',color:'#475569',name:'종목'}
    };
    if (group === '속보' || group === '외신') return generic['속보'];
    // Prefer a specific analyzed asset, not an arbitrary related market.
    const primary = market(item.ai?.asset);
    if (primary) return primary;
    if (group === '종목' || group === '업종') {
      const tickers = [...new Set((item.tickers || []).map(t => stock(newsTicker(t))?.label).filter(Boolean))];
      if (tickers.length === 1) return stock(tickers[0]);
      if (tickers.length > 1) return generic[group];
    }
    if (group === '시장' || group === '업종') {
      if (item.article_format === 'bitcoin_two_sentence_summary' || item.category === '비트코인') return market('BTC');
      const related = [...new Set((item.markets || []).map(m => market(m)?.name).filter(Boolean))];
      if (related.length === 1 && (item.markets || []).length === 1) return market(related[0]) || market(item.markets[0]);
    }
    return generic[group] || null;
  }
  // The list preview can display multiple explicitly supplied related symbols.
  function forNewsList(item) {
    const primary = forNews(item);
    const marks = [];
    if (primary && !['속보','외신','시장','업종','섹터','종목'].includes(primary.label)) marks.push(primary);
    for (const ticker of Array.isArray(item.tickers) ? item.tickers : []) {
      const mark = stock(newsTicker(ticker));
      if (mark && !marks.some(existing => existing.label === mark.label)) marks.push(mark);
    }
    return marks;
  }
  const mainColors = Object.freeze({속보:'#b91c1c', 외신:'#b91c1c', 시장:'#315c94', 업종:'#176b60', 종목:'#475569'});
  function forMainCategory(item) {
    const label = item.main_category;
    return Object.prototype.hasOwnProperty.call(mainColors, label)
      ? {label:label==='업종'?'섹터':label==='속보'?'외신':label, color:mainColors[label], name:label==='업종'?'섹터':label==='속보'?'외신':label} : null;
  }
  // Existing article classifications only: no new AI classification or source rules.
  const categoryColors = Object.freeze({
    속보:'#b23b42', 외신:'#b23b42', 시장:'#42679c', 업종:'#287b70', 종목:'#636675',
    법률:'#704b96', 제품:'#315c94', 계약:'#0e766e', 일정:'#666d87',
    투자의견:'#795d37', 실적:'#9b542b', 움직임:'#387453', 수급:'#805277',
    재무:'#52747b', 인수합병:'#814c66', 경영:'#6b5b8a', 기술적:'#5a6f4a', 공시:'#4d6585',
    지수:'#4b699c', 비트코인:'#92622b', 가상자산:'#92622b', 지표:'#5b718c', 금리:'#66568c',
    정책:'#866039', 국제:'#52647b', 원자재:'#78683c'
  });
  function forCategory(item) {
    const label = item.display_category || item.main_category;
    if (!label) return null;
    const shown=label==='업종'?'섹터':label==='속보'?'외신':label;
    return {label:shown, color:categoryColors[label==='섹터'?'업종':label] || '#636675', name:shown};
  }
  function create(mark, kind = 'ticker') {
    if (!mark) return null;
    const el = document.createElement('span');
    if (kind === 'main-category') el.dataset.mainCategoryMark = mark.label;
    else if (kind === 'category') el.dataset.categoryMark = mark.label;
    else el.dataset.tickerMark = mark.label;
    el.title = mark.name;
    el.textContent = mark.label;
    Object.assign(el.style,{
      display:'inline-flex', alignItems:'center', justifyContent:'center',
      minWidth:'46px', width:'46px', maxWidth:'46px', paddingInline:'3px', height:'23px', boxSizing:'border-box', borderRadius:'4px',
      verticalAlign:'middle', marginInlineEnd:'8px', backgroundColor:mark.color,
      color:'#fff', fontSize:kind !== 'ticker' && /[가-힣]/.test(mark.label) ? (mark.label.length <= 3 ? '11px' : mark.label.length === 4 ? '10px' : '8px') : mark.label.length <= 4 ? '11px' : mark.label.length <= 6 ? '10px' : Math.min(9, 55 / mark.label.length) + 'px',
      fontWeight:'700', lineHeight:'1', whiteSpace:'nowrap',
      fontFamily:'inherit'
    });
    return el;
  }
  const mentionTerms=()=>markets.map(row=>({kind:'market',label:row[2],aliases:[...row[3]]}));
  window.GaemiGTPTickerMarks = Object.freeze({mentionTerms,stock,market,forNews,forNewsList,forMainCategory,forCategory,create});
}());
