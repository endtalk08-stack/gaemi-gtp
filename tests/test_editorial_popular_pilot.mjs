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
