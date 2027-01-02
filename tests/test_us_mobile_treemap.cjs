const assert = require('node:assert/strict');
const {readFileSync}=require('node:fs');
const test=require('node:test');
const vm=require('node:vm');
const js=readFileSync('frontend/shell/left-market-sidebar/market-sidebar.js','utf8');
const extract=(from,to)=>js.slice(js.indexOf(from),js.indexOf(to));
const registryHelpers=extract('    const registeredSectorKeys=', '    const verifiedHeatmap =');
const helpers=registryHelpers+js.slice(js.indexOf('    const squarify ='),js.indexOf('    const treemapTextEm ='))+
  js.slice(js.indexOf('    const broadcastTreemapPane ='),js.indexOf('    const treemapSizeKey ='));
function fixture(viewport,width,page='broadcast',standard=true){
  const classes=(...names)=>({contains:n=>names.includes(n),toggle(){}});
  const pane={classList:classes(),getBoundingClientRect:()=>({top:0,bottom:975})};
  const card={dataset:{centralWidgetId:'industry'}};
  const dock={lastElementChild:card,children:[card]};
  const list={clientWidth:width,parentElement:{classList:classes(...standard?['industry-sector-us-standard']:[])},
    getBoundingClientRect:()=>({top:50}),closest(selector){return selector==='#mainContent'?pane:selector==='#centralWidgetDockBody'?dock:selector==='[data-central-widget-id="industry"]'?card:null;}};
  const context={window:{innerWidth:viewport,innerHeight:975,GaemiGTPPageMode:page},document:{body:{classList:classes()},getElementById:()=>pane},requestedIndustryHeight:0,TREEMAP_MIN_WIDTH:700,TREEMAP_ASPECT:662/1156,list};
  const api=vm.runInNewContext(helpers+';({mobileUsBandLayout,useMobileUsBands,industryTreemapSize,squarify})',context);
  return {api,list};
}
for(const width of [500,375])test('phone '+width+'px uses four non-overlapping bands with all ten sectors',()=>{
  const {api,list}=fixture(width,width);
  assert.equal(api.useMobileUsBands(list),true);
  const layout=api.mobileUsBandLayout(width);
  assert.equal(api.industryTreemapSize(list).height,layout.height);
  assert.ok(layout.height>975);
  const groups=layout.groups;
  assert.equal(groups.length,10);
  assert.equal(new Set(groups.map(v=>v[0])).size,10);
  assert.deepEqual(Array.from(groups.slice(0,2),v=>v[0]),['information_technology','theme_semiconductors']);
  assert.ok(groups.slice(0,2).every(v=>v[1]===0&&v[3]===width&&v[4]>=230));
  assert.deepEqual(Array.from(new Set(groups.map(v=>v[5]))),[1,2,3,4]);
  for(let i=0;i<groups.length;i++){
    const [key,x,y,w,h]=groups[i];
    assert.ok(x>=0&&y>=0&&x+w<=width+1e-5&&y+h<=layout.height+1e-5,key);
    for(const [,X,Y,W,H] of groups.slice(i+1)){
      assert.ok(Math.min(x+w,X+W)-Math.max(x,X)<1e-5||Math.min(y+h,Y+H)-Math.max(y,Y)<1e-5,'overlap');
    }
    // The same cap-weight squarifier sizes every stock within its original sector.
    const caps=[100,70,30,10].map((value,k)=>({value,k}));
    const cells=api.squarify(caps,0,0,w,h-26);
    assert.equal(cells.length,4);
    assert.equal(new Set(cells.map(cell=>cell.item.k)).size,4);
    for(const cell of cells)assert.ok(Math.abs(cell.w*cell.h/(w*(h-26))-cell.item.value/210)<1e-7);
  }
  const fourth=groups.filter(v=>v[5]===4);
  assert.ok(fourth.every(v=>v[3]>=160));
  assert.equal(new Set(fourth.map(v=>v[2])).size,width<430?3:2);
});
test('desktop, non-broadcast pages and non-standard maps never enter phone layout',()=>{
  const desktop=fixture(1440,1156);
  assert.equal(desktop.api.useMobileUsBands(desktop.list),false);
  assert.equal(desktop.api.industryTreemapSize(desktop.list).height,662);
  for(const [page,standard] of [['news',true],['broadcast',false]]){
    const {api,list}=fixture(500,500,page,standard);
    assert.equal(api.useMobileUsBands(list),false);
  }
});

// Real production renderer in a DOM using explicit synthetic cap/return fixtures.
// No live quote or API is requested by this regression.
test('actual US heatmap renderer excludes selected legacy stocks at 500, 375 and desktop',()=>{
  const {JSDOM}=require('jsdom');
  const css=readFileSync('frontend/widgets/industry/industry-widget.css','utf8');
  const geometry=js.slice(js.indexOf('    const TREEMAP_MIN_WIDTH ='),js.indexOf('    const bindIndustryTreemapResize ='));
  const render=js.slice(js.indexOf('    const renderIndustryMapFor ='),js.indexOf('    const renderIndustryMap ='));
  const roster={software:['ANT','AAPL','MSFT','PANW','CRWD','ORCL','CSCO','PLTR'],semiconductors:['NVDA','MU','SNDK','AMD','AVGO','INTC','TSM','MRVL','ASML','LRCX','AMAT','SKHY'],healthcare:['LLY','GILD','MRNA','UNH'],bitcoin_related:['MSTR','COIN','HOOD','IREN'],energy:['GEV','LNG','XOM','CVX'],communication:['SPCX','META','GOOGL','APP'],finance:['JPM','V','BRKB','MA'],consumer_staples:['WMT','COST','KO','PEP'],industrials:['BE','UBER','CAT','VRT'],consumer_discretionary:['TSLA','AMZN','HD','BKNG']};
  const data={items:Object.entries(roster).map(([key,tickers])=>({key,stocks:tickers.map((symbol,i)=>({symbol,name:symbol,market_cap_usd:1e9*(30-i),change_pct:1+i/10}))}))};
  const count=Object.values(roster).flat().length-2;
  for(const [viewport,width] of [[500,500],[375,375],[1440,1156]]){
    const dom=new JSDOM('<style>'+css+'</style><main id="mainContent"><div id="centralWidgetDockBody"><div data-central-widget-id="industry"><div class="industry-sector-us-standard" data-industry-widget-target><div id="marketIndustryMap"></div></div></div></div></main>',{url:'https://example.test/broadcast',runScripts:'outside-only'});
    const w=dom.window,d=w.document;w.GaemiGTPPageMode='broadcast';
    Object.defineProperty(w,'innerWidth',{value:viewport});Object.defineProperty(w,'innerHeight',{value:975});
    const map=d.getElementById('marketIndustryMap');Object.defineProperty(map,'clientWidth',{value:width});
    map.getBoundingClientRect=()=>({top:50});d.getElementById('mainContent').getBoundingClientRect=()=>({top:0,bottom:975});
    const stubs="let requestedIndustryHeight=0,industryTreemapSizeKey='',industryRestQuotes=[],industryMapVerifiedAt=0;const bindIndustryTreemapResize=()=>{},canonicalCompanyTicker=x=>x,canonicalMarkTicker=x=>x,industrySymbol=x=>x,industryTickerMark=()=>document.createElement('span'),tradingValueDisplayName=x=>x.symbol,industryQuoteFor=()=>null,closeExpired=()=>false,formatChange=x=>x==null?'':x.toFixed(2)+'%',mapTileColor=()=>({tone:'is-up heat-mid'}),rememberIndustryEtfQuotes=()=>{},verifiedHeatmap=()=>false;";
    const paint=w.eval('(()=>{'+stubs+registryHelpers+geometry+render+';return renderIndustryMapFor;})()');
    paint(data,map);
    const rows=[...map.querySelectorAll('.industry-map-treemap-sector')],tiles=[...map.querySelectorAll('[data-industry-symbol]')];
    assert.equal(rows.length,10);assert.equal(tiles.length,count);assert.ok(tiles.every(tile=>!['HOOD','CAT'].includes(tile.dataset.industrySymbol)));assert.equal(new Set(tiles.map(x=>x.dataset.industrySymbol)).size,count);
    assert.ok(tiles.every(tile=>parseFloat(tile.style.width)>0&&parseFloat(tile.style.height)>0));
    assert.ok(rows.every(row=>row.querySelector('.industry-map-sector-name').textContent));
    if(viewport<=767){
      assert.ok(map.classList.contains('industry-map-mobile-bands'));
      assert.ok(parseFloat(map.style.height)>975);
      assert.ok(rows.slice(0,2).every(row=>parseFloat(row.style.width)===width));
      assert.equal(rows[0].dataset.industrySectorKey,'information_technology');assert.equal(rows[1].dataset.industrySectorKey,'theme_semiconductors');
      assert.ok(rows.every(row=>parseFloat(row.querySelector('.industry-map-sector').style.getPropertyValue('--us-board-sector-head-font'))>=9));
      assert.ok(rows.every(row=>parseFloat(row.style.top)+parseFloat(row.style.height)<=parseFloat(map.style.height)));
      assert.ok(tiles.filter(tile=>!tile.classList.contains('industry-map-stock-no-text')&&!tile.classList.contains('industry-map-stock-rate-only')).every(tile=>parseFloat(tile.style.getPropertyValue('--industry-treemap-font'))>=9));
    }else{
      assert.equal(map.classList.contains('industry-map-mobile-bands'),false);
      assert.equal(parseFloat(map.style.height),662);
      assert.ok(rows.every(row=>!row.hasAttribute('data-industry-mobile-band')));
    }
    dom.window.close();
  }
});

test('registered 11-sector map uses all four mobile bands without overlaps',()=>{
  for(const width of [320,375,500]){
    const {api,list}=fixture(width,width);
    const layout=api.mobileUsBandLayout(width,true);
    assert.equal(layout.groups.length,11);
    assert.equal(new Set(layout.groups.map(v=>v[0])).size,11);
    assert.deepEqual(Array.from(new Set(layout.groups.map(v=>v[5]))),[1,2,3,4]);
    for(let i=0;i<layout.groups.length;i++){
      const [key,x,y,w,h]=layout.groups[i];
      assert.ok(x>=0&&y>=0&&x+w<=width+1e-5&&y+h<=layout.height+1e-5,key);
      for(const [,X,Y,W,H] of layout.groups.slice(i+1))assert.ok(Math.min(x+w,X+W)-Math.max(x,X)<1e-5||Math.min(y+h,Y+H)-Math.max(y,Y)<1e-5,'overlap');
    }
  }
});

test('actual registered heatmap renders 8 populated sectors and 21 permitted fixture rows on desktop and phone',()=>{
  const {JSDOM}=require('jsdom');
  const roster=JSON.parse(readFileSync('backend/data/sector_map_representatives_v2.json','utf8'));
  const css=readFileSync('frontend/widgets/industry/industry-widget.css','utf8');
  const geometry=extract('    const TREEMAP_MIN_WIDTH =','    const bindIndustryTreemapResize =');
  const render=extract('    const renderIndustryMapFor =','    const renderIndustryMap =');
  // Explicit synthetic returns are only test fixtures, not published quotes.
  const data={ok:true,items:[],broad_sector_version:'registered-11-sector-v2',broad_sectors:roster.groups.map(g=>({key:g.key,name:g.label,stocks:g.US.map((s,i)=>({symbol:s.ticker,name:s.name,market_cap_usd:s.market_cap,change_pct:i-1}))}))};
  for(const [viewport,width,board] of [[320,320,false],[375,375,false],[500,500,false],[1440,464,false],[1440,1156,false],[1440,1156,true]]){
    const dom=new JSDOM('<style>'+css+'</style><main id="mainContent"><div id="centralWidgetDockBody"><div data-central-widget-id="industry"><div class="'+(board?'industry-sector-us-board industry-sector-us-board-separate':'industry-sector-us-standard')+'" data-industry-widget-target><div id="marketIndustryMap"></div></div></div></div></main>',{url:'https://example.test/broadcast',runScripts:'outside-only'});
    const w=dom.window,d=w.document;w.GaemiGTPPageMode='broadcast';
    Object.defineProperty(w,'innerWidth',{value:viewport});Object.defineProperty(w,'innerHeight',{value:975});
    const map=d.getElementById('marketIndustryMap');Object.defineProperty(map,'clientWidth',{value:width});map.getBoundingClientRect=()=>({top:50});
    d.getElementById('mainContent').getBoundingClientRect=()=>({top:0,bottom:975});
    const stubs="let requestedIndustryHeight=0,industryTreemapSizeKey='',industryRestQuotes=[],industryMapVerifiedAt=0;const bindIndustryTreemapResize=()=>{},canonicalCompanyTicker=x=>x,canonicalMarkTicker=x=>x,industrySymbol=x=>x,industryTickerMark=()=>document.createElement('span'),tradingValueDisplayName=x=>x.name,industryQuoteFor=()=>null,closeExpired=()=>false,formatChange=x=>x==null?'':x.toFixed(2)+'%',mapTileColor=()=>({tone:'is-up heat-mid'}),rememberIndustryEtfQuotes=()=>{},verifiedHeatmap=()=>false;";
    const paint=w.eval('(()=>{'+stubs+registryHelpers+geometry+render+';return renderIndustryMapFor;})()');
    paint(data,map);
    const rows=[...map.querySelectorAll('.industry-map-treemap-sector')],tiles=[...map.querySelectorAll('[data-industry-symbol]')];
    assert.equal(rows.length,8,viewport+' '+board);
    assert.equal(tiles.length,21);
    if(width<700){
      assert.deepEqual([...new Set(rows.map(row=>row.dataset.industryMobileBand))],["1","2","3","4"]);
      assert.ok(map.classList.contains('industry-map-mobile-bands'));
      assert.ok(rows.every(row=>parseFloat(row.style.top)+parseFloat(row.style.height)<=parseFloat(map.style.height)+1));
      assert.equal(rows.filter(row=>row.dataset.industryMobileBand==='4').length,2);
    }
    assert.ok(!map.classList.contains('registered-cap-treemap'));
    assert.equal(new Set(tiles.map(x=>x.dataset.industrySymbol)).size,21);
    assert.ok(tiles.every(tile=>!['RTX','CAT','LIN','WELL','NEE','COP','SCCO','PLD','NEM','SO','EQIX','DUK'].includes(tile.dataset.industrySymbol)));
    assert.ok(tiles.every(tile=>parseFloat(tile.style.width)>0&&parseFloat(tile.style.height)>0));
    assert.ok(rows.every(row=>row.querySelector('.industry-map-sector-name').textContent));
    dom.window.close();
  }
});

test('Bitcoin supplemental group keeps prior 3 representatives within four bands (no HOOD)',()=>{
  const {JSDOM}=require('jsdom');
  const roster=JSON.parse(readFileSync('backend/data/sector_map_representatives_v2.json','utf8'));
  const css=readFileSync('frontend/widgets/industry/industry-widget.css','utf8');
  const geometry=extract('    const TREEMAP_MIN_WIDTH =','    const bindIndustryTreemapResize =');
  const render=extract('    const renderIndustryMapFor =','    const renderIndustryMap =');
  // Explicit synthetic returns are only test fixtures, not published quotes.
  const data={ok:true,items:[{key:'bitcoin_related',stocks:[],featured_stocks:[{symbol:'MSTR',name:'스트래티지',market_cap_usd:1e10},{symbol:'COIN',name:'코인베이스',market_cap_usd:2e10},{symbol:'IREN',name:'아이렌',market_cap_usd:5e9}]}],broad_sector_version:'registered-11-sector-v2',broad_sectors:roster.groups.map(g=>({key:g.key,name:g.label,stocks:g.US.map((s,i)=>({symbol:s.ticker,name:s.name,market_cap_usd:s.market_cap,change_pct:i-1}))}))};
  for(const [viewport,width,board] of [[320,320,false],[375,375,false],[500,500,false],[1440,464,false],[1440,1156,false],[1440,1156,true]]){
    const dom=new JSDOM('<style>'+css+'</style><main id="mainContent"><div id="centralWidgetDockBody"><div data-central-widget-id="industry"><div class="'+(board?'industry-sector-us-board industry-sector-us-board-separate':'industry-sector-us-standard')+'" data-industry-widget-target><div id="marketIndustryMap"></div></div></div></div></main>',{url:'https://example.test/broadcast',runScripts:'outside-only'});
    const w=dom.window,d=w.document;w.GaemiGTPPageMode='broadcast';
    Object.defineProperty(w,'innerWidth',{value:viewport});Object.defineProperty(w,'innerHeight',{value:975});
    const map=d.getElementById('marketIndustryMap');Object.defineProperty(map,'clientWidth',{value:width});map.getBoundingClientRect=()=>({top:50});
    d.getElementById('mainContent').getBoundingClientRect=()=>({top:0,bottom:975});
    const stubs="let requestedIndustryHeight=0,industryTreemapSizeKey='',industryRestQuotes=[],industryMapVerifiedAt=0;const bindIndustryTreemapResize=()=>{},canonicalCompanyTicker=x=>x,canonicalMarkTicker=x=>x,industrySymbol=x=>x,industryTickerMark=()=>document.createElement('span'),tradingValueDisplayName=x=>x.name,industryQuoteFor=()=>null,closeExpired=()=>false,formatChange=x=>x==null?'':x.toFixed(2)+'%',mapTileColor=()=>({tone:'is-up heat-mid'}),rememberIndustryEtfQuotes=()=>{},verifiedHeatmap=()=>false;";
    const paint=w.eval('(()=>{'+stubs+registryHelpers+geometry+render+';return renderIndustryMapFor;})()');
    paint(data,map);
    const rows=[...map.querySelectorAll('.industry-map-treemap-sector')],tiles=[...map.querySelectorAll('[data-industry-symbol]')];
    assert.equal(rows.length,9,viewport+' '+board);
    assert.equal(tiles.length,24);
    if(width<700){
      assert.deepEqual([...new Set(rows.map(row=>row.dataset.industryMobileBand))],["1","2","3","4"]);
      assert.ok(map.classList.contains('industry-map-mobile-bands'));
      assert.ok(rows.every(row=>parseFloat(row.style.top)+parseFloat(row.style.height)<=parseFloat(map.style.height)+1));
      assert.equal(rows.filter(row=>row.dataset.industryMobileBand==='4').length,3);
    }
    assert.ok(!map.classList.contains('registered-cap-treemap'));
    assert.deepEqual([...map.querySelector('[data-industry-sector-key="theme_bitcoin"]').querySelectorAll('[data-industry-symbol]')].map(x=>x.dataset.industrySymbol).sort(),['COIN','IREN','MSTR']);
    assert.equal(new Set(tiles.map(x=>x.dataset.industrySymbol)).size,24);
    assert.ok(tiles.every(tile=>!['RTX','CAT','LIN','WELL','NEE','COP','SCCO','PLD','NEM','SO','EQIX','DUK','HOOD'].includes(tile.dataset.industrySymbol)));
    assert.ok(tiles.every(tile=>parseFloat(tile.style.width)>0&&parseFloat(tile.style.height)>0));
    assert.ok(rows.every(row=>row.querySelector('.industry-map-sector-name').textContent));
    dom.window.close();
  }
});

test('Bitcoin group remains on screen without inventing cap values',()=>{
  const {JSDOM}=require('jsdom');
  const roster=JSON.parse(readFileSync('backend/data/sector_map_representatives_v2.json','utf8'));
  const css=readFileSync('frontend/widgets/industry/industry-widget.css','utf8');
  const geometry=extract('    const TREEMAP_MIN_WIDTH =','    const bindIndustryTreemapResize =');
  const render=extract('    const renderIndustryMapFor =','    const renderIndustryMap =');
  // Explicit synthetic returns are only test fixtures, not published quotes.
  const data={ok:true,items:[{key:'bitcoin_related',stocks:[],featured_stocks:[{symbol:'MSTR',name:'스트래티지'},{symbol:'COIN',name:'코인베이스'},{symbol:'IREN',name:'아이렌'}]}],broad_sector_version:'registered-11-sector-v2',broad_sectors:roster.groups.map(g=>({key:g.key,name:g.label,stocks:g.US.map((s,i)=>({symbol:s.ticker,name:s.name,market_cap_usd:s.market_cap,change_pct:i-1}))}))};
  for(const [viewport,width,board] of [[320,320,false],[375,375,false],[500,500,false],[1440,464,false],[1440,1156,false],[1440,1156,true]]){
    const dom=new JSDOM('<style>'+css+'</style><main id="mainContent"><div id="centralWidgetDockBody"><div data-central-widget-id="industry"><div class="'+(board?'industry-sector-us-board industry-sector-us-board-separate':'industry-sector-us-standard')+'" data-industry-widget-target><div id="marketIndustryMap"></div></div></div></div></main>',{url:'https://example.test/broadcast',runScripts:'outside-only'});
    const w=dom.window,d=w.document;w.GaemiGTPPageMode='broadcast';
    Object.defineProperty(w,'innerWidth',{value:viewport});Object.defineProperty(w,'innerHeight',{value:975});
    const map=d.getElementById('marketIndustryMap');Object.defineProperty(map,'clientWidth',{value:width});map.getBoundingClientRect=()=>({top:50});
    d.getElementById('mainContent').getBoundingClientRect=()=>({top:0,bottom:975});
    const stubs="let requestedIndustryHeight=0,industryTreemapSizeKey='',industryRestQuotes=[],industryMapVerifiedAt=0;const bindIndustryTreemapResize=()=>{},canonicalCompanyTicker=x=>x,canonicalMarkTicker=x=>x,industrySymbol=x=>x,industryTickerMark=()=>document.createElement('span'),tradingValueDisplayName=x=>x.name,industryQuoteFor=()=>null,closeExpired=()=>false,formatChange=x=>x==null?'':x.toFixed(2)+'%',mapTileColor=()=>({tone:'is-up heat-mid'}),rememberIndustryEtfQuotes=()=>{},verifiedHeatmap=()=>false;";
    const paint=w.eval('(()=>{'+stubs+registryHelpers+geometry+render+';return renderIndustryMapFor;})()');
    paint(data,map);
    const rows=[...map.querySelectorAll('.industry-map-treemap-sector')],tiles=[...map.querySelectorAll('[data-industry-symbol]')];
    assert.equal(rows.length,9,viewport+' '+board);
    assert.equal(tiles.length,24);
    if(width<700){
      assert.deepEqual([...new Set(rows.map(row=>row.dataset.industryMobileBand))],["1","2","3","4"]);
      assert.ok(map.classList.contains('industry-map-mobile-bands'));
      assert.ok(rows.every(row=>parseFloat(row.style.top)+parseFloat(row.style.height)<=parseFloat(map.style.height)+1));
      assert.equal(rows.filter(row=>row.dataset.industryMobileBand==='4').length,3);
    }
    assert.ok(!map.classList.contains('registered-cap-treemap'));
    assert.deepEqual([...map.querySelector('[data-industry-sector-key="theme_bitcoin"]').querySelectorAll('[data-industry-symbol]')].map(x=>x.dataset.industrySymbol).sort(),['COIN','IREN','MSTR']);
    assert.equal(new Set(tiles.map(x=>x.dataset.industrySymbol)).size,24);
    assert.ok(tiles.every(tile=>!['RTX','CAT','LIN','WELL','NEE','COP','SCCO','PLD','NEM','SO','EQIX','DUK','HOOD'].includes(tile.dataset.industrySymbol)));
    assert.ok(tiles.every(tile=>parseFloat(tile.style.width)>0&&parseFloat(tile.style.height)>0));
    assert.ok(rows.every(row=>row.querySelector('.industry-map-sector-name').textContent));
    dom.window.close();
  }
});
