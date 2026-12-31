import test from 'node:test';
import assert from 'node:assert/strict';
import {readUsSectorWhyUp} from '../functions/_lib/us-sector-why-up.js';
const record={status:'confirmed',market:'us',session_date:'2026-12-30',sector_code:'CIBR',sector_name:'사이버보안',rank:1,change_pct:3.5,
title:'AI 코드 유출에 사이버보안 업종 강세',keyword:'보안 수요 기대에 상승',lines:['미국 보안주 투자 수요가 늘었다.','신규 보안 위협에 대응하는 기대가 반영됐다.'],
sources:[{title:'원문',url:'https://a.example/a'},{title:'시장 기사',url:'https://b.example/b'}]};
const read=(rows,now)=>readUsSectorWhyUp({DATA_R2:{get:async()=>({size:1000,json:async()=>({ok:true,version:1,publication_enabled:true,items:rows})})}},Date.parse(now));
test('verified US intraday and distinct close survive; stale, negative or crossed slots are excluded',async()=>{
  const intraday={...record,slot:'10',rank_mode:'live',rank_as_of:'2026-12-30T15:00:00Z',published_at:'2026-12-30T15:03:00Z'};
  const close={...record,slot:'close',rank_mode:'close',rank_as_of:'2026-12-30T21:15:51Z',published_at:'2026-12-30T21:18:00Z',keyword:'신규 공급계약 기대에 상승'};
  const rows=await read([intraday,{...intraday,slot:'14'},{...intraday,sector_code:'IGV'},
    {...intraday,rank_as_of:'2026-12-30T14:50:00Z'},{...intraday,change_pct:-1},
    {...intraday,slot:'12',rank_as_of:'2026-12-30T17:00:00Z',published_at:'2026-12-30T17:05:00Z'},close],'2026-12-30T21:20:00Z');
  assert.equal(rows.length,2);
  assert.equal(rows[0].slot,'close');assert.equal(rows[1].slot,'10');
  assert.notEqual(rows[0].id,rows[1].id);
  assert.deepEqual(rows[0].tickers,[]);
  assert.equal(rows[0].sector_name,'사이버보안');
});
test('legacy final row and early close remain valid, unverified intraday rejected',async()=>{
  const legacy={...record,published_at:'2026-12-30T21:05:00Z'};
  assert.equal((await read([legacy,{...legacy,published_at:'2026-12-30T15:05:00Z'}],'2026-12-30T21:20:00Z')).length,1);
  const early={...record,session_date:'2026-12-24',slot:'close',rank_mode:'close',rank_as_of:'2026-12-24T18:15:51Z',published_at:'2026-12-24T18:18:00Z'};
  assert.equal((await read([early,{...early,slot:'14'}],'2026-12-24T18:20:00Z')).length,1);
});
