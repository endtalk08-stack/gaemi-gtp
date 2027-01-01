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
// These spelling variants belong to existing verified ticker identities, not
// newly inferred companies. Only explicit ticker context admits new English forms.
const stockNameVariants=Object.freeze({
 XOM:['엑슨모빌','엑손모빌','Exxon Mobil','ExxonMobil'],
 JPM:['JP모건','제이피모간','제이피모간 체이스','JPMorgan','JPMorgan Chase','JPMorgan Chase & Co.'],
 ANT:['앤트로픽','앤스로픽','Anthropic']
});
const koreanName=alias=>/[가-힣]/u.test(alias)&&/^[A-Za-z0-9가-힣\s]+$/u.test(alias)&&alias.replace(/\s/g,'').length>=3;
const stockAliasKey=alias=>alias.replace(/\s+/g,'').toLowerCase();
// Korean company names often acquire or lose spaces in translated articles.
// Preserve word boundaries and actual offsets; never match an unregistered root.
const stockAliasPattern=alias=>koreanName(alias)?(alias.replace(/\s+/g,'').match(/[A-Za-z0-9]+|[가-힣]/gu)||[]).map(escaped).join('\\s*'):alias.split(/\s+/).map(escaped).join('\\s*');
const stockAliases=(entry,symbol,name)=>[name,...(entry.aliases||[]),...(stockNameVariants[symbol]||[]).filter(alias=>entry.explicit||!/^[A-Za-z]/.test(alias)||symbol==='ANT')];
function collect(text, entries, terms=[]){
 const spoken=String(text||''), candidates=new Map();
 for(const entry of entries||[]){
  const symbol=norm(entry.symbol),name=String(entry.name||'').trim();
  if(!/^(?:[A-Z][A-Z0-9.-]{0,14}|[0-9][0-9A-Z]{5})$/.test(symbol)||!name)continue;
  const aliases=stockAliases(entry,symbol,name);
  if((entry.explicit||shortBrands.has(symbol))&&/^[A-Z][A-Z0-9.-]{1,14}$/.test(symbol)&&!ambiguousSymbols.has(symbol))aliases.push(symbol);
  for(let alias of aliases){
   alias=String(alias||'').trim();if(!alias)continue;
   if(/^[A-Za-z0-9.\-]+$/.test(alias)){
    if(ambiguousSymbols.has(alias.toUpperCase())||(!shortBrands.has(alias)&&alias.length<3))continue;
    // An isolated ticker is a stronger signal than a substring, but common
    // English words/codes are accepted only as pre-registered aliases.
    if(!entry.explicit&&!shortBrands.has(alias))continue;
   }else if(alias.replace(/\s/g,'').length<3&&!entry.explicit&&!shortBrands.has(alias))continue;
   const key=stockAliasKey(alias),existing=candidates.get(key);
   // Ambiguous aliases must not invent a specific ticker. Prefer a verified
   // related article ticker; otherwise drop the ambiguous alias.
   if(existing&&existing.symbol!==symbol){
    if(entry.explicit&&!existing.explicit)candidates.set(key,{symbol,name,alias,explicit:true});
    else if(!existing.explicit||entry.explicit)candidates.set(key,{ambiguous:true,explicit:Boolean(existing.explicit||entry.explicit)});
   }else if(!existing)candidates.set(key,{symbol,name,alias,explicit:Boolean(entry.explicit)});
  }
 }
 const matches=[];
 for(const v of candidates.values()){
  if(v.ambiguous)continue;
  const ascii=/^[A-Za-z0-9.\-]+$/.test(v.alias);
  const tail=ascii?'(?=$|[^A-Za-z0-9])':'(?=$|[^가-힣A-Za-z0-9]|'+particle+'(?=$|[^가-힣A-Za-z0-9]))';
  const head=ascii?'(^|[^A-Za-z0-9가-힣])':'(^|[^가-힣A-Za-z0-9])';
  const pattern=new RegExp(head+'('+stockAliasPattern(v.alias)+')'+tail,ascii&&(!v.explicit||v.alias===v.symbol)?'g':'gi');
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
// Full-article pops follow every spoken word in the original order.
const popParticle=/^(?:이나|나|당|으로부터|로부터|에서의|으로의|로의|와의|과의|까지의|부터의|만의|만은|만도|와도|과도|이라는|라는|이라고|라고|에게서|한테서|에서는|에서도|에게는|에게도|으로는|으로도|로는|로도|까지는|까지도|부터는|부터도|보다는|와는|과는|에는|에도|에서|에게|한테|으로|까지|부터|보다|처럼|께서|이랑|은|는|이|가|을|를|의|와|과|에|로|도|만|랑)$/u;
const englishStop=/^(?:a|an|the|to|of|and|or|as|by|at|on|for|in|is|are|was|were|be|been|from|with|that|this|it|not)$/iu;
// Additional matching is deliberately restricted to the full-article editor.
// Verified name/alias spans may contain multiple words or joined spelling. A
// company remains one cue, displayed exactly as spoken (not the canonical name).
function fullRegistryStocks(source,entries){
 const aliases=new Map();
 for(const entry of entries||[]){
  const symbol=norm(entry.symbol),name=String(entry.name||'').trim();
  if(!/^(?:[A-Z][A-Z0-9.-]{0,14}|[0-9][0-9A-Z]{5})$/.test(symbol)||!name)continue;
  const known=stockAliases(entry,symbol,name);
  if((entry.explicit||shortBrands.has(symbol))&&/^[A-Z][A-Z0-9.-]{1,14}$/.test(symbol)&&!ambiguousSymbols.has(symbol))known.push(symbol);
  for(const raw of known){
   const alias=String(raw||'').trim();if(!alias)continue;
   const ascii=/^[A-Za-z0-9.\-]+$/.test(alias);
   if(ascii&&(ambiguousSymbols.has(alias.toUpperCase())||englishStop.test(alias)||alias.length<3&&!entry.explicit&&!shortBrands.has(alias)))continue;
   if(!ascii&&alias.replace(/\s/g,'').length<3&&!entry.explicit&&!shortBrands.has(alias))continue;
   const key=stockAliasKey(alias),prior=aliases.get(key);
   if(prior&&prior.symbol!==symbol){
    if(entry.explicit&&!prior.explicit)aliases.set(key,{symbol,alias,explicit:true});
    else if(!prior.explicit||entry.explicit)aliases.set(key,{ambiguous:true,explicit:Boolean(prior.explicit||entry.explicit)});
   }else if(!prior)aliases.set(key,{symbol,alias,explicit:Boolean(entry.explicit)});
  }
 }
 const suffix=popParticle.source.slice(1,-1);
 const tail='(?=$|[^가-힣A-Za-z0-9]|(?:'+suffix+'|(?:주식|주가|주)(?:'+suffix+')?)(?=$|[^가-힣A-Za-z0-9]))';
 const out=[];
 for(const hit of aliases.values()){
  if(hit.ambiguous)continue;
  const pattern=new RegExp('(^|[^가-힣A-Za-z0-9])('+stockAliasPattern(hit.alias)+')'+tail,'giu');
  for(const match of source.matchAll(pattern)){
   const offset=match.index+match[1].length;
   out.push({symbol:hit.symbol,name:match[2],offset,length:match[2].length});
  }
 }
 return out;
}
const stockSymbol=/^(?:[A-Z][A-Z0-9.-]{0,14}|[0-9][0-9A-Z]{5})$/u;
function fullSpeechMentions(text,registered=[],entries=[]){
 const source=String(text||'');
 const tokens=Array.from(source.matchAll(/[^\s·ㆍ()[\]{}]+/gu),m=>{
  const prefix=m[0].match(/^[,.;:!?…，。！？'"“”‘’(\[]+/u)?.[0].length||0;
  const word=m[0].replace(/^[,.;:!?…，。！？'"“”‘’(\[]+|[,.;:!?…，。！？'"“”‘’)\]]+$/gu,'');
  return {word,offset:m.index,length:m[0].length,start:m.index+prefix,end:m.index+prefix+word.length};
 });
 const stocks=[...(registered||[]).filter(h=>stockSymbol.test(h.symbol||'')),...fullRegistryStocks(source,entries)]
  .filter(h=>Number.isInteger(h.offset)&&Number.isInteger(h.length)&&h.offset>=0&&h.length>0&&h.offset+h.length<=source.length)
  .sort((a,b)=>a.offset-b.offset||b.length-a.length);
 const out=[];
 for(let k=0;k<tokens.length;k++){
  const {word,offset,length,start,end}=tokens[k];
  const stock=stocks.find(h=>h.offset===start);
  if(stock){
   const stockEnd=stock.offset+stock.length;
   let last=k;while(tokens[last+1]&&tokens[last+1].start<stockEnd)last++;
   const name=source.slice(stock.offset,stockEnd);
   const tokenEnd=tokens[last].offset+tokens[last].length;
   const attached=source.slice(stockEnd,tokens[last].end).match(/^(주가|주식)(.*)$/u);
   if(attached&&(!attached[2]||popParticle.test(attached[2]))){
    out.push({symbol:'word:'+offset,name,offset,length:stockEnd-offset});
    out.push({symbol:'word:'+stockEnd,name:attached[1],offset:stockEnd,length:tokenEnd-stockEnd});
   }else out.push({symbol:'word:'+offset,name,offset,length:tokenEnd-offset});
   k=last;continue;
  }
  // Include every spoken lexical token, whether registered or unseen. Strip
  // only surrounding punctuation; keep particles and verb forms intact so
  // the visible sequence stays connected to the actual voice. No allowlist.
  if(word&&/[가-힣A-Za-z0-9]/u.test(word))out.push({symbol:'word:'+offset,name:word,offset,length});
 }
 return out;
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
 // The pop takes a short moment to visibly enter. Start its cue 150ms
 // ahead of the estimated speech boundary; taper at the beginning so close
 // initial words cannot be collapsed into one cue at t=0.
 const out=(mentions||[]).map(m=>{const boundary=at((prefix[m.offset]||0)/total);return {...m,start:boundary-Math.min(.15,boundary*.5)};});
 return out.map((m,i)=>({...m,end:Math.min(duration,hold?Infinity:m.start+2,out[i+1]?.start??Infinity),interrupted:Boolean(out[i+1]&&(hold||out[i+1].start<m.start+2))})).filter(m=>m.end>m.start);
}
function active(cues,time){
 if(!Number.isFinite(time)||time<0)return null;
 const cue=(cues||[]).find(c=>c.start<=time&&time<c.end);if(!cue)return null;
 return {symbol:cue.symbol,name:cue.name,age:time-cue.start,remaining:cue.end-time,interrupted:cue.interrupted===true};
}
window.GaemiGTPEditorialStockMentions=Object.freeze({collect,cues,active,fullSpeechMentions});
}());
