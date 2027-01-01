/* Registered stock, market, sector and theme mentions: one short name cue per spoken occurrence.
 * Supertonic returns a WAV, not word timestamps. Timing is estimated from the
 * actual spoken text, duration and available speech envelope, and rendered from
 * the audio element's currentTime rather than a wall-clock timer. */
(function(){
'use strict';
const shortBrands=new Set(['애플','메타','인텔','기아','구글','우버','보잉','샤오미','퀄컴','안랩','AMD','ASML','TSMC','Arm','ARM','SK하이닉스','테슬라','엔비디아','NVDA','AVGO','MSFT','TSLA','AAPL','PLTR','SOXL','SOXS','TSM','MU','INTC','GOOGL','GOOG']);
const ambiguousSymbols=new Set(['AI','IT','US','UK','EU','ETF','CEO','CFO','GPU','CPU','USD','KRW','FED','FOMC','CPI','PMI','EPS','IPO','NATO']);
const norm=s=>String(s||'').trim().toUpperCase().replace(/^\$/,'').replace(/\.(?:O|N|K)$/,'');
const escaped=s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
const particle='(?:의|은|는|이|가|을|를|와|과|도|에|에서|로|으로|께|에게|보다|만|까지|부터|에선|이랑|랑|등|주식|주가|주)';
function collect(text, entries, terms=[]){
 const spoken=String(text||''), candidates=new Map();
 for(const entry of entries||[]){
  const symbol=norm(entry.symbol),name=String(entry.name||'').trim();
  if(!/^(?:[A-Z][A-Z0-9.-]{0,14}|[0-9][0-9A-Z]{5})$/.test(symbol)||!name)continue;
  const aliases=[name,...(entry.aliases||[])];
  if((entry.explicit||shortBrands.has(symbol))&&/^[A-Z][A-Z0-9.-]{1,14}$/.test(symbol)&&!ambiguousSymbols.has(symbol))aliases.push(symbol);
  for(let alias of aliases){
   alias=String(alias||'').trim();if(!alias)continue;
   if(/^[A-Za-z0-9.\-]+$/.test(alias)){
    if(ambiguousSymbols.has(alias.toUpperCase())||(!shortBrands.has(alias)&&alias.length<3))continue;
    // An isolated ticker is a stronger signal than a substring, but common
    // English words/codes are accepted only as pre-registered aliases.
    if(!entry.explicit&&!shortBrands.has(alias))continue;
   }else if(alias.replace(/\s/g,'').length<3&&!entry.explicit&&!shortBrands.has(alias))continue;
   const key=alias.toLowerCase(),existing=candidates.get(key);
   // Ambiguous aliases must not invent a specific ticker. Prefer a verified
   // related article ticker; otherwise drop the ambiguous alias.
   if(existing&&existing.symbol!==symbol){
    if(entry.explicit&&!existing.explicit)candidates.set(key,{symbol,name,alias,explicit:true});
    else if(!existing.explicit||entry.explicit)candidates.set(key,{ambiguous:true});
   }else if(!existing)candidates.set(key,{symbol,name,alias,explicit:Boolean(entry.explicit)});
  }
 }
 const matches=[];
 for(const v of candidates.values()){
  if(v.ambiguous)continue;
  const ascii=/^[A-Za-z0-9.\-]+$/.test(v.alias);
  const tail=ascii?'(?=$|[^A-Za-z0-9])':'(?=$|[^가-힣A-Za-z0-9]|'+particle+'(?=$|[^가-힣A-Za-z0-9]))';
  const head=ascii?'(^|[^A-Za-z0-9가-힣])':'(^|[^가-힣A-Za-z0-9])';
  const pattern=new RegExp(head+'('+escaped(v.alias)+')'+tail,ascii?'g':'gi');
  for(const m of spoken.matchAll(pattern)){
   const offset=m.index+m[1].length;
   matches.push({symbol:v.symbol,name:v.name,offset,length:m[2].length});
  }
 }
 // Registered compounds are spoken as separate concepts, not one giant pop.
 // The market/indicator names remain whole (e.g. 원·달러 환율, 시카고 PMI).
 const termAliases=new Map(),compounds=new Map();
 const allowedKinds=['market','sector','theme','indicator','keyword'];
 const compact=label=>label.replace(/[·ㆍ\s]/g,'').toLowerCase();
 const onlyWithinCompound=new Set(['기업','서비스','완화','정책','관리','기술']);
 const addAlias=(alias,kind)=>{
  alias=String(alias||'').trim();if(!alias)return;
  const key=alias.toLowerCase();if(!termAliases.has(key))termAliases.set(key,{alias,kind});
 };
 for(const entry of terms||[]){
  if(!['sector','theme'].includes(entry?.kind))continue;
  const label=String(entry.label||'').trim(),parts=label.split(/[·ㆍ]/).map(x=>x.trim()).filter(Boolean);
  if(parts.length<2)continue;
  const key=compact(label);if(!compounds.has(key))compounds.set(key,{parts,kind:entry.kind});
  for(const part of parts)if(!onlyWithinCompound.has(part))addAlias(part,entry.kind);
 }
 for(const entry of terms||[]){
  if(!allowedKinds.includes(entry?.kind))continue;
  for(const raw of [entry.label,...(entry.aliases||[])]){
   const label=String(raw||'').trim();if(!label)continue;
   if(['sector','theme'].includes(entry.kind)&&compounds.has(compact(label)))continue;
   for(const alias of [label,label.replace(/[·ㆍ]/g,' ')])addAlias(alias,entry.kind);
  }
 }
 const head='(^|[^가-힣A-Za-z0-9])';
 const koreanTail='(?=$|[^가-힣A-Za-z0-9]|'+particle+'(?=$|[^가-힣A-Za-z0-9]))';
 const keywordTail='(?=$|[^가-힣A-Za-z0-9]|'+particle+'(?=$|[^가-힣A-Za-z0-9])|(?:하|해|했|되|됐|당하|당해|당했)[가-힣]{0,7}(?=$|[^가-힣A-Za-z0-9])|(?:이(?:다|었[가-힣]{0,5}|고|며|라[가-힣]{0,4})|입니다|인)(?=$|[^가-힣A-Za-z0-9]))';
 // A compound may be written with a dot, space, or no separator. Capture the
 // individual word offsets even in the joined spelling (e.g. 우주항공).
 for(const {parts,kind} of compounds.values()){
  const pattern=new RegExp(head+'('+parts.map(p=>'('+escaped(p)+')').join('[·ㆍ\\s]*')+')'+koreanTail,'gi');
  for(const m of spoken.matchAll(pattern)){
   let from=0;const base=m.index+m[1].length;
   for(let i=0;i<parts.length;i++){
    const word=m[i+3],index=m[2].indexOf(word,from);
    matches.push({symbol:kind+':'+parts[i],name:word,offset:base+index,length:word.length});from=index+word.length;
   }
  }
 }
 for(const {alias,kind} of termAliases.values()){
  const ascii=/^[A-Za-z0-9.\-&]+$/.test(alias);
  const tail=ascii?'(?=$|[^A-Za-z0-9])':kind==='keyword'?keywordTail:koreanTail;
  const pattern=new RegExp(head+'('+escaped(alias)+')'+tail,'gi');
  for(const m of spoken.matchAll(pattern)){
   const offset=m.index+m[1].length;
   // A currency amount is not itself a dollar-market mention.
   if(kind==='market'&&m[2]==='달러'&&/(?:\d|[억만조천백십])\s*$/.test(spoken.slice(0,offset)))continue;
   matches.push({symbol:kind+':'+alias,name:m[2],offset,length:m[2].length});
  }
 }
 matches.sort((a,b)=>a.offset-b.offset||b.length-a.length);
 const out=[];let end=-1;
 for(const m of matches){
  // The owner excludes this generic standalone word; specific registered
  // phrases (e.g. 국방 사이버보안 인증) still keep their full label.
  if(m.name.trim()==='인증')continue;
  if(m.offset<end)continue;
  end=m.offset+m.length;
  // Suppress overlapping aliases of the same written occurrence only.
  // The same company can be spoken more than once and must pop each time.
  out.push(m);
 }
 return out;
}
// Full-article word pops use the original spoken offsets. Only the visual
// label drops a proven particle; unrecognized/ambiguous words stay intact.
const popNouns=new Set(('것 곳 말 수 하이퍼스케일러 삼성전자 SK하이닉스 엔비디아 애플 테슬라 반도체 모바일 D램 DRAM DDR HBM 낸드 메모리 칩 구매 가격 인상 인하 상승 하락 급등 급락 반등 감소 증가 수요 공급 공급망 투자 매출 매출액 순이익 영업이익 실적 발표 전망 가이던스 목표주가 주가 주식 주식시장 증시 시장 나스닥 코스피 코스닥 지수 섹터 업종 테마 종목 기업 회사 제조업 제조 용량 경쟁 인프라 데이터센터 데이터 AI 인공지능 소프트웨어 하드웨어 자동차 모빌리티 우주 항공 전자부품 디스플레이 보안 해킹 성장 산업 제품 원가 비용 부담 마진 부품 소비자 전자 업체 업계 전반 트렌드 압력 변화 심화 완화 구조 요인 영향 해석 여지 배경 경쟁력 판매 판매량 생산 생산량 확대 축소 수익 수익률 이익 실적치 예상 추정치 기대 기대감 우려 불안 불확실성 전망치 상회 하회 부합 금리 기준금리 국채 채권 국채금리 달러 원달러 환율 유가 원유 금 가격 원자재 비트코인 이더리움 가상자산 수급 순유입 순유출 자금 거래량 거래대금 PER PBR EPS RSI ETF 연준 의사록 회의 금리인상 금리인하 물가 인플레이션 고용 실업률 임금 소비 생산자물가 소비자물가 지표 관세 정책 무역 협상 합의 계약 중단 거래 규제 반영 진입 도입 철회 승인 거부 수용 연장 지연 재개 종료 시작 추진 검토 확인 공개 개선 악화 집중 강화 약화 촉진 제한 확정 확보 조정 대응 예상 전망 경제 경기 재정 통화 트럼프 정부 미국 한국 중국 일본 유럽 한국경제 외신 뉴스 기사 기관 시장조사기관 전문가 기업가 작가 화가 국가 공급가 판매가 인상가 매수가 매도가 취득가 투자가 평가 투자자 금융 금융기관 은행 증권사 자산 부채 기준 이번 이달 지난달 올해 내년 오늘 어제 현재 대상 원인 이유 결과 사실 내용 설명 핵심 항목 상황 시점 시간 기간 분기 하반기 상반기 상장 거래소 보고서 집계 자료 연구 보고 발표치 수치 규모 퍼센트 포인트 가능성 리스크 평가 가치 기업가치 투자심리 실질금리 소매판매 상장사 주주 배당 자사주 공시 임원 인증 안전자산 위험자산 규정 매수 매도 순매수 순매도 매수세 매도세 매도압력 수익성 회복 공급과잉 재고 재고량').split(/\s+/));
const popParticle=/^(?:으로부터|로부터|에서의|으로의|로의|와의|과의|까지의|부터의|만의|만은|만도|와도|과도|이라는|라는|이라고|라고|에게서|한테서|에서는|에서도|에게는|에게도|으로는|으로도|로는|로도|까지는|까지도|부터는|부터도|보다는|와는|과는|에는|에도|에서|에게|한테|으로|까지|부터|보다|처럼|께서|이랑|은|는|이|가|을|를|의|와|과|에|로|도|만|랑)$/u;
// In ad-like word mode, discard reporting/connecting boilerplate only.
// Retain negatives, conditions and meaningful native verbs instead of
// turning them into false positive claims. Action nouns are displayed as
// the actual written root (심화되는 → 심화), never a guessed synonym.
const popActions=new Set(('인상 인하 상승 하락 급등 급락 반등 감소 증가 확대 축소 수요 공급 투자 성장 제조 생산 구매 판매 경쟁 심화 완화 변화 반영 합의 협상 발표 공개 예상 전망 상회 하회 부합 중단 재개 종료 시작 도입 진입 승인 거부 철회 연장 지연 체결 계약 확정 추진 검토 확인 개선 악화 강화 약화 제한 촉진 확보 조정 대응 회복 해킹 보안 규제 매수 매도 상장 순매수 순매도 지급 인수 합병 발행 상향 하향 인하 지지 반대 채택 수용 절감 경신 기록 초과 달성 발생 유지 적용 감소 증가 포함 제외 보류 대체 전환').split(/\s+/));
const popActionEnding=/^(?:하는|하다|한다|한|할|하며|하면서|하기|하게|하여|해|해서|했다|했다고|했고|했으며|했지만|했다는|하는지|합니다|했습니다|하고|되는|되다|된다|된|될|되며|되면서|되기|되도록|된다고|되어|되었다|되었으며|되었습니다|됩니다|되고|돼|돼서|됐다|됐고|됐다고|됐으며|됐지만|된다는|되는지)$/u;
const popFiller=/^(?:전해졌(?:다|으며|고|다고|습니다)|전해진(?:다|다고)|전해지(?:는|며)|전했다|전했습니다|전한다고|따르면|따라서|가운데|두고|데|것|것으로|것으로는|것이다|것입니다|것이며|보여준다|보여줍니다|밝혔다|밝혔습니다|밝혔으며|설명했다|설명했습니다|말했다|말했습니다|이라고\s*말했다)$/u;
function fullSpeechMentions(text,registered=[]){
 const source=String(text||'');
 return Array.from(source.matchAll(/\S+/gu),m=>{
  const prefix=m[0].match(/^[,.;:!?…，。！？]+/u)?.[0].length||0;
  const word=m[0].replace(/^[,.;:!?…，。！？]+|[,.;:!?…，。！？]+$/gu,'');
  const start=m.index+prefix,end=start+word.length;
  let name=word;
  if(popFiller.test(word))return {symbol:'word:'+m.index,name:'',offset:m.index,length:m[0].length};
  // Registered issuer / sector / indicator matches are stronger evidence
  // than any suffix heuristic. Never merge separate spoken tokens.
  if(!popNouns.has(word)){
   const candidates=[];
   const latin=word.match(/^[A-Za-z][A-Za-z0-9.&-]*/u)?.[0];
   if(latin&&latin.length<word.length)candidates.push(latin);
   for(const hit of registered||[]){
    const hitEnd=hit.offset+hit.length;
    if(hit.offset<=start&&hitEnd>start&&hitEnd<end)candidates.push(source.slice(start,hitEnd));
   }
   for(let i=word.length-1;i>=1;i--)if(popNouns.has(word.slice(0,i))||(word[i-1]==='들'&&popNouns.has(word.slice(0,i-1))))candidates.push(word.slice(0,i));
   candidates.sort((a,b)=>b.length-a.length);
   const noun=candidates.find(base=>popParticle.test(word.slice(base.length)));
   if(noun)name=noun;
   else if(!/(?:않|못|없)/u.test(word)){
    for(let i=word.length-1;i>=2;i--){
     const base=word.slice(0,i);
     if(popActions.has(base)&&popActionEnding.test(word.slice(i))){name=base;break;}
    }
   }
  }
  return {symbol:'word:'+m.index,name,offset:m.index,length:m[0].length};
 }).filter(m=>m.name);
}
function weights(text){
 const prefix=[0];
 for(let i=0;i<text.length;i++){
  const c=text[i],w=/[가-힣]/.test(c)?1:/[A-Z0-9]/.test(c)?1.3:/[a-z]/.test(c)?.8:/[.!?。;]/.test(c)?2.4:/[,，:]/.test(c)?1.1:/\s/.test(c)?.22:.4;
  prefix.push(prefix[i]+w);
 }
 return prefix;
}
function cues(text,mentions,duration,envelope,step=.06,hold=false){
 if(!Number.isFinite(duration)||duration<=0)return [];
 const prefix=weights(String(text||'')),total=prefix[prefix.length-1]||1;
 // Reuse voice envelope if already decoded. Quiet consonants retain weight;
 // extended silence consumes less of the spoken-text timeline.
 let audioWeights=null;
 if(Array.isArray(envelope)&&envelope.length>3&&envelope.length*step>=duration*.85){
  audioWeights=[0];for(const mouth of envelope)audioWeights.push(audioWeights.at(-1)+(mouth==='closed'?.35:1));
 }
 function at(f){
  if(!audioWeights)return f*duration;
  const target=f*audioWeights.at(-1);let lo=0,hi=audioWeights.length-1;
  while(lo<hi){const m=(lo+hi)>>>1;if(audioWeights[m]<target)lo=m+1;else hi=m;}
  return Math.min(duration,lo*step);
 }
 const out=(mentions||[]).map(m=>({...m,start:at((prefix[m.offset]||0)/total)}));
 return out.map((m,i)=>({...m,end:Math.min(duration,hold?Infinity:m.start+2,out[i+1]?.start??Infinity),interrupted:Boolean(out[i+1]&&(hold||out[i+1].start<m.start+2))})).filter(m=>m.end>m.start);
}
function active(cues,time){
 if(!Number.isFinite(time)||time<0)return null;
 const cue=(cues||[]).find(c=>c.start<=time&&time<c.end);if(!cue)return null;
 return {symbol:cue.symbol,name:cue.name,age:time-cue.start,remaining:cue.end-time,interrupted:cue.interrupted===true};
}
window.GaemiGTPEditorialStockMentions=Object.freeze({collect,cues,active,fullSpeechMentions});
}());
