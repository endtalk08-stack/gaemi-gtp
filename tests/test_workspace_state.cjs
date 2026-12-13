'use strict';

const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { test } = require('node:test');
const { JSDOM } = require('jsdom');

const stateSource = readFileSync('frontend/shell/workspace-state.js', 'utf8');
const shellSource = readFileSync('frontend/shell/workspace-shell-state.js', 'utf8');
const initializerSource = readFileSync('frontend/shell/workspace-initializer.js', 'utf8');
const leftResizerSource = readFileSync('frontend/shell/left-panel/left-panel-resizer.js', 'utf8');
const rightPanelSource = readFileSync('frontend/shell/right-panel/right-panel.js', 'utf8');

function createWindow(saved = null) {
  const dom = new JSDOM(`
    <body class="left-home-closed left-market-closed left-context-closed left-plugin-closed right-panel-closed">
      <aside id="leftSidebarHome"></aside>
      <aside id="leftMarketSidebar"></aside>
      <aside id="leftContextSidebar"></aside>
      <aside id="leftPluginSidebar"></aside>
      <div id="leftPanelResizer"></div>
      <main id="mainContent"><div id="mainHeroView"></div><section id="gaemiCenterNewsFeed" hidden></section></main>
      <div id="rightPanelResizer"></div><aside id="rightPanel"></aside>
      <div id="sidebarBackdrop"></div>
    </body>`, { url: 'https://gaemigtp-main.pages.dev', runScripts: 'outside-only', pretendToBeVisual: true });
  const w = dom.window;
  if (saved) w.localStorage.setItem('gaemiGTP_workspace_state_v1', JSON.stringify(saved));
  w.requestAnimationFrame = callback => w.setTimeout(callback, 0);
  w.GaemiGTPAppState = {
    getActiveStock: () => '삼성전자',
    getCurrentAppMode: () => 'gaemi',
    setActiveStock() {},
    setCurrentAppMode() {}
  };
  w.GaemiGTPRightPanelShell = { setPanelWidth() {}, initializeWorkspaceInteractions() {} };
  w.GaemiGTPCenterChatSearch = { selectAppMode() {}, enterChatWorkspace() {} };
  w.GaemiCenterNews = {
    showNews() {
      w.document.getElementById('mainHeroView').classList.add('hidden');
      w.document.body.classList.add('analysis-mode');
      w.document.getElementById('mainContent').classList.add('is-news-view');
      w.document.getElementById('gaemiCenterNewsFeed').hidden = false;
    },
    showChat() {
      this.showNews();
      w.document.getElementById('mainContent').classList.remove('is-news-view');
      w.document.getElementById('mainContent').classList.add('is-article-view');
    },
    restoreScroll() {}
  };
  w.GaemiGTPApp = { restoreLastConversation() {} };
  w.eval(stateSource);
  w.eval(shellSource);
  w.eval(initializerSource);
  return { dom, window: w };
}

async function waitForRestore(window) {
  await new Promise(resolve => window.setTimeout(resolve, 20));
}

test('open left market sidebar survives page reload and is rendered as open', async () => {
  const first = createWindow();
  first.window.workspaceUIReady = true; // Model a fully initialized page before the user changes state.
  first.window.document.body.classList.add('left-market-open');
  first.window.GaemiGTPWorkspaceShellState.save();
  const saved = JSON.parse(first.window.localStorage.getItem('gaemiGTP_workspace_state_v1'));
  assert.equal(saved.leftMarketOpen, true);
  first.dom.window.close();

  const second = createWindow(saved);
  // Simulate a resize/layout sync before DOMContentLoaded restoration begins.
  second.window.GaemiGTPWorkspaceShellState.apply();
  assert.deepEqual(JSON.parse(second.window.localStorage.getItem('gaemiGTP_workspace_state_v1')), saved);
  second.window.GaemiGTPWorkspaceInitializer.initialize();
  await waitForRestore(second.window);
  assert.equal(second.window.document.body.classList.contains('left-market-open'), true);
  assert.equal(second.window.document.body.classList.contains('left-market-closed'), false);
  assert.equal(second.window.document.getElementById('leftMarketSidebar').getAttribute('aria-hidden'), 'false');
  second.dom.window.close();
});

test('center News selection survives page reload without falling back to Chat home', async () => {
  const first = createWindow();
  first.window.workspaceUIReady = true; // Model a fully initialized page before the user changes state.
  first.window.document.getElementById('mainContent').classList.add('is-news-view');
  first.window.document.getElementById('mainHeroView').classList.add('hidden');
  first.window.document.body.classList.add('analysis-mode');
  first.window.GaemiGTPWorkspaceShellState.save();
  const saved = JSON.parse(first.window.localStorage.getItem('gaemiGTP_workspace_state_v1'));
  assert.equal(saved.centerView, 'news');
  first.dom.window.close();

  const second = createWindow(saved);
  // Simulate a resize/layout sync before DOMContentLoaded restoration begins.
  second.window.GaemiGTPWorkspaceShellState.apply();
  assert.deepEqual(JSON.parse(second.window.localStorage.getItem('gaemiGTP_workspace_state_v1')), saved);
  second.window.GaemiGTPWorkspaceInitializer.initialize();
  await waitForRestore(second.window);
  assert.equal(second.window.document.getElementById('mainContent').classList.contains('is-news-view'), true);
  assert.equal(second.window.document.getElementById('gaemiCenterNewsFeed').hidden, false);
  assert.equal(second.window.document.getElementById('mainHeroView').classList.contains('hidden'), true);
  second.dom.window.close();
});



test('left and right panels use identical minimum, maximum and resize handle width', () => {
  const appCss = readFileSync('frontend/css/app.css', 'utf8');
  const rightCss = readFileSync('frontend/shell/right-panel/right-panel.css', 'utf8');
  assert.match(appCss, /--left-sidebar-width:\s*360px/);
  assert.match(appCss, /#leftPanelResizer\s*\{[^}]*flex:\s*0 0 10px[\s\S]*?width:\s*10px/);
  assert.match(rightCss, /#rightPanelResizer\s*\{[^}]*flex:\s*0 0 10px[\s\S]*?width:\s*10px/);
  assert.match(appCss, /--left-sidebar-width:\s*360px/);
  assert.match(rightCss, /min-width:\s*360px/);
  assert.match(leftResizerSource, /MAX_PANEL_WIDTH_RATIO = 0\.25/);
  assert.match(rightPanelSource, /MAX_PANEL_WIDTH_RATIO = 0\.25/);
  assert.match(leftResizerSource, /LEFT_WIDTH_KEY = 'gaemiGTP_left_sidebar_width_v2'/);
  assert.match(rightPanelSource, /RIGHT_WIDTH_KEY = 'gaemiGTP_right_panel_width_v2'/);
});

test('left sidebar matches the right panel 360px minimum and 25 percent maximum', () => {
  const dom = new JSDOM(`
    <body>
      <div id="leftNavRail"></div>
      <div id="leftPanelResizer"></div>
      <div id="rightPanel"></div>
      <div id="rightPanelResizer"></div>
    </body>`, { url: 'https://gaemigtp-main.pages.dev', runScripts: 'outside-only' });
  const w = dom.window;
  Object.defineProperty(w, 'innerWidth', { value: 1920, configurable: true });
  w.document.getElementById('leftNavRail').getBoundingClientRect = () => ({ width: 58 });
  w.document.getElementById('rightPanel').getBoundingClientRect = () => ({ width: 360 });
  w.document.getElementById('rightPanelResizer').getBoundingClientRect = () => ({ width: 10 });
  w.eval(leftResizerSource);

  w.eval(rightPanelSource);
  assert.equal(w.GaemiGTPLeftPanelShell.getMaxLeftWidth(), w.GaemiGTPRightPanelShell.getMaxPanelWidth());
  assert.equal(w.GaemiGTPLeftPanelShell.applyLeftWidth(100), 360);
  assert.equal(w.GaemiGTPLeftPanelShell.applyLeftWidth(5000), 480);
  dom.window.close();
});

test('left sidebar uses the same drag-and-save behavior as the right panel', () => {
  const dom = new JSDOM(`
    <body class="left-market-open">
      <div id="leftNavRail"></div>
      <div id="leftPanelResizer"></div>
      <div id="rightPanel"></div>
      <div id="rightPanelResizer"></div>
    </body>`, { url: 'https://gaemigtp-main.pages.dev', runScripts: 'outside-only', pretendToBeVisual: true });
  const w = dom.window;
  Object.defineProperty(w, 'innerWidth', { value: 1920, configurable: true });
  w.document.getElementById('leftNavRail').getBoundingClientRect = () => ({ width: 58 });
  w.document.getElementById('rightPanel').getBoundingClientRect = () => ({ width: 360 });
  w.document.getElementById('rightPanelResizer').getBoundingClientRect = () => ({ width: 10 });
  const resizer = w.document.getElementById('leftPanelResizer');
  w.eval(leftResizerSource);

  w.GaemiGTPLeftPanelShell.initializeLeftPanelResizer();
  assert.equal(w.document.documentElement.style.getPropertyValue('--left-sidebar-width'), '360px');

  resizer.dispatchEvent(new w.MouseEvent('pointerdown', { bubbles: true, clientX: 420 }));
  w.dispatchEvent(new w.MouseEvent('pointermove', { bubbles: true, clientX: 480 }));
  assert.equal(w.document.documentElement.style.getPropertyValue('--left-sidebar-width'), '420px');
  w.dispatchEvent(new w.MouseEvent('pointerup', { bubbles: true }));
  assert.equal(w.localStorage.getItem('gaemiGTP_left_sidebar_width_v2'), '420');

  w.localStorage.setItem('gaemiGTP_left_sidebar_width_v2', '1557');
  assert.equal(w.GaemiGTPLeftPanelShell.restoreLeftWidth(), 480);
  dom.window.close();
});

test('right panel width is independently resizable with a 360px minimum and shared 25 percent maximum', () => {
  const dom = new JSDOM(`
    <body class="right-panel-open">
      <div id="gaemiWorkspace">
        <div id="leftNavRail"></div>
        <div id="leftPanelResizer"></div>
        <div id="rightPanelResizer"></div>
        <aside id="rightPanel"></aside>
      </div>
    </body>`, { url: 'https://gaemigtp-main.pages.dev', runScripts: 'outside-only', pretendToBeVisual: true });
  const w = dom.window;
  Object.defineProperty(w, 'innerWidth', { value: 1920, configurable: true });
  const resizer = w.document.getElementById('rightPanelResizer');
  const panel = w.document.getElementById('rightPanel');
  w.eval(rightPanelSource);

  assert.equal(w.GaemiGTPRightPanelShell.applyPanelWidth(100), 360);
  assert.equal(w.GaemiGTPRightPanelShell.applyPanelWidth(1000), 480);

  w.GaemiGTPRightPanelShell.applyPanelWidth(360);
  w.GaemiGTPRightPanelShell.initializeWorkspaceInteractions();
  resizer.dispatchEvent(new w.MouseEvent('pointerdown', { bubbles: true, clientX: 500 }));
  w.dispatchEvent(new w.MouseEvent('pointermove', { bubbles: true, clientX: 440 }));
  assert.equal(w.document.getElementById('gaemiWorkspace').style.getPropertyValue('--right-panel-width'), '420px');
  w.dispatchEvent(new w.MouseEvent('pointerup', { bubbles: true }));
  assert.equal(w.localStorage.getItem('gaemiGTP_right_panel_width_v2'), '420');
  dom.window.close();
});

test('right panel resizer is an interactive desktop column handle and mobile remains full-screen', () => {
  const css = readFileSync('frontend/shell/right-panel/right-panel.css', 'utf8');
  assert.match(css, /#rightPanelResizer[\s\S]*?cursor:\s*col-resize/);
  assert.match(css, /#rightPanelResizer[\s\S]*?pointer-events:\s*auto/);
  assert.match(css, /@media \(max-width:\s*1023px\)[\s\S]*?right-panel-open[\s\S]*?#rightPanelResizer[\s\S]*?display:\s*none/);
});

test('old chat and home workspace states restore the correct surface without analysis calls', async () => {
  for (const centerView of ['chat', 'home', 'news']) {
    const {dom,window:w}=createWindow({centerView,appMode:'pro',leftMarketOpen:true,rightPanelOpen:true});
    const fail=()=>assert.fail('retired chat called during startup');
    w.GaemiGTPCenterChatSearch={selectAppMode:fail,enterChatWorkspace:fail};
    w.GaemiGTPApp={restoreLastConversation:fail};
    w.localStorage.setItem('gaemiGTP_chat_history_v1','saved-history');
    w.GaemiGTPWorkspaceInitializer.initialize();
    await waitForRestore(w);
    assert.equal(w.document.getElementById('mainContent').classList.contains('is-news-view'),centerView !== 'chat');
    assert.equal(w.document.getElementById('mainContent').classList.contains('is-article-view'),centerView === 'chat');
    assert.equal(w.document.getElementById('gaemiCenterNewsFeed').hidden,false);
    assert.equal(w.document.body.classList.contains('left-market-open'),true);
    assert.equal(w.document.body.classList.contains('right-panel-open'),true);
    assert.equal(w.localStorage.getItem('gaemiGTP_chat_history_v1'),'saved-history');
    dom.window.close();
  }
});
test('production entrypoint mounts only the news center and preserves shared widgets', () => {
  const dom=new JSDOM(readFileSync('frontend/index.html','utf8'),{url:'https://gaemigtp-main.pages.dev',runScripts:'outside-only'});
  const w=dom.window;
  const doc=w.document;
  assert.equal(doc.querySelector('#chatArea,#leftSidebarRecentBody,#heroModeMenu,#bottomModeMenu'),null);
  for (const id of ['mainHeroView','heroStockInput','bottomStockInput']) assert.ok(doc.getElementById(id),id);
  assert.equal(doc.querySelector('.gaemi-home-heading').textContent,'시장이 움직인 순간');
  assert.equal(doc.querySelectorAll('.gaemi-home-toolbar__center button').length,4);
  assert.ok(doc.querySelector('#mainContent.is-news-view > #gaemiCenterNewsFeed:not([hidden])'));
  for(const id of ['centralWidgetDock','rightPanel','leftMarketSidebar','leftContextSidebar','leftPluginSidebar']) assert.ok(doc.getElementById(id),id);
  const scripts=[...doc.querySelectorAll('script[src]')].map(x=>x.getAttribute('src').split('?')[0]);
  for(const path of ['js/app.js','shell/center-chat/ai-chat.js','shell/center-chat/analysis-flow.js','shell/center-chat/search-controls.js','js/why-flow.js','js/analysis-api.js']) assert.ok(!scripts.includes(path),path);
  for(const path of ['widgets/news/us-news-ai.js','widgets/news/us-macro-news.js','widgets/news/news-widget.js','widgets/headlines/headlines.js','widgets/market-tags/market-tags.js','shell/center-chat/widget-dock/widget-dock.js','shell/workspace-startup.js','shell/center-chat/news-selection.js']) assert.ok(scripts.includes(path),path);
  let selections=[];
  w.addEventListener('gaemi:news-stock-selected',e=>selections.push(JSON.parse(JSON.stringify(e.detail))));
  w.eval(readFileSync('frontend/shell/center-chat/news-selection.js','utf8'));
  w.selectStockForNews('엔비디아',{symbol:'NVDA',market:'us'});
  assert.deepEqual(selections,[{name:'엔비디아',symbol:'NVDA',market:'us'}]);
  w.eval(readFileSync('frontend/shell/center-chat/news-feed.js','utf8'));
  const dock=doc.getElementById('centralWidgetDock');
  const broadcastWidget=doc.createElement('div');
  dock.appendChild(broadcastWidget);
  w.document.body.classList.add('left-market-open','right-panel-open');
  w.GaemiCenterNews.showChat();
  assert.ok(doc.getElementById('mainContent').classList.contains('is-article-view'));
  assert.ok(doc.getElementById('mainContent').classList.contains('is-chat-home'));
  assert.equal(doc.getElementById('mainHeroView').hidden,false);
  assert.equal(doc.getElementById('gaemiCenterNewsFeed').hidden,true);
  const searchEvents=[];
  w.addEventListener('gaemi:news-search', e=>searchEvents.push(e.detail.query));
  w.fetch=()=>assert.fail('search shell must not call legacy endpoints');
  doc.getElementById('heroStockInput').value='하이닉스';
  w.GaemiCenterNews.submitSearch('heroStockInput');
  assert.deepEqual(searchEvents,['하이닉스']);
  assert.equal(doc.getElementById('mainHeroView').hidden,true);
  assert.equal(doc.getElementById('gaemiCenterNewsFeed').hidden,false);
  assert.equal(doc.getElementById('bottomStockInput').value,'하이닉스');
  assert.equal(doc.getElementById('mainContent').classList.contains('is-chat-home'),false);
  assert.equal(doc.querySelector('[data-center-mode="chat"]').getAttribute('aria-current'),'page');
  assert.equal(broadcastWidget.parentNode,dock);
  w.GaemiCenterNews.showNews();
  assert.ok(doc.getElementById('mainContent').classList.contains('is-news-view'));
  assert.equal(doc.querySelector('[data-center-mode="news"]').getAttribute('aria-current'),'page');
  assert.equal(doc.getElementById('mainHeroView').hidden,true);
  assert.equal(broadcastWidget.parentNode,dock);
  assert.ok(doc.body.classList.contains('left-market-open'));
  assert.ok(doc.body.classList.contains('right-panel-open'));
  assert.equal(typeof w.GaemiCenterNews.setItems,'function');
  dom.window.close();
});
