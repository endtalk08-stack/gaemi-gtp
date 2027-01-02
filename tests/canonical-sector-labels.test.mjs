import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
const read=p=>readFileSync(new URL('../'+p,import.meta.url),'utf8');
const uri=s=>'data:text/javascript;base64,'+Buffer.from(s).toString('base64');
const moduleUrl=uri(read('functions/_lib/canonical-sector-labels.js'));
const {ETF_SECTOR_GROUPS,ETF_SECTOR_REGISTRY_AS_OF,stockSectorLabels}=await import(moduleUrl);
const registry=JSON.parse(read('backend/data/industry_etf_rank_registry.json'));
assert.equal(ETF_SECTOR_REGISTRY_AS_OF,registry.registry_as_of);
assert.deepEqual(ETF_SECTOR_GROUPS,Object.entries(registry.markets).flatMap(([m,rows])=>rows.map(g=>[m.toUpperCase(),g.code,g.name,g.members])));
const {indexStockClassifications,attachStockClassifications}=await import(uri(read('functions/_lib/news-stock-classification.js').replace("'./canonical-sector-labels.js'",JSON.stringify(moduleUrl))));
const fixture={schema_version:1,taxonomy_version:'test',groups:[
 {sector:'정보기술',industry:'컴퓨터 프로세싱 하드웨어',KR:[],US:['IONQ']},
 {sector:'정보기술',industry:'패키지 소프트웨어',KR:[],US:['ANT']},
 {sector:'기초소재',industry:'기타 금속/광물',KR:[],US:['COPR','FCX','UNKNOWN']},
 {sector:'기초소재',industry:'귀금속',KR:[],US:['CDE']},
 {sector:'정보기술',industry:'반도체',KR:['005930'],US:[]},
 {sector:'경기소비재',industry:'인터넷 소매',KR:[],US:['WNW']},
 {sector:'경기소비재',industry:'자동차',KR:[],US:['TSLA']},
 {sector:'산업재',industry:'산업용 기계',KR:[],US:['CDTG']},
 {sector:'산업재',industry:'도매 유통업체',KR:[],US:['JEM']},
 {sector:'금융',industry:'복합 보험',KR:[],US:['INS_UNKNOWN']}
]};
const idx=indexStockClassifications(fixture);
assert.deepEqual(idx.lookup('FCX').sector_labels,['구리','금속·광산']);
assert.equal(idx.lookup('FCX').industry,'기타 금속/광물');
assert.deepEqual(idx.lookup('CDE').sector_labels,['금광','금속·광산','은광']);
assert.deepEqual(idx.lookup('005930').sector_labels,['반도체','자동차','정보기술']);
assert.equal(idx.lookup('IONQ').sector_label_provenance[0].source,'verified_business');
assert.deepEqual(idx.lookup('IONQ').sector_labels,['양자컴퓨터']);
assert.deepEqual(idx.lookup('COPR').sector_labels,['구리']);
assert.equal(idx.lookup('COPR').sector_label_provenance[0].source,'verified_business');
assert.deepEqual(idx.lookup('ANT').sector_labels,['소프트웨어']);
assert.deepEqual(idx.lookup('UNKNOWN').sector_labels,['금속·광산']);
assert.equal(idx.lookup('UNKNOWN').sector_label_provenance[0].source,'registered_business');
assert.deepEqual(idx.lookup('WNW').sector_labels,['소매']);
assert.deepEqual(idx.lookup('CDTG').sector_labels,['기계장비']);
assert.deepEqual(idx.lookup('JEM').sector_labels,['산업재']);
assert.deepEqual(idx.lookup('JEM').sector_label_provenance,[{label:'산업재',source:'registered_broad_sector',representative_etf_code:'XLI'}]);
assert.deepEqual(stockSectorLabels('SPY').sector_labels,[]);
assert.deepEqual(stockSectorLabels('QQQ').sector_labels,[]);
assert.deepEqual(idx.lookup('TSLA').sector_labels,['자동차','로봇','리튬·배터리']);
assert.deepEqual(stockSectorLabels('SOXL').sector_labels,['반도체']);
assert.deepEqual(stockSectorLabels('COPX').sector_labels,['구리']);
assert.deepEqual(stockSectorLabels('NO_UNKNOWN').sector_labels,[]);
const [article,staticRow]=await attachStockClassifications({DATA_R2:{get:async()=>({size:1000,json:async()=>fixture})}},[
 {tickers:['FCX'],article_related_labels:['사이버보안'],title:'원문'},
 {tickers:['FCX'],article_format:'us_popular_close',related_themes:['구리']}
]);
assert.deepEqual(article.related_classifications.sector_labels,['사이버보안']);
assert.deepEqual(article.stock_classifications[0].sector_labels,['구리','금속·광산']);
assert.equal(article.title,'원문');
assert.deepEqual(staticRow.related_classifications.sector_labels,[]);
assert.deepEqual(idx.related(['산업재']).sector_labels,[]); // broad fallback is stock-only
console.log('canonical sector projection: parity, provenance, unknown, article separation passed');
