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
 assert.equal(out.stale,false);assert.match(res.headers.get('cache-control'),/private/);
});
test('US widget requests real endpoint and shows all ranked stocks and ETFs',async t=>{
 const dom=new JSDOM('<div data-kr-popular-target></div>',{url:'https://gaemigtp-main.pages.dev/',runScripts:'outside-only',pretendToBeVisual:true});
 const w=dom.window, root=w.document.querySelector('[data-kr-popular-target]');t.after(()=>w.close());
 root.getClientRects=()=>[{}];
 w.localStorage.setItem('gaemiGTP_broadcast_popular_market_v1','us');
 const calls=[];w.fetch=async url=>{calls.push(url);return {ok:true,json:async()=>snapshot}};
 w.GaemiGTPUsNewsAi={keywordsFor:s=>s==='TQQQ'?['나스닥 반등']:[]};
 w.eval(readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8'));
 await new Promise(r=>setTimeout(r,20));
 root.querySelector('[data-kr-popular-toggle]').click();
 await new Promise(r=>setTimeout(r,30));
 assert.deepEqual(calls,['/broadcast-data/popular/us']);
 const rows=[...root.querySelectorAll('#krPopularRows > li')];
 assert.equal(rows.length,20);
 assert.equal(rows[2].querySelector('.market-stock-rank').textContent,'03');
 assert.equal(rows[2].querySelector('.market-stock-name').textContent,'나스닥 레버리지 ETF');
 assert.equal(rows[2].querySelector('.kr-popular__price'),null);
 assert.ok(rows[2].querySelector('.kr-popular__quote').classList.contains('kr-popular__quote--rate'));
 assert.ok(rows.every(row=>!row.querySelector('.kr-popular__price')));
 assert.equal(rows[2].querySelector('.kr-popular__rate').textContent,'-3.00%');
 assert.equal(rows[2].querySelector('.kr-popular__issue').textContent,'나스닥 반등');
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
