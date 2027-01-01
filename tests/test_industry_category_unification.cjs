const assert=require('node:assert/strict');
const fs=require('node:fs');
const test=require('node:test');
const c=fs.readFileSync('frontend/widgets/news/news-widget.js','utf-8');
const part1=c.slice(c.indexOf('  const AI_CATEGORY'),c.indexOf('  // Real articles only'));
const part2=c.slice(c.indexOf('  const taxonomyField'),c.indexOf('  function listTimeText'));
const part3=c.slice(c.indexOf('  function categoriesOf'),c.indexOf('  // captionOf:'));
const api=new Function(part1+"\nlet selected='전체',sub='',taxonomySelection='';const isBareMetric=()=>false;const broadcastMoveBadge=()=>'';const tabLabel=v=>v==='업종'?'섹터':v==='속보'?'외신':v;"+part2+part3+"\nreturn {MAIN,inCategory,categoriesOf,taxonomyLabels};")();
test('legacy sector and theme articles both appear in one exact industry tab',()=>{
 const a={source:'개미지티피',category:'왜 올랐어?',main_category:'업종',article_format:'us_sector_why_up',related_sectors:['반도체'],related_themes:['반도체','HBM']};
 const b={source:'개미지티피',category:'테마',main_category:'테마',article_format:'us_theme_close',related_themes:['구리'],theme_movement:'up'};
 const stock={source:'개미지티피',category:'경영',related_sectors:['반도체'],related_themes:['HBM']};
 const view=label=>({selected:'업종',sub:'',taxonomySelection:label});
 assert(!api.MAIN.includes('테마'));
 assert(api.inCategory(a,view('HBM')));
 assert(api.inCategory(b,view('구리')));
 assert(!api.inCategory(stock,view('')));
 assert(!api.categoriesOf(b).includes('테마'));
 assert.deepEqual(api.taxonomyLabels(a,'related_industries'),['반도체','HBM']);
});
test('home ranking deduplicates same industry within one article',()=>{
 const w={GaemiGTPPageMode:'other',dispatchEvent(){}};
 new Function('window','CustomEvent',fs.readFileSync('frontend/shell/center-chat/home-topics.js','utf8'))(w,function(){});
 const now=Date.now();
 const r=w.GaemiGTPNewsTopicRanking.rank([{id:'1',published_at:new Date(now-1000).toISOString(),related_sectors:['구리'],related_themes:['구리','금속'],tickers:['TGB']}],now);
 assert.equal(r.sector.find(x=>x.label==='구리').count,1);
 assert.equal(r.theme.length,0);
});
