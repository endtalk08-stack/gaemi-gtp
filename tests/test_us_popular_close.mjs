import assert from 'node:assert/strict';
import test from 'node:test';
import {readUsPopularClose} from '../functions/_lib/us-popular-close.js';
const now=Date.parse('2026-12-23T06:05:00+09:00');
const row={id:'us-popular-close-2026-12-22-SOXL',ticker:'SOXL',stock_name:'SOXL',keyword:'수출통제 우려로 하락',lines:['미국 반도체 수출통제 우려로 반도체주가 하락했다.','반도체 지수의 일일 3배를 추종하는 SOXL도 하락했다.'],sources:[{title:'원문 하나',url:'https://example.com/one'},{title:'원문 둘',url:'https://example.com/two'}],company_intro:'반도체 지수 3배 ETF다.',related_members:[{ticker:'NVDA',name_ko:'엔비디아'}],published_at:'2026-12-23T06:03:00+09:00',ai_analyzed_at:'2026-12-23T06:02:00+09:00'};
const env=items=>({DATA_R2:{get:async key=>{assert.equal(key,'news/stocks/us/POPULAROWN.json');return {size:1000,json:async()=>({ok:true,publication_enabled:true,items})}}}});
test('preserves two sentences, exact keyword and every evidence link, primary ticker only',async()=>{const [a]=await readUsPopularClose(env([row]),now);assert.equal(a.body,row.lines.join('\n\n'));assert.equal(a.keyword,row.keyword);assert.deepEqual(a.tickers,['SOXL']);assert.equal(a.source_articles.length,2);assert.equal(a.related_members[0].name,'엔비디아');assert.equal(a.company_profiles.SOXL,row.company_intro);});
test('no repeat, stale, future, missing evidence or invalid URL',async()=>{assert.equal((await readUsPopularClose(env([row,row]),now)).length,1);assert.equal((await readUsPopularClose(env([row]),now+86400000)).length,0);assert.equal((await readUsPopularClose(env([{...row,published_at:'2026-12-23T06:10:00+09:00'}]),now)).length,0);assert.equal((await readUsPopularClose(env([{...row,sources:[]}]),now)).length,0);assert.equal((await readUsPopularClose(env([{...row,sources:[{url:'javascript:alert(1)'}]}]),now)).length,0);});

test('US feature reasons keep arbitrary sentence counts and classify by observed movement',async()=>{
  const lines=['첫 문장.','둘째 문장.','세 번째 문장.','네 번째 문장.'];
  const down={...row,feature_only:true,change_pct:-5,lines};
  const up={...row,id:'us-popular-close-2026-12-22-ANT',ticker:'ANT',stock_name:'앤트로픽',feature_only:true,change_pct:5,lines};
  const result=await readUsPopularClose(env([down,up,{...up,id:'us-popular-close-2026-12-22-AMD',ticker:'AMD',change_pct:4.999},{...down,id:'us-popular-close-2026-12-22-NVDA',ticker:'NVDA',change_pct:-4.999},{...down,id:'us-popular-close-2026-12-22-AAPL',ticker:'AAPL',sources:[]}]),now);
  assert.equal(result.length,2);assert.equal(result[0].category,'왜 떨어졌어?');assert.equal(result[1].category,'왜 올랐어?');assert.equal(result[0].body,lines.join('\n\n'));
  assert.equal((await readUsPopularClose(env([{...row,lines}]),now)).length,0,'legacy still requires two sentences');
});

test('SOXL and SOXS use verified ETF sector; broad index ETFs remain unassigned',async()=>{
 const rows=['SOXL','SOXS','QQQ'].map(ticker=>({...row,ticker,stock_name:ticker,id:'us-popular-close-2026-12-22-'+ticker}));
 const out=await readUsPopularClose(env(rows),now);
 assert.deepEqual(out.map(r=>r.related_sectors),[['반도체'],['반도체'],[]]);
 assert.deepEqual(out.map(r=>r.tickers),[['SOXL'],['SOXS'],['QQQ']]);
 assert.deepEqual(out.map(r=>r.keyword),rows.map(r=>r.keyword));
});
