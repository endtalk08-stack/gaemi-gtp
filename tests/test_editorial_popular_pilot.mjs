import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { readPopularPilot } from '../functions/_lib/editorial-popular-pilot.js';
import { onRequest } from '../functions/admin/news.js';

test('anonymous pilot requests cannot read R2', async () => {
  const result = await onRequest({request:new Request('https://gaemigtp-main.pages.dev/admin/news?view=popular-analysis'),env:{DATA_R2:{get(){assert.fail('private storage read');}}}});
  assert.equal(result.status,403);
});
test('pilot serve projection drops unsafe references and unverified preferred-share seed', async (t) => {
  // The seed is intentionally visible only during its seven-day window. Freeze
  // this fixture's clock instead of altering production retention behavior.
  let fixtureNow = Date.parse('2026-12-21T15:00:00+09:00');
  t.mock.method(Date, 'now', () => fixtureNow);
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
  fixtureNow = Date.parse('2026-12-28T08:00:00+09:00');
  assert.equal(await readPopularPilot(env,'2026-12-21'),null, 'expired seed is not accessible');
});
test('pilot UI appears only on the editorial screen',()=>{
  assert.match(readFileSync('frontend/editorial.html','utf8'),/open-popular-pilot/);
  assert.doesNotMatch(readFileSync('frontend/index.html','utf8'),/open-popular-pilot|editorial-popular-pilot/);
});

import { krPopularPublished, readKrPopularIntraday, readKrPopularSurges } from '../functions/_lib/kr-popular-public.js';
import { krPopularCompanyMetadata } from '../functions/_lib/kr-popular-company-profiles.js';
test('Korean company profiles use shared taxonomy IDs and never guess the ambiguous Hancom',()=>{
  assert.ok(krPopularCompanyMetadata('데스틴파워').company_profiles['273940']);
  assert.ok(krPopularCompanyMetadata('두산에너빌리티').company_profiles['034020']);
  assert.deepEqual(krPopularCompanyMetadata('데스틴파워').related_theme_ids,['ess','fuel_cell']);
  assert.deepEqual(krPopularCompanyMetadata('SK하이닉스').related_sector_ids,['semiconductor']);
  assert.deepEqual(krPopularCompanyMetadata('컨텍').related_theme_ids,['satellite','space_services']);
  assert.deepEqual(krPopularCompanyMetadata('한컴'),{});
});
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

test('rank keyword starts under the stock name after the rank column',()=>{
 const css=readFileSync('frontend/widgets/kr-popular/kr-popular.css','utf8');
 assert.match(css,/\.kr-popular__issue \{\s*grid-column: 2 \/ -1;/);
});

test('separate intraday sessions keep close report unchanged and reject wrong slot', async()=>{
  const originalNow=Date.now;
  Date.now=()=>Date.parse('2026-12-22T08:10:00Z');
  try {
  const reads=[];
  const env={DATA_R2:{get:async key=>{
    reads.push(key);
    return {size:300,json:async()=>({mode:'private_admin_popular_summary',slot:'13',completed:true,rank_as_of:'2026-12-22T13:00:00+09:00',
      rows:[{rank:1,name:'안랩',direction:'보합',status:'raw_response',reply:{kind:'news',headline_keyword:'새 계약',lines:['첫 문장','둘째 문장','셋째 문장']},
        selected_sources:[{title:'원문',url:'https://example.com/new'}]}]})};
  }}};
  const afternoon=await readPopularPilot(env,'2026-12-22@13');
  assert.equal(afternoon.rows[0].keyword,'새 계약');
  assert.deepEqual(afternoon.rows[0].lines,['첫 문장','둘째 문장','셋째 문장']);
  assert.equal(afternoon.day,'2026-12-22@13');
  assert.equal(reads[0],'private/broadcast-popular/kr-popular-summary-2026-12-22-13.json');
  assert.deepEqual((await readPopularPilot(env,'2026-12-22@11')).rows,[]);
  assert.deepEqual((await readPopularPilot(env,'2026-12-22')).rows,[]);
  assert.equal(await readPopularPilot(env,'2026-12-22@17'),null);
  } finally { Date.now=originalNow; }
});

test('public feed shows only projected scheduled domestic summaries',async()=>{
 const now=Date.parse('2026-12-22T11:05:00+09:00');
 const good={id:'kr-popular-intraday-2026-12-22-11-2',stock_name:'현대차',keyword:'정비 서비스 확대',lines:['첫 문장.','둘째 문장.','셋째 문장.'],published_at:'2026-12-22T11:02:00+09:00',url:'https://example.com/story',reply:{do_not_expose:true}};
 const blob={ok:true,publication_enabled:true,mode:'kr_popular_intraday_public',items:[good,{...good,id:'kr-popular-intraday-2026-12-22-09-4'},{...good,id:'kr-popular-intraday-2026-12-22-11-1'},{...good,id:'kr-popular-intraday-2026-12-22-13-1',published_at:'2026-12-22T13:02:00+09:00'},{...good,id:'kr-popular-intraday-2026-12-22-11-4',url:'javascript:alert(1)'},{...good,id:'kr-popular-intraday-2026-12-21-09-3',published_at:'2026-12-21T09:05:00+09:00'}]};
 let reads=0;
 const env={DATA_R2:{get:async key=>{assert.equal(key,'news/stocks/kr/POPULAROWN.json');reads++;return {size:400,json:async()=>blob};}}};
 const rows=await readKrPopularIntraday(env,now);
 assert.equal(reads,1);
 assert.equal(rows.length,1);
 assert.equal(rows[0].body,'첫 문장.\n\n둘째 문장.\n\n셋째 문장.');
 assert.equal(rows[0].keyword,'정비 서비스 확대');
 assert.equal(rows[0].reply,undefined);
 assert.equal((await readKrPopularIntraday({...env,KR_POPULAR_PUBLIC_NEWS_ENABLED:'false'},now)).length,0);
});

const surgeRankAt = '2026-12-22T10:29:00+09:00';
const surgePublishedAt = '2026-12-22T10:29:04+09:00';
const surgeSample = {
  id: 'kr-popular-surge-2026-12-22-054920-10', ticker: '054920', stock_name: '한컴위드', format_version:2,
  rank: 4, stage: '10', change_pct: 27.26, keyword: '27% 이상 급등',
  lines: ['한컴위드가 27% 이상 급등했다.'],
  rank_as_of: surgeRankAt, published_at: surgePublishedAt,
};

test('new once-only alerts and AI summaries return only to opt-in feed; old US technical articles stay hidden', async () => {
  const { onRequestGet } = await import('../functions/news/macro/us.js');
  const reads = [];
  const env = { KR_POPULAR_SURGE_PUBLIC_ENABLED:'true', DATA_R2: { get: async key => {
    reads.push(key);
    const data = key === 'news/stocks/us/MACROFEED.json' ? {ok:true,items:[
      {id:'1234567890abcdef',source:'개미지티피',category:'기술적',article_format:'ta_premarket',title:'장전 개미 인기종목 엔비디아의 일봉 기술적 신호는 스트롱 바이다.',published_at:surgePublishedAt,tickers:['NVDA'],issues:['기술적 신호 스트롱 바이']},
      {id:'abcdef1234567890',source:'개미지티피',category:'제품',title:'별도 종목 제품 기사',published_at:surgePublishedAt,tickers:['NVDA'],issues:['제품 공개']}
    ]} :
      key === 'news/stocks/kr/POPULARSURGE.json' ? {ok:true, items:[surgeSample]} :
      key === 'news/stocks/kr/POPULAROWN.json' ? {ok:true,publication_enabled:true,mode:'kr_popular_intraday_public',items:[
        {id:'kr-popular-intraday-2026-12-22-09-1',stock_name:'안랩',keyword:'수출탑 수상',lines:['첫 문장.','둘째 문장.'],published_at:surgePublishedAt,url:'https://example.com/story'}
      ]} : null;
    return data ? {size:400,json:async () => data} : null;
  }}};
  const originalNow=Date.now;
  Date.now=()=>Date.parse('2026-12-22T10:31:00+09:00');
  try {
    const plain = await onRequestGet({ env, request:new Request('https://example.test/news/macro/us') });
    assert.equal(plain.status,200);
    assert.ok(!reads.includes('news/stocks/kr/POPULARSURGE.json'));
    const off = await onRequestGet({ env:{...env,KR_POPULAR_SURGE_PUBLIC_ENABLED:undefined}, request:new Request('https://example.test/news/macro/us?include=kr-popular') });
    const offItems=(await off.json()).items;
    assert.equal(offItems.some(x=>x.article_format==='kr_popular_surge'||x.article_format==='us_popular_surge'),false);
    assert.ok(offItems.some(x=>x.id==='macro:kr-popular-intraday-2026-12-22-09-1'));
    assert.ok(offItems.some(x=>x.id==='macro:abcdef1234567890'));
    const full = await onRequestGet({ env, request:new Request('https://example.test/news/macro/us?include=kr-popular') });
    assert.equal(full.status,200);
    const hidden = (await full.json()).items;
    assert.equal(hidden.some(x => x.article_format === 'kr_popular_surge'),true);
    const surge = hidden.find(x => x.article_format === 'kr_popular_surge');
    assert.equal(surge.body, '한컴위드가 27% 이상 급등했다.\n\n한컴위드는 전자 인증과 데이터 암호화 솔루션을 제공하는 기업이다.');
    assert.equal(surge.summary, surge.body);
    assert.doesNotMatch(surge.body, /조회 순위|관심을 받고 있다/);
    assert.equal(surge.keyword, '27% 이상 급등');
    assert.equal(surge.provider, '개미 FM');
    assert.deepEqual(surge.related_sectors, ['사이버보안']);
    assert.deepEqual(surge.related_themes, ['인증·접근관리','데이터 보안']);
    assert.equal(hidden.some(x => x.id === 'macro:1234567890abcdef'),false);
    assert.equal(hidden.some(x => x.id === 'macro:abcdef1234567890'),true);
    assert.ok(reads.includes('news/stocks/kr/POPULARSURGE.json'));
    assert.ok(reads.includes('news/stocks/kr/POPULAROWN.json'));
    assert.ok(hidden.some(x => x.id === 'macro:kr-popular-20261221-1'));
    const story = hidden.find(x => x.id === 'macro:kr-popular-intraday-2026-12-22-09-1');
    assert.equal(story.stock_name,'안랩');
    assert.equal(story.keyword,'수출탑 수상');
    assert.equal(story.body,'첫 문장.\n\n둘째 문장.');
  } finally { Date.now=originalNow; }
});

test('surge projection fails closed for wrong stock/date/threshold, stale or duplicate records', async () => {
  const input = {ok:true,items:[
    {...surgeSample,ticker:'005930'},
    {...surgeSample,change_pct:9.99},
    {...surgeSample,format_version:undefined},
    {...surgeSample,published_at:'2026-12-22T10:33:00+09:00'},
    {...surgeSample,published_at:'2026-12-21T10:29:04+09:00'},
    {...surgeSample,keyword:'20% 급등'},
    surgeSample,surgeSample,
    {...surgeSample,id:'kr-popular-surge-2026-12-22-005930-10',ticker:'005930',stock_name:'삼성전자',stage:'10',
      change_pct:10,lines:['삼성전자가 10% 이상 급등했다.'],keyword:'10% 이상 급등'},
    {...surgeSample,id:'kr-popular-surge-2026-12-22-054920-limit_up',stage:'limit_up',change_pct:29.91,keyword:'한컴위드 상한가'},
  ]};
  const env = {KR_POPULAR_SURGE_PUBLIC_ENABLED:'true',DATA_R2:{get:async () => ({size:900,json:async () => input})}};
  const now = Date.parse('2026-12-22T10:32:01+09:00');
  const projected = await readKrPopularSurges(env,now);
  assert.deepEqual(projected.map(x => x.keyword), ['27% 이상 급등','10% 이상 급등']);
  assert.equal((await readKrPopularSurges(env,now+86400000)).length,0);
  assert.equal((await readKrPopularSurges({...env,KR_POPULAR_SURGE_PUBLIC_ENABLED:'false'},now)).length,0);
});


test('observed CONTEC first surge hides captured rank and preserves verified company intro', async () => {
  const row = {id:'kr-popular-surge-2026-12-22-451760-10',ticker:'451760',stock_name:'컨텍',rank:19,stage:'10',change_pct:10.21,keyword:'10% 이상 급등',format_version:2,lines:['컨텍이 10% 이상 급등했다.'],rank_as_of:'2026-12-22T14:27:00+09:00',published_at:'2026-12-22T14:27:24+09:00'};
  const rows=await readKrPopularSurges({KR_POPULAR_SURGE_PUBLIC_ENABLED:'true',DATA_R2:{get:async()=>({size:1000,json:async()=>({ok:true,items:[row]})})}},Date.parse('2026-12-22T14:29:00+09:00'));
  assert.equal(rows.length,1);
  assert.equal(rows[0].body,'컨텍이 10% 이상 급등했다.\n\n컨텍은 위성 지상국을 설계·구축하고 위성 데이터 수신·처리·분석 서비스를 제공하는 기업이다.');
  assert.deepEqual(rows[0].related_sectors,['우주·항공']);
  assert.deepEqual(rows[0].related_themes,['인공위성','우주 서비스']);
});


test('new stored company metadata connects a real surge without adding rank tags or a second article',async()=>{
  const row={id:'kr-popular-surge-2026-12-22-211270-10',ticker:'211270',stock_name:'AP위성',rank:3,stage:'10',change_pct:16.71,format_version:2,keyword:'16% 이상 급등',lines:['AP위성이 16% 이상 급등했다.'],rank_as_of:'2026-12-22T14:00:00+09:00',published_at:'2026-12-22T14:00:12+09:00'};
  const metadata={ok:true,taxonomy_version:'0.1.0-review',items:{'211270':{ticker:'211270',name:'AP위성',intro:'위성통신 단말기를 제조하는 기업이다.',sector_id:'network',sector_label:'통신·네트워크',theme_ids:['satellite_network'],theme_labels:['위성통신']}}};
  const env={KR_POPULAR_SURGE_PUBLIC_ENABLED:'true',DATA_R2:{get:async key=>({size:1000,json:async()=>key.includes('kr-company-profiles')?metadata:{ok:true,items:[row,row]}})}};
  const items=await readKrPopularSurges(env,Date.parse('2026-12-22T14:01:00+09:00'));
  assert.equal(items.length,1);
  assert.ok(items[0].body.includes('AP위성은 위성통신 단말기를 제조하는 기업이다.'));
  assert.deepEqual(items[0].related_sectors,['통신·네트워크']);
  assert.deepEqual(items[0].related_themes,['위성통신']);
  assert.equal(items[0].keyword,'16% 이상 급등');
});


test('closing analysis preserves a textual two-sentence reply and keeps skipped entries empty', async()=>{
  const originalNow=Date.now;
  Date.now=()=>Date.parse('2026-12-22T07:00:00Z');
  try {
    const first='해당 종목은 전일 대비 4.70% 하락했다.';
    const second='투자자들의 우려가 반영됐다는 분석이다.';
    const env={DATA_R2:{get:async()=>({size:300,json:async()=>({
      mode:'private_admin_popular_pilot',slot:'close',completed:true,rank_as_of:'2026-12-22T15:30:00+09:00',
      rows:[
        {rank:1,name:'테스트',status:'raw_response',reply:{headline_keyword:'우려',lines:first+' '+second},selected_sources:[{title:'원문',url:'https://example.com/source'}]},
        {rank:2,name:'테스트2',status:'raw_response',reply:{headline_keyword:'',lines:'skip'},selected_sources:[]},
        {rank:3,name:'테스트3',status:'raw_response',reply:{headline_keyword:'계약',lines:['첫 문장','둘째 문장']},selected_sources:[{title:'원문',url:'https://example.com/source'}]}
      ]
    })})}};
    const rows=(await readPopularPilot(env,'2026-12-22')).rows;
    assert.deepEqual(rows[0].lines,[first,second]);
    assert.equal(rows[0].lines.join(' '),first+' '+second);
    assert.deepEqual(rows[1].lines,[]);
    assert.deepEqual(rows[2].lines,['첫 문장','둘째 문장']);
  } finally { Date.now=originalNow; }
});

test('closing analysis article is projected through the same public domestic news feed',async()=>{
  const now=Date.parse('2026-12-22T16:30:00+09:00');
  const article={id:'kr-popular-intraday-2026-12-22-close-9',stock_name:'AP위성',keyword:'계약 규모 확대',lines:['계약이 확대됐다.','신규 계약을 체결했다.'],url:'https://example.com/close',published_at:'2026-12-22T16:28:00+09:00',ai_analyzed_at:'2026-12-22T15:38:00+09:00'};
  const data={ok:true,publication_enabled:true,mode:'kr_popular_intraday_public',items:[article]};
  const rows=await readKrPopularIntraday({DATA_R2:{get:async key=>key==='news/stocks/kr/POPULAROWN.json'?{size:450,json:async()=>data}:null}},now);
  assert.equal(rows.length,1);
  assert.equal(rows[0].body,'계약이 확대됐다.\n\n신규 계약을 체결했다.');
  assert.equal(rows[0].ai_analyzed_at,article.ai_analyzed_at);
  assert.equal(rows[0].headline_keyword,article.keyword);
  assert.equal(rows[0].category,'종목');
});

test('negative threshold stock uses the existing news format without rank and preserves company intro',async()=>{
 const drop={...surgeSample,id:'kr-popular-surge-2026-12-22-054920-down10',stage:'down10',change_pct:-14.89,keyword:'14% 이상 급락',lines:['한컴위드가 14% 이상 급락했다.']};
 const rows=await readKrPopularSurges({KR_POPULAR_SURGE_PUBLIC_ENABLED:'true',DATA_R2:{get:async()=>({size:600,json:async()=>({ok:true,items:[drop,{...drop,change_pct:-9.99},{...drop,change_pct:14.89},drop]})})}},Date.parse('2026-12-22T10:29:05+09:00'));
 assert.equal(rows.length,1);
 assert.equal(rows[0].article_format,'kr_popular_surge');
 assert.equal(rows[0].keyword,'14% 이상 급락');
 assert.equal(rows[0].body,'한컴위드가 14% 이상 급락했다.\n\n한컴위드는 전자 인증과 데이터 암호화 솔루션을 제공하는 기업이다.');
 assert.equal(rows[0].summary, rows[0].body);
 assert.doesNotMatch(rows[0].body, /조회 순위|관심을 받고 있다/);
 assert.deepEqual(rows[0].related_sectors,['사이버보안']);
 assert.deepEqual(rows[0].related_themes,['인증·접근관리','데이터 보안']);
});

test('closing ranks 11–20 reach both existing admin and public news routes; summary stays capped at ten', async()=>{
  const originalNow=Date.now, at='2026-12-23T17:15:00+09:00'; Date.now=()=>Date.parse(at);
  try {
    const rows=Array.from({length:21},(_,i)=>({rank:i+1,name:'테스트'+(i+1),direction:'상승',status:'raw_response',reply:{headline_keyword:'공급계약 체결로 상승',lines:['첫 문장.','둘째 문장.']},selected_sources:[{url:'https://example.com/source'}]}));
    const report={mode:'private_admin_popular_pilot',completed:true,slot:'close',rank_as_of:'2026-12-23T15:30:00+09:00',rows};
    const env={DATA_R2:{get:async()=>({size:70000,json:async()=>report})}};
    assert.deepEqual((await readPopularPilot(env,'2026-12-23')).rows.map(r=>r.rank),Array.from({length:20},(_,i)=>i+1));
    const entries=rows.map(r=>({id:'kr-popular-intraday-2026-12-23-close-'+r.rank,stock_name:r.name,keyword:r.reply.headline_keyword,lines:r.reply.lines,published_at:at,url:'https://example.com/source'}));
    entries.push({...entries[0],id:'kr-popular-intraday-2026-12-23-11-20'});
    const projected=await readKrPopularIntraday({DATA_R2:{get:async()=>({size:70000,json:async()=>({ok:true,publication_enabled:true,mode:'kr_popular_intraday_public',items:entries})})}},Date.parse(at));
    assert.equal(projected.length,20);
    assert.ok(projected.some(r=>r.id.endsWith('-close-20')));
    assert.ok(projected.every(r=>!r.id.endsWith('-close-21')&&!r.id.endsWith('-11-20')));
  } finally {Date.now=originalNow;}
});


test('standalone Korean surge feed defaults to off without reading storage',async()=>{assert.deepEqual(await readKrPopularSurges({DATA_R2:{get:async()=>{throw Error('must not read')}}}),[]);});

test('feature-only evening and earlier top20 articles are projected without exposing rates',async()=>{
 const at='2026-12-24T19:10:00+09:00';
 const article={id:'kr-popular-intraday-2026-12-24-19-17',stock_name:'테스트',keyword:'계약 기대감에 강세',lines:['첫 문장.','둘째 문장.'],url:'https://example.com/feature',published_at:at,ai_analyzed_at:at,feature_only:true,change_pct:10};
 const rows=await readKrPopularIntraday({DATA_R2:{get:async k=>k==='news/stocks/kr/POPULAROWN.json'?{size:500,json:async()=>({ok:true,publication_enabled:true,mode:'kr_popular_intraday_public',items:[article,{...article,id:'kr-popular-intraday-2026-12-24-13-11',change_pct:-10},{...article,id:'kr-popular-intraday-2026-12-24-19-18',change_pct:9.99},{...article,id:'kr-popular-intraday-2026-12-24-19-19',feature_only:false}]})}:null}},Date.parse(at));
 assert.equal(rows.length,2);assert.equal(rows[0].change_pct,undefined);
 const saved=Date.now;Date.now=()=>Date.parse(at);
 try {
  const report={feature_only:true,mode:'private_admin_popular_summary',completed:true,slot:'19',rank_as_of:'2026-12-24T19:00:00+09:00',rows:[{rank:17,name:'테스트',direction:'상승',status:'raw_response',reply:{headline_keyword:article.keyword,lines:article.lines},selected_sources:[{url:article.url}]}]};
  const result=await readPopularPilot({DATA_R2:{get:async()=>({size:70000,json:async()=>report})}},'2026-12-24@19');
  assert.equal(result.rows[0].rank,17);assert.equal(result.rows[0].keyword,article.keyword);
 }finally{Date.now=saved}
});


test('popular analysis dialog and native date options use explicit dark contrasting colors',()=>{
  const css=readFileSync('frontend/editorial.css','utf8');
  const html=readFileSync('frontend/editorial.html','utf8');
  assert.match(css,/#popular-pilot-dialog\{[^}]*color-scheme:dark;[^}]*background:#191a1c;color:#e4e4e7/);
  assert.match(css,/#popular-pilot-dialog #popular-pilot-date\{[^}]*color-scheme:dark;[^}]*background:#222326;color:#e4e4e7/);
  assert.match(css,/#popular-pilot-dialog #popular-pilot-date option\{background:#222326;color:#e4e4e7\}/);
  assert.match(html,/editorial\.css\?v=9-popular-dark-list/);
});

test('KR feature analysis keeps arbitrary sentences and classifies by saved observed direction',async()=>{
  const at='2026-12-24T19:02:00+09:00';
  const lines=['첫 문장.','둘째 문장.','세 번째 문장.','네 번째 문장.'];
  const up={id:'kr-popular-intraday-2026-12-24-19-17',stock_name:'테스트',keyword:'계약 기대감에 상승',lines,published_at:at,url:'https://example.com/feature',feature_only:true,change_pct:12};
  const down={...up,id:'kr-popular-intraday-2026-12-24-19-18',change_pct:-13};
  const rows=await readKrPopularIntraday({DATA_R2:{get:async key=>key==='news/stocks/kr/POPULAROWN.json'?{size:500,json:async()=>({ok:true,publication_enabled:true,mode:'kr_popular_intraday_public',items:[up,down]})}:null}},Date.parse(at));
  assert.equal(rows.length,2);assert.equal(rows[0].category,'왜 올랐어?');assert.equal(rows[1].category,'왜 하락했어?');assert.equal(rows[0].body,lines.join('\n\n'));
});


import {onRequestGet as featureRoute} from '../functions/news/macro/us.js';
test('public feed projects independent feature headlines and directional keywords in KR and US, while preserving old rows', async()=>{
  const at='2026-12-28T13:10:00+09:00';
  const lines=['신규 계약을 체결했다.','공급 확대에 대한 기대가 반영됐다.','별도 설명을 유지한다.'];
  const kr={id:'kr-popular-intraday-2026-12-28-13-1',stock_name:'삼성전자',title:'삼성전자, 신규 공급 계약 기대감에 상승',keyword:'공급 계약에 상승',lines,url:'https://example.com/kr',published_at:at,feature_only:true,change_pct:12};
  const us={id:'us-popular-close-2026-12-28-NVDA',ticker:'NVDA',stock_name:'엔비디아',title:'엔비디아, 공급계약 지연 우려로 하락',keyword:'계약 지연에 하락',lines,sources:[{title:'원문',url:'https://example.com/us'}],published_at:at,feature_only:true,change_pct:-11};
  const krOld={...kr,id:'kr-popular-intraday-2026-12-28-13-2',title:undefined};
  const usOld={...us,id:'us-popular-close-2026-12-28-AMD',ticker:'AMD',stock_name:'AMD',title:undefined};
  const krLegacy={...kr,id:'kr-popular-intraday-2026-12-28-13-3',feature_only:false,lines:lines.slice(0,2)};
  const usLegacy={...us,id:'us-popular-close-2026-12-28-TSLA',ticker:'TSLA',stock_name:'TSLA',feature_only:false,lines:lines.slice(0,2)};
  const data={
    'news/stocks/us/MACROFEED.json':{ok:true,items:[]},
    'news/stocks/kr/POPULAROWN.json':{ok:true,publication_enabled:true,mode:'kr_popular_intraday_public',items:[kr,krOld,krLegacy]},
    'news/stocks/us/POPULAROWN.json':{ok:true,publication_enabled:true,items:[us,usOld,usLegacy]}
  };
  const env={DATA_R2:{get:async key=>data[key]?{size:400,json:async()=>data[key]}:null}};
  const savedNow=Date.now; Date.now=()=>Date.parse(at);
  try {
    const response=await featureRoute({env,request:new Request('https://example.test/news/macro/us?include=kr-popular')});
    assert.equal(response.status,200);
    const {items}=await response.json();
    const find=row=>items.find(x=>x.id==='macro:'+row.id);
    for(const row of [kr,us]){
      const out=find(row); assert.ok(out);
      assert.equal(out.title,row.title);
      assert.equal(out.keyword,row.keyword);
      assert.equal(out.headline_keyword,row.keyword);
      assert.deepEqual(out.issues,[row.keyword]);
      assert.equal(out.body,row.lines.join('\n\n'));
      assert.equal(out.category,row.change_pct>0?'왜 올랐어?':'왜 하락했어?');
      assert.notEqual(out.title,out.keyword);
    }
    for(const row of [krOld,usOld,krLegacy,usLegacy]){
      const out=find(row); assert.ok(out);
      assert.equal(out.title,row.stock_name+' · '+row.keyword);
      assert.equal(out.body,row.lines.join('\n\n'));
    }
  } finally {Date.now=savedNow;}
});

test('all six Korean regular analysis slots and preserved close appear only as qualified feature news',async()=>{
  const at='2026-12-30T20:03:00+09:00';
  const base={stock_name:'삼성전자',title:'삼성전자 주요 공급계약',keyword:'공급계약 체결에 상승',lines:['첫 문장.','둘째 문장.','셋째 문장.'],url:'https://example.com/source',published_at:at,feature_only:true,change_pct:10};
  const slots=['10','12','14','16','18','20','close','19'];
  const good=slots.map((slot,i)=>({...base,id:'kr-popular-intraday-2026-12-30-'+slot+'-'+(i+1),change_pct:i%2===0?10:-10}));
  const items=[...good,
    {...base,id:'kr-popular-intraday-2026-12-30-16-19',change_pct:9.999},
    {...base,id:'kr-popular-intraday-2026-12-30-18-20',change_pct:-9.999},
    {...base,id:'kr-popular-intraday-2026-12-30-17-1'},
    {...base,id:'kr-popular-intraday-2026-12-30-10-20',feature_only:false,lines:['첫 문장.','둘째 문장.']}];
  const env={DATA_R2:{get:async key=>key==='news/stocks/kr/POPULAROWN.json'?{size:1024,json:async()=>({ok:true,publication_enabled:true,mode:'kr_popular_intraday_public',items})}:null}};
  const rows=await readKrPopularIntraday(env,Date.parse(at));
  assert.deepEqual(rows.map(row=>row.id),good.map(row=>'macro:'+row.id));
  assert.deepEqual(rows.map(row=>row.category),good.map(row=>row.change_pct>0?'왜 올랐어?':'왜 하락했어?'));
  assert.equal(rows[0].keyword,base.keyword);
});
