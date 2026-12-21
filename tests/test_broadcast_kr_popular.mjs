import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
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
  assert.match(card,/if \(!preview && market === 'us'\) \{ paint\(null, false\); return; \}/);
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
