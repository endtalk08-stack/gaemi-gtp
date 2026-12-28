import assert from 'node:assert/strict';
import test from 'node:test';
import {onRequestGet} from '../functions/news/macro/us.js';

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
    const response=await onRequestGet({env,request:new Request('https://example.test/news/macro/us?include=kr-popular')});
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
      assert.equal(out.category,row.change_pct>0?'왜 올랐어?':'왜 떨어졌어?');
      assert.notEqual(out.title,out.keyword);
    }
    for(const row of [krOld,usOld,krLegacy,usLegacy]){
      const out=find(row); assert.ok(out);
      assert.equal(out.title,row.stock_name+' · '+row.keyword);
      assert.equal(out.body,row.lines.join('\n\n'));
    }
  } finally {Date.now=savedNow;}
});
