import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { readPopularPilot } from '../functions/_lib/editorial-popular-pilot.js';
import { onRequest } from '../functions/admin/news.js';

test('anonymous pilot requests cannot read R2', async () => {
  const result = await onRequest({request:new Request('https://gaemigtp-main.pages.dev/admin/news?view=popular-analysis'),env:{DATA_R2:{get(){assert.fail('private storage read');}}}});
  assert.equal(result.status,403);
});
test('pilot serve projection drops unsafe references and unverified preferred-share seed', async () => {
  const env={DATA_R2:{get:async key=>{
    assert.match(key,/^private\/broadcast-popular\/kr-why-alpaca-six-sources-20261221\.json$/);
    return {size:300,json:async()=>({mode:'private_six_source_all10',completed:true,rank_as_of:'2026-12-21T14:39:00+09:00',
      rows:[{rank:1,name:'삼성전자',direction:'상승',status:'raw_response',reply:{headline_keyword:'HBM 확대 전망',lines:['첫 문장','둘째 문장','제외할 세 번째 문장']},selected_sources:[{title:'기사',url:'https://example.com/story'},{title:'오류',url:'javascript:alert(1)'}]},
      {rank:10,name:'삼성전자우',status:'raw_response',reply:{headline_keyword:'검증 전',lines:['우선주 검증 전']},selected_sources:[{title:'일반 기사',url:'https://example.com/wrong'}]}]})};
  }}};
  const data=await readPopularPilot(env,'2026-12-21');
  assert.equal(data.rows[0].keyword,'HBM 확대 전망');
  assert.deepEqual(data.rows[0].sources,[{title:'기사',url:'https://example.com/story'}]);
  assert.deepEqual(data.rows[0].lines,['첫 문장','둘째 문장']);
  assert.equal(data.rows[1].keyword,'');
  assert.deepEqual(data.rows[1].lines,[]);
  assert.equal(data.rows[1].state,'match_pending');
  assert.equal(await readPopularPilot(env,'../../'),null);
});
test('pilot UI appears only on the editorial screen',()=>{
  assert.match(readFileSync('frontend/editorial.html','utf8'),/open-popular-pilot/);
  assert.doesNotMatch(readFileSync('frontend/index.html','utf8'),/open-popular-pilot|editorial-popular-pilot/);
});

import { krPopularPublished, readKrPopularIntraday } from '../functions/_lib/kr-popular-public.js';
test('public popularity batch has only reviewed article fields, source links and 24h expiry',()=>{
  const at=Date.parse('2026-12-21T18:00:00+09:00');
  assert.equal(krPopularPublished(at-86400000).length,0);
  const stories=krPopularPublished(at);
  assert.equal(stories.length,9);
  assert.equal(stories.some(row => row.title.startsWith('삼성전자우')),false);
  for(const row of stories) {
    assert.equal(row.category,'종목');
    assert.match(row.url,/^https:\/\//);
    assert.equal(row.body.split('\n\n').length,2);
    assert.equal(row.reply,undefined);
    assert.match(row.tickers[0],/^[0-9][A-Z0-9]{5}$/);
    assert.ok(row.company_profiles[row.tickers[0]]);
    assert.equal(row.related_sectors.length,1);
    assert.ok(row.related_themes.length);
  }
  const byName=Object.fromEntries(stories.map(row=>[row.stock_name,row.tickers[0]]));
  assert.equal(byName['엔키화이트햇'],'0091L0');
  assert.equal(byName['다비오'],'0012G0');
  assert.equal(byName['페스카로'],'0015S0');
  assert.equal(byName['삼성전자우'],undefined);
  assert.equal(krPopularPublished(at+86400000).length,0);
});
test('approved popularity articles are available to both news and the live broadcast',()=>{
  const loader=readFileSync('frontend/widgets/news/us-macro-news.js','utf8');
  assert.match(loader,/\['news','broadcast'\]\.includes\(window\.GaemiGTPPageMode\)/);
  assert.match(loader,/\?include=kr-popular' : '\/news\/macro\/us'/);
});

test('rank keyword starts under the stock name after the rank and logo columns',()=>{
 const css=readFileSync('frontend/widgets/kr-popular/kr-popular.css','utf8');
 assert.match(css,/\.kr-popular__issue \{\s*grid-column: 3 \/ -1;/);
});

test('separate intraday sessions keep close report unchanged and reject wrong slot', async()=>{
  const originalNow=Date.now;
  Date.now=()=>Date.parse('2026-12-22T08:10:00Z');
  try {
  const reads=[];
  const env={DATA_R2:{get:async key=>{
    reads.push(key);
    return {size:300,json:async()=>({mode:'private_admin_popular_summary',slot:'13',completed:true,rank_as_of:'2026-12-22T13:00:00+09:00',
      rows:[{rank:1,name:'안랩',direction:'보합',status:'raw_response',reply:{kind:'news',headline_keyword:'새 계약',lines:['첫 문장','둘째 문장']},
        selected_sources:[{title:'원문',url:'https://example.com/new'}]}]})};
  }}};
  const afternoon=await readPopularPilot(env,'2026-12-22@13');
  assert.equal(afternoon.rows[0].keyword,'새 계약');
  assert.equal(afternoon.day,'2026-12-22@13');
  assert.equal(reads[0],'private/broadcast-popular/kr-popular-summary-2026-12-22-13.json');
  assert.deepEqual((await readPopularPilot(env,'2026-12-22@11')).rows,[]);
  assert.deepEqual((await readPopularPilot(env,'2026-12-22')).rows,[]);
  assert.equal(await readPopularPilot(env,'2026-12-22@17'),null);
  } finally { Date.now=originalNow; }
});

test('public feed shows only projected scheduled domestic summaries',async()=>{
 const now=Date.parse('2026-12-22T11:05:00+09:00');
 const good={id:'kr-popular-intraday-2026-12-22-11-2',stock_name:'현대차',keyword:'정비 서비스 확대',lines:['첫 문장.','둘째 문장.'],published_at:'2026-12-22T11:02:00+09:00',url:'https://example.com/story',reply:{do_not_expose:true}};
 const blob={ok:true,publication_enabled:true,mode:'kr_popular_intraday_public',items:[good,{...good,id:'kr-popular-intraday-2026-12-22-13-1',published_at:'2026-12-22T13:02:00+09:00'},{...good,id:'kr-popular-intraday-2026-12-22-11-4',url:'javascript:alert(1)'},{...good,id:'kr-popular-intraday-2026-12-21-09-3',published_at:'2026-12-21T09:05:00+09:00'}]};
 let reads=0;
 const env={DATA_R2:{get:async key=>{assert.equal(key,'news/stocks/kr/POPULAROWN.json');reads++;return {size:400,json:async()=>blob};}}};
 const rows=await readKrPopularIntraday(env,now);
 assert.equal(reads,1);
 assert.equal(rows.length,1);
 assert.equal(rows[0].body,'첫 문장.\n\n둘째 문장.');
 assert.equal(rows[0].keyword,'정비 서비스 확대');
 assert.equal(rows[0].reply,undefined);
 assert.equal((await readKrPopularIntraday({...env,KR_POPULAR_PUBLIC_NEWS_ENABLED:'false'},now)).length,0);
});
