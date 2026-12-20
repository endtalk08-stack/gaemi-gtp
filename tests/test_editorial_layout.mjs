import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import test from 'node:test';

const html=readFileSync('frontend/editorial.html','utf8');
const index=readFileSync('frontend/index.html','utf8');
test('the desk mounts the existing widget and opens the article form only in a dialog',()=>{
  assert.match(html,/data-central-widget-id="news-feed"/);
  assert.match(html,/widgets\/news\/news-widget\.js/);
  assert.match(html,/<dialog id="edit-dialog"/);
  assert.doesNotMatch(html,/촬영 화면|OBS 녹화|id="shot"|editorial-obs\.js/);
});
test('only the opted-in existing broadcast page loads the receiver',()=>{
  const loader=index.match(/<script data-editorial-broadcast-loader>([\s\S]*?)<\/script>/)[1];
  function loads(pathname,search){
    const assets=[];
    runInNewContext(loader,{location:{pathname,search},URLSearchParams,document:{
      createElement:()=>({}),head:{appendChild:e=>assets.push(e.href||e.src)}
    }});
    return assets;
  }
  assert.deepEqual(loads('/','?editorial-control=1'),[]);
  assert.deepEqual(loads('/broadcast',''),[]);
  assert.deepEqual(loads('/broadcast','?editorial-control=1'),[
    '/editorial-broadcast-control.css?v=1','/editorial-broadcast-control.js?v=1',
  ]);
});
