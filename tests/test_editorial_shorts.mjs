import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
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
  assert.match(ui,/playEditorialShort\?\.\(selected\?\.article,setPhase,\{directText:text\}\)/);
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
  assert.match(head,/data-esh-full/);
  assert.match(head,/aria-controls="editorialShortsBody"/);
  assert.match(css,/\.esh-head \.gsc-head__title\{flex:1/);
  assert.match(css,/editorial-shorts"\] \{[^}]*background:none/);
  assert.doesNotMatch(ui,/data-esh-dimensions|뉴스 위젯에서 기사를 선택하거나 멘트를 쓰세요/);
  assert.doesNotMatch(edit,/준비됐어요\. 저장한 초안은 자동으로 발행되지 않아요/);
});

test('market chart background reads only selected existing history and can render the same snapshot for recording',async()=>{
  const {runInNewContext}=await import('node:vm');
  const src=read('editorial-market-chart.js'),browser={};
  runInNewContext(src,{window:browser,AbortSignal,Intl,Date});
  const chart=browser.GaemiGTPEditorialMarketChart;
  const now=Date.parse('2027-01-01T05:00:00Z'),t=now-60000;
  const calls=[];
  const fetcher=async(url)=>{calls.push(url);return {ok:true,json:async()=>url.includes('bitget')
    ?{code:'00000',data:[[t,'102','104','100','103'],[t-300000,'100','102','99','101'],[t+600000,'100','102','99','101'],[t-600000,'100','99','98','101']]}
    :{bars:[{openTime:t,close:'103'},{openTime:t-60000,close:'102'},{openTime:t+600000,close:'104'}]}};};
  const one=await chart.load('nasdaq',fetcher,now);
  assert.equal(one.length,1);
  assert.equal(calls.length,1);
  assert.equal(one[0].rows.length,2);
  assert.equal(one[0].rows[0].at,t-300000);
  assert.equal(one[0].rows[1].close,103);
  calls.length=0;
  const all=await chart.load('all',fetcher,now);
  assert.equal(all.length,4);
  assert.equal(new Set(calls).size,4);
  assert.equal(all[2].unit,'USD/oz');
  assert.equal(all[3].symbol,'DXY');
  const ctx={globalAlpha:1,labels:[],strokes:0,rects:0,save(){},restore(){},fillText(v){this.labels.push(v)},beginPath(){},moveTo(){},lineTo(){},stroke(){this.strokes++},fillRect(){this.rects++}};
  assert.equal(chart.draw(ctx,all,1080,1920,'dark'),true);
  assert.ok(ctx.labels.includes('나스닥선물 100')&&ctx.labels.includes('국제 금')&&ctx.labels.includes('달러인덱스'));
  assert.ok(ctx.rects>=2&&ctx.strokes>=12);
  assert.equal(calls.length,4,'drawing preview/recording must not fetch');
  assert.doesNotMatch(src,/setInterval|WebSocket|setTimeout\(/);
  assert.match(desk,/editorial-market-chart\.js/);
  assert.doesNotMatch(index,/editorial-market-chart\.js/);
  assert.match(ui,/market-chart.*해외 시장 차트/);
  assert.match(ui,/GaemiGTPEditorialMarketChart\.draw\(ctx,bg.charts,W,H,model.tone\)/);
  assert.match(ui,/canvas.captureStream\(30\)/);
});
