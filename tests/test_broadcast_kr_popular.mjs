import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { runInNewContext } from 'node:vm';
import { serveKoreanPopularity } from '../functions/broadcast-data/popular/kr.js';

const req = () => new Request('https://gaemigtp-main.pages.dev/broadcast-data/popular/kr');

test('anonymous callers cannot read R2 or popularity rows', async () => {
  const response = await serveKoreanPopularity({request:req(),env:{DATA_R2:{get(){assert.fail('private R2 read');}}}});
  assert.equal(response.status,403);
});

test('owner gets twenty whitelisted fields, stale after three minutes, never prices',async()=>{
  const time=Date.parse('2026-12-21T00:30:00Z');
  const items=Array.from({length:20},(_,i)=>({rank:i+1,name:'Test '+i,price:123,change_pct:i-3}));
  const env={DATA_R2:{get:async key=>{
    if (key.endsWith('kr-company-profiles.json')) return null;
    assert.equal(key,'private/broadcast-popular/kr.json');
    return {size:1000,json:async()=>({ok:true,market:'kr',window:'1m',rank_as_of:new Date(time).toISOString(),items})};
  }}};
  const request=req();
  const res=await serveKoreanPopularity({request,env},async()=>true,time+181000);
  assert.equal(res.status,200);
  assert.match(res.headers.get('cache-control'),/no-store/);
  const json=await res.json();
  assert.equal(json.items.length,20);
  assert.equal(json.stale,true);
  assert.equal(json.items[0].change_pct,-3);
  assert.equal(json.items[0].price,undefined);
});

test('news page excludes the plugin and its loader, domestic quote omits price',()=>{
  const html=readFileSync('frontend/index.html','utf8');
  const catalog=readFileSync('frontend/widgets/catalog/catalog.js','utf8');
  const card=readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8');
  assert.match(html,/if \(window\.GaemiGTPPageMode === 'broadcast' && window\.GaemiGTPWidgetCatalog/);
  const dock=readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js','utf8');
  assert.match(dock,/data-kr-popular-target class="gtv".*위젯을 불러오는 중/);
  assert.doesNotMatch(catalog.match(/const NEWS_PAGE_WIDGETS = .*;/)[0],/kr-popular/);
  assert.match(card,/if \(market === 'us'\) quote\.append\(price\)/);
  assert.doesNotMatch(card,/if \(!preview && market === 'us'\) \{ paint\(null, false\); return; \}/);
});

test('domestic rankings including retained rows show no update caption and preserve the horizontal market menu',()=>{
  const card=readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8');
  assert.doesNotMatch(card,/kr-popular__note|순위 기준|최근 1분 조회/);
  assert.match(card,/message.hidden = !notice/);
  assert.doesNotMatch(card,/업데이트 지연|이전 데이터/);
  assert.match(card,/else if \(!rows\.length\) notice/);
  assert.match(card,/!signal\.aborted\) paint\(last, true\)/);
  assert.match(card,/data-kr-popular-market-toggle/);
});

test('ranking title puts the selected market after 인기순위',()=>{
  const card=readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8');
  assert.match(card,/data-kr-popular-title>인기순위 국내/);
  assert.match(card,/textContent = '인기순위 ' \+ markets\[market\]\.label/);
});

test('popularity starts folded on reload and fetches as soon as the panel can be seen', async()=>{
  const source=readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8');
  function mount(){
    const els=new Map(), classes=new Set(), requests=[], events=new Map(), intervals=new Set();
    let showing=false, mounted=false, resized, appliedTimeout;
    const element=()=>({
      children:[],dataset:{},classList:{add(){}},textContent:'',
      setAttribute(key,value){this[key]=value;}, addEventListener(key,fn){this[key]=fn;},
      replaceChildren(){this.children=[];}, append(...nodes){this.children.push(...nodes);},
      closest(){return widget;},
    });
    const widget={
      isConnected:true,getClientRects:()=>showing?[{}]:[],
      classList:{contains:c=>classes.has(c),toggle(c,on){if(on)classes.add(c);else classes.delete(c);}},
      set innerHTML(_){mounted=true;},
      querySelector(sel){if(!mounted)return null;if(!els.has(sel))els.set(sel,element());return els.get(sel);},
      querySelectorAll:()=>[],
    };
    const document={readyState:'complete',hidden:false,querySelector:()=>widget,createElement:element,addEventListener(){}};
    const window={addEventListener:(name,fn)=>events.set(name,fn)};
    runInNewContext(source,{document,window,URLSearchParams,AbortController,localStorage:{getItem:()=>null},
      location:{hostname:'gaemigtp-main.pages.dev',search:''},ResizeObserver:class{
        constructor(fn){ resized=fn; } observe(){} disconnect(){}
      },setTimeout(fn){appliedTimeout=fn;return 1;},clearTimeout(){appliedTimeout=null;},
      setInterval(fn){intervals.add(fn);return fn;},clearInterval:fn=>intervals.delete(fn),
      fetch(url,{signal}){
        return new Promise((resolve,reject)=>{
          signal.addEventListener('abort',()=>reject(new Error('aborted')),{once:true});
          requests.push({url,signal,resolve});
        });
      },
    });
    const toggle=widget.querySelector('[data-kr-popular-toggle]');
    return {requests,intervals,toggle,rows:widget.querySelector('.kr-popular__rows'),
      message:widget.querySelector('.kr-popular__message'),
      show(){showing=true;resized();},click(){toggle.click({currentTarget:toggle});},
      timeout(){appliedTimeout();}};
  }
  const first=mount();
  assert.equal(first.toggle['aria-expanded'],'false');
  assert.equal(first.message.hidden,true);
  assert.equal(first.rows.hidden,true);
  assert.equal(first.intervals.size,0);
  first.show();
  assert.equal(first.requests.length,0);
  first.click();
  assert.equal(first.requests.length,1);
  assert.equal(first.requests[0].url,'/broadcast-data/popular/kr');
  first.requests[0].resolve({ok:true,json:async()=>({ok:true,market:'kr',items:[{rank:1,name:'안랩',change_pct:2}]})});
  await new Promise(setImmediate);
  assert.equal(first.rows.children.length,1);
  assert.equal(first.message.hidden,true);
  first.click();
  assert.equal(first.intervals.size,0);
  const reloaded=mount();
  reloaded.click();
  assert.equal(reloaded.requests.length,0);
  reloaded.show();
  assert.equal(reloaded.requests.length,1);
  reloaded.timeout();
  await new Promise(setImmediate);
  assert.equal(reloaded.requests[0].signal.aborted,true);
  assert.match(reloaded.message.textContent,/아직 키움/);
  reloaded.click();
  assert.equal(reloaded.message.hidden,true);
});

test('broadcast desktop popularity name matches market-card title without resizing quotes or issues',()=>{
 const shared=readFileSync('frontend/widgets/trading-value/trading-value.css','utf8');
 const popular=readFileSync('frontend/widgets/kr-popular/kr-popular.css','utf8');
 assert.match(shared,/\.gtv \.market-stock-name\s*\{[^}]*font-size:\s*15px/);
 assert.match(shared,/\.gtv \.market-stock-issue\s*\{[^}]*font-size:\s*var\(--gtp-quote-size, 16px\)/);
 assert.match(popular,/@media \(min-width: 768px\)\s*\{\s*:root\[data-broadcast-market-layout\] \.gtv\.kr-popular #krPopularRows \.market-stock-name\s*\{\s*font-size:\s*21px;\s*\}/);
 const market=readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css','utf8');
 assert.match(market,/\.central-widget-card__kospi-change\s*\{\s*font-size: 21px !important;/);
 assert.doesNotMatch(popular,/\.kr-popular__issue\s*\{[^}]*font-size:/);
 assert.match(popular,/\.kr-popular__quote\s*\{[^}]*font-size:\s*clamp\(13px, 4\.25cqi, 21px\)/);
});

test('desktop broadcast rankings share one row height and gap regardless of news, without changing rank',()=>{
 const css=readFileSync('frontend/widgets/trading-value/trading-value.css','utf8');
 const html=readFileSync('frontend/index.html','utf8');
 assert.match(html,/GaemiGTPPageMode === 'broadcast' && window\.GaemiGTPWidgetCatalog[^\n]+\n\s+document\.documentElement\.setAttribute\('data-broadcast-rank-grid'/);
 assert.match(css,/--broadcast-rank-row-height:\s*54px/);
 assert.match(css,/#marketRankingList > \.market-stock-row,\s*:root\[data-broadcast-rank-grid\] \.gtv\.kr-popular #krPopularRows > \.market-stock-row \{\s*height:\s*var\(--broadcast-rank-row-height\)/);
 assert.match(css,/#marketRankingList,\s*:root\[data-broadcast-rank-grid\] \.gtv\.kr-popular #krPopularRows \{\s*gap:\s*var\(--broadcast-rank-row-gap\)/);
 assert.match(readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8'),/String\(item\.rank\)\.padStart/);
});

test('broadcast reads newer evening ranks without overwriting closing snapshot and prefers next-day regular rank',async()=>{
  const close=Date.parse('2026-12-22T06:30:00Z');
  const late=Date.parse('2026-12-22T07:16:00Z');
  const next=Date.parse('2026-12-23T00:00:00Z');
  let baseTime=close, lateTime=late, reads=[];
  const env={DATA_R2:{get:async key=>{
    reads.push(key);
    const time=key.endsWith('kr-after-hours.json')?lateTime:baseTime;
    return {size:1000,json:async()=>({ok:true,market:'kr',window:'1m',rank_as_of:new Date(time).toISOString(),
      items:Array.from({length:20},(_,i)=>({rank:i+1,name:'Test '+i,change_pct:time===late?3:2}))})};
  }}};
  const read=async now=>(await serveKoreanPopularity({request:req(),env},async()=>true,now)).json();
  const evening=await read(late+30000);
  assert.equal(evening.rank_as_of,new Date(late).toISOString());
  assert.equal(evening.items[0].change_pct,3);
  assert.equal(baseTime,close);
  baseTime=next;reads=[];
  const morning=await read(next+30000);
  assert.equal(morning.rank_as_of,new Date(next).toISOString());
  assert.deepEqual(reads,['private/broadcast-popular/kr.json','private/broadcast-popular/kr-company-profiles.json']);
  baseTime=close;lateTime=late+86400000;
  assert.equal((await read(late+30000)).rank_as_of,new Date(close).toISOString());
});
