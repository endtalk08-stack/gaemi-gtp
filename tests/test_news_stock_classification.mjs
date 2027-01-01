import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {attachStockClassifications,indexStockClassifications,STOCK_CLASSIFICATIONS_KEY} from '../functions/_lib/news-stock-classification.js';
const data={schema_version:1,taxonomy_version:'verified',groups:[
 {sector:'금융',industry:'주요 은행',US:['JPM'],KR:[]},
 {sector:'정보기술',industry:'반도체',US:['NVDA'],KR:['005930']},
 {sector:'커뮤니케이션',industry:'인터넷 소프트웨어/서비스',US:['GOOG','GOOGL'],KR:[]}]};
test('fixed ticker classification is an additive display projection and does not rewrite article tags',async()=>{
 const row={id:'jpm',tickers:['JPM'],keyword:'AIXTRON 의결권 공시',related_sectors:['반도체'],related_themes:['투자'],title:'기사 제목',body:'본문'};
 let reads=0;const env={DATA_R2:{get:async key=>{reads++;assert.equal(key,STOCK_CLASSIFICATIONS_KEY);return {json:async()=>data};}}};
 const [a,b,c]=await attachStockClassifications(env,[row,{tickers:['$005930']},{tickers:['MISSING']}]);
 assert.deepEqual(a,{...row,related_classifications:{sectors:['정보기술'],industries:['반도체']},stock_classifications:[{symbol:'JPM',sector:'금융',industry:'주요 은행'}]});
 assert.deepEqual(b.stock_classifications,[{symbol:'005930',sector:'정보기술',industry:'반도체'}]);
 assert.equal(c.stock_classifications,undefined);assert.equal(row.stock_classifications,undefined);
 assert.equal(indexStockClassifications(data).lookup('GOOG').symbol,'GOOGL');
 await attachStockClassifications(env,[row]);assert.equal(reads,1);
});
test('latest cards use fixed classifications only for stocks and preserve market/sector subjects',()=>{
 const now=Date.now(),at=new Date(now-100).toISOString();
 const items=[
  {id:'JPM',main_category:'종목',tickers:['JPM'],stock_name:'제이피모간',keyword:'의결권 공시',title:'제이피모간의 실제 기사 제목',display_category:'재무',published_at:at,related_sectors:['반도체'],related_classifications:{sectors:['정보기술'],industries:['반도체']},stock_classifications:[{symbol:'JPM',sector:'금융',industry:'주요 은행'}]},
  {id:'unknown',main_category:'종목',tickers:['UNKNOWN'],stock_name:'미등록',keyword:'뉴스',published_at:at,related_sectors:['사이버보안']},
  {id:'oil',main_category:'시장',display_category:'원자재',markets:['유가'],keyword:'공급 전망',published_at:at,tickers:['JPM'],stock_classifications:[{symbol:'JPM',sector:'금융',industry:'주요 은행'}]},
  {id:'index',main_category:'속보',rule_category:'정책',markets:['나스닥'],keyword:'관세 뉴스',published_at:at,tickers:['JPM'],stock_classifications:[{symbol:'JPM',sector:'금융',industry:'주요 은행'}]},
  {id:'sector',main_category:'업종',sector_name:'반도체',sector_code:'SOXX',keyword:'업종 뉴스',published_at:at,related_sectors:['반도체']}
 ];
 const marks={stock:s=>({label:s,name:s}),market:s=>({'유가':{label:'WTI',name:'국제유가'},'나스닥':{label:'NDX',name:'나스닥100'}}[s]||null)};
 const w={GaemiGTPTickerMarks:marks,addEventListener(){},dispatchEvent(){},removeEventListener(){}};
 vm.runInNewContext(fs.readFileSync('frontend/widgets/news/news-data.js','utf8'),{window:w,Date,CustomEvent:function(){}});
 w.GaemiGTPNewsData.registerReader(()=>items);
 const result=JSON.parse(JSON.stringify(w.GaemiGTPNewsData.getLatestBroadcastNews(now).items));
 const by=id=>result.find(x=>x.id===id);
 assert.equal(by('JPM').title,'제이피모간의 실제 기사 제목');assert.equal(by('JPM').category,'재무');assert.deepEqual(by('JPM').relatedSectors,['정보기술']);assert.deepEqual(by('JPM').industries,['반도체']);assert.equal(by('JPM').sector,'금융');assert.deepEqual(by('JPM').themes,['주요 은행']);
 assert.equal(by('unknown').sector,'');assert.deepEqual(by('unknown').themes,[]);
 assert.equal(by('oil').sector,'원자재');assert.equal(by('oil').kind,'market');assert.equal(by('index').sector,'정책');
 assert.equal(by('sector').sector,'섹터');assert.equal(items[0].related_sectors[0],'반도체');
});
