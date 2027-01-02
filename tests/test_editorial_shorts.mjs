import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {runInNewContext} from 'node:vm';
const read=path=>readFileSync('frontend/'+path,'utf8');
const index=read('index.html'),desk=read('editorial.html'),edit=read('editorial.js');
const ui=read('editorial-shorts.js'),css=read('editorial-shorts.css'),news=read('widgets/news/news-widget.js');
test('the existing editorial grid installs the Shorts widget without putting it on broadcast or public news',()=>{
  assert.match(desk,/editorial-shorts\.js/);
  assert.doesNotMatch(index,/editorial-shorts\.js|editorial-shorts\.css/);
  assert.match(edit,/'editorial-shorts':\{title:'쇼츠',required:true/);
  assert.match(ui,/gsc-head gnw-head/);
  assert.match(ui,/'1080':1920,'1920':1080/);
  assert.match(css,/aspect-ratio:9\/16/);
  assert.match(ui,/data-esh-size-toggle/);
  assert.equal((ui.match(/data-esh-size-choice="(?:1080|1920)"/g)||[]).length,2);
});
test('shorts read the selected detail with existing voice/character and do not enter the broadcast queue',()=>{
  assert.match(news,/data-gnw-editor-single/);
  assert.match(news,/deskControl\?\.selectForShorts\?\.\(item,editorialShortMetadata\(item\)\)/);
  const local= news.slice(news.indexOf('function playEditorialShort('),news.indexOf('function hideBroadcastTalker('));
  assert.match(local,/!IS_EDITORIAL/);
  assert.match(local,/broadcastText\(article\)/);
  assert.match(local,/voiceForBroadcastItem\(directText \?/);
  assert.doesNotMatch(local,/startBroadcast|broadcast\.queue|showBroadcastCaption|BroadcastChannel/);
  assert.match(ui,/playEditorialShort\?\.\(selected\?\.article,setPhase,\{directText:text,fullSpeechEffects:/);
  assert.match(ui,/data-esh-script maxlength="1200"/);
  assert.match(local,/directText \|\| \(article \? broadcastText\(article\)/);
  assert.match(ui,/mouth_open\.webp/);
  assert.doesNotMatch(ui,/data-gnw-onair-caption/);
});

test('the optional Shorts rate label accepts and displays literal text',()=>{
  assert.match(ui,/data-esh-rate type="text"/);
  assert.match(ui,/text\('value',wording\)/);
  assert.doesNotMatch(ui,/data-esh-rate type="number"/);
});

test('Shorts controls belong to the draggable widget header and redundant guidance is omitted',()=>{
  const head=ui.match(/head\.innerHTML=.*$/m)?.[0]||'';
  assert.match(head,/data-widget-drag-handle="editorial-shorts"/);
  assert.match(head,/data-esh-play/);
  assert.doesNotMatch(head,/data-esh-full(?:\s|=|>)/); // obsolete full-screen control, not full-speech pop
  assert.match(head,/aria-controls="editorialShortsBody"/);
  assert.match(css,/\.esh-head \.gsc-head__title\{flex:1/);
  assert.match(css,/editorial-shorts"\] \{[^}]*background:none/);
  assert.doesNotMatch(ui,/data-esh-dimensions|뉴스 위젯에서 기사를 선택하거나 멘트를 쓰세요/);
  assert.doesNotMatch(edit,/준비됐어요\. 저장한 초안은 자동으로 발행되지 않아요/);
});

test('existing broadcast registered mentions use actual WAV duration, switch immediately, and expire',()=>{
 const sandbox={window:{}};runInNewContext(read('js/editorial-stock-mentions.js'),sandbox);
 const api=sandbox.window.GaemiGTPEditorialStockMentions;
 const entries=[{symbol:'NVDA',name:'엔비디아'},{symbol:'AMD',name:'AMD',explicit:true},{symbol:'AVGO',name:'브로드컴'},{symbol:'MU',name:'마이크론'},{symbol:'AAPL',name:'애플'},{symbol:'AI',name:'AI'}];
 const spoken='엔비디아, AMD, 브로드컴, 마이크론';
 const found=api.collect(spoken,entries);
 assert.deepEqual(Array.from(found,x=>x.symbol),['NVDA','AMD','AVGO','MU']);
 const timed=api.cues(spoken,found,3.3437);
 assert.equal(timed.length,4);assert.equal(timed[0].start,0);
 for(let i=0;i<timed.length;i++){
  const cue=timed[i];assert.ok(cue.end-cue.start<=2.000001);
  assert.equal(api.active(timed,cue.start).symbol,cue.symbol);
  if(i<timed.length-1){assert.equal(cue.end,timed[i+1].start);assert.equal(cue.interrupted,true);}
 }
 assert.equal(api.active(timed,3.3437),null);
 assert.deepEqual(Array.from(api.collect('AI ETF 애플리케이션 엔비디아와 엔비디아 브로드컴',entries),x=>x.symbol),['NVDA','NVDA','AVGO']);
 const single=api.cues('엔비디아 실적에 대한 설명이 이어집니다',api.collect('엔비디아 실적에 대한 설명이 이어집니다',entries),9);
 assert.equal(single[0].end,2);assert.equal(api.active(single,2),null);
 assert.match(desk,/editorial-stock-mentions\.js/);assert.match(index,/editorial-stock-mentions\.js/);
 assert.match(news,/function startBroadcastMention\(audio,spoken,item\)\{\s*if\(!IS_BROADCAST_PAGE\)return;/);
 assert.match(ui,/if\(!portrait\|\|!mention\?\.symbol/);
 assert.match(news,/mentionApi\.active\(mentionCues,audio\.currentTime\)/);
});

test('full-word Shorts playback invokes the matcher with the actual issuer registry and refreshed scripts',()=>{
 assert.match(desk,/editorial-stock-mentions\.js\?v=20270102-all-spoken-v11/);
 assert.match(desk,/news-widget\.js\?v=[^"]+full-word-noun-strict-v9/);
 const real=news.slice(news.indexOf('function playEditorialShort('),news.indexOf('function hideBroadcastTalker('));
 const registry=[{symbol:'GEV',name:'GE 버노바'}],article={title:'GE 버노바의 공급 확대'};
 const seen=[];
 const api={fullSpeechMentions(text,registered,entries){seen.push({text,registered,entries});return [];}};
 const collect=[{symbol:'GEV',name:'GE 버노바',offset:0,length:6}];
 const invoke=new Function('api','registry','collect','article',`
   const IS_EDITORIAL=true,deskControl={},broadcast={running:false,previewing:false};
   const window={GaemiGTPEditorialStockMentions:api};
   let editorialShortSession=null;
   const broadcastText=item=>item.title,broadcastSpeechText=text=>text;
   const editorialMentionEntries=item=>{if(item!==article)throw Error('wrong article');return registry;};
   const speechMentionMatches=(api,text,item)=>collect;
   const TTS_ENDPOINT='unused',voiceForBroadcastItem=()=>'',fetch=()=>new Promise(()=>{});
   ${real}
   return playEditorialShort(article,()=>{},{fullSpeechEffects:true});
 `);
 const handle=invoke(api,registry,collect,article);
 assert.ok(handle);
 assert.deepEqual(seen,[{text:article.title,registered:collect,entries:registry}]);
 handle.stop();
});


test('admin retains only the checked full-word pop control; both play and recording use it',()=>{
 const head=ui.match(/head\.innerHTML=.*$/m)?.[0]||'';
 assert.match(head,/전체 멘트 팝<input type="checkbox" data-esh-full-speech checked>/);
 assert.doesNotMatch(head,/data-esh-stock-effects|종목 팝 효과|전체 멘트 팝 \(테스트\)/);
 assert.doesNotMatch(ui,/stockEffects|model\.stockMention|stockMentionPop/);
 assert.match(ui,/fullSpeechPop\(model\.fullSpeechCue\)/);
 assert.match(ui,/const stretch=max\/width;/);
 assert.match(ui,/ctx\.fillStyle=light\?'#35373a':'#b8b8b8'/);
 assert.match(ui,/directText:text,fullSpeechEffects:size\.value==='1080'&&fullSpeech\.checked/);
 assert.match(ui,/directText:directText\(\),fullSpeechEffects:size\.value==='1080'&&fullSpeech\.checked,prepareAudio:/);
 assert.match(ui,/fullSpeech\.disabled=locked\|\|size\.value!=='1080'/);
});
test('deprecated partial pop flags cannot activate pop matching in the administrator',()=>{
 const real=news.slice(news.indexOf('function playEditorialShort('),news.indexOf('function hideBroadcastTalker('));
 const seen=[];
 const invoke=new Function('seen',`
  const IS_EDITORIAL=true,deskControl={},broadcast={running:false,previewing:false};
  const window={GaemiGTPEditorialStockMentions:{fullSpeechMentions(){seen.push('full');return [];}}};
  let editorialShortSession=null;
  const broadcastText=item=>item.title,broadcastSpeechText=text=>text;
  const editorialMentionEntries=()=>{seen.push('registry');return [];};
  const speechMentionMatches=()=>{seen.push('registration');return [];};
  const TTS_ENDPOINT='unused',voiceForBroadcastItem=()=>'',fetch=()=>new Promise(()=>{});
  ${real}
  return playEditorialShort({title:'반도체와 엔비디아'},()=>{},{stockEffects:true,fullSpeechEffects:false});
 `);
 const handle=invoke(seen);
 assert.ok(handle);assert.deepEqual(seen,[]);handle.stop();
});

test('full pop keeps unregistered connectors and verbs across market and company sentences',()=>{
 const sandbox={window:{}};
 runInNewContext(read('js/editorial-stock-mentions.js'),sandbox);
 const api=sandbox.window.GaemiGTPEditorialStockMentions;
 const spoken='반도체 수요가 늘어났고 기업은 투자 계획을 발표했다.';
 const registered=api.collect(spoken,[],[{kind:'sector',label:'반도체'},{kind:'keyword',label:'투자'}]);
 const full=api.fullSpeechMentions(spoken,registered,[]);
 assert.deepEqual(Array.from(full,x=>x.name),['반도체','수요가','늘어났고','기업은','투자','계획을','발표했다']);
 assert.ok(full.length>registered.length);
});
