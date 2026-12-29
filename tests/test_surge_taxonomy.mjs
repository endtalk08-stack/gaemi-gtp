import { test } from 'node:test';
import assert from 'node:assert/strict';
import {readKrPopularSurges} from '../functions/_lib/kr-popular-public.js';
import {readUsPopularSurges} from '../functions/_lib/us-popular-surge.js';
import {STOCK_TAXONOMY_VERSION} from '../functions/_lib/stock-taxonomy.js';

const now=Date.parse('2026-12-28T14:00:15+09:00');
const kr={id:'kr-popular-surge-2026-12-28-285490-10',format_version:2,ticker:'285490',stage:'10',rank:1,change_pct:15.2,stock_name:'노바텍',keyword:'15% 이상 급등',lines:['노바텍이 15% 이상 급등했다.'],rank_as_of:'2026-12-28T14:00:00+09:00',published_at:'2026-12-28T14:00:10+09:00'};
function krEnv(code='285490') {
  const profile={ticker:code,name:'노바텍',intro:'자석을 제조하는 기업이다.',sector_id:'metals',sector_label:'철강·금속·광물',theme_ids:['rare_earth','magnet'],theme_labels:['희토류','영구자석']};
  return {KR_POPULAR_SURGE_PUBLIC_ENABLED:'true',DATA_R2:{get:async k=>({size:1024,json:async()=>k.endsWith('POPULARSURGE.json')?{ok:true,items:[kr]}:{ok:true,taxonomy_version:STOCK_TAXONOMY_VERSION,items:{[code]:profile}}})}};
}
test('KR surge export carries verified registry taxonomy without changing title or ticker',async()=>{
  const [a]=await readKrPopularSurges(krEnv(),now);
  assert.deepEqual(a.tickers,['285490']);
  assert.deepEqual(a.related_sectors,['철강·금속·광물']);
  assert.deepEqual(a.related_themes,['희토류','영구자석']);
  assert.equal(a.title,'노바텍 15% 이상 급등');
  assert.equal(a.keyword,kr.keyword);
  const [b]=await readKrPopularSurges(krEnv('123456'),now);
  assert.deepEqual(b.tickers,['285490']);
  assert.equal(b.related_themes,undefined);
});
test('US surge export carries only the existing registered ticker taxonomy',async()=>{
  const us={id:'us-popular-surge-2026-12-22-NVDA-10',session_date:'2026-12-22',format_version:1,stock_name:'엔비디아',ticker:'NVDA',kind:'stock',stage:'10',change_pct:10.3,keyword:'10% 이상 급등',lines:['엔비디아가 10% 이상 급등했다.','반도체 기업이다.'],rank_as_of:'2026-12-23T05:42:00+09:00',published_at:'2026-12-23T05:42:10+09:00'};
  function env(row){return {US_POPULAR_SURGE_PUBLIC_ENABLED:'true',DATA_R2:{get:async()=>({size:1024,json:async()=>({ok:true,items:[row]})})}};}
  const [a]=await readUsPopularSurges(env(us),Date.parse('2026-12-23T05:42:15+09:00'));
  assert.deepEqual(a.tickers,['NVDA']);
  assert.deepEqual(a.related_sectors,['반도체']);
  assert.ok(a.related_themes.length);
  assert.equal(a.keyword,'엔비디아 10% 이상 급등');
  const [b]=await readUsPopularSurges(env({...us,id:'us-popular-surge-2026-12-22-UNKNOWN-10',ticker:'UNKNOWN'}),Date.parse('2026-12-23T05:42:15+09:00'));
  assert.equal(b.related_themes,undefined);
});

test('US registered CRML taxonomy is displayed on the existing surge article, static and missing entries unchanged',async()=>{
  const actual={"id":"us-popular-surge-2026-12-29-CRML-10","session_date":"2026-12-29","stock_name":"크리티컬 메탈스","ticker":"CRML","kind":"stock","stage":"10","change_pct":17.09,"lines":["크리티컬 메탈스가 17% 이상 급등했다.","그린란드 희토류와 오스트리아 리튬 프로젝트를 개발하는 광물 탐사·개발 기업."],"keyword":"17% 이상 급등","format_version":1,"published_at":"2026-12-29T23:32:56+09:00","rank_as_of":"2026-12-29T23:32:00+09:00"};
  const profile={name_ko:'크리티컬 메탈스',source_url:'https://www.sec.gov/Archives/edgar/data/1951089/000121390026103607/R7.htm',taxonomy_version:STOCK_TAXONOMY_VERSION,sector_id:'metals',sector_label:'철강·금속·광물',theme_ids:['rare_earth','lithium','critical_minerals'],theme_labels:['희토류','리튬','핵심광물']};
  const at=Date.parse('2026-12-30T01:57:00+09:00');
  const env=(profiles,row=actual)=>({US_POPULAR_SURGE_PUBLIC_ENABLED:'true',DATA_R2:{get:async key=>key.endsWith('POPULARSURGE.json')?{size:1024,json:async()=>({ok:true,items:[row]})}:profiles==null?null:{size:1024,json:async()=>({version:1,items:profiles})}}});
  const [a]=await readUsPopularSurges(env({CRML:profile}),at);
  assert.deepEqual(a.related_sector_ids,['metals']);
  assert.deepEqual(a.related_themes,['희토류','리튬','핵심광물']);
  assert.deepEqual(a.related_theme_ids,['rare_earth','lithium','critical_minerals']);
  assert.equal(a.title,'크리티컬 메탈스 17% 이상 급등');
  assert.equal(a.body,actual.lines.join('\n\n'));
  assert.equal(a.keyword,'크리티컬 메탈스 17% 이상 급등');
  const [b]=await readUsPopularSurges(env(null),at);
  assert.equal(b.related_sectors,undefined);assert.equal(b.title,a.title);
  const [c]=await readUsPopularSurges(env({CRML:{...profile,sector_label:'잘못된 섹터'}}),at);
  assert.equal(c.related_sectors,undefined);
});
