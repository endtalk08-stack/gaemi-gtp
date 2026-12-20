import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
const html=readFileSync('frontend/editorial.html','utf8');
const index=readFileSync('frontend/index.html','utf8');
const source=readFileSync('frontend/widgets/news/news-widget.js','utf8');
const editor=readFileSync('frontend/editorial.js','utf8');
test('editorial mounts the normal news widget in the center and keeps editing on demand',()=>{
  assert.match(html,/<aside id="desk-left"[^>]*hidden/);
  assert.match(html,/<aside id="desk-right"[^>]*hidden/);
  assert.match(html,/aria-controls="desk-left"/);
  assert.match(html,/aria-controls="desk-right"/);
  assert.match(html,/id="desk-center"[\s\S]*data-central-widget-id="news-feed"/);
  assert.match(html,/widgets\/news\/news-widget\.js/);
  assert.match(html,/<dialog id="edit-dialog"/);
  assert.doesNotMatch(html,/촬영 화면|OBS 녹화|id="shot"|editorial-obs\.js/);
  assert.match(editor,/gaemiGTP_editorial_layout_v1/);
  assert.doesNotMatch(index,/gaemiGTP_editorial_layout_v1/);
});
test('the desk has its own voice and mode preferences and no cross-tab relay',()=>{
  assert.match(source,/gaemiGTP_editorial_anchor_voices_v1[\s\S]*gaemiGTP_news_anchor_voices_v1/);
  assert.match(source,/gaemiGTP_editorial_read_mode_v1/);
  assert.match(source,/startBroadcast\(\{story:/);
  assert.doesNotMatch(html+index+source+editor,/BroadcastChannel|editorial-control=1|GaemiGTPEditorialRelay|편집국 재생 허용/);
});
