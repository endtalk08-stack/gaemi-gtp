import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
const read=path=>readFileSync('frontend/'+path,'utf8');
const index=read('index.html'),desk=read('editorial.html'),edit=read('editorial.js');
const ui=read('editorial-shorts.js'),css=read('editorial-shorts.css'),news=read('widgets/news/news-widget.js');
test('the existing editorial grid installs the Shorts widget without putting it on broadcast or public news',()=>{
  assert.match(desk,/editorial-shorts\.js/);
  assert.doesNotMatch(index,/editorial-shorts\.js|editorial-shorts\.css/);
  assert.match(edit,/'editorial-shorts':\{title:'쇼츠',required:true/);
  assert.match(ui,/gsc-head gnw-head/);
  assert.match(ui,/'1080':1920,'1920':1080/);
  assert.match(css,/aspect-ratio:9\/16/);
  assert.match(ui,/data-esh-size-toggle/);
  assert.equal((ui.match(/data-esh-size-choice="(?:1080|1920)"/g)||[]).length,2);
});
test('shorts read the selected detail with existing voice/character and do not enter the broadcast queue',()=>{
  assert.match(news,/data-gnw-editor-single/);
  assert.match(news,/deskControl\?\.selectForShorts\?\.\(item,editorialShortMetadata\(item\)\)/);
  const local= news.slice(news.indexOf('function playEditorialShort('),news.indexOf('function hideBroadcastTalker('));
  assert.match(local,/!IS_EDITORIAL/);
  assert.match(local,/broadcastText\(article\)/);
  assert.match(local,/voiceForBroadcastItem\(directText \?/);
  assert.doesNotMatch(local,/startBroadcast|broadcast\.queue|showBroadcastCaption|BroadcastChannel/);
  assert.match(ui,/playEditorialShort\?\.\(selected\?\.article,setPhase,\{directText:text\}\)/);
  assert.match(ui,/data-esh-script maxlength="1200"/);
  assert.match(local,/directText \|\| \(article \? broadcastText\(article\)/);
  assert.match(ui,/mouth_open\.webp/);
  assert.doesNotMatch(ui,/data-gnw-onair-caption/);
});

test('the optional Shorts rate label accepts and displays literal text',()=>{
  assert.match(ui,/data-esh-rate type="text"/);
  assert.match(ui,/text\('value',wording\)/);
  assert.doesNotMatch(ui,/data-esh-rate type="number"/);
});

test('Shorts controls belong to the draggable widget header and redundant guidance is omitted',()=>{
  const head=ui.match(/head\.innerHTML=.*$/m)?.[0]||'';
  assert.match(head,/data-widget-drag-handle="editorial-shorts"/);
  assert.match(head,/data-esh-play/);
  assert.match(head,/data-esh-full/);
  assert.match(head,/aria-controls="editorialShortsBody"/);
  assert.match(css,/\.esh-head \.gsc-head__title\{flex:1/);
  assert.match(css,/editorial-shorts"\] \{[^}]*background:none/);
  assert.doesNotMatch(ui,/data-esh-dimensions|뉴스 위젯에서 기사를 선택하거나 멘트를 쓰세요/);
  assert.doesNotMatch(edit,/준비됐어요\. 저장한 초안은 자동으로 발행되지 않아요/);
});

test('market chart background reads only selected existing history and can render the same snapshot for recording',async()=>{
  const {runInNewContext}=await import('node:vm');
  const src=read('editorial-market-chart.js'),browser={};
  runInNewContext(src,{window:browser,AbortSignal,Intl,Date});
  const chart=browser.GaemiGTPEditorialMarketChart;
  const now=Date.parse('2027-01-01T05:00:00Z'),t=now-60000;
  const calls=[];
  const fetcher=async(url)=>{calls.push(url);return {ok:true,json:async()=>url.includes('bitget')
    ?{code:'00000',data:[[t,'102','104','100','103'],[t-300000,'100','102','99','101'],[t+600000,'100','102','99','101'],[t-600000,'100','99','98','101']]}
    :{bars:[{openTime:t,close:'103'},{openTime:t-60000,close:'102'},{openTime:t+600000,close:'104'}]}};};
  const one=await chart.load('nasdaq',fetcher,now);
  assert.equal(one.length,1);
  assert.equal(calls.length,1);
  assert.equal(one[0].rows.length,2);
  assert.equal(one[0].rows[0].at,t-300000);
  assert.equal(one[0].rows[1].close,103);
  calls.length=0;
  const all=await chart.load('all',fetcher,now);
  assert.equal(all.length,4);
  assert.equal(new Set(calls).size,4);
  assert.equal(all[2].unit,'USD/oz');
  assert.equal(all[3].symbol,'DXY');
  const ctx={globalAlpha:1,labels:[],strokes:0,rects:0,save(){},restore(){},fillText(v){this.labels.push(v)},beginPath(){},moveTo(){},lineTo(){},stroke(){this.strokes++},fillRect(){this.rects++}};
  assert.equal(chart.draw(ctx,all,1080,1920,'dark'),true);
  assert.ok(ctx.labels.includes('나스닥선물 100')&&ctx.labels.includes('국제 금')&&ctx.labels.includes('달러인덱스'));
  assert.ok(ctx.rects>=2&&ctx.strokes>=12);
  assert.equal(calls.length,4,'drawing preview/recording must not fetch');
  assert.doesNotMatch(src,/setInterval|WebSocket|setTimeout\(/);
  assert.match(desk,/editorial-market-chart\.js/);
  assert.doesNotMatch(index,/editorial-market-chart\.js/);
  assert.match(ui,/market-chart.*해외 시장 차트/);
  assert.match(ui,/GaemiGTPEditorialMarketChart\.draw\(ctx,bg.charts,W,H,model.tone\)/);
  assert.match(ui,/canvas.captureStream\(30\)/);
});

test('two selectable industry blocks reuse one verified heatmap snapshot and render actual cap-weighted tiles',async()=>{
  const {runInNewContext}=await import('node:vm');
  const src=read('editorial-industry-map.js'),browser={};
  runInNewContext(src,{window:browser,AbortSignal,Intl,Date});
  const map=browser.GaemiGTPEditorialIndustryMap;
  const now=Date.parse('2027-01-01T05:00:00Z');
  const fixture={ok:true,items:[
    {key:'software',stocks:[{symbol:'MSFT',name:'마이크로소프트',market_cap_usd:300,change_pct:-2.4},{symbol:'X',name:'미등록 종목',market_cap_usd:1000,change_pct:99},{symbol:'ORCL',name:'오라클',market_cap_usd:60,change_pct:4,stale:true}]},
    {key:'it_hardware',featured_stocks:[{symbol:'AAPL',name:'애플',market_cap_usd:250,change_pct:.5}]},
    {key:'semiconductors',featured_stocks:[{symbol:'NVDA',name:'엔비디아',market_cap_usd:450,change_pct:3.1},{symbol:'MU',name:'마이크론',market_cap_usd:100,change_pct:-1.3},{symbol:'AMD',name:'AMD',change_pct:5}]}
  ]};
  let count=0;
  const raw=await map.load(async(url)=>{count++;assert.equal(url,'/market/us-industries?include_stocks=1&view=heatmap');return {ok:true,json:async()=>fixture};});
  const rows=map.select(raw,['information_technology','theme_semiconductors'],now);
  assert.equal(rows.length,2);
  assert.equal(rows[0].name,'정보기술');assert.equal(rows[1].name,'반도체');
  assert.equal(rows[0].stocks.length,3);assert.equal(rows[1].stocks.length,2);
  assert.equal(rows[0].stocks.find(s=>s.symbol==='ORCL').rate,null);
  assert.equal(rows[1].stocks[0].symbol,'NVDA');
  const cells=map.boxes(rows[1].stocks,0,0,100,100);
  assert.ok(cells[0].w*cells[0].h>cells[1].w*cells[1].h);
  assert.equal(map.color(4),'#6e8e65');assert.equal(map.color(-2),'#814951');assert.equal(map.color(null),'#202228');
  const ctx={globalAlpha:1,labels:[],rects:0,save(){},restore(){},fillText(v){this.labels.push(v)},fillRect(){this.rects++},measureText(v){return {width:v.length*22}}};
  assert.ok(map.draw(ctx,rows,1080,1920,now));
  assert.ok(ctx.labels.includes('정보기술')&&ctx.labels.includes('반도체'));
  assert.ok(ctx.rects>=7);
  map.select(raw,['energy','finance'],now);
  assert.equal(count,1,'changing groups must not refetch');
  assert.doesNotMatch(src,/setInterval|WebSocket/);
  assert.match(desk,/editorial-industry-map\.js/);assert.doesNotMatch(index,/editorial-industry-map\.js/);
  assert.match(ui,/GaemiGTPEditorialIndustryMap\.draw\(ctx,bg.groups,W,H,bg.asOf\)/);
});
