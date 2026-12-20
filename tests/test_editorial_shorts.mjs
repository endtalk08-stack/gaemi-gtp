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
  assert.match(ui,/'1080':1920,'720':1280/);
  assert.match(css,/aspect-ratio:9\/16/);
});
test('shorts read the selected detail with existing voice/character and do not enter the broadcast queue',()=>{
  assert.match(news,/data-gnw-editor-single/);
  assert.match(news,/deskControl\?\.selectForShorts\?\.\(item,editorialShortMetadata\(item\)\)/);
  const local= news.slice(news.indexOf('function playEditorialShort('),news.indexOf('function hideBroadcastTalker('));
  assert.match(local,/!IS_EDITORIAL/);
  assert.match(local,/broadcastText\(article\)/);
  assert.match(local,/voiceForBroadcastItem\(directText \?/);
  assert.doesNotMatch(local,/startBroadcast|broadcast\.queue|showBroadcastCaption|BroadcastChannel/);
  assert.match(ui,/playEditorialShort\?\.\(selected\?\.article,setPhase,\{directText:text,audioDocument:out\?\.doc\}\)/);
  assert.match(ui,/data-esh-script maxlength="1200"/);
  assert.match(local,/directText \|\| \(article \? broadcastText\(article\)/);
  assert.match(ui,/mouth_open\.webp/);
  assert.doesNotMatch(ui,/data-gnw-onair-caption/);
});

test('the capture window mirrors the frame at 9:16 without taking over the controller',()=>{
  assert.match(ui,/window\.open\('about:blank'/);
  assert.match(ui,/doc\.importNode\(art,true\)/);
  assert.match(ui,/audioDocument:out\?\.doc/);
  assert.doesNotMatch(ui,/requestFullscreen|exitFullscreen/);
  assert.match(css,/min\(100vw,56\.25vh\)/);
});
