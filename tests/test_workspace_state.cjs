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

test('the News tab survives reload on / without changing the broadcast workspace', async () => {
  const keys = { news: 'gaemiGTP_workspace_state_news_v1', broadcast: 'gaemiGTP_workspace_state_v1' };
  for (const [mode, expected] of [['news', 'all-news'], ['broadcast', 'chat']]) {
    const first = createWindow();
    first.window.workspaceUIReady = true;
    first.window.GaemiGTPPageMode = mode;
    first.window.GaemiGTPApp.getChatState = () => ({ all: true, stock: null, messages: [] });
    first.window.document.getElementById('mainHeroView').classList.add('hidden');
    first.window.GaemiGTPWorkspaceShellState.save();
    const saved = JSON.parse(first.window.localStorage.getItem(keys[mode]));
    assert.equal(first.window.localStorage.getItem(keys[mode === 'news' ? 'broadcast' : 'news']), null, mode);
    assert.equal(saved.centerView, expected, mode);
    first.dom.window.close();
  }

  // A search typed after opening all news is a normal chat again.
  const searched = createWindow();
  searched.window.workspaceUIReady = true;
  searched.window.GaemiGTPPageMode = 'news';
  searched.window.GaemiGTPApp.getChatState = () => ({ all: false, stock: '엔비디아' });
  searched.window.document.getElementById('mainHeroView').classList.add('hidden');
  searched.window.GaemiGTPWorkspaceShellState.save();
  assert.equal(JSON.parse(searched.window.localStorage.getItem(keys.news)).centerView, 'chat');
  searched.dom.window.close();

  for (const [mode, opensAllNews] of [['news', true], ['broadcast', false]]) {
    const second = createWindow();
    second.window.GaemiGTPPageMode = mode;
    second.window.localStorage.setItem(keys.news, JSON.stringify({ centerView: 'all-news' }));
    second.window.localStorage.setItem(keys.broadcast, JSON.stringify({ centerView: 'chat', rightPanelOpen: true }));
    const calls = [];
    second.window.GaemiCenterNews.showAllNews = () => calls.push('all-news');
    second.window.GaemiGTPApp.restoreLastConversation = () => calls.push('last-chat');
    second.window.GaemiGTPWorkspaceInitializer.initialize();
    await waitForRestore(second.window);
    assert.deepEqual(calls, opensAllNews ? ['all-news'] : ['last-chat'], mode);
    assert.equal(second.window.document.body.classList.contains('right-panel-open'), !opensAllNews, mode);
    second.dom.window.close();
  }
});


test('broadcast desktop left maximize replaces search and restores layout without moving widgets',()=>{
 const {dom,window:w}=createWindow();
 const d=w.document;
 Object.defineProperty(w,'innerWidth',{value:1920,configurable:true});
 w.GaemiGTPPageMode='broadcast';
 w.workspaceUIReady=true;
 const home=d.getElementById('leftSidebarHome');
 home.innerHTML='<button data-left-home-search>search</button><button data-left-panel-maximize hidden><i data-left-panel-maximize-icon="maximize"></i><i data-left-panel-maximize-icon="restore" class="hidden"></i></button><ul id="leftSidebarHomePluginList"></ul><div id="portableMap">업종맵</div>';
 const map=d.getElementById('portableMap');
 d.body.classList.add('left-home-open','right-panel-open');
 w.eval(readFileSync('frontend/shell/left-sidebar-home/left-sidebar-home.js','utf8'));
 w.GaemiGTPWorkspaceShellState.apply();
 const max=home.querySelector('[data-left-panel-maximize]'),search=home.querySelector('[data-left-home-search]');
 assert.equal(max.hidden,false);assert.equal(search.hidden,true);
 w.toggleLeftPanelMaximize();
 assert.equal(d.body.classList.contains('left-home-maximized'),true);
 assert.equal(d.body.classList.contains('right-panel-open'),true);
 assert.equal(max.getAttribute('aria-pressed'),'true');
 assert.equal(max.querySelector('[data-left-panel-maximize-icon="restore"]').classList.contains('hidden'),false);
 assert.equal(map.parentElement,home);
 w.toggleLeftPanelMaximize();
 assert.equal(d.body.classList.contains('left-home-maximized'),false);
 assert.equal(d.body.classList.contains('right-panel-open'),true);
 assert.equal(map.parentElement,home);
 w.toggleLeftPanelMaximize();w.closeLeftSidebarHome();
 assert.equal(d.body.classList.contains('left-home-maximized'),false);
 assert.equal(d.body.classList.contains('right-panel-open'),true);
 w.GaemiGTPPageMode='news';w.GaemiGTPWorkspaceShellState.apply();
 assert.equal(max.hidden,true);assert.equal(search.hidden,false);
 w.GaemiGTPPageMode='broadcast';Object.defineProperty(w,'innerWidth',{value:500,configurable:true});
 w.GaemiGTPWorkspaceShellState.apply();assert.equal(max.hidden,true);assert.equal(search.hidden,false);
 const css=readFileSync('frontend/shell/left-sidebar-home/left-sidebar-home.css','utf8');
 assert.match(css,/body\.left-home-open\.left-home-maximized #leftSidebarHome\.left-sidebar-home\s*\{[^}]*width:100vw!important/);
 dom.window.close();
});
