import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { runInNewContext } from 'node:vm';
import { JSDOM } from 'jsdom';
import { serveKoreanPopularity } from '../functions/broadcast-data/popular/kr.js';

const req = () => new Request('https://gaemigtp-main.pages.dev/broadcast-data/popular/kr');

test('reader rejects closed-day rankings and delayed-open false snapshots',async()=>{
  for(const stamp of ['2026-12-31T15:30:00+09:00','2027-01-01T09:21:00+09:00','2027-01-04T09:59:00+09:00']){
    const now=Date.parse(stamp);
    const data={ok:true,market:'kr',window:'1m',rank_as_of:stamp,items:Array.from({length:20},(_,i)=>({rank:i+1,name:'Test '+i,change_pct:1}))};
    const env={DATA_R2:{get:async()=>({size:1000,json:async()=>data})}};
    const res=await serveKoreanPopularity({request:req(),env},async()=>true,now);
    assert.equal(res.status,503);
  }
});

test('reader retains a genuine previous close when newer snapshot is invalid',async()=>{
  const valid='2026-12-30T20:00:00+09:00', invalid='2027-01-01T09:21:00+09:00';
  const env={DATA_R2:{get:async key=>{
    if(key.endsWith('kr-company-profiles.json'))return null;
    const stamp=key.endsWith('kr-after-hours.json')?valid:invalid;
    return {size:1000,json:async()=>({ok:true,market:'kr',window:'1m',rank_as_of:stamp,
      items:Array.from({length:20},(_,i)=>({rank:i+1,name:'Test '+i,change_pct:1}))})};
  }}};
  const res=await serveKoreanPopularity({request:req(),env},async()=>true,Date.parse(invalid));
  assert.equal(res.status,200);
  const data=await res.json();
  assert.equal(data.rank_as_of,valid);
  assert.equal(data.stale,true);
});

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
  assert.match(card,/quote\.append\(change\)/);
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
  assert.equal(reloaded.message.textContent,'데이터 없음');
  reloaded.click();
  assert.equal(reloaded.message.hidden,true);
});

test('broadcast desktop popularity name matches market-card title without resizing quotes; broadcast news matches title size',()=>{
 const shared=readFileSync('frontend/widgets/trading-value/trading-value.css','utf8');
 const popular=readFileSync('frontend/widgets/kr-popular/kr-popular.css','utf8');
 assert.match(shared,/\.gtv \.market-stock-name\s*\{[^}]*font-size:\s*15px/);
 assert.match(shared,/\.gtv \.market-stock-issue\s*\{[^}]*font-size:\s*var\(--gtp-quote-size, 16px\)/);
 assert.match(popular,/@media \(min-width: 768px\)\s*\{\s*:root\[data-broadcast-market-layout\] \.gtv\.kr-popular #krPopularRows \.market-stock-name\s*\{\s*font-size:\s*21px;\s*\}/);
 const market=readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css','utf8');
 assert.match(market,/\.central-widget-card__kospi-change\s*\{\s*font-size: 21px !important;/);
 assert.match(popular,/\.gtv\.kr-popular--typography #krPopularRows \.kr-popular__issue\{font-size:21px;line-height:24px;min-height:24px;font-weight:400\}/);
 assert.match(popular,/\.kr-popular__quote\s*\{[^}]*font-size:\s*clamp\(13px, 4\.25cqi, 21px\)/);
});

test('desktop broadcast rankings inherit the same row minimum and gap without changing rank',()=>{
 const css=readFileSync('frontend/widgets/trading-value/trading-value.css','utf8');
 const popular=readFileSync('frontend/widgets/kr-popular/kr-popular.css','utf8');
 assert.match(css,/\.gtv #krPopularRows,\s*\.gtv #marketRankingList \{ display: grid; gap: 8px;/);
 assert.match(css,/\.gtv #krPopularRows > \.market-stock-row,\s*\.gtv #marketRankingList > \.market-stock-row \{\s*height: auto; min-height: 56px;/);
 assert.doesNotMatch(popular,/\.kr-popular__headline--sector\s*\{[^}]*\bheight:/);
 assert.match(readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8'),/String\(displayedRank\)\.padStart/);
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

test('domestic rank attaches only existing sector labels and leaves unmatched stocks blank',async()=>{
  const now=Date.parse('2026-12-23T08:38:00+09:00');
  const names=['삼성전자','LS에코에너지','삼성전자우','미등록','안랩','SK하이닉스','현대차','강원에너지','포스코엠텍','고려아연'];
  const rank={ok:true,market:'kr',window:'1m',rank_as_of:new Date(now).toISOString(),items:names.map((name,i)=>({name,rank:i+1,change_pct:i-1,sector:'잘못된 분류'}))};
  const registry={ok:true,taxonomy_version:'0.1.0-review',items:{'229640':{ticker:'229640',name:'LS에코에너지',intro:'전력 케이블을 제조한다.',sector_id:'power',sector_label:'전력·전기설비',theme_ids:['power_cable'],theme_labels:['전력 케이블']}}};
  const env={DATA_R2:{get:async key=>({size:3000,json:async()=>key.endsWith('kr-company-profiles.json')?registry:rank})}};
  const res=await serveKoreanPopularity({request:req(),env},async()=>true,now);
  const data=await res.json();
  assert.equal(data.items[0].sector,'반도체');
  assert.equal(data.items[1].sector,'전력·전기설비');
  assert.equal(data.items[2].sector,undefined);
  assert.equal(data.items[3].sector,undefined);
  assert.equal(data.items[4].sector,'사이버보안');
  assert.deepEqual(Object.keys(data.items[1]).sort(),['change_pct','name','rank','sector','themes']);
  assert.deepEqual(data.items[0].themes,['HBM','DRAM','파운드리']);
  assert.deepEqual(data.items[1].themes,['전력 케이블']);
  assert.equal(data.items[2].themes,undefined);
  assert.equal(data.items[3].themes,undefined);
  assert.deepEqual(data.items.map(x=>x.rank),rank.items.map(x=>x.rank));
  const degraded=await serveKoreanPopularity({request:req(),env:{DATA_R2:{get:async key=>{if(key.endsWith('kr-company-profiles.json'))throw Error('unavailable');return {size:3000,json:async()=>rank};}}}},async()=>true,now);
  assert.equal(degraded.status,200);
  assert.equal((await degraded.json()).items[0].sector,'반도체');
});

test('domestic sector is inline, matches rate direction, leaves keywords and market toggle intact', async t=>{
  const dom=new JSDOM('<div data-kr-popular-target></div>',{url:'https://gaemigtp-main.pages.dev/',runScripts:'outside-only',pretendToBeVisual:true});
  const w=dom.window,root=w.document.querySelector('[data-kr-popular-target]');t.after(()=>w.close());
  root.getClientRects=()=>[{}];
  const items=[{rank:1,name:'삼성전자',sector:'반도체',change_pct:-0.06},{rank:2,name:'LS에코에너지',sector:'전력·전기설비',change_pct:24.37},{rank:3,name:'미등록',change_pct:2}];
  w.fetch=async url=>({ok:true,json:async()=>({ok:true,market:url.endsWith('/us')?'us':'kr',items:url.endsWith('/us')?items.map(({sector,...x})=>x):items})});
  w.GaemiGTPUsMacroNews={rows:()=>[{article_format:'kr_popular_published_summary',stock_name:'삼성전자',published_at:new Date().toISOString(),keyword:'HBM 투자'}]};
  w.eval(readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8'));
  await new Promise(r=>setTimeout(r,20));
  root.querySelector('[data-kr-popular-toggle]').click();
  await new Promise(r=>setTimeout(r,20));
  const rows=[...root.querySelectorAll('#krPopularRows > li')];
  assert.deepEqual(rows.map(r=>r.querySelector('.market-stock-name').textContent),['삼성전자','LS에코에너지','미등록']);
  assert.deepEqual(rows.map(r=>r.querySelector('.market-stock-rank').textContent),['01','02','03']);
  assert.equal(root.querySelectorAll('.market-stock-logo, .market-stock-logo-fallback').length,0);
  assert.deepEqual([...rows[0].querySelector('.kr-popular__headline').children].map(n=>n.textContent),['삼성전자','반도체','-0.06%']);
  assert.equal(rows[0].querySelector('.kr-popular__sector').dataset.direction,'down');
  assert.equal(rows[1].querySelector('.kr-popular__sector').dataset.direction,'up');
  assert.equal(rows[2].querySelector('.kr-popular__sector'),null);
  assert.equal(rows[0].querySelector('.kr-popular__issue').textContent,'HBM 투자');
  root.querySelector('[data-kr-popular-market="us"]').click();
  await new Promise(r=>setTimeout(r,20));
  assert.equal(root.querySelector('.kr-popular__sector'),null);
  assert.equal(root.querySelectorAll('.market-stock-logo, .market-stock-logo-fallback').length,0);
  const css=readFileSync('frontend/widgets/kr-popular/kr-popular.css','utf8');
  assert.match(css,/grid-template-columns: 22px minmax\(0, 1fr\)/);
  assert.match(css,/grid-column: 2 \/ -1/);
  assert.ok(css.includes('.kr-popular__sector[data-direction="up"] { color: #cbb067; }'));
  assert.ok(css.includes('.kr-popular__sector[data-direction="down"] { color: #7F9CD6; }'));
});


test('domestic minute refresh preserves source rank, animates one rank move, ignores rate-only changes', async t=>{
  const dom=new JSDOM('<div data-kr-popular-target></div>',{url:'https://gaemigtp-main.pages.dev/',runScripts:'outside-only',pretendToBeVisual:true});
  const w=dom.window,root=w.document.querySelector('[data-kr-popular-target]');t.after(()=>w.close());
  root.getClientRects=()=>[{}];
  let tick,delay,requests=0;
  w.setInterval=(fn,ms)=>{tick=fn;delay=ms;return 1;};
  w.clearInterval=()=>{};
  const animations=[];
  w.HTMLElement.prototype.getBoundingClientRect=function(){return {top:[...this.parentNode.children].indexOf(this)*60};};
  w.HTMLElement.prototype.animate=function(frames,opts){animations.push({name:this.dataset.popularStock,frames,opts});};
  let items=[{rank:4,name:'A',change_pct:-2},{rank:1,name:'B',change_pct:5},{rank:2,name:'C',change_pct:1},{rank:3,name:'D',change_pct:1}];
  w.fetch=async()=>{requests++;return {ok:true,json:async()=>({ok:true,market:'kr',items})};};
  w.eval(readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8'));
  await new Promise(r=>setTimeout(r,20));
  root.querySelector('[data-kr-popular-toggle]').click();
  await new Promise(r=>setTimeout(r,20));
  const names=()=>[...root.querySelectorAll('#krPopularRows li')].map(row=>row.querySelector('.market-stock-name').textContent);
  const ranks=()=>[...root.querySelectorAll('#krPopularRows li')].map(row=>row.querySelector('.market-stock-rank').textContent);
  assert.deepEqual(names(),['B','C','D','A']);assert.deepEqual(ranks(),['01','02','03','04']);
  assert.equal(delay,60000); assert.equal(requests,1);assert.equal(animations.length,0);
  const originalA=[...root.querySelectorAll('#krPopularRows li')].find(row=>row.dataset.popularStock==='A');
  items=[{rank:1,name:'A',change_pct:-2},{rank:4,name:'B',change_pct:5},{rank:2,name:'C',change_pct:1},{rank:3,name:'D',change_pct:1}];
  tick();await new Promise(r=>setTimeout(r,20));
  assert.deepEqual(names(),['A','C','D','B']);assert.deepEqual(ranks(),['01','02','03','04']);
  assert.equal(requests,2);assert.deepEqual(animations.map(a=>a.name),['A']);
  assert.equal(root.querySelector('#krPopularRows li'),originalA);
  assert.equal(animations[0].frames[0].transform,'translateY(180px)');
  assert.equal(animations[0].opts.duration,1900);assert.match(animations[0].frames[0].boxShadow,/#cbb067/);
  animations.length=0;
  tick();await new Promise(r=>setTimeout(r,20));assert.equal(animations.length,0);
  items=items.map(x=>x.name==='A'?{...x,change_pct:7}:x);
  tick();await new Promise(r=>setTimeout(r,20));assert.equal(animations.length,0);assert.equal(root.querySelector('#krPopularRows li'),originalA);
});


test('Both markets default to top ten from twenty and more exposes 11–20', async t=>{
 const dom=new JSDOM('<div data-kr-popular-target></div>',{url:'https://gaemigtp-main.pages.dev/',runScripts:'outside-only',pretendToBeVisual:true});
 const w=dom.window,root=w.document.querySelector('[data-kr-popular-target]');t.after(()=>w.close());
 root.getClientRects=()=>[{}];
 const items=Array.from({length:20},(_,i)=>({rank:i+1,name:'종목'+(i+1),change_pct:i-10}));
 w.fetch=async url=>({ok:true,json:async()=>({ok:true,market:url.endsWith('/us')?'us':'kr',items})});
 w.eval(readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8'));
 await new Promise(r=>setTimeout(r,20));root.querySelector('[data-kr-popular-toggle]').click();await new Promise(r=>setTimeout(r,20));
 const rows=()=>[...root.querySelectorAll('#krPopularRows li')];
 const names=()=>rows().map(r=>r.querySelector('.market-stock-name').textContent);
 const ranks=()=>rows().map(r=>r.querySelector('.market-stock-rank').textContent);
 const more=root.querySelector('[data-kr-popular-more]');
 assert.equal(rows().length,10);assert.equal(names()[0],'종목1');assert.equal(names()[9],'종목10');
 assert.deepEqual(ranks(),Array.from({length:10},(_,i)=>String(i+1).padStart(2,'0')));
 assert.equal(more.hidden,false);assert.equal(more.textContent,'더보기');
 more.click();assert.equal(rows().length,20);assert.equal(names()[19],'종목20');assert.equal(ranks()[19],'20');assert.equal(more.textContent,'접기');
 more.click();assert.equal(rows().length,10);
 root.querySelector('[data-kr-popular-market="us"]').click();await new Promise(r=>setTimeout(r,20));
 assert.equal(rows().length,10);assert.equal(names()[0],'종목1');assert.equal(more.hidden,false);
 more.click();assert.equal(rows().length,20);assert.equal(names()[19],'종목20');
});

test('broadcast detail slots retain taxonomy plus two articles without extra requests',async t=>{
 const dom=new JSDOM('<div data-kr-popular-target></div>',{url:'https://gaemigtp-main.pages.dev/broadcast',runScripts:'outside-only',pretendToBeVisual:true});
 const w=dom.window,root=w.document.querySelector('[data-kr-popular-target]');t.after(()=>w.close());
 w.GaemiGTPPageMode='broadcast';root.getClientRects=()=>[{}];
 const delays=new Map(), nativeTimeout=w.setTimeout.bind(w), nativeClear=w.clearTimeout.bind(w);
 let serial=100000, requests=0;
 w.setTimeout=(fn,ms)=>{if(ms===4000||ms===6000){const id=++serial;delays.set(id,{fn,ms});return id;}return nativeTimeout(fn,ms);};
 w.clearTimeout=id=>{if(!delays.delete(id))nativeClear(id);};
 const advance=ms=>{const found=[...delays].find(([,v])=>v.ms===ms);assert.ok(found);delays.delete(found[0]);found[1].fn();};
 const items=[{rank:1,name:'삼성전자',sector:'반도체',themes:['HBM','DRAM'],change_pct:2},{rank:2,name:'안랩',sector:'사이버보안',themes:['정보보안'],change_pct:1},{rank:3,name:'미등록',change_pct:0},{rank:4,name:'기사만',change_pct:1}];
 w.fetch=async()=>{requests++;return {ok:true,json:async()=>({ok:true,market:'kr',items})};};
 let news=[{article_format:'kr_popular_published_summary',stock_name:'삼성전자',published_at:new Date().toISOString(),keyword:'HBM 공급 확대'},{article_format:'kr_popular_published_summary',stock_name:'삼성전자',published_at:new Date(Date.now()-1000).toISOString(),keyword:'신규 반도체 투자'},{article_format:'kr_popular_published_summary',stock_name:'기사만',published_at:new Date().toISOString(),keyword:'신규 계약'}];
 w.GaemiGTPUsMacroNews={rows:()=>news};
 w.eval(readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8'));
 await new Promise(r=>setTimeout(r,20));root.querySelector('[data-kr-popular-toggle]').click();await new Promise(r=>setTimeout(r,20));
 const rows=[...root.querySelectorAll('#krPopularRows > li')];
 const tag=i=>rows[i].querySelector('.kr-popular__taxonomy'),issue=i=>rows[i].querySelector('.kr-popular__issue');
 assert.equal(rows.length,4);assert.equal(tag(0).querySelector('.kr-popular__taxonomy-sector').textContent,'반도체');assert.equal(tag(0).querySelector('.kr-popular__taxonomy-themes').textContent,'HBM · DRAM');
 assert.equal(tag(0).hidden,false);assert.equal(issue(0).hidden,false);assert.equal(issue(0).textContent,'HBM 공급 확대');assert.equal(rows[0].querySelector('.kr-popular__issue-secondary').textContent,'신규 반도체 투자');
 assert.equal(tag(1).hidden,false);assert.equal(issue(1).hidden,true);assert.equal(tag(2).hidden,true);assert.equal(issue(2).hidden,true);assert.equal(issue(3).hidden,false);
 assert.equal(delays.size,0);assert.equal(tag(0).hidden,false);assert.equal(issue(0).hidden,false);
 news=news.map(x=>x.stock_name==='삼성전자'?{...x,keyword:'새로운 뉴스'}:x);w.dispatchEvent(new w.Event('gaemi:news-data-changed'));assert.equal(issue(0).textContent,'새로운 뉴스');assert.equal(issue(0).hidden,false);
 assert.equal(tag(0).hidden,false);assert.equal(issue(0).hidden,false);assert.equal(requests,1);
 root.querySelector('[data-kr-popular-toggle]').click();assert.equal(delays.size,0);
 const css=readFileSync('frontend/widgets/kr-popular/kr-popular.css','utf8');assert.match(css,/\.kr-popular__taxonomy \{grid-row:2;grid-column:1\/-1\}/);
 assert.match(css,/\.kr-popular__issue\{\s*display:block;[^}]*padding-inline-start:0;/s);
 assert.ok(tag(0).compareDocumentPosition(issue(0))&w.Node.DOCUMENT_POSITION_FOLLOWING);
});
