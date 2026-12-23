import { test } from 'node:test';
import assert from 'node:assert/strict';
import {readUsPopularSurges} from '../functions/_lib/us-popular-surge.js';
const now=Date.parse('2026-12-23T05:42:15+09:00');
const row={id:'us-popular-surge-2026-12-22-SOXL-down10',session_date:'2026-12-22',format_version:1,stock_name:'SOXL',ticker:'SOXL',kind:'etf',stage:'down10',change_pct:-14.78,keyword:'14% 이상 급락',lines:['SOXL이 14% 이상 급락했다.','SOXL은 반도체 ETF다.'],rank_as_of:'2026-12-23T05:42:00+09:00',published_at:'2026-12-23T05:42:10+09:00'};
const env= items=>({US_POPULAR_SURGE_PUBLIC_ENABLED:'true',DATA_R2:{get:async key=>{assert.equal(key,'news/stocks/us/POPULARSURGE.json');return {size:1024,json:async()=>({ok:true,items})}}}});
test('US alert contains the exact two lines and ticker display, no rank, unique across directions',async()=>{
 const a=await readUsPopularSurges(env([row,row]),now);
 assert.equal(a.length,1);
 assert.equal(a[0].body,'SOXL이 14% 이상 급락했다.\n\nSOXL은 반도체 ETF다.');
 assert.equal(a[0].stock_name,'SOXL');assert.equal(a[0].keyword,'SOXL 14% 이상 급락');
 assert.deepEqual(a[0].issues,['SOXL 14% 이상 급락']);
 assert.equal(a[0].article_format,'us_popular_surge');
 assert.deepEqual(await readUsPopularSurges(env([{...row,keyword:'15% 이상 급락'}]),now),[]);
 assert.deepEqual(await readUsPopularSurges(env([{...row,lines:['SOXL이 14% 이상 급락했다.']}]),now),[]);
});

 test('standalone US surge feed defaults to off',async()=>{assert.deepEqual(await readUsPopularSurges({...env([row]),US_POPULAR_SURGE_PUBLIC_ENABLED:undefined},now),[]);assert.deepEqual(await readUsPopularSurges({...env([row]),US_POPULAR_SURGE_PUBLIC_ENABLED:'false'},now),[]);});
