import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
const read=p=>readFileSync('frontend/'+p,'utf8');
const html=read('editorial.html'), index=read('index.html');
const source=read('widgets/news/news-widget.js'), shell=read('shell/workspace-state.js');
const dock=read('shell/center-chat/widget-dock/widget-dock.js'), script=read('editorial.js');
test('admin uses live broadcast shell markup and scripts, not a second layout or chat',()=>{
  for(const id of ['leftMarketSidebar','gaemiWorkspace','mainContent','leftPanelResizer','rightPanelResizer','rightPanel','centralWidgetDock','centralWidgetDockBody'])
    for(const page of [index,html]) assert.match(page,new RegExp('id="'+id+'"'));
  for(const asset of ['css/app.css','shell/workspace-state.js','shell/workspace-shell-state.js','shell/left-panel/left-panel-resizer.js','shell/right-panel/right-panel.js','shell/center-chat/widget-dock/widget-dock.js']) {
    const version=index.match(new RegExp(asset.replaceAll('.','\\.')+'\\?v=[^"]+'))?.[0];
    assert.ok(version, asset);
    assert.ok(html.includes(version), asset);
  }
  assert.doesNotMatch(html,/id="chatArea"|data-center-mode=|chat-input|editorial-layout\.js|quote-client|market-sidebar\.js|workspace-initializer\.js/);
  assert.match(html,/<dialog id="edit-dialog"/);
  assert.match(html,/<dialog id="drafts-dialog"/);
});
test('editorial dock is mode-isolated and only initialises after the owner API or fixture',()=>{
  assert.match(html,/data-workspace-kind="editorial"/);
  assert.doesNotMatch(index,/data-workspace-kind="editorial"/);
  assert.match(script,/await api\(\)[\s\S]+startWidget\(\)/);
  assert.match(script,/GaemiGTPEditorialWidgets=Object\.freeze\(\{'news-feed'/);
  assert.match(dock,/EDITORIAL_PLACEMENTS_KEY[\s\S]+onEditorialPage/);
  assert.match(dock,/return; \/\/ No broadcast migrations, quote listeners, subscriptions, or timers\./);
  assert.match(shell,/gaemiGTP_workspace_state_editorial_v1/);
});
test('the desk has its own voice and mode preferences and no cross-tab relay',()=>{
  assert.match(source,/gaemiGTP_editorial_anchor_voices_v1[\s\S]*gaemiGTP_news_anchor_voices_v1/);
  assert.match(source,/gaemiGTP_editorial_read_mode_v1/);
  assert.match(source,/startBroadcast\(\{story:/);
  assert.doesNotMatch(html+index+source+script,/BroadcastChannel|editorial-control=1|GaemiGTPEditorialRelay|편집국 재생 허용/);
});
