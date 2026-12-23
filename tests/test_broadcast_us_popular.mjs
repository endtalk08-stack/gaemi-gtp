import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { JSDOM } from 'jsdom';
import { serveUnitedStatesPopularity } from '../functions/broadcast-data/popular/us.js';
const at='2026-12-23T04:30:00+09:00', now=Date.parse(at)+2000;
const items=Array.from({length:20},(_,i)=>({rank:i+1,name:i===2?'나스닥 레버리지 ETF':'종목 '+(i+1),
  symbol:i===2?'TQQQ':'TEST'+(i+1),price:10+i,change_pct:i-5,quote_at:at}));
const snapshot={ok:true,market:'us',window:'1m',rank_as_of:at,items};
const req=()=>new Request('https://gaemigtp-main.pages.dev/broadcast-data/popular/us');
test('US route is private, keeps source ranks and ETF price',async()=>{
 const denied=await serveUnitedStatesPopularity({request:req(),env:{DATA_R2:{get(){assert.fail('private read')}}}},async()=>false,now);
 assert.equal(denied.status,403);
 const env={DATA_R2:{get:async key=>{assert.equal(key,'private/broadcast-popular/us.json');return {size:3000,json:async()=>snapshot};}}};
 const res=await serveUnitedStatesPopularity({request:req(),env},async()=>true,now);
 assert.equal(res.status,200);const out=await res.json();
 assert.equal(out.items.length,20);assert.equal(out.items[2].symbol,'TQQQ');assert.equal(out.items[2].rank,3);
 assert.equal(out.items[2].price,12);assert.equal(out.items[2].change_pct,-3);
 assert.equal(out.items[2].display_name,'TQQQ');assert.equal(out.items[2].sector,'나스닥100');
 assert.equal(out.stale,false);assert.match(res.headers.get('cache-control'),/private/);
});
test('US widget shows short ETF and issuer names, top ten and more without changing source order',async t=>{
 const dom=new JSDOM('<div data-kr-popular-target></div>',{url:'https://gaemigtp-main.pages.dev/',runScripts:'outside-only',pretendToBeVisual:true});
 const w=dom.window, root=w.document.querySelector('[data-kr-popular-target]');t.after(()=>w.close());
 root.getClientRects=()=>[{}];
 w.localStorage.setItem('gaemiGTP_broadcast_popular_market_v1','us');
 const env={DATA_R2:{get:async()=>({size:3000,json:async()=>snapshot})}};const ranked=await(await serveUnitedStatesPopularity({request:req(),env},async()=>true,now)).json();
 const calls=[];w.fetch=async url=>{calls.push(url);return {ok:true,json:async()=>ranked}};
 w.GaemiGTPUsNewsAi={keywordsFor:s=>s==='TQQQ'?['나스닥 반등']:[]};
 w.eval(readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8'));
 await new Promise(r=>setTimeout(r,20));
 root.querySelector('[data-kr-popular-toggle]').click();
 await new Promise(r=>setTimeout(r,30));
 assert.deepEqual(calls,['/broadcast-data/popular/us']);
 let rows=[...root.querySelectorAll('#krPopularRows > li')];
 assert.equal(rows.length,10);assert.equal(rows[0].querySelector('.market-stock-name').textContent,'종목 20');
 root.querySelector('[data-kr-popular-more]').click();
 rows=[...root.querySelectorAll('#krPopularRows > li')];
 assert.equal(rows.length,20);
 const etf=rows.find(row=>row.dataset.popularStock==='TQQQ');
 assert.equal(etf.querySelector('.market-stock-rank').textContent,'18');
 assert.equal(etf.querySelector('.market-stock-name').textContent,'TQQQ');
 assert.equal(etf.querySelector('.kr-popular__sector').textContent,'나스닥100');
 assert.equal(etf.querySelector('.kr-popular__sector').dataset.direction,'down');
 assert.equal(etf.querySelector('.kr-popular__price'),null);
 assert.ok(etf.querySelector('.kr-popular__quote').classList.contains('kr-popular__quote--rate'));
 assert.ok(rows.every(row=>!row.querySelector('.kr-popular__price')));
 assert.equal(etf.querySelector('.kr-popular__rate').textContent,'-3.00%');
 assert.equal(etf.querySelector('.kr-popular__issue').textContent,'나스닥 반등');
 assert.equal(rows[19].querySelector('.market-stock-rank').textContent,'20');
 root.querySelector('[data-kr-popular-toggle]').click();
});

test('domestic and overseas popularity use the same down colour as market cards',()=>{
 const css=readFileSync('frontend/widgets/kr-popular/kr-popular.css','utf8');
 const market=readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css','utf8');
 assert.match(css,/\.kr-popular__rate\[data-direction="down"\]\s*\{\s*color:\s*#7F9CD6;/i);
 assert.match(market,/\.central-widget-card__kospi-change--down\s*\{\s*color:\s*#7F9CD6\s*!important/i);
 assert.match(css,/\.kr-popular__rate\[data-direction="up"\]\s*\{\s*color:\s*#cbb067;/i);
});


test('US sector and ETF display metadata use exact ticker, preserve original names and allow unknowns',async()=>{
 const symbols=['SOXL','SOXS','QQQ','TQQQ','SOXX','KORU','FLD','HTCR','NVDA','MU','AAPL','IONQ','SKHY','SPCX','ANT','TSLA','GOOGL','SNDK','MSFT','UNKNOWN'];
 const actual={...snapshot,items:items.map((r,i)=>({...r,symbol:symbols[i],name:'원본 '+symbols[i]}))};
 const env={DATA_R2:{get:async()=>({size:3000,json:async()=>actual})}};
 const data=await(await serveUnitedStatesPopularity({request:req(),env},async()=>true,now)).json();
 assert.deepEqual(data.items.map(x=>x.rank),actual.items.map(x=>x.rank));
 assert.equal(data.items[0].name,'원본 SOXL');assert.equal(data.items[0].display_name,'SOXL');assert.equal(data.items[0].sector,'반도체');
 assert.equal(data.items[1].sector,'반도체');assert.equal(data.items[5].sector,'한국주식');
 assert.equal(data.items[6].sector,'디지털자산·블록체인');assert.equal(data.items[7].sector,'기업·교육 서비스');
 assert.equal(data.items[8].sector,'반도체');assert.equal(data.items[11].sector,'AI·소프트웨어');
 assert.equal(data.items[19].sector,undefined);assert.equal(data.items[19].display_name,undefined);
});

test('current US popularity snapshot has verified sector labels for six new companies',async()=>{
 const symbols=['SOXL','NVDA','HTCR','AAPL','SKHY','ANT','MU','SPCX','JUNS','SOXS','JDZG','TSLA','AIIO','AMOD','GOOGL','IONQ','TQQQ','QQQ','RETO','VRAX'];
 const actual={...snapshot,items:items.map((r,i)=>({...r,symbol:symbols[i],name:'원본 '+symbols[i]}))};
 const env={DATA_R2:{get:async()=>({size:3000,json:async()=>actual})}};
 const data=await(await serveUnitedStatesPopularity({request:req(),env},async()=>true,now)).json();
 assert.deepEqual(data.items.map(x=>x.rank),actual.items.map(x=>x.rank));
 assert.deepEqual(data.items.map(x=>x.change_pct),actual.items.map(x=>x.change_pct));
 const map=Object.fromEntries(data.items.map(x=>[x.symbol,x.sector]));
 assert.equal(Object.keys(map).length,20);
 assert.ok(Object.values(map).every(x=>typeof x==='string'&&x.length>0));
 assert.equal(map.JUNS,'제약·바이오');
 assert.equal(map.JDZG,'기업·교육 서비스');
 assert.equal(map.AIIO,'운송·물류');
 assert.equal(map.AMOD,'AI·소프트웨어');
 assert.equal(map.RETO,'식품·농축수산');
 assert.equal(map.VRAX,'헬스케어·의료기기');
 const next={...actual,items:actual.items.map((r,i)=>i===19?{...r,symbol:'HIHO',name:'하이웨이 홀딩스'}:r)};
 const nextEnv={DATA_R2:{get:async()=>({size:3000,json:async()=>next})}};
 const later=await(await serveUnitedStatesPopularity({request:req(),env:nextEnv},async()=>true,now)).json();
 assert.equal(later.items[19].sector,'기계·산업장비');
 assert.ok(later.items.every(x=>x.sector));
});
