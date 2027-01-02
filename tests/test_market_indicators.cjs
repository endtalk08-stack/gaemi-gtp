const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { JSDOM } = require('jsdom');

test('Dollar Index and WTI use the BiQuote live quote feed and existing movable widget cards', async () => {
  const dom = new JSDOM(
    '<main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main>' +
    '<aside id="leftMarketSidebar"><div class="flex-1 overflow-y-auto"></div></aside>' +
    '<aside id="rightPanel"><div id="rightPanelContent"></div></aside>',
    { url: 'https://example.test/broadcast', runScripts: 'outside-only' }
  );
  const w = dom.window;
  w.setInterval = () => 0;
  Object.defineProperty(w.document, 'hidden', { value: false });
  w.fetch = async url => {
    if (String(url).includes('/latest?')) return {
      ok: true,
      json: async () => ({
        DXY: { mid: 100.2, dayDiffPercent: 0.3, timestamp: new Date().toISOString(), marketState: 'closed', stale: true, quoteAgeSeconds: 600 },
        CLUSDT: { mid: 62.5, dayDiffPercent: -0.4, timestamp: new Date().toISOString(), marketState: 'closed', stale: true, quoteAgeSeconds: 600 }
      })
    };
    if (String(url).includes('/ohlc?')) return { ok: true, json: async () => ({ bars: [] }) };
    throw new Error('Unexpected request: ' + url);
  };
  w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
  w.eval(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js', 'utf8'));
  const dock = w.GaemiGTPWidgetDock;
  dock.initialize();

  for (const id of ['dollar-index', 'wti']) {
    assert.ok(w.GaemiGTPWidgetCatalog[id]);
    assert.equal(dock.add(id), true);
    const card = w.document.querySelector('[data-central-widget-id="' + id + '"]');
    assert.ok(card);
    assert.ok(card.classList.contains('central-widget-card--kospi'));
    assert.equal(card.querySelector('.central-widget-card__kospi-title span').textContent, id === 'dollar-index' ? 'DXY 달러인덱스' : '유가 USDT');
    assert.ok(card.querySelector('[data-market-indicator-value]'));
  }
  assert.equal(w.GaemiGTPWidgetCatalog.vix, undefined);
  for (const id of ['us-2y', 'us-10y']) assert.ok(w.GaemiGTPWidgetCatalog[id]);

  w.eval(readFileSync('frontend/widgets/market-indicators/market-indicators-widget.js', 'utf8'));
  await w.GaemiGTPMarketIndicators.refresh();
  for (const id of ['dollar-index', 'wti']) {
    const card = w.document.querySelector('[data-market-indicator-widget="' + id + '"]');
    assert.ok(card.querySelector('[data-market-indicator-value]').textContent !== '—');
    assert.equal(card.querySelector('[data-market-indicator-source]').textContent, '');
    assert.notEqual(card.querySelector('[data-market-indicator-change]').textContent, '—');
    assert.equal(dock.move(id, 'right'), true);
  }
  dom.window.close();
});

test('Bitcoin currency cards refresh independently and retain but mute quotes after failure', async () => {
  const dom=new JSDOM('<main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main><aside id="leftMarketSidebar"><div class="flex-1 overflow-y-auto"></div></aside><aside id="rightPanel"><div id="rightPanelContent"></div></aside>',
    {url:'https://example.test/broadcast',runScripts:'outside-only'});
  const w=dom.window;w.setInterval=()=>0;
  Object.defineProperty(w.document,'hidden',{value:false,configurable:true});
  let fail=false;const calls=[];
  w.fetch=async url=>{calls.push(url);if(fail)throw new Error('offline');if(String(url).startsWith('https://api.bitget.com/api/v2/mix/market/ticker?')&&String(url).includes('symbol=BTCUSDT'))return {ok:true,json:async()=>({code:'00000',data:[{symbol:'BTCUSDT',lastPr:'50000',open24h:'49019.6078',ts:String(Date.now())}]})};const krw=String(url).endsWith('KRW');return {ok:true,json:async()=>({ok:true,currency:krw?'KRW':'USD',price:krw?70000000:50000,change_pct:krw?-1:2,quote_at:krw?new Date().toISOString():null,retrieved_at:new Date().toISOString()})};};
  for(const path of ['frontend/widgets/catalog/catalog.js','frontend/shell/center-chat/widget-dock/widget-dock.js'])w.eval(readFileSync(path,'utf8'));
  const dock=w.GaemiGTPWidgetDock;dock.initialize();dock.add('btc-usd');dock.add('btc-krw');
  w.eval(readFileSync('frontend/widgets/market-indicators/market-indicators-widget.js','utf8'));
  const api=w.GaemiGTPMarketIndicators;await api.refreshCrypto();
  const card=id=>w.document.querySelector('[data-market-indicator-widget="'+id+'"]');
  assert.equal(card('btc-usd').querySelector('[data-market-indicator-value]').textContent,'$50,000.00');
  assert.equal(card('btc-krw').querySelector('[data-market-indicator-value]').textContent,'₩70,000,000');
  assert.equal(card('btc-usd').querySelector('[data-market-indicator-source]').textContent,'');
  assert.match(card('btc-usd').title,/비트겟.*24시간/);
  assert.ok(calls.some(u=>String(u).includes('symbol=BTCUSDT')));assert.ok(!calls.some(u=>String(u).includes('currency=USD')));
  assert.equal(dock.move('btc-krw','right'),true);
  await new Promise(r=>setImmediate(r));fail=true;await api.refreshCrypto();
  assert.equal(card('btc-usd').querySelector('[data-market-indicator-value]').textContent,'$50,000.00');
  assert.ok(card('btc-usd').classList.contains('central-widget-card--qqq-muted'));
  const before=calls.length;Object.defineProperty(w.document,'hidden',{value:true});await api.refreshCrypto();assert.equal(calls.length,before);
  dom.window.close();
});

test('SOXX USDT uses Bitget live prices with a daily 08:00 KST baseline, while Treasury remains unchanged', async () => {
  const dom=new JSDOM('<main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main><aside id="leftMarketSidebar"><div class="flex-1 overflow-y-auto"></div></aside><aside id="rightPanel"><div id="rightPanelContent"></div></aside>',{url:'https://example.test/broadcast',runScripts:'outside-only'});
  const w=dom.window;w.setInterval=()=>0;Object.defineProperty(w.document,'hidden',{value:false,configurable:true});
  let fail=false, soxxPrice=141.48, soxxSymbol='SOXXUSDT';const calls=[];
  let now=Date.parse('2026-12-07T12:00:00Z');w.Date.now=()=>now;
  w.fetch=async url=>{calls.push(String(url));return {ok:true,json:async()=>{
    if(url==='/market/us-treasury')return {ok:true,rows:[{date:'2026-12-02',y2:4.86,y10:5.07},{date:'2026-12-03',y2:4.86,y10:5.08}]};
    if(fail)throw new Error('offline');
    if(String(url).includes('/market/ticker?')&&String(url).includes('symbol=SOXXUSDT'))return {code:'00000',data:[{symbol:soxxSymbol,lastPr:String(soxxPrice),open24h:'145.0',ts:String(now)}]};
    if(String(url).includes('/market/history-candles?')&&String(url).includes('symbol=SOXXUSDT')){const end=Number(new URL(url).searchParams.get('endTime'));return {code:'00000',data:[[String(end-60000),'143.1','143.3','143.1','143.2','10']]};}
    if(String(url).includes('/market/candles?')&&String(url).includes('symbol=SOXXUSDT'))return {code:'00000',data:[[String(now-600000),'140','141','139','140.5','10'],[String(now-300000),'141','142','140','141.1','10']]};
    assert.equal(url,'/market/us-etf-quotes?indicator=us-10y');
    return {ok:true,indicator:'us-10y',price:5.01,change_pct:-6.4,as_of:'2026-12-04',rows:[{date:'2026-12-03',value:5.08},{date:'2026-12-04',value:5.01}]};
  }};};
  for(const path of ['frontend/widgets/catalog/catalog.js','frontend/shell/center-chat/widget-dock/widget-dock.js'])w.eval(readFileSync(path,'utf8'));
  w.GaemiGTPWidgetDock.initialize();for(const id of ['sox','us-2y','us-10y'])w.GaemiGTPWidgetDock.add(id);
  w.eval(readFileSync('frontend/widgets/market-indicators/market-indicators-widget.js','utf8'));
  const api=w.GaemiGTPMarketIndicators;await api.refreshTreasury();await api.refreshKis();await api.refreshSox();
  const card=id=>w.document.querySelector('[data-market-indicator-widget="'+id+'"]');
  const text=(id,field)=>card(id).querySelector('[data-market-indicator-'+field+']').textContent;
  assert.equal(text('sox','value'),'141.48');assert.equal(text('sox','change'),'-1.20%');assert.equal(text('us-10y','value'),'5.01%');
  assert.equal(card('sox').querySelector('.central-widget-card__kospi-title > span').textContent,'반도체 USDT');
  assert.match(card('sox').title,/비트겟.*SOXXUSDT.*매일 오전 8시/);
  assert.notEqual(card('sox').querySelector('[data-market-indicator-line]').getAttribute('points'),'');
  assert.ok(!calls.some(u=>u.includes('indicator=sox')),'do not query KIS SOX for this card');
  assert.equal(text('us-10y','change'),'-0.07%p');assert.equal(text('us-10y','source'),'');
  assert.match(card('us-10y').title,/한국투자증권.*2026-12-04/);
  assert.equal(text('us-2y','value'),'4.86%');assert.equal(text('us-2y','source'),'');
  for (const id of ['us-2y', 'us-10y']) {
    const status = card(id).querySelector('[data-treasury-close-status]');
    assert.equal(status.textContent, '마감');assert.equal(status.hidden, false);
  }
  assert.equal(card('sox').querySelector('[data-treasury-close-status]'), null);
  assert.match(card('us-2y').title,/미국 재무부.*2026-12-03/);
  now+=5000;soxxPrice=143.2;await api.refreshSox();
  assert.equal(text('sox','value'),'143.20');assert.equal(text('sox','change'),'0.00%');
  assert.equal(calls.filter(u=>u.includes('/market/candles?')).length,1);
  assert.equal(calls.filter(u=>u.includes('/market/history-candles?')).length,1);
  soxxSymbol='SOXUSDT';now+=5000;await api.refreshSox();assert.equal(text('sox','value'),'143.20');assert.ok(card('sox').classList.contains('central-widget-card--qqq-muted'));
  soxxSymbol='SOXXUSDT';fail=true;now+=61000;await api.refreshKis();await api.refreshSox();
  assert.equal(text('sox','value'),'143.20');assert.equal(text('sox','source'),'');assert.match(card('sox').title,/재조회 중/);
  assert.equal(text('us-10y','value'),'5.01%');
  const prior=calls.length;Object.defineProperty(w.document,'hidden',{value:true});await api.refreshSox();assert.equal(calls.length,prior);
  dom.window.close();
});


test('BTC market analysis appears on both currency widgets, not SOXX or IBIT', async () => {
  const dom = new JSDOM(['btc-usd','btc-krw','qqq','sox','ibit','soxx'].map(id => '<article class="central-widget-card--kospi" data-central-widget-id="'+id+'"></article>').join(''), {url:'https://example.test/broadcast',runScripts:'outside-only'});
  const w = dom.window; w.setInterval = () => 0;
  const now = new Date().toISOString();
  const item = (asset, tag, at=now) => ({asset,status:'ok',generated_at:at,keywords:[tag]});
  let items = [item('btc','기관 매수'),item('nasdaq','AI 투자'),item('sox','반도체 수요')];
  w.GaemiGTPUsMacroNews = {load:async()=>[]};
  w.fetch = async () => ({ok:true,json:async()=>({ok:true,items})});
  w.eval(readFileSync('frontend/widgets/market-tags/market-tags.js','utf8'));
  const tags = w.GaemiGTPMarketTags;
  await tags.refresh();
  const line = id => w.document.querySelector('[data-central-widget-id="'+id+'"] [data-market-tags]');
  assert.equal(line('btc-usd').textContent,'기관 매수');
  assert.equal(line('btc-krw').textContent,'기관 매수');
  assert.equal(line('qqq').textContent,'AI 투자');
  for(const id of ['sox','ibit','soxx']) assert.equal(line(id),null);
  items = [item('btc','오래된 뉴스',new Date(Date.now()-25*3600000).toISOString())];
  await tags.refresh();
  assert.equal(line('btc-usd'),null); assert.equal(line('btc-krw'),null);
  dom.window.close();
});


test('Treasury close status is only visible for confirmed daily observations, preserves zero and updates with new data', async () => {
  const dom = new JSDOM(['us-2y','us-10y','sox'].map(id =>
    '<article data-market-indicator-widget="'+id+'"><div class="central-widget-card__kospi-title"><span>'+id+'</span><span data-market-indicator-source hidden></span></div><strong data-market-indicator-value></strong><span data-market-indicator-change></span></article>').join(''),
    {url:'https://example.test/broadcast',runScripts:'outside-only'});
  const w=dom.window;w.setInterval=()=>0;Object.defineProperty(w.document,'hidden',{value:false});
  let now=Date.parse('2026-12-07T15:00:00Z'), official=[], kis=null;
  w.Date.now=()=>now;
  w.GaemiGTPWidgetDock={isActive:id=>['us-2y','us-10y'].includes(id)};
  w.fetch=async url=>({ok:true,json:async()=>url==='/market/us-treasury'?{ok:true,rows:official}:kis});
  w.eval(readFileSync('frontend/widgets/market-indicators/market-indicators-widget.js','utf8'));
  const api=w.GaemiGTPMarketIndicators, card=id=>w.document.querySelector('[data-market-indicator-widget="'+id+'"]');
  const status=id=>card(id).querySelector('[data-treasury-close-status]');
  await api.refreshTreasury();
  for(const id of ['us-2y','us-10y']) {assert.equal(status(id).hidden,true);assert.equal(status(id).textContent,'');}
  official=[{date:'2026-12-03',y2:4.86,y10:5.08},{date:'2026-12-04',y2:4.79,y10:5.01}];
  kis={ok:true,indicator:'us-10y',price:5.02,as_of:'2026-12-07',rows:[{date:'2026-12-04',value:5.01},{date:'2026-12-07',value:5.02}]};
  now+=601000;await api.refreshTreasury();await api.refreshKis();
  assert.equal(status('us-2y').textContent,'마감');
  assert.equal(status('us-10y').hidden,true);
  official.push({date:'2026-12-07',y2:4.79,y10:5.01});
  kis={...kis,price:5.01,rows:[{date:'2026-12-04',value:5.01},{date:'2026-12-07',value:5.01}]};
  now+=601000;await api.refreshTreasury();await api.refreshKis();
  for(const id of ['us-2y','us-10y']){
    assert.equal(status(id).textContent,'마감');assert.equal(status(id).hidden,false);
    assert.equal(card(id).querySelector('[data-market-indicator-change]').textContent,'0.00%p');
    assert.equal(card(id).querySelector('[data-market-indicator-source]').textContent,'');
    assert.equal(card(id).querySelectorAll('[data-treasury-close-status]').length,1);
  }
  assert.equal(status('sox'),null);
  dom.window.close();
});


test('saved BTC KRW and Hynix positions become independent KRX index cards, sharing existing benchmarks', async t=>{
 const dom=new JSDOM('<main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main><aside id="leftMarketSidebar"><div class="flex-1 overflow-y-auto"></div></aside><aside id="rightPanel"><div id="rightPanelContent"></div></aside><div id="leftPluginContent"></div>',{url:'https://example.test/broadcast',runScripts:'outside-only'});
 const w=dom.window,d=w.document;t.after(()=>w.close());w.setInterval=()=>0;Object.defineProperty(d,'hidden',{value:false});
 const saved=['news-feed','btc-krw','skhynix-chart','schedule'];
 w.localStorage.setItem('gaemiGTP_central_widget_dock_broadcast_v2',JSON.stringify(saved));
 w.localStorage.setItem('gaemiGTP_widget_placements_v1',JSON.stringify({'news-feed':'center','btc-krw':'left','skhynix-chart':'right','schedule':'right'}));
 w.localStorage.setItem('gaemiGTP_trading_value_widget_added_v1','true');
 let stamp=Date.now(),data={ok:true,market:'kr',mode:'closed',session_date:'2026-12-29',fixed_quotes_as_of:new Date(stamp).toISOString(),benchmarks:[{id:'kospi',price:4555.12,change_pct:1.23},{id:'kosdaq',price:934.56,change_pct:-0.56},{id:'krx300',price:100,change_pct:0}]};
 const calls=[];w.fetch=async url=>{calls.push(url);assert.equal(url,'/market/us-industries?view=kr-etf-ranks&part=indices');return {ok:true,json:async()=>data};};
 w.GaemiGTPIndustryWidget={peekRank:()=>data,rankPolling:()=>true};
 for(const p of ['frontend/widgets/catalog/catalog.js','frontend/shell/center-chat/widget-dock/widget-dock.js','frontend/shell/left-plugin-sidebar/plugin-sidebar.js'])w.eval(readFileSync(p,'utf8'));
 const dock=w.GaemiGTPWidgetDock;dock.initialize();
 assert.deepEqual(Array.from(dock.getActiveIds()),['news-feed','kospi-index','kosdaq-index','schedule']);
 assert.equal(dock.getPlacement('kospi-index'),'left');assert.equal(dock.getPlacement('kosdaq-index'),'right');
 assert.equal(dock.getPlacement('schedule'),'right');
 assert.equal(d.querySelector('[data-central-widget-id="btc-krw"],[data-central-widget-id="skhynix-chart"]'),null);
 assert.equal(d.querySelector('[data-plugin-widget-id="btc-krw"],[data-plugin-widget-id="skhynix-chart"]'),null);
 assert.ok(d.querySelector('[data-plugin-widget-id="kospi-index"]'));assert.ok(d.querySelector('[data-plugin-widget-id="kosdaq-index"]'));
 w.eval(readFileSync('frontend/widgets/market-indicators/market-indicators-widget.js','utf8'));
 const api=w.GaemiGTPMarketIndicators;
 const price=id=>d.querySelector('[data-market-indicator-widget="'+id+'"] [data-market-indicator-value]').textContent;
 const pct=id=>d.querySelector('[data-market-indicator-widget="'+id+'"] [data-market-indicator-change]').textContent;
 await api.refreshKrIndices();
 assert.equal(price('kospi-index'),'4,555.12');assert.equal(pct('kospi-index'),'+1.23%');
 assert.equal(price('kosdaq-index'),'934.56');assert.equal(pct('kosdaq-index'),'-0.56%');
 assert.equal(calls.length,1,'index cards use one independent request, never the stock or rank response');
 w.GaemiGTPIndustryWidget=undefined;
 await api.refreshKrIndices();await api.refreshKrIndices();
 assert.equal(calls.length,1,'standalone cards share one cached existing endpoint request');
 assert.equal(price('kospi-index'),'4,555.12');assert.equal(price('kosdaq-index'),'934.56');
 assert.equal(dock.move('kosdaq-index','center'),true);
 assert.equal(dock.getPlacement('kosdaq-index'),'center');
});

test('SOXX boundary resets at 8 KST Saturday, Sunday and Monday and never uses rolling 24h when the baseline is missing',async()=>{
 const dom=new JSDOM('<article data-market-indicator-widget="sox"><span data-market-indicator-value></span><span data-market-indicator-change></span></article>',{url:'https://example.test',runScripts:'outside-only'});
 const w=dom.window;w.setInterval=()=>0;Object.defineProperty(w.document,'hidden',{value:false});
 w.GaemiGTPWidgetDock={isActive:id=>id==='sox'};
 let now=Date.parse('2026-12-25T22:59:00Z'),price=140,missing=false;const history=[];
 w.Date.now=()=>now;
 w.fetch=async url=>({ok:true,json:async()=>{
  if(url.includes('/market/ticker?'))return {code:'00000',data:[{symbol:'SOXXUSDT',lastPr:String(price),open24h:'200',ts:String(now)}]};
  if(url.includes('/market/history-candles?')){
   const end=Number(new URL(url).searchParams.get('endTime'));history.push(end);
   return {code:'00000',data:missing?[[String(end-120000),'99','99','99','99','10']]:[[String(end-60000),'139','140','139','140','10']]};
  }
  if(url.includes('/market/candles?'))return {code:'00000',data:[]};
  throw Error('unexpected request '+url);
 }});
 w.eval(readFileSync('frontend/widgets/market-indicators/market-indicators-widget.js','utf8'));
 const api=w.GaemiGTPMarketIndicators,change=()=>w.document.querySelector('[data-market-indicator-change]').textContent,value=()=>w.document.querySelector('[data-market-indicator-value]').textContent;
 await api.refreshSox();assert.equal(change(),'0.00%');
 for(const time of ['2026-12-25T23:00:00Z','2026-12-26T23:00:00Z','2026-12-27T23:00:00Z']){
  now=Date.parse(time);price=142;await api.refreshSox();assert.equal(change(),'+1.43%');assert.equal(history.at(-1),now);
  now+=5000;await api.refreshSox();assert.equal(history.at(-1),now-5000);
 }
 assert.equal(history.length,4,'one successful baseline every calendar day');
 now=Date.parse('2026-12-28T23:00:00Z');missing=true;price=145;await api.refreshSox();
 assert.equal(value(),'145.00');assert.equal(change(),'—','no wrong 24h or prior-day rate');assert.equal(history.length,5);
 now+=5000;await api.refreshSox();assert.equal(history.length,5);
 now+=60000;missing=false;await api.refreshSox();assert.equal(change(),'+3.57%');assert.equal(history.length,6);
 dom.window.close();
});

test('Treasury new-year endpoint failure still serves the last official 2-year close', async () => {
  const { loadCurve, parseCurve } = await import('../functions/market/us-treasury.js');
  const csv = 'Date,"2 Yr","10 Yr"\n12/31/2026,4.98,5.21\n12/30/2026,4.83,5.06';
  const prior = parseCurve(csv);
  const calls = [];
  let rejectNewYear;
  const current = new Promise((_, reject) => { rejectNewYear = reject; });
  const pending = loadCurve(new Date('2027-01-02T10:00:00Z'), async y => {
    calls.push(y);
    if (y === 2027) return current;
    assert.equal(y, 2026);
    return prior;
  });
  assert.deepEqual(calls, [2027, 2026], 'prior-year data is fetched before the current-year failure');
  rejectNewYear(new Error('treasury_http_504'));
  const rows = await pending;
  assert.deepEqual(rows, [
    {date:'2026-12-30',y2:4.83,y10:5.06},
    {date:'2026-12-31',y2:4.98,y10:5.21}
  ]);
  assert.equal((rows.at(-1).y2 - rows.at(-2).y2).toFixed(2), '0.15');
});

test('Treasury keeps each year in order and does not fetch previous year outside carry-over when sufficient', async () => {
  const { loadCurve } = await import('../functions/market/us-treasury.js');
  const finalPrior = {date:'2026-12-31', y2:4.98, y10:5.21};
  const firstCurrent = {date:'2027-01-04', y2:4.99, y10:5.22};
  assert.deepEqual(await loadCurve(new Date('2027-01-04T20:00:00Z'), async y =>
    y === 2027 ? [firstCurrent] : [finalPrior]), [finalPrior, firstCurrent]);
  const calls = [];
  const full = Array.from({length:30}, (_,i) => ({date:'2027-03-'+String(i+1).padStart(2,'0'),y2:4.99,y10:5.22}));
  assert.deepEqual(await loadCurve(new Date('2027-03-31T20:00:00Z'), async y => { calls.push(y); return full; }), full);
  assert.deepEqual(calls, [2027]);
});
