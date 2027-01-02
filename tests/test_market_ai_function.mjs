// Pages Function /news/ai/us/market serves only well-formed market analyses, never their sources.
import test from 'node:test';
import assert from 'node:assert/strict';
import { onRequestGet } from '../functions/news/ai/us/market.js';

const env = data => ({ DATA_R2: { get: async key => {
  assert.equal(key, 'news/ai/us/MARKET.json');
  return data === null ? null : { json: async () => ({ ...data, items: Array.isArray(data.items) ? data.items.map(row => ({ ...row, generated_at: row.generated_at === "expired" ? "2000-01-01T00:00:00Z" : new Date().toISOString() })) : data.items }) };
} } });

test('keeps valid market analyses, drops broken ones and never exposes sources', async () => {
  const response = await onRequestGet({ env: env({ ok: true, generated_at: 'x', items: [
    { asset: 'gold', name: '금', status: 'ok', change_pct: -1.2, change: -30, unit: '%',
      keywords: ['#금리 인상 우려', '달러 강세'], lines: ['금은 달러 강세로 하락했어요.', '달러가 올라서예요.'],
      sources: [{ title: 't', url: 'https://secret.example' }], generated_at: 'g' },
    { asset: 'us10y', name: '미국 10년물', status: 'ok', change: 0.04, change_pct: 1, unit: '%p',
      keywords: ['국채 매도'], lines: ['미국 10년물 국채 금리는 국채 매도로 상승했다.'] },
    { asset: 'wti', status: 'ok', keywords: [], lines: ['x'] },
    { asset: 'btc', status: 'invalid', keywords: ['a'], lines: ['x'] },
    { asset: 'BAD KEY', status: 'ok', keywords: ['a'], lines: ['x'] },
  ] }) });
  const body = await response.json();
  assert.deepEqual(body.items.map(i => i.asset), ['gold', 'us10y']);
  assert.deepEqual(body.items[0].keywords, ['달러 강세로 하락']);
  assert.equal(body.items[1].unit, '%p');
  assert.equal('sources' in body.items[0], false);
});

test('empty list before the first analysis and 503 without R2', async () => {
  const empty = await (await onRequestGet({ env: env(null) })).json();
  assert.deepEqual([empty.ok, empty.items], [true, []]);
  const none = await onRequestGet({ env: {} });
  assert.equal(none.status, 503);
});


test('index analysis keeps its body and uses exactly one body-grounded keyword', async () => {
  const lines = ['나스닥 지수는 반도체 주 반등으로 상승했다.', 'AI 수요 기대가 지수 상승을 견인했다.'];
  const analysis = { status: 'ok', keywords: ['반도체 주 반등', '유가 급락'], lines, change_pct: 0.62 };
  const response = await onRequestGet({ env: env({ ok: true, items: [
    { ...analysis, asset: 'nasdaq', headline: '반도체 주 반등·유가 급락으로 상승' },
    { ...analysis, asset: 'nasdaq' },
    { ...analysis, asset: 'sox', lines: ['필라델피아 반도체지수는 AI 데이터센터 투자 차질 우려가 완화되면서 반등했다.', '매수세가 가속화됐다.'] },
    { ...analysis, asset: 'dxy', lines: ['달러 인덱스(DXY)가 중동 긴장 완화 기대와 유가 급락으로 하락했다.', '달러 가치가 떨어졌다.'] },
    { ...analysis, asset: 'btc', lines: ['비트코인 가격이 달러 강세와 금리 인상 우려로 하락했다.', '위험자산 매도세가 이어졌다.'] }
  ] }) });
  const body = await response.json();
  assert.deepEqual(body.items.map(i => i.asset), ['nasdaq', 'nasdaq', 'dxy', 'btc']);
  for (const item of body.items.slice(0, 2)) {
    assert.deepEqual(item.lines, lines);
    assert.deepEqual(item.keywords, ['반도체 주 반등으로 상승']);
    assert.equal(item.headline, item.keywords[0]);
  }
  assert.deepEqual(body.items[2].keywords, ['중동 긴장 완화 기대와 유가 급락으로 하락']);
  assert.deepEqual(body.items[3].keywords, ['달러 강세와 금리 인상 우려로 하락']);
});

test('new completed AI keyword is returned verbatim without rebuilding from the body', async () => {
  const keyword = '중동 긴장 완화 기대·유가 급락으로 하락';
  const lines = ['달러 인덱스(DXY)가 중동 긴장 완화 기대와 유가 급락으로 하락했다.', '달러 가치가 떨어졌다.'];
  const response = await onRequestGet({ env: env({ ok: true, items: [
    { asset: 'dxy', status: 'ok', keywords: [keyword], headline: keyword, lines }
  ] }) });
  const { items } = await response.json();
  assert.deepEqual(items[0].keywords, [keyword]);
  assert.equal(items[0].headline, keyword);
  assert.deepEqual(items[0].lines, lines);
});

test('expired market news is never served', async () => {
  const row = { asset: 'gold', name: '금', status: 'ok', keywords: ['달러 강세로 하락'],
    headline: '달러 강세로 하락', lines: ['금은 달러 강세로 하락했다.'] };
  const data = { ok: true, items: [{ ...row, generated_at: 'expired' }, row] };
  const result = await (await onRequestGet({ env: env(data) })).json();
  assert.equal(result.items.length, 1);
});

test('domestic opt-in adds fresh index articles without overwriting the US feed', async () => {
  const stamp = new Date().toISOString();
  const item = asset => ({ asset, status: 'ok', headline: '외국인 매수로 상승',
    keywords: ['외국인 매수로 상승'], lines: ['지수는 외국인 매수로 상승했다.', '대형주 매수가 이어졌다.'],
    generated_at: stamp, sources: [{ url: 'https://secret.example' }] });
  const keys = [];
  let kr = [item('kospi'), item('kosdaq'), item('gold')];
  const binding = { DATA_R2: { get: async key => {
    keys.push(key);
    if (key === 'news/ai/us/MARKET.json') return { json: async () => ({ ok: true, items: [item('nasdaq')] }) };
    if (key === 'news/ai/us/KRMARKET.json') return { json: async () => ({ ok: true, items: kr }) };
    return null;
  } } };
  const us = await (await onRequestGet({ env: binding })).json();
  assert.deepEqual(us.items.map(row => row.asset), ['nasdaq']);
  assert.equal(keys.includes('news/ai/us/KRMARKET.json'), true); // FX is read by default
  const context = { env: binding, request: new Request('https://gaemigtp.example/news/ai/us/market?include=kr') };
  const combined = await (await onRequestGet(context)).json();
  assert.deepEqual(combined.items.map(row => row.asset), ['nasdaq', 'kospi', 'kosdaq']);
  assert.equal('sources' in combined.items[1], false);
  kr = [];
  assert.deepEqual((await (await onRequestGet(context)).json()).items.map(row => row.asset), ['nasdaq']);
});

test('combined New York close is one article and retains long body and linked indexes', async () => {
  const date=new Date().toISOString(), keyword='미중 무역 휴전 연장으로 상승';
  const body=['뉴욕증시에서 24일 세 지수가 상승했다.', ...Array.from({length:5},(_,i)=>'구체적인 원문 근거에 따른 시황 분석 문장이다. '.repeat(8)+i+'다.')];
  const base={status:'ok',keywords:[keyword],headline:keyword,lines:body,generated_at:date};
  const data=await (await onRequestGet({env:env({ok:true,items:[{...base,asset:'usclose',name:'뉴욕증시',session_date:'2026-12-24'}, {...base,asset:'nasdaq',lines:['나스닥이 올랐다.']} ]})})).json();
  assert.equal(data.items.length,1);
  assert.deepEqual(data.items[0].related_assets,['nasdaq','sp500','dow']);
  assert.deepEqual(data.items[0].lines,body);
});

test('combined Korean close is one article with both index links and all lines', async () => {
  const keyword='기관 매수와 매도로 혼조', date=new Date().toISOString();
  const lines=['코스피가 상승했다.','기관의 매수세가 이어졌다.','코스닥은 하락했다.','기관 매도가 이어졌다.'];
  const row={asset:'krclose',name:'국내증시',status:'ok',keywords:[keyword],headline:keyword,lines,session_date:'2026-12-24',generated_at:date};
  const binding={DATA_R2:{get:async key=>key==='news/ai/us/KRMARKET.json'?{json:async()=>({ok:true,items:[row,{...row,asset:'kospi'},{...row,asset:'kosdaq'}]})}:null}};
  const context={env:binding,request:new Request('https://gaemigtp.example/news/ai/us/market?include=kr')};
  const result=await (await onRequestGet(context)).json();
  assert.equal(result.items.length,1);
  assert.deepEqual(result.items[0].related_assets,['kospi','kosdaq']);
  assert.deepEqual(result.items[0].lines,lines);
  assert.equal(result.items[0].headline,keyword);
});

test('individual Dow, S&P500, and duplicate SOX close articles are excluded; other assets and original view remain intact', async () => {
  const {marketFeed} = await import('../functions/news/ai/us/market.js');
  const row = asset => ({asset,status:'ok',keywords:['금리 우려로 하락'],headline:'금리 우려로 하락',lines:['금리 우려로 하락했다.']});
  const input = {ok:true,items:['nasdaq','sp500','dow','sox','btc','us10y','dxy','gold','wti','usdkrw'].map(row)};
  for (const original of [false,true]) {
    const result = await (await marketFeed({env:env(input)}, original)).json();
    assert.deepEqual(result.items.map(i=>i.asset), ['nasdaq','btc','us10y','dxy','gold','wti']);
  }
});

test('article-specific market labels are validated without changing narration or keyword',async()=>{
 const keyword='반도체 수요 확대에 상승',lines=['나스닥은 반도체 수요 확대에 상승했다.'];
 const row={asset:'nasdaq',status:'ok',headline:keyword,keywords:[keyword],lines,article_related_labels:['반도체','정보기술','미등록'],generated_at:new Date().toISOString()};
 const context={env:{DATA_R2:{get:async key=>key==='news/ai/us/MARKET.json'?{json:async()=>({ok:true,items:[row]})}:key==='private/industry/stock-classifications-v2.json'?{size:1000,json:async()=>({schema_version:1,taxonomy_version:'registered',groups:[{sector:'정보기술',industry:'반도체',KR:[],US:[]}]})}:null}}};
 const {items}=await (await onRequestGet(context)).json();
 assert.deepEqual(items[0].lines,lines);assert.deepEqual(items[0].keywords,[keyword]);
 assert.deepEqual(items[0].related_classifications,{sectors:['정보기술'],industries:['반도체'],sector_labels:['반도체'],sector_label_provenance:[{label:'반도체',source:'article_analysis',original_label:'반도체'}]});
});

// Keep the standalone projection fixture in the existing required portable CI suite.
test('canonical sector projection matches the registered ETF universe and preserves article separation',async()=>{
 await import('./canonical-sector-labels.test.mjs');
});

test('FX-only/default and opt-in Korean views expose verified afternoon FX exactly once and hide legacy US FX',async()=>{
 const stamp=new Date().toISOString();
 const item=asset=>({asset,status:'ok',headline:'외국인 매수로 상승',keywords:['외국인 매수로 상승'],lines:['달러 매수세로 상승했다.'],generated_at:stamp});
 const fx={...item('usdkrw'),quote_session:'seoul_1530_close',session_date:'2027-01-04'};
 let us=[item('nasdaq'),item('usdkrw')], kr=[item('kospi'),item('usdkrw'),fx];
 const env={DATA_R2:{get:async key=>key==='news/ai/us/MARKET.json'?(us===null?null:{json:async()=>({ok:true,items:us})}):key==='news/ai/us/KRMARKET.json'?{json:async()=>({ok:true,items:kr})}:null}};
 let items=(await(await onRequestGet({env})).json()).items;
 assert.deepEqual(items.map(i=>i.asset),['nasdaq','usdkrw']);
 assert.equal(items[1].quote_session,'seoul_1530_close');
 items=(await(await onRequestGet({env,request:new Request('https://example.com/news/ai/us/market?include=kr')})).json()).items;
 assert.deepEqual(items.map(i=>i.asset),['nasdaq','kospi','usdkrw']);
 us=null;
 items=(await(await onRequestGet({env})).json()).items;
 assert.deepEqual(items.map(i=>i.asset),['usdkrw']);
 kr=[item('usdkrw')];
 items=(await(await onRequestGet({env})).json()).items;
 assert.deepEqual(items,[]);
});
