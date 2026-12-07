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
const widthLimitsSource = readFileSync('frontend/shell/workspace-width-limits.js', 'utf8');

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



test('left and right panels use identical shared maximum and preserve five market columns', () => {
  const appCss = readFileSync('frontend/css/app.css', 'utf8');
  const rightCss = readFileSync('frontend/shell/right-panel/right-panel.css', 'utf8');
  const dockCss = readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css', 'utf8');
  const indexHtml = readFileSync('frontend/index.html', 'utf8');
  const helperIndex = indexHtml.indexOf('workspace-width-limits.js');
  const rightControllerIndex = indexHtml.indexOf('right-panel.js?v=20261208-five-column-sidebar-budget-v1');
  const leftControllerIndex = indexHtml.indexOf('left-panel-resizer.js?v=20261208-five-column-sidebar-budget-v1');
  assert.ok(helperIndex >= 0 && helperIndex < rightControllerIndex && rightControllerIndex < leftControllerIndex);
  assert.match(appCss, /--left-sidebar-width:\s*360px/);
  assert.match(appCss, /#leftPanelResizer\s*\{[^}]*flex:\s*0 0 10px[\s\S]*?width:\s*10px/);
  assert.match(rightCss, /#rightPanelResizer\s*\{[^}]*flex:\s*0 0 10px[\s\S]*?width:\s*10px/);
  assert.match(rightCss, /min-width:\s*360px/);
  assert.match(dockCss, /--central-widget-min-columns:\s*5/);
  assert.match(dockCss, /--central-widget-min-column-width:\s*180px/);
  assert.match(dockCss, /--central-widget-column-gap:\s*8px/);
  assert.match(dockCss, /--central-widget-inline-padding:\s*12px/);
  assert.match(dockCss, /--central-widget-max-width:\s*1143px/);
  assert.match(dockCss, /max-width:\s*var\\(--central-widget-max-width\\)/);
  assert.match(leftResizerSource, /getSharedMaxSidebarWidth/);
  assert.match(rightPanelSource, /getSharedMaxSidebarWidth/);
  assert.match(leftResizerSource, /LEFT_WIDTH_KEY = 'gaemiGTP_left_sidebar_width_v2'/);
  assert.match(rightPanelSource, /RIGHT_WIDTH_KEY = 'gaemiGTP_right_panel_width_v2'/);
  assert.match(widthLimitsSource, /FALLBACK_COLUMNS = 5/);
  assert.match(widthLimitsSource, /FALLBACK_CARD_MIN_WIDTH = 180/);
});

test('left sidebar maximum is the shared five-column width budget', () => {
  const dom = new JSDOM(`
    <body>
      <div id="leftNavRail"></div>
      <div id="leftPanelResizer"></div>
      <div id="rightPanel"></div>
      <div id="rightPanelResizer"></div>
    </body>`, { url: 'https://gaemigtp-main.pages.dev', runScripts: 'outside-only' });
  const w = dom.window;
  Object.defineProperty(w, 'innerWidth', { value: 1920, configurable: true });
  w.document.getElementById('leftNavRail').getBoundingClientRect = () => ({ width: 0 });
  w.document.getElementById('rightPanel').getBoundingClientRect = () => ({ width: 360 });
  w.document.getElementById('rightPanelResizer').getBoundingClientRect = () => ({ width: 10 });
  w.eval(widthLimitsSource);
  w.eval(leftResizerSource);
  w.eval(rightPanelSource);
  assert.equal(w.GaemiGTPWorkspaceWidthLimits.getCenterMinimumWidth(), 956);
  assert.equal(w.GaemiGTPWorkspaceWidthLimits.getCenterMaximumWidth(), 1143);
  assert.equal(w.GaemiGTPWorkspaceWidthLimits.getSharedMaxSidebarWidth(), 378);
  assert.equal(w.GaemiGTPLeftPanelShell.getMaxLeftWidth(), 378);
  assert.equal(w.GaemiGTPRightPanelShell.getMaxPanelWidth(), 378);
  assert.equal(1920 - 378 * 2 - 10 * 2, 1144);
  assert.equal(w.GaemiGTPLeftPanelShell.applyLeftWidth(100), 360);
  assert.equal(w.GaemiGTPLeftPanelShell.applyLeftWidth(5000), 378);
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
  w.document.getElementById('leftNavRail').getBoundingClientRect = () => ({ width: 0 });
  w.document.getElementById('rightPanel').getBoundingClientRect = () => ({ width: 360 });
  w.document.getElementById('rightPanelResizer').getBoundingClientRect = () => ({ width: 10 });
  const resizer = w.document.getElementById('leftPanelResizer');
  w.eval(widthLimitsSource);
  w.eval(leftResizerSource);

  w.GaemiGTPLeftPanelShell.initializeLeftPanelResizer();
  assert.equal(w.document.documentElement.style.getPropertyValue('--left-sidebar-width'), '360px');

  resizer.dispatchEvent(new w.MouseEvent('pointerdown', { bubbles: true, clientX: 420 }));
  w.dispatchEvent(new w.MouseEvent('pointermove', { bubbles: true, clientX: 438 }));
  assert.equal(w.document.documentElement.style.getPropertyValue('--left-sidebar-width'), '378px');
  w.dispatchEvent(new w.MouseEvent('pointerup', { bubbles: true }));
  assert.equal(w.localStorage.getItem('gaemiGTP_left_sidebar_width_v2'), '378');

  w.localStorage.setItem('gaemiGTP_left_sidebar_width_v2', '1557');
  assert.equal(w.GaemiGTPLeftPanelShell.restoreLeftWidth(), 378);
  dom.window.close();
});

test('right panel width is independently resizable with the shared five-column maximum', () => {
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
  w.eval(widthLimitsSource);
  w.eval(rightPanelSource);

  assert.equal(w.GaemiGTPWorkspaceWidthLimits.getCenterMinimumWidth(), 956);
  assert.equal(w.GaemiGTPWorkspaceWidthLimits.getCenterMaximumWidth(), 1143);
  assert.equal(w.GaemiGTPWorkspaceWidthLimits.getSharedMaxSidebarWidth(1728), 282);
  assert.equal(w.GaemiGTPRightPanelShell.applyPanelWidth(100), 360);
  assert.equal(w.GaemiGTPRightPanelShell.applyPanelWidth(1000), 378);

  w.GaemiGTPRightPanelShell.applyPanelWidth(360);
  w.GaemiGTPRightPanelShell.initializeWorkspaceInteractions();
  resizer.dispatchEvent(new w.MouseEvent('pointerdown', { bubbles: true, clientX: 500 }));
  w.dispatchEvent(new w.MouseEvent('pointermove', { bubbles: true, clientX: 482 }));
  assert.equal(w.document.getElementById('gaemiWorkspace').style.getPropertyValue('--right-panel-width'), '378px');
  w.dispatchEvent(new w.MouseEvent('pointerup', { bubbles: true }));
  assert.equal(w.localStorage.getItem('gaemiGTP_right_panel_width_v2'), '378');
  dom.window.close();
});

test('right panel resizer is an interactive desktop column handle and mobile remains full-screen', () => {
  const css = readFileSync('frontend/shell/right-panel/right-panel.css', 'utf8');
  assert.match(css, /#rightPanelResizer[\s\S]*?cursor:\s*col-resize/);
  assert.match(css, /#rightPanelResizer[\s\S]*?pointer-events:\s*auto/);
  assert.match(css, /@media \(max-width:\s*1023px\)[\s\S]*?right-panel-open[\s\S]*?#rightPanelResizer[\s\S]*?display:\s*none/);
});
