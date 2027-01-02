const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { JSDOM } = require('jsdom');

function dispatchPointer(window, target, type, x, y, pointerType = 'mouse') {
  const event = new window.Event(type, { bubbles: true, cancelable: true });
  Object.defineProperties(event, {
    pointerId: { value: 1 },
    pointerType: { value: pointerType },
    button: { value: 0 },
    clientX: { value: x },
    clientY: { value: y }
  });
  target.dispatchEvent(event);
}

test('widgets keep identity and live content while moving without move buttons', () => {
  const dom = new JSDOM('<aside id="leftMarketSidebar"><div class="flex-1 overflow-y-auto"></div></aside><main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main><aside id="rightPanel"><div id="rightPanelContent"></div></aside>', { url: 'https://example.test/broadcast', runScripts: 'outside-only' });
  const w = dom.window;
  w.setInterval = () => 0;
  w.fetch = async () => ({ ok: false });
  w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
  w.eval(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js', 'utf8'));
  const dock = w.GaemiGTPWidgetDock;
  dock.initialize();
  dock.add('qqq');
  const card = w.document.querySelector('[data-central-widget-id="qqq"]');
  assert.ok(card);
  assert.equal(card.querySelector('[aria-label="위젯 위치"]'), null);
  for (const place of ['right', 'left', 'center']) {
    assert.equal(dock.move('qqq', place), true);
    const slot = place === 'center'
      ? w.document.getElementById('centralWidgetDockBody')
      : place === 'left'
        ? w.document.querySelector('[data-portable-widget-slot="left"]')
        : w.document.querySelector('[data-portable-widget-slot="' + place + '"]');
    assert.equal(card.parentElement, slot);
  }
  dock.move('qqq', 'right');
  dock.add('spy');
  assert.equal(w.document.querySelector('[data-central-widget-id="qqq"]'), card);
  w.dispatchEvent(new w.CustomEvent('gaemi:qqq-quote', { detail: { quote: { symbol: 'QQQ', price: 600, change_pct: 2, received_at_ms: Date.now(), stale: false } } }));
  assert.equal(card.querySelector('[data-kospi-price]').textContent, '600.00');
  dock.add('news-caption');
  dock.move('news-caption', 'left');
  dock.setNewsHeadline('테스트 속보');
  assert.equal(w.document.querySelector('[data-news-caption-title]').textContent, '테스트 속보');
  Object.defineProperty(w, 'innerWidth', { value: 390 });
  w.document.body.classList.add('left-plugin-open', 'right-panel-open');
  dock.move('spy', 'left');
  assert.equal(w.document.body.classList.contains('left-market-open'), true);
  assert.equal(w.document.body.classList.contains('left-home-open'), false);
  assert.equal(w.document.body.classList.contains('left-context-open'), false);
  assert.equal(w.document.body.classList.contains('left-plugin-open'), false);
  assert.equal(w.document.body.classList.contains('right-panel-open'), false);
  w.eval(readFileSync('frontend/shell/workspace-shell-state.js', 'utf8'));
  w.GaemiGTPWorkspaceShellState.apply();
  assert.equal(w.document.body.classList.contains('left-market-closed'), false);
  assert.equal(w.document.body.classList.contains('left-plugin-closed'), true);
  dock.remove('qqq');
  assert.equal(card.isConnected, false);
  assert.equal(dock.move('qqq', 'right'), false);
  dom.window.close();
});


test('dragging a widget into the left market sidebar keeps that sidebar open', () => {
  const dom = new JSDOM(
    '<aside id="leftMarketSidebar"><div class="flex-1 overflow-y-auto"></div></aside><main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main><aside id="rightPanel"><div id="rightPanelContent"></div></aside>',
    { url: 'https://example.test/broadcast', runScripts: 'outside-only' }
  );
  const w = dom.window;
  w.setInterval = () => 0;
  w.fetch = async () => ({ ok: false });
  Object.defineProperty(w, 'innerWidth', { value: 1440 });
  w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
  w.eval(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js', 'utf8'));
  w.eval(readFileSync('frontend/shell/workspace-shell-state.js', 'utf8'));

  const dock = w.GaemiGTPWidgetDock;
  dock.initialize();
  dock.add('qqq');
  const card = w.document.querySelector('[data-central-widget-id="qqq"]');
  assert.ok(card);
  w.document.body.classList.add('left-plugin-open', 'right-panel-open');
  w.document.elementFromPoint = () => w.document.getElementById('leftMarketSidebar');

  dispatchPointer(w, card, 'pointerdown', 10, 0);
  dispatchPointer(w, w.document, 'pointermove', 100, 0);
  dispatchPointer(w, w.document, 'pointerup', 100, 0);

  const slot = w.document.querySelector('[data-portable-widget-slot="left"]');
  assert.equal(card.parentElement, slot);
  assert.equal(w.document.body.classList.contains('left-market-open'), true);
  assert.equal(w.document.body.classList.contains('left-plugin-open'), false);
  assert.equal(w.document.body.classList.contains('right-panel-open'), true);
  w.GaemiGTPWorkspaceShellState.apply();
  assert.equal(w.document.body.classList.contains('left-market-closed'), false);
  assert.equal(w.document.body.classList.contains('left-plugin-closed'), true);
  dom.window.close();
});


test('embedded gaemiGTP market sidebar has no tabs; left widgets stack and restore after refresh', () => {
  const html = readFileSync('frontend/index.html', 'utf8');
  const boot = (w) => {
    w.setInterval = () => 0;
    w.fetch = async () => ({ ok: false });
    w.WebSocket = undefined;
    Object.defineProperty(w, 'innerWidth', { value: 1920 });
    for (const path of [
      'frontend/shell/workspace-shell-state.js',
      'frontend/shell/left-sidebar-home/left-sidebar-home.js',
      'frontend/widgets/catalog/catalog.js',
      'frontend/shell/left-market-sidebar/market-sidebar.js',
      'frontend/widgets/trading-value/trading-value-widget.js',
      'frontend/shell/center-chat/widget-dock/widget-dock.js'
    ]) w.eval(readFileSync(path, 'utf8'));
    w.GaemiGTPMarketSidebar.bindMarketControls();
    w.GaemiGTPWidgetDock.initialize();
    w.GaemiGTPSidebarHome.showSection('market');
    w.document.body.classList.add('right-panel-open');
    w.GaemiGTPWorkspaceShellState.apply();
    return w.GaemiGTPWidgetDock;
  };
  const dom = new JSDOM(html, { url: 'https://example.test/broadcast', runScripts: 'outside-only' });
  const w = dom.window;
  // Old layout: QQQ saved under the 시장 tab, SPY under the 업종 tab.
  w.localStorage.setItem('gaemiGTP_central_widget_dock_v1', JSON.stringify(['qqq', 'spy']));
  w.localStorage.setItem('gaemiGTP_widget_placements_v1', JSON.stringify({ qqq: 'left', spy: 'left' }));
  w.localStorage.setItem('gaemiGTP_widget_left_tabs_v1', JSON.stringify({ qqq: 'realtime', spy: 'industry' }));
  const dock = boot(w);
  const market = w.document.getElementById('leftMarketSidebar');
  const card = id => w.document.querySelector('[data-central-widget-id="' + id + '"]');
  assert.equal(market.querySelectorAll('[data-info-tab-action]').length, 0, 'no 시장/업종/거래대금 tabs');
  // Quote widgets move to the center; 거래대금 becomes a left widget once.
  assert.equal(dock.getPlacement('qqq'), 'center');
  assert.equal(dock.getPlacement('spy'), 'center');
  assert.equal(card('qqq').parentElement.id, 'centralWidgetDockBody');
  assert.deepEqual(Array.from(dock.getActiveIds()), ['qqq', 'spy', 'trading-value']);
  assert.equal(dock.getPlacement('trading-value'), 'left');
  const leftSlot = market.querySelector('[data-portable-widget-slot="left"]');
  assert.equal(card('trading-value').parentElement, leftSlot);
  assert.equal(leftSlot.hidden, false);
  assert.ok(card('trading-value').querySelector('#marketRankingWidget #marketRankingList'), 'the ranking node sits in the widget card');
  assert.equal(w.localStorage.getItem('gaemiGTP_widget_left_tabs_v1'), null);
  // Another left widget stacks in the same slot (no tab switching).
  w.document.elementFromPoint = () => market;
  dispatchPointer(w, card('qqq'), 'pointerdown', 700, 0);
  dispatchPointer(w, w.document, 'pointermove', 150, 0);
  dispatchPointer(w, w.document, 'pointerup', 150, 0);
  assert.equal(card('qqq').parentElement, leftSlot);
  assert.equal(market.querySelectorAll('[data-portable-widget-slot="left"]').length, 1);
  assert.equal(market.parentElement.id, 'leftSidebarHomeSectionContent');
  assert.equal(w.document.body.classList.contains('left-home-open'), true);
  // Removing 거래대금 returns its node home hidden; it is not re-added on refresh.
  dock.remove('trading-value');
  assert.equal(w.document.getElementById('marketRankingWidget').parentElement.id, 'marketRankingHome');
  const saved = Object.fromEntries(['gaemiGTP_central_widget_dock_broadcast_v2', 'gaemiGTP_widget_placements_v1', 'gaemiGTP_trading_value_widget_added_v1']
    .map(key => [key, w.localStorage.getItem(key)]));
  const second = new JSDOM(html, { url: 'https://example.test/broadcast', runScripts: 'outside-only' });
  for (const [key, value] of Object.entries(saved)) second.window.localStorage.setItem(key, value);
  const restoredDock = boot(second.window);
  assert.equal(restoredDock.getPlacement('qqq'), 'left', 'a manual left move is kept after refresh');
  assert.equal(restoredDock.isActive('trading-value'), false);
  dom.window.close();
  second.window.close();
});

test('plugin widgets add to their designated slots without switching away from the plugin or center view', () => {
  const html = readFileSync('frontend/index.html', 'utf8');
  assert.match(html, /catalog\.js\?v=20261221-kr-popular-live-v1/);
  assert.match(html, /plugin-sidebar\.js\?v=20261219-left-order-v1/);
  assert.match(html, /widget-dock\.js\?v=20261221-kr-popular-mount-v1/);
  assert.match(html, /widget-dock\.css\?v=20261220-center-drag-v1/);
  const dom = new JSDOM(html, { url: 'https://example.test/broadcast', runScripts: 'outside-only' });
  const w = dom.window;
  w.setInterval = () => 0;
  w.fetch = async () => ({ ok: false, status: 404, json: async () => ({}) });
  w.WebSocket = undefined;
  Object.defineProperty(w, 'innerWidth', { value: 1440 });
  w.GaemiGTPWorkspaceState = { save() {} };
  w.GaemiGTPAnalysisWidgets = { mount() {} };
  w.GaemiGTPNewsWidget = { mount() {} };
  w.GaemiGTPIndustryWidget = { mount() {} };
  w.GaemiGTPSchedule = { render() {} };
  w.GaemiGTPMarketQuoteWidgets = { mount() {} };
  w.localStorage.setItem('gaemiGTP_daily_chart_size_v1', JSON.stringify({width:360,height:320}));
  let chatEntries = 0;
  let newsEntries = 0;
  w.enterChatWorkspace = () => {
    chatEntries += 1;
    w.document.getElementById('mainHeroView')?.classList.add('hidden');
    w.document.getElementById('mainContent')?.classList.remove('is-news-view');
    w.document.getElementById('gaemiCenterNewsFeed')?.setAttribute('hidden', '');
  };
  for (const path of [
    'frontend/shell/workspace-shell-state.js',
    'frontend/shell/left-sidebar-home/left-sidebar-home.js',
    'frontend/widgets/catalog/catalog.js',
    'frontend/shell/left-market-sidebar/market-sidebar.js',
    'frontend/shell/center-chat/news-feed.js',
    'frontend/shell/center-chat/widget-dock/widget-dock.js',
    'frontend/shell/left-plugin-sidebar/plugin-sidebar.js'
  ]) w.eval(readFileSync(path, 'utf8'));
  w.GaemiGTPMarketSidebar.bindMarketControls();
  w.GaemiGTPWidgetDock.initialize();
  w.GaemiGTPPluginSidebar.initialize();

  const realShowNews = w.GaemiCenterNews.showNews.bind(w.GaemiCenterNews);
  realShowNews();
  w.GaemiCenterNews.showNews = () => {
    newsEntries += 1;
    return realShowNews();
  };

  // Quote widgets start in the center news area; 거래대금 is already a left widget.
  assert.equal(w.GaemiGTPWidgetDock.getPlacement('trading-value'), 'left');
  w.GaemiGTPWidgetDock.remove('trading-value');
  const expected = {
    qqq: ['center', ''], spy: ['center', ''], dia: ['center', ''],
    gold: ['center', ''], usdkrw: ['center', ''],
    'dollar-index': ['center', ''], wti: ['center', ''],
    industry: ['center', ''],
    'news-feed': ['center', ''], 'news-caption': ['center', ''],
    schedule: ['right', ''], 'trading-value': ['left', '']
  };
  for (const [id, [where, tab]] of Object.entries(expected)) {
    w.GaemiGTPSidebarHome.showSection('plugin');
    const newsModeBefore = w.document.getElementById('mainContent').classList.contains('is-news-view');
    const feedHiddenBefore = w.document.getElementById('gaemiCenterNewsFeed').hidden;
    const rightPanelBefore = w.document.body.classList.contains('right-panel-open');

    const button = w.document.querySelector('[data-plugin-widget-id="' + id + '"][data-plugin-widget-action="add"]');
    assert.ok(button, id + ' is available to add from the plugin list');
    button.click();

    assert.equal(w.GaemiGTPWidgetDock.getPlacement(id), where, id + ' initial placement');
    const card = w.document.querySelector('[data-central-widget-id="' + id + '"]');
    assert.ok(card, id + ' card was created');
    if (where === 'left') {
      assert.equal(card.parentElement.dataset.portableWidgetSlot, 'left', id + ' is in the left sidebar');
    } else if (where === 'center') {
      assert.equal(card.parentElement.id, 'centralWidgetDockBody', id + ' is in the central dock');
    } else {
      assert.equal(card.parentElement.dataset.portableWidgetSlot, 'right', id + ' is in the right panel');
    }

    // The add action must not navigate the user away from the plugin catalog.
    assert.equal(w.document.body.classList.contains('left-home-open'), true, id + ' keeps the home sidebar open');
    assert.equal(w.document.getElementById('leftSidebarHomeSectionContent').firstElementChild.id, 'leftPluginSidebar');
    assert.equal(w.document.body.classList.contains('right-panel-open'), rightPanelBefore, id + ' does not open the right panel');
    assert.equal(w.document.getElementById('mainContent').classList.contains('is-news-view'), newsModeBefore, id + ' keeps the current center mode');
    assert.equal(w.document.getElementById('gaemiCenterNewsFeed').hidden, feedHiddenBefore, id + ' keeps the current news visibility');
    assert.equal(chatEntries, 0, 'adding a widget never forces Chat');
    assert.equal(newsEntries, 0, 'adding a widget never forces News');
    assert.equal(w.document.querySelector('[data-plugin-widget-id="' + id + '"][data-plugin-widget-action="remove"]') !== null, true, id + ' remains manageable in the plugin list');
  }
  assert.deepEqual(Object.keys(w.GaemiGTPWidgetCatalog).filter(id => w.GaemiGTPWidgetCatalog[id].title.includes('유가')), ['wti']);
  dom.window.close();
});

test('the existing semiconductor tile drags the same industry map into a panel', () => {
  const dom = new JSDOM('<aside id="leftMarketSidebar"><div class="flex-1 overflow-y-auto"><button data-info-tab-action="industry">업종</button><div id="marketIndustryWidgetSlot" data-widget-drop-zone="left"><div id="marketIndustryMap"><div class="industry-map-sector" data-widget-drag-handle="industry">반도체</div></div></div><div id="rankingSection"><div id="marketRankingList"></div></div></div></aside><main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main><aside id="rightPanel"><div id="rightPanelContent"></div></aside>', { url: 'https://example.test/broadcast', runScripts: 'outside-only' });
  const w = dom.window;
  w.setInterval = () => 0;
  w.fetch = async () => ({ ok: false });
  const menu = w.document.querySelector('[data-info-tab-action="industry"]');
  const homeSlot = w.document.getElementById('marketIndustryWidgetSlot');
  const map = w.document.getElementById('marketIndustryMap');
  const handle = map.querySelector('[data-widget-drag-handle="industry"]');
  w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
  w.eval(readFileSync('frontend/widgets/industry/industry-widget.js', 'utf8'));
  w.eval(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js', 'utf8'));
  const dock = w.GaemiGTPWidgetDock;
  dock.initialize();

  w.document.elementFromPoint = (x) => x > 50
    ? w.document.getElementById('mainContent')
    : w.document.getElementById('leftMarketSidebar');
  Object.defineProperty(w, 'innerWidth', {value: 390, configurable: true});
  dispatchPointer(w, handle, 'pointerdown', 10, 10, 'touch');
  dispatchPointer(w, w.document, 'pointermove', 100, 100, 'touch');
  assert.equal(w.document.body.classList.contains('gaemi-widget-dragging'), false);
  dispatchPointer(w, w.document, 'pointerup', 100, 100, 'touch');
  assert.equal(dock.isActive('industry'), false, 'mobile swipe must not move the map');
  assert.equal(map.parentElement, homeSlot);
  Object.defineProperty(w, 'innerWidth', {value: 1920, configurable: true});
  dispatchPointer(w, handle, 'pointerdown', 10, 10);
  dispatchPointer(w, w.document, 'pointermove', 100, 10);
  dispatchPointer(w, w.document, 'pointerup', 100, 10);

  assert.equal(dock.isActive('industry'), true);
  const widget = w.document.querySelector('[data-central-widget-id="industry"]');
  const target = widget.querySelector('[data-industry-widget-target]');
  assert.ok(widget);
  assert.equal(widget.parentElement, w.document.getElementById('centralWidgetDockBody'));
  assert.equal(target.firstElementChild, map);
  assert.equal(map.querySelector('[data-widget-drag-handle="industry"]'), handle);
  assert.equal(widget.querySelector('[aria-label="위젯 위치"]'), null);
  assert.equal(menu.isConnected, true);

  dock.move('industry', 'right');
  assert.equal(widget.parentElement, w.document.querySelector('[data-portable-widget-slot="right"]'));
  assert.equal(target.firstElementChild, map);
  dock.move('industry', 'left');
  assert.equal(widget.parentElement, homeSlot);
  assert.equal(homeSlot.contains(map), true);
  dock.remove('industry');
  assert.equal(map.parentElement, homeSlot);
  assert.equal(menu.isConnected, true);
  dom.window.close();
});


test('right panel displays all moved widgets before its full-height dashboard and restores saved positions', () => {
  const html = readFileSync('frontend/index.html', 'utf8');
  const dom = new JSDOM(html, { url: 'https://example.test/broadcast', runScripts: 'outside-only' });
  const w = dom.window;
  w.setInterval = () => 0;
  w.fetch = async () => ({ ok: false });
  const right = w.document.getElementById('rightPanelContent');
  const dashboard = right.firstElementChild;
  const map = w.document.getElementById('marketIndustryMap');
  const ids = ['qqq', 'spy', 'dia', 'news-caption', 'news-feed', 'industry'];
  w.localStorage.setItem('gaemiGTP_central_widget_dock_v1', JSON.stringify(ids));
  w.localStorage.setItem('gaemiGTP_widget_placements_v1', JSON.stringify(Object.fromEntries(ids.map(id => [id, 'right']))));
  w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
  w.eval(readFileSync('frontend/widgets/industry/industry-widget.js', 'utf8'));
  w.eval(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js', 'utf8'));
  const dock = w.GaemiGTPWidgetDock;
  dock.initialize();
  for (const id of ids) {
    if (!dock.isActive(id)) dock.add(id);
    assert.equal(dock.getPlacement(id), 'right');
  }
  const slot = right.querySelector('[data-portable-widget-slot="right"]');
  assert.equal(right.firstElementChild, slot);
  assert.equal(slot.nextElementSibling, dashboard);
  assert.equal(slot.style.maxHeight, 'none');
  assert.equal(slot.style.overflow, 'visible');
  assert.deepEqual(Array.from(slot.children, card => card.dataset.centralWidgetId), ids);
  assert.ok(slot.contains(map));
  for (const id of ids) {
    const card = slot.querySelector('[data-central-widget-id="' + id + '"]');
    assert.equal(dock.move(id, 'center'), true);
    assert.equal(dock.move(id, 'right'), true);
    assert.equal(card.parentElement, slot);
    assert.equal(right.firstElementChild, slot);
  }
  assert.equal(dashboard.isConnected, true);
  for (const id of ids) dock.move(id, 'center');
  assert.equal(slot.children.length, 0);
  assert.equal(dashboard.isConnected, true);
  dom.window.close();
});


test('news widget in the right panel uses the panel scroll instead of its old viewport height cap', () => {
  const css = readFileSync('frontend/widgets/news/news-widget.css', 'utf8');
  const rule = css.match(/#rightPanelContent > \[data-portable-widget-slot="right"\] \.central-widget-card--news-feed \.gnw-root\s*\{([^}]*)\}/);
  assert.ok(rule, 'right-panel-specific news widget rule exists');
  assert.match(rule[1], /max-height:\s*none/);
  assert.match(rule[1], /overflow:\s*visible/);
  assert.match(rule[1], /scrollbar-gutter:\s*auto/);
  assert.match(css, /\.gnw-root\s*\{[^}]*max-height:\s*calc\(100vh - 150px\)/s, 'center widget layout keeps its original height rule');
  const leftSlot = css.match(/#leftMarketSidebar > \.flex-1\.overflow-y-auto > \[data-portable-widget-slot="left"\]\s*\{([^}]*)\}/);
  assert.ok(leftSlot, 'left sidebar slot lets the outer sidebar own scrolling');
  assert.match(leftSlot[1], /max-height:\s*none\s*!important/);
  assert.match(leftSlot[1], /overflow:\s*visible\s*!important/);
  const leftRoot = css.match(/#leftMarketSidebar > \.flex-1\.overflow-y-auto > \[data-portable-widget-slot="left"\] \.central-widget-card--news-feed \.gnw-root\s*\{([^}]*)\}/);
  assert.ok(leftRoot, 'left sidebar news content uses natural height');
  assert.match(leftRoot[1], /max-height:\s*none/);
  assert.match(leftRoot[1], /overflow:\s*visible/);
  assert.match(leftRoot[1], /scrollbar-gutter:\s*auto/);
});


test('three remaining TradingView mini charts keep one 86px market row; SK Hynix uses the same-height own-data host', () => {
  const css = readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css', 'utf8');
  const rule = css.match(/\.central-widget-card\.central-widget-card--tv-mini\s*\{([^}]*)\}/);
  assert.ok(rule);
  assert.match(rule[1], /height: 86px/);
  assert.match(rule[1], /min-height: 86px/);
  assert.match(css, /\[data-portable-widget-slot\] > \.central-widget-card--tv-mini/);
  assert.match(rule[1], /overflow: hidden/);
  const host = css.match(/\.central-widget-card--tv-mini > \[data-tv-chart-host\]\s*\{([^}]*)\}/);
  assert.ok(host);
  assert.match(host[1], /width: 100%/);
  assert.match(host[1], /height: 110px/);
  assert.doesNotMatch(host[1], /transform:/);
  const ownHost = css.match(/\.central-widget-card--tv-mini > \[data-perp-widget-host\]\s*\{([^}]*)\}/);
  assert.ok(ownHost, 'SK Hynix own-data widget uses the same mini-card frame');
  assert.match(ownHost[1], /height: 100%/);
});


test('right panel constrains only vertical scrolling and keeps the moved news widget at full panel width', () => {
  const panelCss = readFileSync('frontend/pages/panel-workspace/panel-workspace.css', 'utf8');
  const override = panelCss.match(/#rightPanelContent:has\(#rightPanelTabView-dashboard\):has\(> \[data-portable-widget-slot="right"\] > \[data-central-widget-id\]\)\s*\{([^}]*)\}/);
  assert.ok(override, 'right panel scroll override matches a real moved widget regardless of tab visibility');
  assert.match(override[1], /display:\s*flex/);
  assert.match(override[1], /flex-direction:\s*column/);
  assert.match(override[1], /min-height:\s*0/);
  assert.match(override[1], /overflow-y:\s*auto\s*!important/);
  assert.match(override[1], /overflow-x:\s*hidden\s*!important/);
  assert.match(override[1], /scrollbar-gutter:\s*stable/);

  const slot = panelCss.match(/#rightPanelContent > \[data-portable-widget-slot="right"\]\s*\{([^}]*)\}/);
  assert.ok(slot, 'right widget slot uses natural content height');
  assert.match(slot[1], /flex:\s*0 0 auto/);
  assert.match(slot[1], /width:\s*100%/);
  assert.match(slot[1], /max-width:\s*100%/);
  assert.match(slot[1], /max-height:\s*none/);
  assert.match(slot[1], /overflow:\s*visible/);

  const newsCss = readFileSync('frontend/widgets/news/news-widget.css', 'utf8');
  const root = newsCss.match(/#rightPanelContent > \[data-portable-widget-slot="right"\] \.central-widget-card--news-feed \.gnw-root\s*\{([^}]*)\}/);
  assert.ok(root, 'news content uses its natural height inside the panel slot');
  assert.match(root[1], /width:\s*100%/);
  assert.match(root[1], /max-height:\s*none/);
  assert.match(root[1], /overflow:\s*visible/);
  assert.match(newsCss, /\.gnw-root\s*\{[^}]*max-height:\s*calc\(100vh - 150px\)/s, 'center/left news widget keeps its original viewport behavior');

  const shellCss = readFileSync('frontend/shell/right-panel/right-panel.css', 'utf8');
  assert.match(shellCss, /flex:\s*0 0 var\(--right-panel-width\)/);
  assert.match(shellCss, /width:\s*var\(--right-panel-width\)/, 'right panel outer width remains unchanged');

  const dashboardCss = readFileSync('frontend/pages/dashboard/dashboard.css', 'utf8');
  assert.match(dashboardCss, /panel-workspace\/panel-workspace\.css\?v=20261125-right-news-height-scroll-v2/);
  const html = readFileSync('frontend/index.html', 'utf8');
  assert.match(html, /dashboard\.css\?v=20261125-right-news-height-scroll-v2/);
  assert.match(html, /news-widget\.css\?v=20261220-classify-reverted-v1/);
  assert.match(html, /news-widget\.js\?v=20261221-kr-market-close-v1/);
});


test('only daily TradingView loader is restored; native history route remains',()=>{
  const js=readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js','utf8');
  for(const source of ['mountTvChart','mountMarketTicker','tv-mini-chart.js','tv-ticker-tape.js'])assert.ok(!js.includes(source),source);
  assert.ok(js.includes('mountTvDailyChart'));
  assert.ok(js.includes('tv-advanced-chart.js'));
  assert.ok(!js.includes('embed-widget-advanced-chart.js'));
  assert.ok(js.includes('/market/us-daily-chart?symbol='));
  assert.ok(js.includes('renderInlineChart'));
  const html=readFileSync('frontend/index.html','utf8');
  assert.ok(html.includes('retire-tv-embeds-v1'));
});


test('left sidebar has no tabs and restores moved widgets after refresh', () => {
  const html = readFileSync('frontend/index.html', 'utf8');
  const boot = (window) => {
    window.setInterval = () => 0;
    window.fetch = async () => ({ ok: false });
    window.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
    window.eval(readFileSync('frontend/widgets/industry/industry-widget.js', 'utf8'));
    window.eval(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js', 'utf8'));
    const dock = window.GaemiGTPWidgetDock;
    dock.initialize();
    return dock;
  };

  const firstDom = new JSDOM(html, { url: 'https://example.test/broadcast', runScripts: 'outside-only' });
  const first = firstDom.window;
  const firstDock = boot(first);
  assert.equal(firstDock.add('news-feed'), true);
  assert.equal(firstDock.move('news-feed', 'left'), true);
  const savedPlacements = first.localStorage.getItem('gaemiGTP_widget_placements_v1');
  assert.equal(JSON.parse(savedPlacements)['news-feed'], 'left');
  assert.deepEqual(JSON.parse(first.localStorage.getItem('gaemiGTP_central_widget_dock_broadcast_v2')), ['trading-value', 'news-feed']);
  firstDom.window.close();

  // Simulate a partial/legacy save where the active-ID key is missing but the
  // moved widget's placement record survived.
  const secondDom = new JSDOM(html, { url: 'https://example.test/broadcast', runScripts: 'outside-only' });
  const second = secondDom.window;
  second.localStorage.setItem('gaemiGTP_widget_placements_v1', savedPlacements);
  second.localStorage.setItem('gaemiGTP_trading_value_widget_added_v1', 'true');
  const secondDock = boot(second);

  // The 거래대금 widget is added once per browser, so a fresh browser gets it too.
  assert.deepEqual(Array.from(secondDock.getActiveIds()), ['trading-value', 'news-feed']);
  assert.equal(secondDock.getPlacement('news-feed'), 'left');
  const widget = second.document.querySelector('[data-central-widget-id="news-feed"]');
  assert.ok(widget);
  assert.equal(widget.parentElement, second.document.querySelector('[data-portable-widget-slot="left"]'));
  assert.equal(second.document.querySelectorAll('[data-central-widget-id="news-feed"]').length, 1);

  assert.equal(second.document.querySelectorAll('[data-info-tab-action]').length, 0);
  assert.ok(second.document.querySelector('#marketRankingList'));
  assert.ok(second.document.querySelector('#leftMarketSidebar #marketIndustryWidgetSlot'));

  const marketSidebar = readFileSync('frontend/shell/left-market-sidebar/market-sidebar.js', 'utf8');
  assert.equal(marketSidebar.includes('시장 시세'), false);
  assert.match(marketSidebar, /const rankingVisible = /);
  assert.match(html, /market-sidebar\.css\?v=20261217-industry-navy-down-v1/);
  assert.match(html, /market-sidebar\.js\?v=20261220-broadcast-fill-v2/);
  assert.match(html, /widget-dock\.js\?v=20261221-kr-popular-mount-v1/);
  secondDom.window.close();
});


test('retired night futures cannot be added or rendered', () => {
 const dom=new JSDOM('<main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main>',{url:'https://example.test/broadcast',runScripts:'outside-only'});
 const w=dom.window;w.setInterval=()=>0;w.fetch=async()=>({ok:false});
 for(const p of ['frontend/widgets/catalog/catalog.js','frontend/shell/center-chat/widget-dock/widget-dock.js'])w.eval(readFileSync(p,'utf8'));
 const dock=w.GaemiGTPWidgetDock;dock.initialize();
 assert.equal(dock.add('night-futures'),false);assert.equal(w.document.querySelector('[data-night-futures-widget]'),null);
 dom.window.close();
});


test('retired night futures stays retired on the admin recording layout',()=>{
 const dom=new JSDOM('<html data-workspace-kind="editorial"><main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main></html>',{url:'https://example.test/admin',runScripts:'outside-only'});
 const w=dom.window;w.setInterval=()=>0;w.fetch=async()=>({ok:false});
 w.localStorage.setItem('gaemiGTP_editorial_dock_ids_v1',JSON.stringify(['night-futures','qqq']));
 w.localStorage.setItem('gaemiGTP_editorial_dock_placements_v1',JSON.stringify({'night-futures':'center',qqq:'center'}));
 for(const p of ['frontend/widgets/catalog/catalog.js','frontend/shell/center-chat/widget-dock/widget-dock.js'])w.eval(readFileSync(p,'utf8'));
 w.GaemiGTPWidgetDock.initialize();
 assert.equal(w.GaemiGTPWidgetDock.add('night-futures'),false);
 assert.deepEqual(JSON.parse(w.localStorage.getItem('gaemiGTP_editorial_dock_ids_v1')),['qqq']);
 dom.window.close();
});


test('주요일정 widget: 오늘 / 주별 / 월별 tabs, 더보기, drop toggle and close', () => {
  const dom = new JSDOM(
    '<main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main>',
    { url: 'https://example.test/broadcast', runScripts: 'outside-only' }
  );
  const w = dom.window;
  w.setInterval = () => 0;
  w.fetch = async () => ({ ok: false });
  w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
  w.eval(readFileSync('frontend/widgets/schedule/schedule.js', 'utf8'));
  w.eval(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js', 'utf8'));
  const dock = w.GaemiGTPWidgetDock;
  dock.initialize();
  assert.equal(dock.add('schedule'), true);
  assert.equal(dock.getPlacement('schedule'), 'right');                          // opens in the right panel
  const card = w.document.querySelector('[data-central-widget-id="schedule"]');
  assert.equal(card.querySelector('.gsc-placeholder').textContent, '주요일정이 여기에 표시됩니다');
  assert.deepEqual([...card.querySelectorAll('.gsc-tab')].map(n => n.textContent), ['오늘', '주별', '월별']);
  assert.equal(card.querySelector('[data-gsc-stars]'), null);
  assert.equal(card.querySelector('[data-gsc-move]'), null);
  w.GaemiGTPSchedule.setItems([
    { time: '2026-11-30T15:00:00Z', title: '10월 ISM 제조업 PMI', importance: 2, forecast: '56', previous: '55.9' },
    { time: '2026-11-30T14:45:00Z', title: '10월 S&P글로벌 제조업 PMI', importance: 3, actual: '54.9', forecast: '56', previous: '55.9' },
    { kind: 'earnings', time: '2026-12-02T21:05:00Z', title: '엔비디아 실적 발표', session: 'after', eps_forecast: '0.85', revenue_forecast: '570억 달러' },
  ]);
  w.GaemiGTPSchedule.setDay(Date.parse('2026-11-30T00:00:00+09:00'));
  assert.deepEqual([...card.querySelectorAll('.gsc-day__title')].map(n => n.textContent), ['11월 30일 월요일']);
  const first = card.querySelector('.gsc-row:not(.gsc-row--head)');
  assert.deepEqual([...first.children].map(n => n.textContent), ['23:45', '10월 S&P글로벌 제조업 PMI', '54.9', '56', '55.9']);
  assert.ok(first.querySelector('.gsc-cell--actual').classList.contains('gsc-val--down'));
  assert.equal(card.querySelector('.gsc-stars'), null);
  card.querySelector('[data-gsc-more]').click();
  assert.deepEqual([...card.querySelectorAll('.gsc-day__title')].map(n => n.textContent), ['11월 30일 월요일', '12월 1일 화요일', '12월 3일 목요일']);
  card.querySelector('[data-gsc-period="week"]').click();
  assert.equal(card.querySelector('[data-gsc-more]'), null);
  const earningsRow = [...card.querySelectorAll('.gsc-row:not(.gsc-row--head)')].pop();
  assert.equal(earningsRow.querySelector('.gsc-time').textContent, '06:05');
  assert.equal(earningsRow.querySelector('.gsc-session').textContent, '장 후');
  const toggle = card.querySelector('[data-schedule-toggle]');
  toggle.click();
  assert.equal(w.document.getElementById('scheduleWidgetBody').hidden, true);
  toggle.click();
  card.querySelector('[data-schedule-close]').click();
  assert.equal(dock.isActive('schedule'), false);
  dom.window.close();
});

test('QQQ keeps the verified regular-session close on weekends and holidays (never a dash)', () => {
  const dom = new JSDOM('<main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main>', { url: 'https://example.test/broadcast', runScripts: 'outside-only' });
  const w = dom.window;
  w.setInterval = () => 0;
  w.fetch = async () => ({ ok: false });
  w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
  w.eval(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js', 'utf8'));
  const dock = w.GaemiGTPWidgetDock;
  dock.initialize();
  dock.add('qqq');
  const card = w.document.querySelector('[data-central-widget-id="qqq"]');
  const send = quote => w.dispatchEvent(new w.CustomEvent('gaemi:qqq-quote', { detail: { quote } }));
  const threeDaysAgo = Date.now() - 3 * 86400000;
  // Friday's close sent by the server on Monday morning: still on the board.
  send({ symbol: 'QQQ', price: 650.58, change_pct: 2.63, received_at_ms: threeDaysAgo, stale: true,
         source: 'kiwoom:regular-last-verified' });
  assert.equal(card.querySelector('[data-kospi-price]').textContent, '650.58');
  assert.equal(card.querySelector('[data-kospi-change]').textContent, '+2.63%');
  // An old unverified tick still expires.
  send({ symbol: 'QQQ', price: 640, change_pct: 1, received_at_ms: threeDaysAgo, stale: true, source: 'kiwoom:websocket' });
  assert.equal(card.querySelector('[data-kospi-price]').textContent, '—');
  dom.window.close();
});


test('news widget detail displays ticker-specific issue hashtags for analyst and earnings articles', () => {
  const dom = new JSDOM(
    '<section data-central-widget-id="news-feed"><div data-gnw-root></div></section>',
    { url: 'https://example.test/broadcast', runScripts: 'outside-only' }
  );
  const w = dom.window;
  w.setInterval = () => 0;
  w.clearInterval = () => {};
  w.eval(readFileSync('frontend/widgets/news/news-widget.js', 'utf8'));
  w.GaemiGTPNewsWidget.setItems([
    {
      id: 'analyst:mrvl', source: '개미지티피', category: '투자의견', title: '마벨 목표주가 하향',
      summary: '증권사가 마벨 목표주가를 내렸어요.',
      issues: ['#목표주가하향', '#투자의견유지'], tickers: ['MRVL']
    },
    {
      id: 'earn:mrvl', source: '개미지티피', category: '실적', title: '마벨 장 후 EPS 예상치 상회',
      summary: 'EPS와 매출이 시장 예상치를 웃돌았어요.',
      issues: ['#EPS 예상치 13.9% 상회'],
      tickers: ['MRVL']
    }
  ]);
  const card = w.document.querySelector('[data-central-widget-id="news-feed"]');
  for (const [id, expected] of [
    ['analyst:mrvl', ['목표주가 하향', '투자의견 유지']],
    ['earn:mrvl', ['EPS 예상치 13.9% 상회']]
  ]) {
    const row = card.querySelector('[data-gnw-open="' + id + '"]');
    assert.ok(row, id + ' article is listed in the news widget');
    row.click();
    const issueSection = [...card.querySelectorAll('.gnw-detail-section')]
      .find(section => section.querySelector('h4')?.textContent === '관련 이슈');
    assert.ok(issueSection, id + ' detail includes the related-issues section');
    assert.deepEqual([...issueSection.querySelectorAll('.gnw-chip')].map(chip => chip.textContent), expected);
    card.querySelector('[data-gnw-back]').click();
  }
  dom.window.close();
});

 
test('manual SPY and DIA moves preserve actual panel order across reloads and quote updates', () => {
  const html = '<aside id="leftMarketSidebar"><div class="flex-1 overflow-y-auto"></div></aside><main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main><aside id="rightPanel"><div id="rightPanelContent"></div></aside>';
  const keys = ['gaemiGTP_central_widget_dock_broadcast_v2','gaemiGTP_widget_placements_v1','gaemiGTP_trading_value_widget_added_v1'];
  const boot = saved => {
    const dom = new JSDOM(html, {url:'https://example.test/broadcast',runScripts:'outside-only'});
    const w = dom.window; w.setInterval=()=>0; w.fetch=async()=>({ok:false});
    for(const [key,value] of Object.entries(saved)) w.localStorage.setItem(key,value);
    w.eval(readFileSync('frontend/widgets/catalog/catalog.js','utf8'));
    w.eval(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js','utf8'));
    const dock = w.GaemiGTPWidgetDock; dock.initialize();
    const order = where => Array.from((where==='center'?w.document.getElementById('centralWidgetDockBody'):w.document.querySelector('[data-portable-widget-slot="'+where+'"]'))?.children||[], card=>card.dataset.centralWidgetId);
    const save = () => Object.fromEntries(keys.map(key=>[key,w.localStorage.getItem(key)]));
    return {dom,w,dock,order,save};
  };
  const ids=['qqq','spy','gold','dia','btc-usd','news-caption'];
  const initial = {[keys[0]]:JSON.stringify(ids),[keys[1]]:JSON.stringify(Object.fromEntries(ids.map(id=>[id,'center']))),[keys[2]]:'true'};
  const a=boot(initial);
  a.dock.move('spy','center'); a.dock.move('dia','right'); a.dock.move('dia','center');
  a.dock.move('btc-usd','right'); a.dock.move('news-caption','right');
  a.dock.move('btc-usd','right');
  assert.deepEqual(a.order('center'),['qqq','gold','spy','dia']);
  assert.deepEqual(a.order('right'),['news-caption','btc-usd']);
  // Saving occurs immediately, even without relying on a pagehide event.
  const b=boot(a.save());
  assert.deepEqual(b.order('center'),a.order('center'));
  assert.deepEqual(b.order('right'),a.order('right'));
  b.w.dispatchEvent(new b.w.CustomEvent('gaemi:market-etf-quotes',{detail:{items:['SPY','DIA'].map(symbol=>({symbol,price:500,change_pct:1,received_at_ms:Date.now(),stale:false}))}}));
  assert.deepEqual(b.order('center'),a.order('center'));
  b.dock.add('usdkrw'); b.dock.remove('gold');
  assert.deepEqual(b.order('center'),['qqq','spy','dia','usdkrw']);
  b.w.dispatchEvent(new b.w.Event('pagehide'));
  const c=boot(b.save());
  assert.deepEqual(c.order('center'),b.order('center'));
  assert.deepEqual(c.order('right'),b.order('right'));
  assert.equal(c.dock.isActive('gold'),false);
  for(const x of [a,b,c]) x.dom.window.close();
});

test('daily TradingView chart drags from its invisible top-left hotspot to the left sidebar and restores its placement', () => {
  const html = '<aside id="leftMarketSidebar"><div class="flex-1 overflow-y-auto"></div></aside><main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main><aside id="rightPanel"><div id="rightPanelContent"></div></aside>';
  const boot = (saved = {}) => {
    const dom = new JSDOM(html, {url:'https://example.test/broadcast',runScripts:'outside-only'});
    const w=dom.window; w.setInterval=()=>0; w.fetch=async()=>({ok:false});
    w.localStorage.setItem('gaemiGTP_trading_value_widget_added_v1','true');
    for(const [k,v] of Object.entries(saved)) w.localStorage.setItem(k,v);
    w.eval(readFileSync('frontend/widgets/catalog/catalog.js','utf8'));
    w.eval(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js','utf8'));
    const dock=w.GaemiGTPWidgetDock; dock.initialize();
    return {dom,w,dock};
  };
  const {dom,w,dock}=boot({
    'gaemiGTP_daily_chart_size_v1': JSON.stringify({width:360,height:320})
  });
  dock.add('qqq'); dock.add('schedule'); dock.add('daily-chart');
  const card=w.document.querySelector('[data-central-widget-id="daily-chart"]');
  const host=card.querySelector('[data-tv-daily-host]');
  const grip=card.querySelector('[data-daily-chart-resize]');
  const close=card.querySelector('[data-central-widget-remove="daily-chart"]');
  const chart=host.querySelector('tv-advanced-chart');
  const script=w.document.querySelector('script[data-tv-advanced-module]');
  assert.ok(chart);
  assert.equal(chart.getAttribute('symbol'),'FOREXCOM:NSXUSD');
  assert.equal(chart.getAttribute('interval'),'1D');
  assert.equal(chart.getAttribute('chart-type'),'candles');
  assert.equal(chart.getAttribute('theme'),'dark');
  assert.equal(chart.getAttribute('timezone'),'Asia/Seoul');
  assert.equal(script.src,'https://widgets.tradingview-widget.com/w/kr/tv-advanced-chart.js');
  assert.ok(chart.hasAttribute('allow-symbol-change'));
  assert.ok(!chart.hasAttribute('hide-legend'));
  assert.ok(chart.hasAttribute('hide-snapshot-button'));
  assert.equal(dock.getPlacement('daily-chart'),'right');
  const rightSlot=card.parentElement;
  assert.equal(rightSlot.dataset.portableWidgetSlot,'right');
  assert.equal(rightSlot.firstElementChild,card,'daily chart stays above other right-panel widgets');
  assert.ok(close);
  assert.equal(card.querySelector('.central-widget-card__daily-drag'),null,'visible title and move grip are removed');
  assert.equal(card.querySelector('[data-widget-drag-handle]'),null,'daily chart has no generic visible drag handle');
  const dragHandle=card.querySelector('[data-daily-chart-drag-handle]');
  assert.ok(dragHandle,'an invisible drag hotspot is available at the chart top-left');
  assert.equal(dragHandle.previousElementSibling,host,'drag hotspot overlays the chart rather than creating a separate title row');
  assert.equal(close.previousElementSibling,dragHandle,'close control remains over the chart, not in a separate title row');
  assert.equal(card.style.getPropertyValue('--daily-chart-width'),'360px');
  assert.equal(card.style.getPropertyValue('--daily-chart-height'),'244px','legacy 320px height is migrated to the combined gold, dollar and headline height');

  const css=readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css','utf8');
  const closeRule=css.match(/\.central-widget-card--tv-daily > \.central-widget-card__close--overlay\s*\{([^}]*)\}/);
  assert.ok(closeRule,'daily chart has its own close-control position');
  assert.match(closeRule[1],/top:\s*44px/,'X sits below the TradingView candle toolbar');
  const chartFrameRule=css.match(/\.central-widget-card--tv-daily > \.tradingview-widget-container\s*\{([^}]*)\}/);
  assert.ok(chartFrameRule);
  assert.match(chartFrameRule[1],/inset:\s*0/,'chart fills the card after the title row is removed');
  assert.match(css,/height:\s*var\(--daily-chart-height,\s*244px\)/);
  const dragRule=css.match(/\.central-widget-card--tv-daily > \[data-daily-chart-drag-handle\]\s*\{([^}]*)\}/);
  assert.ok(dragRule,'daily chart has a dedicated invisible drag hotspot');
  assert.match(dragRule[1],/top:\s*44px/);
  assert.match(dragRule[1],/left:\s*0/);
  assert.match(dragRule[1],/width:\s*36px/);
  assert.match(dragRule[1],/cursor:\s*grab/);

  card.getBoundingClientRect=()=>({width:360,height:244,top:0,left:0,bottom:244,right:360});
  dispatchPointer(w,grip,'pointerdown',360,244);
  dispatchPointer(w,w.document,'pointermove',560,470);
  dispatchPointer(w,w.document,'pointerup',560,470);
  assert.equal(card.style.getPropertyValue('--daily-chart-width'),'560px');
  assert.equal(card.style.getPropertyValue('--daily-chart-height'),'470px');
  assert.equal(w.localStorage.getItem('gaemiGTP_daily_chart_size_v2'),JSON.stringify({width:560,height:470}));

  const left=w.document.getElementById('leftMarketSidebar');
  w.document.elementFromPoint=()=>left;
  // Clicking the chart body must not start a drag or interfere with TradingView.
  dispatchPointer(w,card,'pointerdown',20,0);
  dispatchPointer(w,w.document,'pointermove',100,0);
  dispatchPointer(w,w.document,'pointerup',100,0);
  assert.equal(dock.getPlacement('daily-chart'),'right');
  assert.equal(card.parentElement, rightSlot);

  // The invisible top-left hotspot is the only area that starts a daily-chart drag.
  dispatchPointer(w,dragHandle,'pointerdown',4,48);
  dispatchPointer(w,w.document,'pointermove',100,0);
  dispatchPointer(w,w.document,'pointerup',100,0);
  assert.equal(dock.getPlacement('daily-chart'),'left','daily chart can be moved into the left sidebar');
  const leftSlot=card.parentElement;
  assert.equal(leftSlot.dataset.portableWidgetSlot,'left');
  assert.equal(leftSlot.firstElementChild,card);
  assert.equal(dock.move('daily-chart','center',{beforeId:'qqq'}),false,'daily chart is limited to the sidebars');
  assert.equal(card.querySelector('[data-tv-daily-host]'),host);
  assert.equal(host.querySelector('tv-advanced-chart'),chart,'moving the chart does not remount the TradingView embed');
  assert.equal(w.document.querySelectorAll('script[data-tv-advanced-module]').length,1);

  const slot=card.parentElement; Object.defineProperty(slot,'clientWidth',{value:316});
  card.getBoundingClientRect=()=>({width:300,height:470,top:0});
  dispatchPointer(w,grip,'pointerdown',300,470);
  dispatchPointer(w,w.document,'pointermove',500,520);
  dispatchPointer(w,w.document,'pointerup',500,520);
  assert.equal(card.style.getPropertyValue('--daily-chart-width'),'284px');
  assert.equal(card.style.getPropertyValue('--daily-chart-height'),'520px');
  const saved=Object.fromEntries(['gaemiGTP_central_widget_dock_broadcast_v2','gaemiGTP_widget_placements_v1','gaemiGTP_daily_chart_size_v2'].map(k=>[k,w.localStorage.getItem(k)]));
  const next=boot(saved);
  const restored=next.w.document.querySelector('[data-central-widget-id="daily-chart"]');
  assert.equal(next.dock.getPlacement('daily-chart'),'left','the left-sidebar placement survives refresh');
  assert.equal(restored.parentElement.dataset.portableWidgetSlot,'left');
  assert.equal(restored.style.getPropertyValue('--daily-chart-width'),'284px');
  assert.equal(restored.style.getPropertyValue('--daily-chart-height'),'520px');
  assert.equal(next.dock.move('daily-chart','right'),true,'the chart can also be moved back to the right sidebar');
  assert.equal(next.dock.getPlacement('daily-chart'),'right');
  dom.window.close(); next.dom.window.close();

});

test('retired TradingView widgets disappear from existing saved layouts, preserving all other IDs and positions',()=>{
  const dom=new JSDOM(readFileSync('frontend/index.html','utf8'),{url:'https://example.test/broadcast',runScripts:'outside-only'});
  const w=dom.window;w.setInterval=()=>0;w.fetch=async()=>({ok:false});
  w.localStorage.setItem('gaemiGTP_trading_value_widget_added_v1','true');
  const retired=["market-ticker-tape","nasdaq-chart","treasury-10y-chart","semiconductor-chart","night-futures"];
  const saved=['qqq',retired[0],'gold',retired[1],'us-10y',retired[2],'sox',retired[3],'schedule',retired[4]];
  const places={qqq:'center',gold:'right','us-10y':'right',sox:'center',schedule:'left',...Object.fromEntries(retired.map(x=>[x,'left']))};
  const savedKey='gaemiGTP_central_widget_dock_broadcast_v2',placeKey='gaemiGTP_widget_placements_v1';
  w.localStorage.setItem(savedKey,JSON.stringify(saved));w.localStorage.setItem(placeKey,JSON.stringify(places));
  w.eval(readFileSync('frontend/widgets/catalog/catalog.js','utf8'));
  w.eval(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js','utf8'));
  const dock=w.GaemiGTPWidgetDock;dock.initialize();
  for(const id of retired){
    assert.equal(w.GaemiGTPWidgetCatalogAll[id],undefined);
    assert.equal(dock.isActive(id),false);
    assert.equal(dock.add(id),false);
    assert.equal(w.document.querySelector('[data-central-widget-id="'+id+'"]'),null);
  }
  assert.deepEqual(JSON.parse(w.localStorage.getItem(savedKey)),saved.filter(x=>!retired.includes(x)));
  assert.deepEqual(JSON.parse(w.localStorage.getItem(placeKey)),Object.fromEntries(Object.entries(places).filter(([x])=>!retired.includes(x))));
  for(const id of ['qqq','gold','us-10y','sox','schedule'])assert.equal(dock.getPlacement(id),places[id]);
  assert.equal(w.document.querySelector('tv-mini-chart,tv-ticker-tape,[data-tv-daily-host],script[src*="tradingview-widget.com"],script[src*="embed-widget-advanced-chart"]'),null);
  dom.window.close();
});

test('left sidebar header shows LIVE while the real-time section is selected and restores section labels', () => {
  const html = readFileSync('frontend/index.html', 'utf8');
  assert.match(html, /left-sidebar-home\.js\?v=20261219-home-title-v1/);
  const dom = new JSDOM(html, { url: 'https://example.test/broadcast', runScripts: 'outside-only' });
  const w = dom.window;
  w.eval(readFileSync('frontend/shell/left-sidebar-home/left-sidebar-home.js', 'utf8'));
  const title = w.document.querySelector('.left-sidebar-home__title');
  const menuToggle = w.document.querySelector('[data-left-sidebar-home-menu-toggle]');
  const home = w.GaemiGTPSidebarHome;

  assert.equal(title.textContent, 'gaemiGTP');
  home.showSection('market');
  assert.equal(title.textContent, 'LIVE', 'the broadcast-facing header replaces the gaemiGTP brand on the real-time page');
  assert.equal(menuToggle.getAttribute('aria-label'), 'LIVE 메뉴');
  assert.equal(menuToggle.getAttribute('title'), 'LIVE 메뉴');
  assert.equal(w.document.getElementById('leftMarketSidebar').parentElement.id, 'leftSidebarHomeSectionContent');

  home.showSection('context');
  assert.equal(title.textContent, '관심종목');
  home.showSection('plugin');
  assert.equal(title.textContent, '플러그인');
  home.showSection('home');
  assert.equal(title.textContent, 'gaemiGTP');
  assert.equal(menuToggle.getAttribute('aria-label'), 'gaemiGTP 메뉴');
  dom.window.close();
});

test('news and schedule share the same header, and collapsing news preserves its mounted body and controls', async () => {
  const dom = new JSDOM(readFileSync('frontend/index.html','utf8'), {url:'https://example.test/broadcast',runScripts:'outside-only'});
  const w=dom.window; w.setInterval=()=>0; w.fetch=async()=>({ok:false});
  w.localStorage.setItem('gaemiGTP_trading_value_widget_added_v1','true');
  for(const path of ['frontend/widgets/catalog/catalog.js','frontend/widgets/schedule/schedule.js','frontend/widgets/news/news-widget.js','frontend/shell/center-chat/widget-dock/widget-dock.js']) w.eval(readFileSync(path,'utf8'));
  const dock=w.GaemiGTPWidgetDock; dock.initialize();
  dock.add('schedule'); dock.add('news-feed');
  const news=w.document.querySelector('[data-central-widget-id="news-feed"]');
  const schedule=w.document.querySelector('[data-central-widget-id="schedule"]');
  const header=news.querySelector('.gsc-head');
  assert.equal(header.querySelector('.gsc-head__title').textContent,'뉴스');
  assert.equal(header.querySelectorAll('.gsc-head__button').length,schedule.querySelectorAll('.gsc-head__button').length);
  assert.match(readFileSync('frontend/widgets/schedule/schedule.css','utf8'),/\.gsc-head\s*\{[^}]*height:\s*32px/);
  const body=news.querySelector('[data-gnw-root]');
  const toggle=header.querySelector('[data-news-toggle]');
  assert.ok(header.querySelector('[data-gnw-settings-toggle]'));
  // ▶ sits in the header right before the three dots, not inside the settings menu (owner 2026-12-19).
  const play=header.querySelector('[data-gnw-broadcast]');
  assert.ok(play); assert.equal(play.nextElementSibling,header.querySelector('[data-gnw-settings-toggle]'));
  assert.equal(header.querySelector('[data-gnw-settings-menu] [data-gnw-broadcast]'),null);
  assert.equal(body.querySelector('[data-gnw-settings-toggle]'),null);
  assert.equal(body.querySelector('.gnw-close'),null);
  toggle.click(); assert.equal(body.hidden,true); assert.equal(toggle.getAttribute('aria-expanded'),'false');
  w.GaemiGTPNewsWidget.setItems([]);
  assert.equal(body.hidden,true); assert.equal(news.querySelector('[data-gnw-root]'),body);
  dock.move('news-feed','right'); assert.equal(body.hidden,true);
  toggle.click(); assert.equal(body.hidden,false); assert.equal(toggle.getAttribute('aria-expanded'),'true');
  header.querySelector('[data-news-close]').click(); assert.equal(dock.isActive('news-feed'),false);
  assert.equal(dock.isActive('schedule'),true);
  await new Promise(resolve => setTimeout(resolve, 30)); // let mocked news/calendar refreshes settle before closing the DOM
  dom.window.close();
});

test('native Bitget and market widgets remain available without external TradingView embeds',t=>{
  const dom=new JSDOM(readFileSync('frontend/index.html','utf8'),{url:'https://example.test/broadcast',runScripts:'outside-only'});
  const w=dom.window;t.after(()=>dom.window.close());w.setInterval=()=>0;w.fetch=async()=>({ok:false});
  w.localStorage.setItem('gaemiGTP_trading_value_widget_added_v1','true');
  const perpScript=w.document.querySelector('script[src*="perpetual-quotes.js"]');
  assert.ok(perpScript,'broadcast entry page loads the actual native chart script');
  const pathFromEntry=new URL(perpScript.src).pathname;
  assert.equal(pathFromEntry,'/widgets/perpetual-quotes/perpetual-quotes.js','chart script URL must not be corrupted by unrelated cache versions');
  for(const path of ['frontend/widgets/catalog/catalog.js','frontend/shell/center-chat/widget-dock/widget-dock.js','frontend'+pathFromEntry])w.eval(readFileSync(path,'utf8'));
  const dock=w.GaemiGTPWidgetDock;dock.initialize();
  for(const id of ['nasdaq-cfd-chart','skhynix-chart','us-10y','sox','qqq'])assert.equal(dock.add(id),true,id);
  const card=w.document.querySelector('[data-central-widget-id="nasdaq-cfd-chart"]');
  const sk=w.document.querySelector('[data-central-widget-id="skhynix-chart"]');
  assert.equal(card.querySelector('[data-perp-widget-host] [data-perp-symbol]').getAttribute('data-perp-symbol'),'NDX100USDT');
  assert.equal(sk.querySelector('[data-perp-widget-host] [data-perp-symbol]').getAttribute('data-perp-symbol'),'SKHYNIXUSDT');
  assert.equal(dock.getPlacement('nasdaq-cfd-chart'),'left');
  assert.equal(dock.getPlacement('skhynix-chart'),'right');
  assert.equal(w.document.querySelector('tv-mini-chart,tv-ticker-tape,[data-tv-daily-host],script[src*="tradingview-widget.com"],script[src*="embed-widget-advanced-chart"]'),null);
  dock.remove('nasdaq-cfd-chart');assert.equal(dock.isActive('skhynix-chart'),true);
});

test('Nasdaq USDT percent alone uses the five-minute candle colors, preserving other widgets', () => {
  const css = readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css','utf8');
  const js = readFileSync('frontend/widgets/perpetual-quotes/perpetual-quotes.js','utf8');
  assert.match(css,/\.gtp-perp-widget\[data-direction="up"\] \.gtp-perp-widget__change \{ color: #C5A65C; \}/);
  assert.match(css,/\.gtp-perp-widget\[data-direction="down"\] \.gtp-perp-widget__change \{ color: #7F9CD6; \}/);
  assert.match(css,/\[data-perp-symbol="NDX100USDT"\]\[data-direction="up"\] \.gtp-perp-widget__change \{ color: #26a69a; \}/);
  assert.match(css,/\[data-perp-symbol="NDX100USDT"\]\[data-direction="down"\] \.gtp-perp-widget__change \{ color: #ef5350; \}/);
  assert.match(js,/up: '#26a69a', down: '#ef5350'/);
});

test('large Nasdaq chart matches two market rows and their gap', () => {
  const css=readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css','utf8');
  const frame=css.match(/\n\.central-widget-card--tv-nasdaq-cfd\s*\{([^}]*)\}/);
  assert.ok(frame);
  assert.match(frame[1], /height: 180px;/);
  assert.match(frame[1], /min-height: 180px;/);
  assert.match(css, /\.central-widget-card--tv-nasdaq-cfd > \[data-perp-widget-host\][^}]*height: 100%;/);
});

test('Bitget Nasdaq and SK Hynix charts use 60 five-minute OHLC bars, live kline updates and 5-second REST fallback', async t => {
  const dom = new JSDOM(
    '<aside id="leftMarketSidebar"><div class="flex-1 overflow-y-auto"></div></aside><main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main><aside id="rightPanel"><div id="rightPanelContent"></div></aside>',
    { url: 'https://example.test/broadcast', runScripts: 'outside-only' }
  );
  const w = dom.window;
  Object.defineProperty(w.document, 'hidden', { value: false, configurable: true });
  t.after(() => dom.window.close());

  const intervals = [];
  w.setInterval = (fn, ms) => { intervals.push({ fn, ms }); return intervals.length; };
  w.clearInterval = () => {};
  const fixedNow = Date.UTC(2026, 11, 10, 22, 59); // 2026-12-11 07:59 KST, one minute before both winter session opens.
  w.Date.now = () => fixedNow;
  const requests = [];
  let candleFetches = 0;
  let fxRate = 1320;
  w.AbortSignal.timeout ||= () => undefined;
  const candleStart = Math.floor(Date.now() / 300000) * 300000 - 59 * 300000;
  const candleRows = Array.from({ length: 60 }, (_, index) => {
    const price = 100 + index;
    return [
      String(candleStart + index * 300000),
      String(price), String(price + 2), String(price - 2), String(index === 0 ? price - 1 : index === 1 ? price : price + 1),
      '10', '1000'
    ];
  }).reverse();

  w.fetch = async url => {
    const parsed = new URL(url);
    requests.push(parsed);
    const symbol = parsed.searchParams.get('symbol');
    if (parsed.hostname === 'biquote.io' && parsed.pathname.endsWith('/latest')) {
      return { ok:true, json:async()=>({USDKRW:{mid:fxRate, timestamp:w.Date.now(),quoteAgeSeconds:0}}) };
    }
    if (parsed.pathname.endsWith('/ticker')) {
      return {
        ok: true,
        json: async () => ({
          code: '00000',
          data: [{
            symbol, lastPrice: '160.0', openPrice24h: '150.0',
            price24hPcnt: '0.0666', ts: String(Date.now())
          }]
        })
      };
    }
    if (parsed.pathname.endsWith('/candles')) {
      if (parsed.searchParams.has('startTime')) {
        const sessionStart = Number(parsed.searchParams.get('startTime')) + 300000;
        const dailyOpen = sessionStart === Date.UTC(2026, 6, 13, 20) ? '700' : (sessionStart >= Date.UTC(2026, 11, 10, 21) || sessionStart === Date.UTC(2026, 11, 10, 6, 30)) ? '600' : '500';
        return {
          ok: true,
          json: async () => ({ code: '00000', data: [[String(sessionStart), dailyOpen, dailyOpen, dailyOpen, dailyOpen, '0', '0']] })
        };
      }
      candleFetches += 1;
      const rows = candleRows.map(row => row.slice());
      if (candleFetches > 2) rows[0][4] = '170';
      return { ok: true, json: async () => ({ code: '00000', data: rows }) };
    }
    return { ok: false, status: 404, json: async () => ({}) };
  };

  class FakeWebSocket {
    static CONNECTING = 0;
    static OPEN = 1;
    constructor(url) {
      this.url = url;
      this.readyState = FakeWebSocket.CONNECTING;
      this.sent = [];
      FakeWebSocket.last = this;
    }
    send(value) { this.sent.push(value); }
    close() { this.readyState = 3; }
    open() { this.readyState = FakeWebSocket.OPEN; this.onopen?.(); }
    push(value) { this.onmessage?.({ data: JSON.stringify(value) }); }
  }
  w.WebSocket = FakeWebSocket;

  w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
  w.eval(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js', 'utf8'));
  w.eval(readFileSync('frontend/widgets/market-quotes/market-quotes-widget.js', 'utf8'));
  w.eval(readFileSync('frontend/widgets/perpetual-quotes/perpetual-quotes.js', 'utf8'));
  const dock = w.GaemiGTPWidgetDock;
  dock.initialize();
  assert.equal(dock.add('nasdaq-cfd-chart'), true);
  assert.equal(dock.add('skhynix-chart'), true);
  await new Promise(resolve => setImmediate(resolve));

  const ws = FakeWebSocket.last;
  assert.ok(ws);
  assert.equal(ws.url, 'wss://ws.bitget.com/v3/ws/public');
  ws.open();
  const subscribe = ws.sent.map(value => {
    try { return JSON.parse(value); } catch (_) { return null; }
  }).find(value => value?.op === 'subscribe');
  assert.ok(subscribe);
  const klineArgs = subscribe.args.filter(arg => arg.topic === 'kline');
  assert.deepEqual(klineArgs.map(arg => [arg.symbol, arg.interval]), [
    ['NDX100USDT', '5m'], ['SKHYNIXUSDT', '5m']
  ]);
  assert.equal(subscribe.args.filter(arg => arg.topic === 'ticker').length, 2);

  const candleRequests = () => requests.filter(url => url.pathname.endsWith('/candles') && !url.searchParams.has('startTime'));
  const dailyOpenRequests = () => requests.filter(url => url.pathname.endsWith('/candles') && url.searchParams.has('startTime'));
  assert.equal(candleRequests().length, 2);
  assert.equal(dailyOpenRequests().length, 2, 'both symbols load their daily-change baseline candle');
  for (const url of dailyOpenRequests()) {
    assert.equal(url.searchParams.get('granularity'), '5m');
    const expected = url.searchParams.get('symbol') === 'NDX100USDT'
      ? Date.UTC(2026, 11, 9, 21) // Nasdaq: previous CME settlement, 16:00 New York (06:00 KST).
      : Date.UTC(2026, 11, 9, 6, 30); // SK Hynix: Wednesday 15:30 KST KRX close (session that opened Thursday 08:00 KST).
    assert.equal(Number(url.searchParams.get('startTime')) + 300000, expected);
    assert.equal(url.searchParams.get('productType'), 'USDT-FUTURES');
  }
  for (const url of candleRequests()) {
    assert.equal(url.searchParams.get('granularity'), '5m');
    assert.equal(url.searchParams.get('limit'), '60');
    assert.equal(url.searchParams.get('productType'), 'USDT-FUTURES');
  }

  const nasdaq = w.document.querySelector('[data-central-widget-id="nasdaq-cfd-chart"]');
  const skhynix = w.document.querySelector('[data-central-widget-id="skhynix-chart"]');
  assert.equal(skhynix.querySelector('[data-perp-krw]').textContent,'211,200원');
  assert.equal(nasdaq.querySelector('[data-perp-krw]'),null);
  assert.equal(w.document.querySelector('[data-market-quote-widget="usdkrw"]'),null);
  fxRate = 1330;
  await w.GaemiGTPMarketQuoteWidgets.refresh();
  assert.equal(skhynix.querySelector('[data-perp-krw]').textContent,'212,800원');
  const root = nasdaq.querySelector('[data-perp-root]');
  const candlePaths = [...root.querySelectorAll('[data-perp-candle-bodies]')];
  const candleSignature = () => [...root.querySelectorAll('[data-perp-candle-bodies],[data-perp-candle-wicks]')].map(p=>p.getAttribute('d')).join('|');
  assert.equal(root.querySelector('[data-perp-line]'),null);
  assert.ok(skhynix.querySelector('[data-perp-line]'));
  assert.equal(root.dataset.candleInterval, '5m');
  assert.equal(root.dataset.candleCount, '60');
  assert.equal(skhynix.querySelector('[data-perp-root]').dataset.candleInterval, '5m');
  assert.equal(skhynix.querySelector('[data-perp-root]').dataset.candleCount, '60');
  const before = candleSignature();
  assert.equal(candlePaths.length,3);
  assert.equal(candlePaths.map(p=>(p.getAttribute('d').match(/M /g)||[]).length).reduce((a,b)=>a+b,0),60,'all 60 actual OHLC candles render');
  assert.ok(root.querySelector('[data-perp-candle-bodies="up"]').getAttribute('d').includes('Z'));
  assert.ok(root.querySelector('[data-perp-candle-bodies="down"]').getAttribute('d').includes('Z'));
  assert.ok(root.querySelector('[data-perp-candle-bodies="flat"]').getAttribute('d').includes('Z'));

  const latest = candleRows[0];
  ws.push({
    arg: { instType: 'usdt-futures', topic: 'kline', symbol: 'NDX100USDT', interval: '5m' },
    action: 'update',
    ts: String(Date.now()),
    data: [{
      start: latest[0], open: latest[1], high: '500', low: latest[3], close: '499',
      volume: '20', turnover: '9000'
    }]
  });
  const after = candleSignature();
  assert.notEqual(after, before, 'the live 5-minute candle update changes the plotted close');

  ws.push({
    arg: { instType: 'usdt-futures', topic: 'ticker', symbol: 'NDX100USDT' },
    action: 'snapshot',
    ts: String(Date.now()),
    data: [{ lastPrice: '499.0', openPrice24h: '400.0', price24hPcnt: '0.2475' }]
  });
  assert.equal(nasdaq.querySelector('[data-perp-price]').textContent, '499.0');
  assert.equal(nasdaq.querySelector('[data-perp-change]').textContent, '-0.20%', 'the displayed change uses the market-session open, not the rolling 24-hour ticker field');

  const fallback = intervals.find(timer => timer.ms === 5000);
  assert.ok(fallback, 'the REST fallback timer runs every five seconds');
  const realNow = w.Date.now.bind(w.Date);
  w.Date.now = () => realNow() + 15000;
  const beforeFallback = candleRequests().length;
  const beforeTickerFallback = requests.filter(url => url.pathname.endsWith('/ticker')).length;
  fallback.fn();
  await new Promise(resolve => setImmediate(resolve));
  assert.ok(candleRequests().length > beforeFallback, 'stale kline WebSocket data triggers REST candle refresh');
  assert.ok(requests.filter(url => url.pathname.endsWith('/ticker')).length > beforeTickerFallback, 'stale ticker WebSocket data triggers REST quote refresh');
  assert.notEqual(candleSignature(), after, 'REST fallback replaces the stale WebSocket candle in the plotted series');
  w.Date.now = () => fixedNow + 60000; // 08:00 KST: both widgets' winter reset.
  ws.push({
    arg: { instType: 'usdt-futures', topic: 'ticker', symbol: 'NDX100USDT' },
    action: 'update', ts: String(Date.now()), data: [{ lastPrice: '499.0' }]
  });
  ws.push({
    arg: { instType: 'usdt-futures', topic: 'ticker', symbol: 'SKHYNIXUSDT' },
    action: 'update', ts: String(Date.now()), data: [{ lastPrice: '160.0' }]
  });
  assert.equal(skhynix.querySelector('[data-perp-krw]').textContent,'212,800원');
  const beforeReset = dailyOpenRequests().length;
  fallback.fn();
  await new Promise(resolve => setImmediate(resolve));
  assert.ok(dailyOpenRequests().length > beforeReset, 'the daily baseline is fetched again at 08:00 KST');
  assert.equal(nasdaq.querySelector('[data-perp-change]').textContent, '-16.83%', 'at 08:00 KST (18:00 New York) Nasdaq switches to the 16:00 New York settlement candle of the day that just closed');
  assert.equal(skhynix.querySelector('[data-perp-change]').textContent, '-73.33%', 'at 08:00 KST SK Hynix switches to the 15:30 KST KRX close of the trading day that just ended');

  // During US DST Nasdaq switches at 07:00 KST; SK Hynix remains at 08:00 KST.
  // 2026-07-13 is a Monday: before 18:00 New York the Sunday-evening session still uses Friday's settlement.
  const beforeSummer = dailyOpenRequests().length;
  w.Date.now = () => Date.UTC(2026, 6, 13, 21, 59); // 2026-07-14 06:59 KST.
  fallback.fn();
  await new Promise(resolve => setImmediate(resolve));
  const preReset = dailyOpenRequests().slice(beforeSummer);
  assert.equal(preReset.length, 2);
  for (const url of preReset) {
    const expected = url.searchParams.get('symbol') === 'SKHYNIXUSDT'
      ? Date.UTC(2026, 6, 10, 6, 30) // Friday 15:30 KST KRX close, kept until Tuesday 08:00 KST.
      : Date.UTC(2026, 6, 10, 20); // Friday 16:00 EDT settlement.
    assert.equal(Number(url.searchParams.get('startTime')) + 300000, expected);
  }
  const beforeResetAtSeven = dailyOpenRequests().length;
  w.Date.now = () => Date.UTC(2026, 6, 13, 22); // 2026-07-14 07:00 KST.
  fallback.fn();
  await new Promise(resolve => setImmediate(resolve));
  const resetAtSeven = dailyOpenRequests().slice(beforeResetAtSeven);
  assert.equal(resetAtSeven.length, 1);
  assert.equal(resetAtSeven[0].searchParams.get('symbol'), 'NDX100USDT');
  for (const url of resetAtSeven) {
    assert.equal(Number(url.searchParams.get('startTime')) + 300000, Date.UTC(2026, 6, 13, 20), 'Monday 16:00 EDT settlement');
  }
  w.Date.now = () => Date.UTC(2026, 6, 13, 23);
  fallback.fn();
  await new Promise(resolve => setImmediate(resolve));
  const resetAtEight = dailyOpenRequests().slice(beforeResetAtSeven + 1);
  assert.equal(resetAtEight.length, 1, 'only SK Hynix resets at 08:00 KST in summer');
  assert.equal(resetAtEight[0].searchParams.get('symbol'), 'SKHYNIXUSDT');
  assert.equal(Number(resetAtEight[0].searchParams.get('startTime')) + 300000, Date.UTC(2026, 6, 13, 6, 30), 'Monday 15:30 KST KRX close');

  // Weekends and KRX holidays keep the last trading day's 15:30 KST close.
  const skhynixBaselineAt = async now => {
    const before = dailyOpenRequests().length;
    w.Date.now = () => now;
    fallback.fn();
    await new Promise(resolve => setImmediate(resolve));
    const fetched = dailyOpenRequests().slice(before).filter(url => url.searchParams.get('symbol') === 'SKHYNIXUSDT');
    assert.equal(fetched.length, 1);
    return Number(fetched[0].searchParams.get('startTime')) + 300000;
  };
  assert.equal(await skhynixBaselineAt(Date.UTC(2026, 11, 19, 0)), Date.UTC(2026, 11, 18, 6, 30), 'Saturday uses Friday 15:30 KST');
  assert.equal(await skhynixBaselineAt(Date.UTC(2026, 11, 27, 23)), Date.UTC(2026, 11, 24, 6, 30), 'Monday 12-28 compares with 12-24 (12-25 closed)');
  assert.equal(await skhynixBaselineAt(Date.UTC(2026, 11, 28, 23)), Date.UTC(2026, 11, 28, 6, 30), 'Tuesday 12-29 compares with Monday 12-28');
  assert.equal(await skhynixBaselineAt(Date.UTC(2027, 0, 3, 23, 30)), Date.UTC(2026, 11, 30, 6, 30), '2027-01-04 compares with 12-30 (12-31 year-end and 01-01 closed)');
  assert.equal(await skhynixBaselineAt(Date.UTC(2027, 1, 9, 23)), Date.UTC(2027, 1, 5, 6, 30), '2027-02-10 compares with 02-05 (Lunar New Year 02-08, 02-09 closed)');
  w.Date.now = realNow;
  w.dispatchEvent(new w.Event('pagehide'));
});



test('collapsed trading-value card uses the same natural header height and spacing as news', () => {
  const css = readFileSync('frontend/widgets/trading-value/trading-value.css', 'utf8');
  const news = readFileSync('frontend/widgets/news/news-widget.css', 'utf8');
  assert.match(css, /\.central-widget-card\.central-widget-card--trading-value\s*\{[^}]*min-height:\s*0\s*;/);
  assert.match(news, /\.central-widget-card--news-feed\s*\{[^}]*min-height:\s*0\s*;/);
  assert.match(css, /\.gtv-head:has\(\[data-trading-value-toggle\]\[aria-expanded="false"\]\)\s*\{\s*margin-bottom:\s*0\s*;/);
  assert.match(css, /\.gtv-head\s*\{[^}]*height:\s*32px[^}]*margin-bottom:\s*8px/);
  assert.match(css, /\.gtv #marketRankingList\[hidden\]\s*\{\s*display:\s*none/);
  assert.match(css, /\.gtv #marketRankingList\[hidden\] \+ \.gtv-more\s*\{\s*display:\s*none/);
});

test('quote names, prices and changes share one size and weight (owner 2026-12-15)', () => {
  const theme = readFileSync('frontend/theme/theme.css', 'utf8');
  assert.match(theme, /--gtp-quote-size: 16px;/);
  assert.match(theme, /--gtp-quote-weight: 700;/);
  const dock = readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css', 'utf8');
  const cards = dock.match(/\.central-widget-card\.central-widget-card--kospi\[data-central-widget-id\] \.central-widget-card__kospi-change \{([^}]*)\}/);
  assert.ok(cards, 'market cards use the shared quote rule');
  assert.match(cards[1], /font-size: var\(--gtp-quote-size\) !important/);
  assert.match(cards[1], /font-weight: var\(--gtp-quote-weight\) !important/);
  assert.match(dock, /\.gtp-perp-widget \.gtp-perp-widget__change \{\s*font-size: var\(--gtp-quote-size\);\s*font-weight: var\(--gtp-quote-weight\);/);
  assert.doesNotMatch(dock.slice(dock.lastIndexOf('Owner 2026-12-15'), dock.indexOf('민재 2026-12-16: on PC, market cards')), /market-tags|__krw|__unit/, 'keyword, KRW and unit lines keep their own size');
  const map = readFileSync('frontend/shell/left-market-sidebar/market-sidebar.css', 'utf8');
  assert.match(map, /#marketIndustryMap \.industry-map-sector-change \{\s*font-size: var\(--gtp-quote-size\);\s*font-weight: var\(--gtp-quote-weight\);/);
});

test('Nasdaq-100 futures widget name and change use the 21px headline size on PC (민재 2026-12-16)', () => {
  const css = readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css', 'utf8');
  const block = css.slice(css.indexOf('민재 2026-12-16: on PC the Nasdaq-100 futures widget'));
  assert.match(block, /@media \(min-width: 768px\) \{\s*\.gtp-perp-widget--large \.gtp-perp-widget__heading,\s*\.gtp-perp-widget--large \.gtp-perp-widget__change \{\s*font-size: 21px;\s*line-height: 24px;/);
  assert.doesNotMatch(block, /__price|__unit|--mini/, 'price, unit and the SK Hynix mini widget keep their size');
});

test('market cards in the left sidebar take the full width with the Bitcoin look (owner 2026-12-15)', () => {
  const css = readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css', 'utf8');
  // 민재 2026-12-19: the right panel gets the same look (it used to drop the chart).
  const scope = ':is([data-portable-widget-slot] > .central-widget-card--kospi[data-central-widget-id="btc-usd"], #leftMarketSidebar [data-portable-widget-slot="left"] > .central-widget-card--kospi:not([data-central-widget-id="us-2y"]):not([data-central-widget-id="us-10y"]), #rightPanelContent > [data-portable-widget-slot="right"] > .central-widget-card--kospi:not([data-central-widget-id="us-2y"]):not([data-central-widget-id="us-10y"]))';
  const esc = scope.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  assert.match(css, new RegExp(esc + ' \\{ grid-column: 1 / -1; \\}'), 'left-sidebar market cards span the whole row');
  const card = css.match(new RegExp(esc + ' \\{([^}]*)\\}', 'g'))[1];
  assert.match(card, /grid-template-columns: minmax\(0, 1fr\) minmax\(0, 36%\)/, 'price on the left, chart on the right');
  const spark = css.match(new RegExp(esc + ' \\.central-widget-card__sparkline \\{([^}]*)\\}'));
  assert.ok(spark);
  assert.match(spark[1], /display: block !important/);
  assert.match(spark[1], /grid-column: 2/);
  // The center dock rule (PR 777) stays as it was.
  assert.match(css, /\.central-widget-dock__body > \.central-widget-card--kospi:not\(\[data-central-widget-id="us-2y"\]\):not\(\[data-central-widget-id="us-10y"\]\) \{/);

});

test('market card names and changes use the headline size on PC, prices keep theirs (owner 2026-12-16)', () => {
  const css = readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css', 'utf8');
  const caption = css.match(/\.central-widget-card__news-caption-title\.hl-roll \{([^}]*)\}/);
  assert.match(caption[1], /font-size: 21px/, 'the headline caption is 21px');
  const block = css.slice(css.indexOf('민재 2026-12-16: on PC, market cards'),css.indexOf('/* The two replacement index cards'));
  for (const scope of ['.central-widget-dock__body > ', ':is(#leftMarketSidebar [data-portable-widget-slot="left"], #rightPanelContent > [data-portable-widget-slot="right"]) > ']) {
    const esc = scope.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    assert.match(block, new RegExp(esc + '\\.central-widget-card--kospi:not\\(\\[data-central-widget-id="us-2y"\\]\\):not\\(\\[data-central-widget-id="us-10y"\\]\\) \\{\\s*grid-template-rows: 24px 24px 18px;\\s*row-gap: 0;'), scope + ' rows keep the card at 86px');
    const sized = block.match(new RegExp('(' + esc + '[^{]*\\{\\s*font-size: 21px !important;\\s*line-height: 24px !important;\\s*\\})'));
    assert.ok(sized, scope + ' has a 21px rule');
    assert.match(sized[1], /__kospi-title/);
    assert.match(sized[1], /__kospi-change/);
    assert.doesNotMatch(sized[1], /__kospi-market strong/, 'prices keep --gtp-quote-size');
  }
  assert.match(block, /^@container central-dock \(min-width: 724px\)/m, 'center dock change is desktop only');
  assert.match(block, /^@media \(min-width: 768px\)/m, 'sidebar change is desktop only');
  assert.match(block, /portable-widget-slot="right"/, 'right panel follows the left sidebar (민재 2026-12-19)');
  assert.doesNotMatch(block, /--gtp-quote-size:/, 'shared quote size is not changed');
  assert.doesNotMatch(block, /market-tags\][^{]*\{[^}]*font-size/, 'keyword lines keep their size');
});

test('the BTC/USD market card is titled 비트코인 USD (owner 2026-12-16)', () => {
  const js = readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js', 'utf8');
  assert.match(js, /'btc-usd': '비트코인 USD'/);
  assert.match(js, /'btc-krw': 'BTC\/KRW'/, 'the KRW card keeps its name');
  const catalog = readFileSync('frontend/widgets/catalog/catalog.js', 'utf8');
  assert.match(catalog, /'btc-usd': \{ title: 'BTC\/USD'/, 'the widget list name is unchanged');
});

test('trading-value elapsed time aligns with the final wrapped keyword line', () => {
  const css = readFileSync('frontend/widgets/trading-value/trading-value.css', 'utf8');
  assert.match(css, /:root\[data-broadcast-market-layout\] \.gtv #marketRankingList \.market-stock-issue \.ai-stock-keyword-line\s*\{[^}]*align-items: flex-end;[^}]*align-items: last baseline;/);
  assert.match(css, /:root\[data-broadcast-market-layout\] \.gtv #marketRankingList \.market-stock-issue \.ai-stock-keyword-age\s*\{\s*display: inline-block;/);
  assert.match(css, /\.gtv \.market-stock-issue \.ai-stock-keyword-age\s*\{\s*display: none;/);
});

test('trading-value: long keywords slide left on PC only instead of "…"', () => {
  const css = readFileSync('frontend/widgets/trading-value/trading-value.css', 'utf8');
  const js = readFileSync('frontend/widgets/trading-value/trading-value-widget.js', 'utf8');
  assert.match(css, /@media \(min-width: 1024px\) and \(prefers-reduced-motion: no-preference\)\s*\{\s*\.gtv \.market-stock-issue \.ai-stock-keyword-text\.is-marquee\s*\{[^}]*text-overflow:\s*clip[^}]*animation:\s*gtv-keyword-marquee/);
  assert.match(css, /@keyframes gtv-keyword-marquee/);
  assert.match(js, /const PC_QUERY = '\(min-width: 1024px\)'/);
});

test('gold market card: long news keyword uses transform marquee while other market cards retain the original marquee', () => {
  const css = readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css', 'utf8');
  const js = readFileSync('frontend/widgets/market-tags/market-tags.js', 'utf8');
  assert.match(css, /\.central-widget-card__market-tags \.ai-stock-keyword-text\.is-marquee\s*\{[^}]*animation: market-tag-marquee/);
  assert.match(css, /@keyframes market-tag-marquee\s*\{\s*0%, 20% \{ text-indent: 0; \}/);
  assert.match(css, /\.central-widget-card--kospi\[data-central-widget-id="gold"\].*market-tag-marquee-inner\.is-marquee-inner/);
  assert.match(css, /animation: gold-market-tag-marquee/);
  assert.match(css, /@keyframes gold-market-tag-marquee\s*\{\s*0%, 20% \{ transform: translate3d\(0, 0, 0\)/);
  assert.match(js, /const GOLD_CARD = '\.central-widget-card--kospi\[data-central-widget-id="gold"\]'/);
  assert.match(js, /document\.querySelectorAll\('\.central-widget-card__market-tags \.ai-stock-keyword-text'\)/);
  assert.match(js, /inner\.scrollWidth - text\.clientWidth/);
  assert.match(js, /text\.classList\.add\('is-marquee'\)/);
});


test('Nasdaq lead chart sits left at equal width to stacked Bitcoin and Philadelphia widgets', () => {
  const css=readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css','utf8');
  assert.match(css, /central-widget-dock__body:has\(> \[data-central-widget-id="nasdaq-cfd-chart"\]\):has\(> \[data-central-widget-id="btc-usd"\]\):has\(> \[data-central-widget-id="sox"\]\)\s*\{\s*grid-template-columns: repeat\(2, minmax\(0, 1fr\)\)/);
  assert.match(css, /\[data-central-widget-id="nasdaq-cfd-chart"\]\s*\{\s*grid-column: 1;\s*grid-row: 1 \/ span 2;\s*height: 180px;/);
  assert.match(css, /\[data-central-widget-id="btc-usd"\]\s*\{\s*grid-column: 2;\s*grid-row: 1;/);
  assert.match(css, /\[data-central-widget-id="sox"\]\s*\{\s*grid-column: 2;\s*grid-row: 2;/);
});


test('center market summary places six cards two per row (2 columns, 3 rows) on wide layouts', () => {
  const css = readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css', 'utf8');
  const narrow = css.slice(css.indexOf('Center market summary cards retain'), css.indexOf('Wide center: six market cards'));
  const wide = css.slice(css.indexOf('Wide center: six market cards'), css.indexOf('/* Desktop broadcast: preserve the two-column layout'));
  assert.match(narrow, /grid-template-columns: repeat\(2, minmax\(0, 1fr\)\)/);
  assert.match(narrow, /\[data-central-widget-id="usdkrw"\]\s*\{\s*display: none;/);
  assert.match(wide, /@container central-dock \(min-width: 880px\)/);
  assert.match(wide, /grid-template-columns: repeat\(2, minmax\(0, 1fr\)\)/);
  assert.doesNotMatch(wide, /repeat\(3,/);
  assert.ok(wide.includes(':not(:has(> [data-central-widget-id="nasdaq-cfd-chart"], > .central-widget-card--tv-chart))'));
  const ids = ['qqq', 'btc-usd', 'sox', 'gold', 'wti', 'dollar-index'];
  for (const [i, id] of ids.entries()) {
    const block = wide.split(`> [data-central-widget-id="${id}"] {`)[1]?.split('}')[0];
    assert.ok(block, `missing wide market widget placement: ${id}`);
    assert.ok(block.includes(`grid-column: ${i % 2 + 1};`));
    assert.ok(block.includes(`grid-row: ${Math.floor(i / 2) + 1};`));
  }
});


test('central market news keywords match the shared quote number size', () => {
  const css = readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css', 'utf8');
  const block = css.match(/\.central-widget-card__market-tags\s*\{[^}]*\}/)?.[0] || '';
  assert.match(block, /font-size: var\(--gtp-quote-size, 16px\)/);
  assert.match(block, /line-height: 20px/);
  assert.doesNotMatch(block, /font-size: 14px/);
  // Both ranking widgets share the issue class, without changing their quote sizes or row layout.
  const ranks = readFileSync('frontend/widgets/trading-value/trading-value.css', 'utf8');
  const popular = readFileSync('frontend/widgets/kr-popular/kr-popular.css', 'utf8');
  const issue = ranks.match(/\.gtv \.market-stock-issue\s*\{[^}]*\}/)?.[0] || '';
  assert.match(issue, /font-size: var\(--gtp-quote-size, 16px\)/);
  assert.match(ranks, /\.gtv \.market-stock-issue \{[^}]*line-height: 20px/);
  assert.match(popular, /\.gtv\.kr-popular--typography #krPopularRows \.kr-popular__issue\{font-size:21px;line-height:24px;min-height:24px;font-weight:400\}/);
});

test('center market cards stay two per row on PC whatever the card count', () => {
  const css = readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css', 'utf8');
  const block = css.slice(css.indexOf('stay two per row however'));
  assert.match(block, /@container central-dock \(min-width: 724px\)/);
  assert.match(block, /\.central-widget-dock__body:has\(> \.central-widget-card--kospi, > \.central-widget-card--tv-mini\):not\(:has\(> \[data-central-widget-id="nasdaq-cfd-chart"\], > \.central-widget-card--tv-daily\)\) \{\s*grid-template-columns: repeat\(2, minmax\(0, 1fr\)\);/);
  assert.doesNotMatch(block, /> \.central-widget-card--tv-chart,/, 'the SK Hynix mini chart no longer sends the dock back to three per row');
});

test('market cards in both sidebars sit one per row, the US 2-year and 10-year yields too (민재 2026-12-19)', () => {
  const css = readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css', 'utf8');
  assert.match(css, /\[data-portable-widget-slot\]:has\(> \.central-widget-card--kospi\) \{\s*display: grid !important;\s*grid-template-columns: minmax\(0, 1fr\);/);
});

// 뉴스 페이지(/)와 방송 페이지(/broadcast) 위젯 나누기

const NEWS_PAGE_HTML = '<aside id="leftSidebarHome"><div id="leftSidebarHomeDefault"><div class="left-sidebar-home__sections"></div></div></aside><aside id="leftMarketSidebar"><div class="flex-1 overflow-y-auto"></div></aside><main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main><aside id="rightPanel"><div id="rightPanelContent"></div></aside>';
const NEWS_PAGE_STATE_KEY = 'gaemiGTP_central_widget_dock_v1';
const BROADCAST_STATE_KEY = 'gaemiGTP_central_widget_dock_broadcast_v2';
const NEWS_OWN_STATE_KEY = 'gaemiGTP_central_widget_dock_news_v1';
const NEWS_PAGE_PLACEMENT_KEY = 'gaemiGTP_widget_placements_v1';

function openNewsPageTest(url, saved) {
  const dom = new JSDOM(NEWS_PAGE_HTML, { url, runScripts: 'outside-only' });
  const w = dom.window;
  w.setInterval = () => 0;
  w.fetch = async () => ({ ok: false });
  // 뉴스 페이지 기본 순서 한 번 맞추기(gaemiGTP_news_layout_v2)는 따로 시험하고, 여기선 이미 끝난 것으로 둔다.
  if (!('gaemiGTP_news_layout_v2' in saved)) w.localStorage.setItem('gaemiGTP_news_layout_v2', 'true');
  for (const [key, value] of Object.entries(saved)) w.localStorage.setItem(key, value);
  w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
  w.eval(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js', 'utf8'));
  w.GaemiGTPWidgetDock.initialize();
  return dom;
}

const broadcastLayout = {
  [NEWS_PAGE_STATE_KEY]: JSON.stringify(['qqq', 'news-feed', 'spy', 'schedule', 'trading-value']),
  [NEWS_PAGE_PLACEMENT_KEY]: JSON.stringify({ qqq: 'center', 'news-feed': 'center', spy: 'left', schedule: 'right', 'trading-value': 'left' }),
  gaemiGTP_trading_value_widget_added_v1: 'true'
};

test('dragging a broadcast card onto a center slot reorders it without opening Chat, and survives reload', () => {
  const ids = ['spy', 'gold', 'qqq', 'wti', 'sox', 'industry'];
  const dom = openNewsPageTest('https://example.test/broadcast', {
    [NEWS_PAGE_STATE_KEY]: JSON.stringify(ids),
    [NEWS_PAGE_PLACEMENT_KEY]: JSON.stringify(Object.fromEntries(ids.map(id => [id, 'center']))),
    gaemiGTP_trading_value_widget_added_v1: 'true'
  });
  const w = dom.window;
  const main = w.document.getElementById('mainContent');
  main.classList.add('is-news-view');
  w.document.body.classList.add('left-market-open', 'right-panel-open');
  let navigations = 0;
  w.enterChatWorkspace = () => { navigations++; main.classList.remove('is-news-view'); };
  const grid = w.document.getElementById('centralWidgetDockBody');
  const byId = id => grid.querySelector('[data-central-widget-id="' + id + '"]');
  const readOrder = target => Array.from(target.children, card => card.dataset.centralWidgetId);
  // Simulate a default preset that pins QQQ to the first visual slot.
  const visual = ['qqq', 'spy', 'gold', 'wti', 'sox', 'industry'];
  for (const [i, id] of visual.entries()) {
    const left = 10 + i % 2 * 320, top = 10 + Math.floor(i / 2) * 90;
    byId(id).getBoundingClientRect = () => ({ left, right: left + 300, top, bottom: top + 80, height: 80, width: 300 });
  }
  const drag = (sourceId, destinationId) => {
    const source = byId(sourceId), target = byId(destinationId);
    const start = source.getBoundingClientRect(), end = target.getBoundingClientRect();
    w.document.elementFromPoint = () => target;
    dispatchPointer(w, source, 'pointerdown', start.left + 10, start.top + 10);
    dispatchPointer(w, w.document, 'pointermove', end.left + 45, end.top + 35);
    dispatchPointer(w, w.document, 'pointerup', end.left + 45, end.top + 35);
  };
  drag('spy', 'spy');
  assert.deepEqual(readOrder(grid), ids);
  assert.equal(grid.hasAttribute('data-center-manual'), false);
  drag('wti', 'qqq');
  assert.deepEqual(readOrder(grid), ['wti', 'qqq', 'spy', 'gold', 'sox', 'industry']);
  drag('qqq', 'sox');
  assert.deepEqual(readOrder(grid), ['wti', 'spy', 'gold', 'sox', 'qqq', 'industry']);
  assert.equal(navigations, 0);
  assert.ok(main.classList.contains('is-news-view'));
  assert.ok(w.document.body.classList.contains('left-market-open'));
  assert.ok(w.document.body.classList.contains('right-panel-open'));
  const saved = Object.fromEntries(Object.keys(w.localStorage).map(key => [key, w.localStorage.getItem(key)]));
  const reloaded = openNewsPageTest('https://example.test/broadcast', saved);
  const restored = reloaded.window.document.getElementById('centralWidgetDockBody');
  assert.equal(restored.dataset.centerManual, 'true');
  assert.deepEqual(readOrder(restored), readOrder(grid));
  const news = openNewsPageTest('https://example.test/', saved);
  assert.equal(news.window.document.getElementById('centralWidgetDockBody').hasAttribute('data-center-manual'), false);
  dom.window.close();
  reloaded.window.close();
  news.window.close();
});

test('a stale news tab cannot move broadcast schedule and trading-value to the top again', () => {
  const left = ['nasdaq-cfd-chart', 'qqq', 'schedule'];
  const right = ['dollar-index', 'us-2y', 'us-10y', 'news-feed', 'trading-value'];
  const center = ['industry', 'gold', 'wti'];
  const ids = [...left, ...center, ...right];
  const positions = Object.fromEntries(ids.map(id => [id, left.includes(id) ? 'left' : right.includes(id) ? 'right' : 'center']));
  const corrupted = ['schedule', 'trading-value', 'watchlist', ...ids.filter(id => !['schedule', 'trading-value'].includes(id))];
  const oldTabWrite = JSON.stringify(corrupted);
  const saved = { ...broadcastLayout, [NEWS_PAGE_STATE_KEY]: oldTabWrite,
    [NEWS_PAGE_PLACEMENT_KEY]: JSON.stringify(positions) };
  const row = (w, side) => Array.from(w.document.querySelector('[data-portable-widget-slot="' + side + '"]').children,
    card => card.dataset.centralWidgetId);
  const first = openNewsPageTest('https://example.test/broadcast', saved);
  const w = first.window;
  assert.deepEqual(row(w, 'left'), left);
  assert.deepEqual(row(w, 'right'), right);
  assert.deepEqual(Array.from(w.document.getElementById('centralWidgetDockBody').children, n => n.dataset.centralWidgetId), center);
  const corrected = w.localStorage.getItem(BROADCAST_STATE_KEY);
  assert.equal(w.localStorage.getItem(NEWS_PAGE_STATE_KEY), oldTabWrite);
  first.window.close();

  // Previous-version news tab writes the old list after the new broadcast initialized.
  const second = openNewsPageTest('https://example.test/broadcast', { ...saved, [BROADCAST_STATE_KEY]: corrected,
    [NEWS_PAGE_STATE_KEY]: JSON.stringify(['schedule', 'trading-value', 'watchlist']) });
  assert.deepEqual(row(second.window, 'left'), left);
  assert.deepEqual(row(second.window, 'right'), right);
  second.window.close();

  // Once migrated, an intentional schedule-first layout stays how it was saved.
  const custom = ['schedule', ...ids.filter(id => id !== 'schedule')];
  const third = openNewsPageTest('https://example.test/broadcast', { ...saved, [BROADCAST_STATE_KEY]: JSON.stringify(custom) });
  assert.deepEqual(row(third.window, 'left'), ['schedule', 'nasdaq-cfd-chart', 'qqq']);
  assert.deepEqual(row(third.window, 'right'), right);
  third.window.close();

  // Do not guess a different saved sidebar layout.
  const other = openNewsPageTest('https://example.test/broadcast', { ...saved,
    [NEWS_PAGE_STATE_KEY]: JSON.stringify(corrupted.filter(id => id !== 'news-feed')) });
  assert.equal(row(other.window, 'left')[0], 'schedule');
  assert.equal(row(other.window, 'right')[0], 'trading-value');
  other.window.close();
});

test('news page (/) offers only the fixed schedule and watchlist widgets; /broadcast has no watchlist', () => {
  const dom = openNewsPageTest('https://example.test/', broadcastLayout);
  const w = dom.window;
  assert.equal(w.GaemiGTPPageMode, 'news');
  assert.deepEqual(Object.keys(w.GaemiGTPWidgetCatalog).sort(), ['schedule', 'watchlist']);
  assert.deepEqual(Array.from(w.GaemiGTPWidgetDock.getActiveIds()), ['schedule', 'watchlist']);
  assert.equal(w.GaemiGTPWidgetDock.isActive('news-feed'), false);
  assert.equal(w.document.querySelector('[data-central-widget-id="qqq"]'), null);
  assert.equal(w.document.querySelector('[data-central-widget-id="spy"]'), null);
  assert.equal(w.GaemiGTPWidgetDock.add('qqq'), false);
  assert.equal(w.GaemiGTPWidgetDock.isActive('qqq'), false);
  dom.window.close();
});

test('editing news widgets and panels leaves all 13 broadcast widget positions and order unchanged on reload', () => {
  const ids = ['industry', 'qqq', 'spy', 'gold', 'btc-usd', 'sox', 'wti', 'dollar-index',
    'news-feed', 'dia', 'schedule', 'trading-value', 'news-caption'];
  const positions = Object.fromEntries(ids.map((id, i) => [id, i < 8 ? 'center' : i < 10 ? 'left' : 'right']));
  const broadcastShell = JSON.stringify({ centerView: 'news', rightPanelOpen: true, leftMarketOpen: true, newsScrollTop: 17 });
  const savedBefore = { ...broadcastLayout, [NEWS_PAGE_STATE_KEY]: JSON.stringify(ids),
    [NEWS_PAGE_PLACEMENT_KEY]: JSON.stringify(positions), gaemiGTP_workspace_state_v1: broadcastShell,
    gaemiGTP_left_sidebar_width_v2: '410', gaemiGTP_right_panel_width_v2: '460' };
  const broadcast = openNewsPageTest('https://example.test/broadcast', savedBefore);
  const orderFrom = w => Object.fromEntries(['center', 'left', 'right'].map(where => {
    const host = where === 'center' ? w.document.getElementById('centralWidgetDockBody')
      : w.document.querySelector('[data-portable-widget-slot="' + where + '"]');
    return [where, Array.from(host?.children || [], card => card.dataset.centralWidgetId)];
  }));
  const expected = orderFrom(broadcast.window);
  assert.equal(Object.values(expected).flat().length, ids.length);
  broadcast.window.close();

  const first = openNewsPageTest('https://example.test/', savedBefore);
  const w = first.window;
  w.eval(readFileSync('frontend/shell/workspace-state.js', 'utf8'));
  w.eval(readFileSync('frontend/shell/left-panel/left-panel-resizer.js', 'utf8'));
  w.eval(readFileSync('frontend/shell/right-panel/right-panel.js', 'utf8'));
  w.workspaceUIReady = true;
  w.GaemiGTPWorkspaceState.save();
  w.GaemiGTPWorkspaceState.setNewsScrollTop(32);
  assert.equal(w.GaemiGTPWorkspaceState.read().newsScrollTop, 32);
  assert.notEqual(w.GaemiGTPLeftPanelShell.getCurrentLeftWidth(), 410);
  w.document.getElementById('mainContent').id = 'gaemiWorkspace';
  assert.notEqual(w.GaemiGTPRightPanelShell.applyPanelWidth(), 460);
  Object.defineProperty(w, 'innerWidth', { value: 1920 });
  w.GaemiGTPLeftPanelShell.applyLeftWidth(420, true);
  w.GaemiGTPRightPanelShell.applyPanelWidth(450, true);
  assert.equal(w.localStorage.getItem('gaemiGTP_left_sidebar_width_news_v2'), '420');
  assert.equal(w.localStorage.getItem('gaemiGTP_right_panel_width_news_v2'), '450');
  assert.equal(w.GaemiGTPWidgetDock.move('schedule', 'right'), false);
  assert.equal(w.GaemiGTPWidgetDock.remove('trading-value'), false);
  assert.equal(w.GaemiGTPWidgetDock.add('watchlist'), false);
  w.dispatchEvent(new w.Event('pagehide'));
  for (const [key, original] of Object.entries(savedBefore)) assert.equal(w.localStorage.getItem(key), original, key);
  const afterNews = Object.fromEntries(Object.keys(w.localStorage).map(key => [key, w.localStorage.getItem(key)]));
  assert.deepEqual(JSON.parse(afterNews[NEWS_OWN_STATE_KEY]), ['schedule', 'watchlist']);
  first.window.close();

  const again = openNewsPageTest('https://example.test/', afterNews);
  assert.deepEqual(Array.from(again.window.GaemiGTPWidgetDock.getActiveIds()), ['schedule', 'watchlist']);
  assert.equal(again.window.GaemiGTPWidgetDock.getPlacement('schedule'), 'left');
  again.window.close();
  const reloaded = openNewsPageTest('https://example.test/broadcast', afterNews);
  const b = reloaded.window;
  b.eval(readFileSync('frontend/shell/workspace-state.js', 'utf8'));
  assert.equal(b.GaemiGTPWorkspaceState.read().centerView, 'news');
  assert.equal(b.GaemiGTPWorkspaceState.read().newsScrollTop, 17);
  assert.deepEqual(orderFrom(b), expected);
  assert.equal(b.GaemiGTPWidgetDock.isActive('trading-value'), true);
  b.GaemiGTPWidgetDock.move('trading-value', 'center');
  assert.equal(b.localStorage.getItem(NEWS_OWN_STATE_KEY), afterNews[NEWS_OWN_STATE_KEY]);
  assert.equal(b.localStorage.getItem('gaemiGTP_workspace_state_news_v1'), afterNews.gaemiGTP_workspace_state_news_v1);
  reloaded.window.close();
});

test('first news visit must not consume the broadcast-only widget migration', () => {
  const news = openNewsPageTest('https://example.test/', {});
  const w = news.window;
  assert.equal(w.localStorage.getItem('gaemiGTP_trading_value_widget_added_v1'), null);
  assert.equal(w.localStorage.getItem(NEWS_PAGE_STATE_KEY), null);
  news.window.close();
});

test('news page (/) shows the 개미 FM icon instead of the top tabs and it returns to the first screen; /broadcast preserves A/B using the gaemi switch', () => {
  for (const url of ['https://example.test/', 'https://example.test/broadcast']) {
    const dom = new JSDOM(readFileSync('frontend/index.html', 'utf8'), { url, runScripts: 'outside-only' });
    const w = dom.window;
    w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
    w.eval(readFileSync('frontend/shell/center-chat/news-feed.js', 'utf8'));
    const navs = [...w.document.querySelectorAll('.gaemi-center-mode-nav')];
    assert.equal(navs.length, 2);
    for (const nav of navs) {
      const visible=[...nav.querySelectorAll('button')].filter(b=>!b.hidden&&!b.hasAttribute('data-chat-play'));
      assert.equal(visible.length,1);
      if(url.endsWith('/')) {
        assert.equal(nav.hidden,false);
        assert.equal(visible[0].getAttribute('aria-label'),nav.closest('#mainHeroView')?'전체 뉴스 열기':'개미 FM 첫 화면');
        assert.equal(nav.querySelector('.fm-gaemi-wordmark'),null);
        assert.equal(visible[0].querySelectorAll('.fm-gaemi-round-lid').length,2);
        assert.match(visible[0].querySelector('img').getAttribute('src'),/assets\/gaemi-playing\.png/);
      }
      else {
        assert.ok(visible[0].hasAttribute('data-broadcast-gaemi'));
        assert.equal(visible[0].querySelectorAll('.fm-broadcast-gaemi-eye').length,2);
        assert.equal(visible[0].querySelector('svg g').getAttribute('stroke-width'),'25');
        assert.deepEqual([...nav.querySelectorAll('[data-center-mode]')].map(b=>[b.hidden,b.textContent.trim()]),[[true,'A'],[true,'B']]);
      }
    }
    if (url.endsWith('/')) {
      let opened=0;
      w.GaemiGTPApp={showAllNews(options){opened++;assert.equal(options.thinking,true);w.document.getElementById('mainHeroView').classList.add('hidden');}};
      assert.equal(w.document.getElementById('heroNewsButton'),null);
      navs[0].querySelector('.gaemi-center-brand').click();
      assert.equal(opened,1);
      assert.equal(w.document.getElementById('mainHeroView').classList.contains('hidden'),true);
      navs[1].querySelector('.gaemi-center-brand').click();
      assert.equal(w.document.getElementById('mainContent').classList.contains('is-news-view'), false);
      assert.equal(w.document.getElementById('mainHeroView').classList.contains('hidden'), false);
    } else {
      const heroToggle=navs[0].querySelector('[data-broadcast-gaemi]');
      const workspaceToggle=navs[1].querySelector('[data-broadcast-gaemi]');
      heroToggle.click();
      assert.equal(w.document.getElementById('mainContent').classList.contains('is-news-view'),true);
      assert.equal(workspaceToggle.getAttribute('aria-label'),'채팅 화면으로 전환');
      workspaceToggle.click();
      assert.equal(w.document.getElementById('mainContent').classList.contains('is-news-view'),false);
      assert.equal(heroToggle.getAttribute('aria-label'),'방송 위젯 화면으로 전환');
    }
    dom.window.close();
  }
  const css = readFileSync('frontend/shell/center-chat/news-feed.css', 'utf8');
  assert.match(css,/\.gaemi-broadcast-page #mainContent \.gaemi-app-header \{height:40px;min-height:40px/);
  assert.match(css,/\.gaemi-broadcast-page \{ --gtp-header-height: 40px; \}/);
  assert.match(readFileSync('frontend/shell/left-sidebar-home/left-sidebar-home.css','utf8'),/\.left-sidebar-home__header \{[^}]*height: var\(--gtp-header-height\);/);
  assert.match(readFileSync('frontend/shell/right-panel/right-panel-tabs.css','utf8'),/\.right-panel-header \{[^}]*height: var\(--gtp-header-height\) !important;/);
  assert.match(css, /\.gaemi-news-page \.gaemi-center-mode-nav\.is-fm-brand \{ background: transparent !important; padding: 3px;/);
  assert.match(css, /\.gaemi-news-page #mainHeroView \.gaemi-center-mode-nav\[hidden\] \{ display: none !important; \}/);
  assert.match(css, /\.gaemi-center-mode-nav\.is-fm-brand > button\[aria-current="page"\] \{ background: transparent !important;/);
});

test('news page (/) hides the play button on the Plugin tab; /broadcast keeps it', () => {
  const css = readFileSync('frontend/shell/center-chat/news-feed.css', 'utf8');
  assert.match(css, /\.gaemi-news-page #mainContent\.is-news-view \[data-chat-play\] \{ display: none !important; \}/);
  for (const [url, marked] of [['https://example.test/', true], ['https://example.test/broadcast', false]]) {
    const dom = new JSDOM(readFileSync('frontend/index.html', 'utf8'), { url, runScripts: 'outside-only' });
    const w = dom.window;
    w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
    w.eval(readFileSync('frontend/shell/center-chat/news-feed.js', 'utf8'));
    assert.equal(w.document.documentElement.classList.contains('gaemi-news-page'), marked);
    w.GaemiCenterNews.showNews();
    assert.ok(w.document.querySelector('#mainContent.is-news-view [data-chat-play]'));
    dom.window.close();
  }
});

test('news page (/) narrow header pulls the right icons to the edge; rules apply only with the news-page mark', () => {
  const css = readFileSync('frontend/shell/center-chat/news-feed.css', 'utf8');
  const narrow = css.slice(css.indexOf('/* 뉴스 페이지(/) 좁은 화면'));
  assert.match(narrow, /\.gaemi-news-page \.gaemi-app-header > div:last-child > \.icon-hit \{\s*width: 32px !important;/);
  assert.match(narrow, /\.gaemi-news-page \.gaemi-app-header \{ padding-right: 4px; \}/);
  for (const rule of narrow.match(/^\s*\.[^{]+\{/gm)) assert.match(rule.trim(), /^\.gaemi-news-page /);
  const html = readFileSync('frontend/index.html', 'utf8');
  assert.match(html, /news-feed\.css\?v=20261221-latest-gap-v1/);
});

test('news page (/) removes composer shortcuts and + tools; /broadcast keeps original controls', () => {
  for (const [url, isNews] of [['https://example.test/', true], ['https://example.test/broadcast', false]]) {
    const dom = new JSDOM(readFileSync('frontend/index.html', 'utf8'), { url, runScripts: 'outside-only' });
    const w = dom.window, d = w.document;
    w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
    w.eval(readFileSync('frontend/shell/center-chat/news-feed.js', 'utf8'));
    assert.deepEqual([...d.querySelectorAll('.gaemi-home-toolbar__center > button')].map(b=>b.textContent.trim()), isNews ? [] : ['뉴스','플러그인','관심종목','실시간','프로젝트']);
    assert.equal(Boolean(d.querySelector('.gaemi-home-more')), !isNews);
    for (const id of ['stockToolsTrigger','stockToolsMenu','stockCalculatorMenuItem','memoPadMenuItem','sketchPadMenuItem','fortuneMenuItem']) assert.equal(Boolean(d.getElementById(id)), !isNews, id);
    if (isNews) {
      assert.ok(d.querySelector('.gaemi-home-toolbar__left [data-home-chat-play]'));
      assert.ok(d.querySelector('.gaemi-chat-bottom form > [data-chat-play]'));
    }
    dom.window.close();
  }
});

test('news page (/) hides the three suggested questions under the search box; the HTML keeps them for /broadcast', () => {
  const css = readFileSync('frontend/shell/center-chat/news-feed.css', 'utf8');
  assert.match(css, /\.gaemi-news-page \.gaemi-home-prompts \{ display: none !important; \}/);
  const html = readFileSync('frontend/index.html', 'utf8');
  assert.ok(html.includes('오늘 미국 강세 업종 뭐야?'));
});

test('news page (/) fixes the two side positions, excludes turnover, and preserves broadcast placements', () => {
  const NEWS_KEY='gaemiGTP_widget_placements_news_v1';
  const saved={...broadcastLayout,[NEWS_OWN_STATE_KEY]:JSON.stringify(['trading-value','schedule']),[NEWS_KEY]:JSON.stringify({'trading-value':'right',schedule:'right',watchlist:'left'})};
  const news=openNewsPageTest('https://example.test/',saved),w=news.window;
  const dock=w.GaemiGTPWidgetDock;
  assert.deepEqual(Array.from(dock.getActiveIds()),['schedule','watchlist']);
  assert.equal(dock.getPlacement('schedule'),'left');
  assert.equal(dock.getPlacement('watchlist'),'right');
  assert.equal(dock.isActive('trading-value'),false);
  assert.equal(dock.add('trading-value'),false);
  assert.equal(dock.remove('schedule'),false);
  assert.equal(dock.remove('watchlist'),false);
  assert.equal(dock.move('schedule','right'),false);
  assert.equal(dock.move('watchlist','left'),false);
  assert.equal(w.document.querySelector('[data-central-widget-id="trading-value"]'),null);
  assert.deepEqual(JSON.parse(w.localStorage.getItem(NEWS_KEY)),{schedule:'left',watchlist:'right'});
  for(const key of [NEWS_PAGE_STATE_KEY,NEWS_PAGE_PLACEMENT_KEY])assert.equal(w.localStorage.getItem(key),saved[key]);
  const after=Object.fromEntries(Object.keys(w.localStorage).map(key=>[key,w.localStorage.getItem(key)]));
  news.window.close();
  const broadcast=openNewsPageTest('https://example.test/broadcast',after);
  assert.equal(broadcast.window.GaemiGTPWidgetDock.getPlacement('trading-value'),'left');
  assert.equal(broadcast.window.GaemiGTPWidgetDock.getPlacement('schedule'),'right');
  assert.equal(broadcast.window.GaemiGTPWidgetDock.isActive('watchlist'),false);
  assert.equal(broadcast.window.GaemiGTPWidgetDock.move('trading-value','right',{preserveWorkspace:true}),true);
  assert.equal(broadcast.window.localStorage.getItem(NEWS_KEY),after[NEWS_KEY]);
  broadcast.window.close();
});

test('news page has schedule on left, watchlist on right and no widget drop zones; broadcast still supports drag',()=>{
  const news=openNewsPageTest('https://example.test/',broadcastLayout),w=news.window;
  const d=w.document,home=d.getElementById('leftSidebarHomeDefault');
  const schedule=d.querySelector('[data-central-widget-id="schedule"]'),watch=d.querySelector('[data-central-widget-id="watchlist"]');
  assert.ok(schedule.closest('#leftSidebarHomeDefault [data-portable-widget-slot="left"]'));
  assert.ok(watch.closest('#rightPanelContent [data-portable-widget-slot="right"]'));
  assert.equal(home.querySelector('[data-portable-widget-slot="left"]').children.length,1);
  assert.equal(d.getElementById('rightPanelContent').querySelector('[data-portable-widget-slot="right"]').children.length,1);
  assert.equal(home.dataset.widgetDropZone,undefined);
  assert.equal(d.getElementById('rightPanel').dataset.widgetDropZone,undefined);
  assert.equal(d.getElementById('mainContent').dataset.widgetDropZone,undefined);
  news.window.close();
  const broadcast=openNewsPageTest('https://example.test/broadcast',broadcastLayout);
  assert.equal(broadcast.window.document.getElementById('leftMarketSidebar').dataset.widgetDropZone,'left');
  assert.equal(broadcast.window.document.getElementById('rightPanel').dataset.widgetDropZone,'right');
  assert.ok(broadcast.window.document.querySelector('[data-central-widget-id="trading-value"]').closest('#leftMarketSidebar'));
  broadcast.window.close();
});

test('fixed news cards start expanded, have only fold controls, and restore after legacy empty state',()=>{
  const dom=openNewsPageTest('https://example.test/',{[NEWS_OWN_STATE_KEY]:JSON.stringify([]),'gaemiGTP_widget_placements_news_v1':JSON.stringify({schedule:'right',watchlist:'left'})});
  const w=dom.window,d=w.document;
  assert.deepEqual(Array.from(w.GaemiGTPWidgetDock.getActiveIds()),['schedule','watchlist']);
  assert.equal(d.getElementById('scheduleWidgetBody').hidden,false);
  assert.equal(d.getElementById('gwlBody').hidden,false);
  for(const selector of ['[data-schedule-close]','[data-watchlist-close]'])assert.equal(d.querySelector(selector),null);
  w.eval(readFileSync('frontend/widgets/schedule/schedule.js','utf8'));
  w.eval(readFileSync('frontend/widgets/watchlist/watchlist.js','utf8'));
  for(const [selector,bodyId] of [['[data-schedule-toggle]','scheduleWidgetBody'],['[data-watchlist-toggle]','gwlBody']]){
    const toggle=d.querySelector(selector); assert.ok(toggle); assert.equal(toggle.parentElement.lastElementChild,toggle); assert.equal(toggle.getAttribute('aria-expanded'),'true');
    toggle.click();assert.equal(d.getElementById(bodyId).hidden,true);assert.equal(toggle.getAttribute('aria-expanded'),'false');
    toggle.click();assert.equal(d.getElementById(bodyId).hidden,false);assert.equal(toggle.getAttribute('aria-expanded'),'true');
  }
  assert.ok(d.querySelector('#gwlBody .gwl-list'));
  assert.equal(d.querySelector('#gwlCard .gsc-head__title').textContent,'관심종목');
  dom.window.close();
});

test('news page (/) 거래대금 and 주요일정 work as before "위젯 모두 펼침": 20 rows + 더보기, and both 접기 buttons (민재 2026-12-19)', () => {
  const css = readFileSync('frontend/shell/center-chat/news-feed.css', 'utf8');
  for (const gone of ['[data-trading-value-more]', '[data-trading-value-toggle]', '[data-schedule-toggle]',
    '#marketRankingList > .market-stock-row:nth-child(n+21)', '#scheduleWidgetBody[hidden]', '#marketRankingList[hidden]']) {
    assert.ok(!css.includes(gone), gone);
  }
  // The shared rule (both pages) shows 20 rows until 더보기.
  const tv = readFileSync('frontend/widgets/trading-value/trading-value.css', 'utf8');
  assert.match(tv, /\.gtv:not\(\.is-expanded\) #marketRankingList > \.market-stock-row:nth-child\(n\+21\) \{ display: none; \}/);
  assert.match(readFileSync('frontend/index.html', 'utf8'), /data-trading-value-more/);
});

test('news page (/) Plugin tab: the widget area itself scrolls, and the empty feed under it is hidden; rules apply only with the news-page mark', () => {
  const css = readFileSync('frontend/shell/center-chat/news-feed.css', 'utf8');
  const block = css.slice(css.indexOf('/* 뉴스 페이지(/) Plugin 탭: 위젯 칸이'));
  const dock = block.match(/\.gaemi-news-page #mainContent\.is-news-view > #centralWidgetDock \{([^}]*)\}/);
  assert.ok(dock);
  assert.match(dock[1], /flex: 1 1 auto;/);
  assert.match(dock[1], /min-height: 0;/);
  assert.match(dock[1], /overflow-y: auto;/);
  assert.match(block, /\.gaemi-news-page #mainContent\.is-news-view > #gaemiCenterNewsFeed \{ display: none !important; \}/);
  for (const rule of block.match(/^\.[^{]+\{/gm)) assert.match(rule.trim(), /^\.gaemi-news-page /);
  // The broadcast page keeps the non-shrinking dock from the shared rule.
  assert.match(css, /#mainContent\.is-news-view > #centralWidgetDock \{ display: block; order: 1; \}/);
  const html = readFileSync('frontend/index.html', 'utf8');
  assert.match(html, /news-feed\.css\?v=20261221-latest-gap-v1/);
});

test('news page no longer requests turnover when opening the legacy Plugin surface; /broadcast unchanged', () => {
  for (const [url, expected] of [['https://example.test/', 0], ['https://example.test/broadcast', 0]]) {
    const dom = new JSDOM(readFileSync('frontend/index.html', 'utf8'), { url, runScripts: 'outside-only' });
    const w = dom.window;
    let reads = 0;
    w.GaemiGTPMarketSidebar = { refreshRanking() { reads += 1; } };
    w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
    w.eval(readFileSync('frontend/shell/center-chat/news-feed.js', 'utf8'));
    w.GaemiCenterNews.showNews();
    assert.equal(reads, expected, url);
    w.GaemiCenterNews.showChat();
    assert.equal(reads, expected, url);
    dom.window.close();
  }
  const html = readFileSync('frontend/index.html', 'utf8');
  assert.match(html, /news-feed\.js\?v=20261221-three-home-buttons-v1/);
});

test('news header keeps static gaemiGTP brand and no dropdown; broadcast keeps its menu',()=>{
  for(const url of ['https://example.test/','https://example.test/broadcast']){
    const dom=new JSDOM(readFileSync('frontend/index.html','utf8'),{url,runScripts:'outside-only'}),w=dom.window,d=w.document;
    w.eval(readFileSync('frontend/widgets/catalog/catalog.js','utf8'));
    w.eval(readFileSync('frontend/shell/center-chat/news-feed.js','utf8'));
    w.eval(readFileSync('frontend/shell/left-sidebar-home/left-sidebar-home.js','utf8'));
    assert.equal(d.querySelector('.left-sidebar-home__title').textContent,'gaemiGTP');
    if(!url.endsWith('/broadcast')){
      assert.ok(d.querySelector('.left-sidebar-home__title.is-gaemifm-brand'));
      assert.equal(d.querySelector('[data-left-sidebar-home-menu-toggle]'),null);
      assert.equal(d.getElementById('leftSidebarHomeMenu'),null);
      w.GaemiGTPSidebarHome.showSection('market');
      assert.equal(d.querySelector('.left-sidebar-home__title').textContent,'gaemiGTP');
      assert.ok(d.getElementById('leftSidebarHomeSectionContent').classList.contains('hidden'));
    }else{
      assert.equal(d.querySelector('[data-left-sidebar-home-menu-toggle]').getAttribute('aria-label'),'gaemiGTP 메뉴');
      assert.deepEqual(Array.from(d.querySelectorAll('#leftSidebarHomeMenu > button'),b=>b.textContent.trim()),['메인','실시간','관심종목','플러그인']);
      w.GaemiGTPSidebarHome.showSection('market');
      assert.equal(d.querySelector('.left-sidebar-home__title').textContent,'LIVE');
      w.GaemiGTPSidebarHome.showSection('home');
      assert.equal(d.querySelector('.left-sidebar-home__title').textContent,'gaemiGTP');
    }
    dom.window.close();
  }
});

test('거래대금 rows have two lines on both pages (name ... ☆, then the keyword unclipped, no marquee)', () => {
  const css = readFileSync('frontend/widgets/trading-value/trading-value.css', 'utf8');
  const block = css.slice(css.indexOf('/* 두 줄(민재 2026-12-19'));
  assert.ok(!block.includes('.gaemi-news-page'));
  const row = block.match(/\.gtv #marketRankingList > \.market-stock-row \{([^}]*)\}/);
  assert.ok(row);
  assert.match(row[1], /height: auto;/);
  assert.match(row[1], /grid-template-columns: 22px 20px minmax\(0, 1fr\) 18px;/);
  assert.match(block, /\.market-stock-row::after \{\s*content: '☆'; grid-column: 4;/);
  assert.match(block, /\.gtv \.market-stock-oneline \{ grid-template-columns: minmax\(0, 1fr\);/);
  assert.match(block, /\.ai-stock-keyword-text \{\s*white-space: normal; overflow: visible; text-overflow: clip;[^}]*animation: none !important;/);
  // The two-line rules come after the old one-line rules, so they win on both pages.
  assert.ok(css.indexOf('/* 두 줄(민재 2026-12-19') > css.indexOf('height: 32px; min-height: 32px;'));
  assert.match(readFileSync('frontend/index.html', 'utf8'), /trading-value\.css\?v=20261220-shared-rank-card-v1/);
});

test('news page (/) 관심종목 widget: star registration, bell alerts and exact stock news search', async () => {
  const dom = new JSDOM(readFileSync('frontend/index.html', 'utf8'), { url: 'https://example.test/', runScripts: 'outside-only' });
  const w = dom.window;
  const painted = [];
  let articles=[{id:'initial',tickers:['NVDA']}];
  w.GaemiGTPNewsData={getItems:()=>articles};
  const openedNews=[];
  w.GaemiGTPApp={requestStock:(name,selection)=>{openedNews.push([name,selection]);return true;}};
  Object.defineProperty(w,'innerWidth',{value:800,configurable:true});
  w.eval(readFileSync('frontend/shell/center-chat/news-search-controls.js','utf8'));
  w.GaemiGTPUsNewsAi = { renderKeyword(el, symbol) { painted.push(symbol); el.textContent = symbol + ' 키워드'; }, load() { return Promise.resolve(); } };
  w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
  const list = w.document.getElementById('marketRankingList');
  let opened = 0;
  for (const [symbol, name] of [['NVDA', '엔비디아'], ['TSLA', '테슬라']]) {
    const row = w.document.createElement('button');
    row.className = 'market-stock-row';
    row.dataset.stockSymbol = symbol;
    row.innerHTML = `<span class="market-stock-rank">01</span><span class="market-stock-logo"><span class="market-stock-logo-fallback">${symbol}</span></span><div class="market-stock-content"><span class="market-stock-name">${name}</span><span class="market-stock-issue"></span></div>`;
    row.addEventListener('click', () => { opened += 1; });
    list.appendChild(row);
  }
  w.setInterval = () => 0;
  w.fetch = async () => ({ ok: false });
  w.eval(readFileSync('frontend/widgets/watchlist/watchlist.js', 'utf8'));
  w.eval(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js', 'utf8'));
  if (w.document.readyState === 'loading') await new Promise(resolve => w.addEventListener('DOMContentLoaded', resolve));
  w.GaemiGTPWidgetDock.initialize();
  const card = w.document.getElementById('gwlCard');
  assert.ok(card);
  assert.equal(card.querySelector('.gsc-head__title').textContent, '관심종목');
  assert.ok(card.querySelector('[data-watchlist-toggle]'));
  assert.ok(w.document.documentElement.classList.contains('gaemi-watchlist-on'));
  assert.ok(card.closest('#rightPanelContent'));
  assert.equal(card.querySelector('.gwl-empty').hidden, false);

  const star = list.querySelector('[data-watch-star="NVDA"]');
  assert.equal(star.textContent, '☆');
  star.dispatchEvent(new w.MouseEvent('click', { bubbles: true }));
  assert.equal(opened, 0, 'the ☆ click does not open the stock');
  assert.deepEqual(JSON.parse(w.localStorage.getItem('gaemiGTP_watchlist_v1')), [{ symbol: 'NVDA', name: '엔비디아' }]);
  assert.equal(star.textContent, '★');
  const rows = [...card.querySelectorAll('.gwl-row')];
  assert.equal(rows.length, 1);
  assert.equal(rows[0].querySelector('.gwl-name').textContent, '엔비디아');
  assert.equal(rows[0].querySelector('.gwl-issue').textContent, 'NVDA 키워드');
  assert.ok(rows[0].querySelector('.market-stock-logo'));
  assert.equal(card.querySelector('.gwl-empty').hidden, true);

  assert.equal(rows[0].querySelector('[data-watch-alert]').getAttribute('aria-pressed'),'true');
  rows[0].querySelector('[data-watch-alert]').click();
  assert.equal(card.querySelector('[data-watch-alert]').getAttribute('aria-pressed'),'false');
  assert.equal(openedNews.length,0);
  assert.equal(w.GaemiGTPWatchlistWidget.has('NVDA'),true);
  card.querySelector('[data-watch-alert]').click();
  articles=[...articles,{id:'fresh',tickers:['$NVDA']}];
  w.dispatchEvent(new w.Event('gaemi:news-data-changed'));
  assert.ok(card.querySelector('[data-watch-alert]').classList.contains('has-news'));
  w.document.body.classList.add('left-home-open','left-market-open');
  card.querySelector('.gwl-name').click();
  assert.equal(w.document.body.classList.contains('left-home-open'),false);
  assert.equal(w.document.body.classList.contains('left-market-open'),false);
  assert.ok(w.document.body.classList.contains('analysis-mode'));
  assert.equal(openedNews.length,1);
  assert.equal(openedNews[0][0],'엔비디아');
  assert.equal(openedNews[0][1].symbol,'NVDA');
  assert.equal(openedNews[0][1].market,'us');
  assert.equal(card.querySelector('[data-watch-alert]').classList.contains('has-news'),false);
  list.querySelector('[data-watch-star="NVDA"]').click();
  assert.deepEqual(JSON.parse(w.localStorage.getItem('gaemiGTP_watchlist_v1')), []);
  assert.equal(card.querySelectorAll('.gwl-row').length, 0);
  assert.equal(list.querySelector('[data-watch-star="NVDA"]').textContent, '☆');

  // News watchlist starts expanded; user can fold it without deleting it.
  assert.equal(w.document.getElementById('gwlBody').hidden, false);
  dom.window.close();

  const css = readFileSync('frontend/widgets/watchlist/watchlist.css', 'utf8');
  assert.match(css, /\.gaemi-watchlist-on #leftSidebarHomeDefault \.left-sidebar-home__section \{ display: none !important; \}/);
  assert.match(css, /\.gaemi-watchlist-on \.gtv #marketRankingList > \.market-stock-row::after \{ content: none; \}/);
});

test('/broadcast gets no 관심종목 widget and no clickable ☆ (the ☆ stays shape only)', async () => {
  const dom = new JSDOM(readFileSync('frontend/index.html', 'utf8'), { url: 'https://example.test/broadcast', runScripts: 'outside-only' });
  const w = dom.window;
  w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
  const row = w.document.createElement('button');
  row.className = 'market-stock-row';
  row.dataset.stockSymbol = 'NVDA';
  w.document.getElementById('marketRankingList').appendChild(row);
  w.eval(readFileSync('frontend/widgets/watchlist/watchlist.js', 'utf8'));
  if (w.document.readyState === 'loading') await new Promise(resolve => w.addEventListener('DOMContentLoaded', resolve));
  assert.equal(w.document.getElementById('gwlCard'), null);
  assert.equal(w.document.querySelector('[data-watch-star]'), null);
  assert.equal(w.document.documentElement.classList.contains('gaemi-watchlist-on'), false);
  assert.equal(w.GaemiGTPWatchlistWidget, undefined);
  dom.window.close();
});

test('news page (/) first screen has no hashtags: the #sector chips, the #전체 category row and their scripts are gone (민재 2026-12-21)', () => {
  const html = readFileSync('frontend/index.html', 'utf8');
  assert.ok(!html.includes('sector-chips.js'));
  assert.ok(!html.includes('category-chips.js'));
  const css = readFileSync('frontend/shell/center-chat/news-feed.css', 'utf8');
  assert.ok(!css.includes('.gaemi-sector-chip'));
  assert.ok(!css.includes('.gaemi-news-categories'));
  assert.match(html, /news-feed\.css\?v=20261221-latest-gap-v1/);
});

test('news home uses only its current topic heading; /broadcast keeps its original heading', () => {
  for (const [url, news] of [['https://example.test/', true], ['https://example.test/broadcast', false]]) {
    const dom = new JSDOM(readFileSync('frontend/index.html', 'utf8'), { url, runScripts: 'outside-only' });
    const w = dom.window;
    w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
    w.eval(readFileSync('frontend/shell/center-chat/news-feed.js', 'utf8'));
    w.eval(readFileSync('frontend/shell/center-chat/home-topics.js', 'utf8'));
    const heading = w.document.querySelector('#mainHeroView .gaemi-home-heading');
    assert.equal(heading.textContent, news ? '어떤 섹터를 듣고 싶으세요?' : '시장이 움직인 순간');
    assert.equal(w.document.querySelectorAll('.fm-home-typography').length,news ? 1 : 0);
    assert.equal(heading.querySelector('.gaemi-home-kicker'), null);
    dom.window.close();
  }
});

test('news page has no center drop zone; left and right placement cannot change; broadcast keeps drag',()=>{
  const src=readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js','utf8');
  assert.doesNotMatch(src,/window\.enterChatWorkspace/);
  const news=openNewsPageTest('https://example.test/',broadcastLayout),w=news.window;
  assert.equal(w.document.getElementById('mainContent').dataset.widgetDropZone,undefined);
  assert.equal(w.GaemiGTPWidgetDock.move('schedule','center',{preserveWorkspace:true}),false);
  assert.equal(w.GaemiGTPWidgetDock.getPlacement('schedule'),'left');
  assert.equal(w.GaemiGTPWidgetDock.getPlacement('watchlist'),'right');
  news.window.close();
  const broadcast=openNewsPageTest('https://example.test/broadcast',broadcastLayout);
  assert.equal(broadcast.window.document.getElementById('mainContent').dataset.widgetDropZone,'center');
  assert.equal(broadcast.window.GaemiGTPWidgetDock.getPlacement('qqq'),'center');
  broadcast.window.close();
});

test('/broadcast: 주요일정·뉴스·거래대금 start folded on every load (민재 2026-12-19); the news page keeps its own list', () => {
  const dom = openNewsPageTest('https://example.test/broadcast', broadcastLayout);
  const w = dom.window;
  for (const [selector, name] of [['[data-schedule-toggle]', '주요일정'], ['[data-news-toggle]', '뉴스']]) {
    const button = w.document.querySelector('[data-central-widget-id] ' + selector);
    assert.ok(button, name + ' toggle exists');
    assert.equal(button.getAttribute('aria-expanded'), 'false', name + ' starts folded');
    assert.equal(button.getAttribute('aria-label'), name + ' 펼치기');
    assert.equal(w.document.getElementById(button.getAttribute('aria-controls')).hidden, true);
  }
  const src = readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js', 'utf8');
  assert.match(src, /BROADCAST_FOLD_TOGGLES = Object\.freeze\(\{ '\[data-schedule-toggle\]': '주요일정', '\[data-news-toggle\]': '뉴스', '\[data-trading-value-toggle\]': '거래대금' \}\)/);
  assert.match(src, /if \(!onNewsPage\(\)\) foldNewsWidgets\(BROADCAST_FOLD_TOGGLES\)/);
  dom.window.close();
});


test('news page (/) composer uses gaemiGTP에게 물어보세요; /broadcast keeps its previous hint', () => {
  for (const [url, expected] of [['https://example.test/', 'gaemiGTP에게 물어보세요'], ['https://example.test/broadcast', '뉴스를 검색하세요']]) {
    const dom = new JSDOM(readFileSync('frontend/index.html', 'utf8'), { url, runScripts: 'outside-only' });
    const w = dom.window;
    w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
    w.eval(readFileSync('frontend/shell/center-chat/news-feed.js', 'utf8'));
    assert.equal(w.document.getElementById('heroStockInput').placeholder, expected, url);
    assert.equal(w.document.getElementById('bottomStockInput').placeholder, expected, url);
    dom.window.close();
  }
});

test('news homepage centers greeting, anchors composer at bottom and centers mascot', () => {
  const html = readFileSync('frontend/index.html', 'utf8');
  const css = readFileSync('frontend/shell/center-chat/news-feed.css', 'utf8');
  assert.match(css, /\.gaemi-news-page #mainHeroView \.gaemi-home-center \{[^}]*left: 50%;[^}]*bottom: 0;[^}]*transform: translateX\(-50%\);/);
  assert.match(css, /\.gaemi-news-page #mainHeroView \.gaemi-home-heading \{[^}]*top: calc\(50%[^}]*text-align: center;/);
  assert.match(css, /\.gaemi-news-page \.fm-gaemi-mascot \{[^}]*left: 50%;[^}]*transform: translate\(-50%, -90%\);/);
  assert.match(css, /\.gaemi-news-page #mainHeroView \.gaemi-home-search \{[^}]*bottom: max\(16px/);
  assert.match(css, /@media \(max-height: 540px\)/);
  for (const url of ['https://example.test/', 'https://example.test/broadcast']) {
    const dom = new JSDOM(html, { url, runScripts: 'outside-only' });
    const w = dom.window;
    w.eval(readFileSync('frontend/widgets/catalog/catalog.js','utf8'));
    w.eval(readFileSync('frontend/shell/center-chat/news-feed.js','utf8'));
    const news = url.endsWith('/');
    assert.equal(w.document.documentElement.classList.contains('gaemi-news-page'), news);
    w.eval(readFileSync('frontend/shell/center-chat/home-topics.js','utf8'));
    assert.equal(w.document.querySelector('#mainHeroView .gaemi-home-heading').textContent, news ? '어떤 섹터를 듣고 싶으세요?' : '시장이 움직인 순간');
    assert.ok(w.document.querySelector('#mainHeroView .gaemi-home-search #heroStockInput'));
    const homeCaption = w.document.querySelector('#mainHeroView [data-home-news-caption]');
    assert.equal(Boolean(homeCaption),news);
    assert.equal(w.document.querySelector('#mainHeroView .gaemi-home-slogan'),null);
    assert.equal(w.document.querySelector('#mainHeroView .gaemi-home-gtp-lockup'),null);
    if (news) {
      assert.equal(homeCaption.hidden,true);
      assert.deepEqual([...w.document.querySelectorAll('.gaemi-home-toolbar__left button')].map(b=>b.getAttribute('data-home-news-skip')||'play'),['previous','play','next']);
    } else assert.equal(w.document.querySelectorAll('[data-home-news-skip]').length,0);
    assert.match(w.document.querySelector('#mainHeroView .gaemi-home-composer').getAttribute('onsubmit'), /handleHeroSearch/);
    dom.window.close();
  }
});


// Ensure mobile live caption measurements remain unchanged.
test('mobile news home measures the real rank clearance for the mascot and caption',()=>{
  const html=readFileSync('frontend/index.html','utf8');
  const css=readFileSync('frontend/shell/center-chat/news-feed.css','utf8');
  const dom=new JSDOM(html,{url:'https://example.test/',runScripts:'outside-only'});
  const w=dom.window,d=w.document;
  let observerCallback, captionTop=414, captionHeight=70;
  w.matchMedia=q=>({matches:q.includes('orientation: portrait')});
  w.requestAnimationFrame=callback=>{callback(0);return 1;};
  w.ResizeObserver=class {constructor(fn){observerCallback=fn;} observe(){} disconnect(){}};
  const rectangle=(top,bottom)=>({top,bottom,height:bottom-top,left:0,width:360,right:360});
  w.Element.prototype.getBoundingClientRect=function(){
    if(this.matches('.gaemi-home-center'))return rectangle(64,682);
    if(this.matches('.fm-gaemi-mascot'))return rectangle(500,548);
    if(this.matches('.fm-home-caption')&&!this.hidden)return rectangle(captionTop,captionTop+captionHeight);
    return rectangle(0,0);
  };
  w.eval(readFileSync('frontend/widgets/catalog/catalog.js','utf8'));
  w.eval(readFileSync('frontend/shell/center-chat/news-feed.js','utf8'));
  const center=d.querySelector('#mainHeroView .gaemi-home-center');
  const caption=d.querySelector('#mainHeroView .fm-home-caption');
  assert.equal(center.style.getPropertyValue('--gaemi-home-rank-top'),'0px');
  assert.equal(center.style.getPropertyValue('--gaemi-home-rank-bottom'),'204px');
  caption.hidden=false;
  observerCallback([]);
  assert.equal(center.style.getPropertyValue('--gaemi-home-rank-bottom'),'282px');
  captionTop=390;captionHeight=94;
  observerCallback([]);
  assert.equal(center.style.getPropertyValue('--gaemi-home-rank-bottom'),'306px');
  caption.hidden=true;
  observerCallback([]);
  assert.equal(center.style.getPropertyValue('--gaemi-home-rank-bottom'),'204px');
  assert.match(css,/--gaemi-home-mobile-type:clamp\(28px,8vw,42px\)/);
  assert.match(css,/bottom:var\(--gaemi-home-rank-bottom,190px\)/);
  assert.match(css,/font-size:var\(--gaemi-home-mobile-type\)/);
  dom.window.close();
});


test('desktop news home uses measured caption clearance and keeps mobile bounds independent',()=>{
  const html=readFileSync('frontend/index.html','utf8');
  const css=readFileSync('frontend/shell/center-chat/news-feed.css','utf8');
  const dom=new JSDOM(html,{url:'https://example.test/',runScripts:'outside-only'});
  const w=dom.window,d=w.document;
  let observerCallback, captionTop=686, captionHeight=47, mobile=false;
  Object.defineProperty(w,'innerHeight',{value:953});
  w.matchMedia=q=>({matches:mobile?q.includes('orientation: portrait'):q.includes('min-width: 641px')});
  w.requestAnimationFrame=cb=>{cb(0);return 1;};
  w.ResizeObserver=class {constructor(fn){observerCallback=fn;} observe(){} disconnect(){}};
  const rectangle=(top,bottom)=>({top,bottom,height:bottom-top,left:0,width:704,right:704});
  w.Element.prototype.getBoundingClientRect=function(){
    if(this.matches('.gaemi-home-center'))return rectangle(64,953);
    if(this.matches('.fm-gaemi-mascot'))return rectangle(758,810);
    if(this.matches('.fm-home-caption')&&!this.hidden)return rectangle(captionTop,captionTop+captionHeight);
    return rectangle(0,0);
  };
  w.eval(readFileSync('frontend/widgets/catalog/catalog.js','utf8'));
  w.eval(readFileSync('frontend/shell/center-chat/news-feed.js','utf8'));
  const center=d.querySelector('#mainHeroView .gaemi-home-center');
  const caption=d.querySelector('#mainHeroView .fm-home-caption');
  observerCallback([]);
  assert.equal(center.style.getPropertyValue('--gaemi-home-rank-top'),'0px');
  assert.equal(center.style.getPropertyValue('--gaemi-home-rank-bottom'),'217px');
  assert.equal(center.style.getPropertyValue('--gaemi-home-rank-space'),'672px');
  assert.ok(Math.abs(parseFloat(center.style.getPropertyValue('--gaemi-home-desktop-rank-base'))-59.086)<.01);
  caption.hidden=false;observerCallback([]);
  assert.equal(center.style.getPropertyValue('--gaemi-home-rank-bottom'),'281px');
  assert.equal(center.style.getPropertyValue('--gaemi-home-rank-space'),'608px');
  captionTop=662;captionHeight=71;observerCallback([]);
  assert.equal(center.style.getPropertyValue('--gaemi-home-rank-bottom'),'305px');
  assert.equal(center.style.getPropertyValue('--gaemi-home-rank-space'),'584px');
  caption.hidden=true;observerCallback([]);
  assert.equal(center.style.getPropertyValue('--gaemi-home-rank-bottom'),'217px');
  mobile=true;observerCallback([]);
  assert.equal(center.style.getPropertyValue('--gaemi-home-rank-bottom'),'217px');
  assert.match(css, /@media\(min-width:641px\) and \(min-height:541px\) \{/);
  assert.match(css, /justify-content:safe flex-end; gap:14px; padding:0 4px 5px/);
  assert.match(css, /--gaemi-home-desktop-rank-type/);
  assert.match(css, /font-size:var\(--gaemi-home-mobile-type\)/);
  dom.window.close();
});

test('news home has no latest-article rows; broadcast prompts and existing news entry remain', () => {
  const html = readFileSync('frontend/index.html', 'utf8');
  const css = readFileSync('frontend/shell/center-chat/news-feed.css', 'utf8');
  assert.doesNotMatch(html, /<script[^>]+latest-news\.js/);
  assert.match(css, /\.gaemi-news-page \.gaemi-home-prompts \{ display: none !important; \}/);
  assert.doesNotMatch(css, /\.gaemi-home-prompts\.is-latest-news/);
  for (const url of ['https://example.test/', 'https://example.test/broadcast']) {
    const dom = new JSDOM(html, { url, runScripts: 'outside-only' });
    const w = dom.window;
    w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
    w.eval(readFileSync('frontend/shell/center-chat/news-feed.js', 'utf8'));
    assert.equal(w.document.querySelectorAll('.gaemi-latest-news').length, 0);
    assert.ok(w.document.getElementById('heroStockInput'));
    if (url.endsWith('/broadcast')) {
      assert.deepEqual([...w.document.querySelectorAll('#mainHeroView .gaemi-home-prompts button')].map(b=>b.textContent), ['오늘 미국 강세 업종 뭐야?', '전일 대비 거래량 폭증한 미국 종목 알려줘', '52주 신고가 신저가 종목 알려줘']);
    }
    dom.window.close();
  }
});


test('broadcast drops into a populated sidebar insert next to the visible card, not below the list', () => {
  for (const side of ['left','right']) {
    const dom = openNewsPageTest('https://example.test/broadcast', {
      [NEWS_PAGE_STATE_KEY]: JSON.stringify(['news-feed', 'schedule', 'dollar-index']),
      [NEWS_PAGE_PLACEMENT_KEY]: JSON.stringify({ 'news-feed': 'center', schedule: side, 'dollar-index': side }),
      gaemiGTP_trading_value_widget_added_v1: 'true'
    });
    const w = dom.window, d = w.document;
    const source = d.querySelector('[data-widget-drag-handle="news-feed"]');
    const destination = d.querySelector('[data-central-widget-id="schedule"]');
    const slot = destination.parentElement;
    assert.equal(slot.dataset.portableWidgetSlot, side);
    const x = side === 'left' ? 50 : 950;
    d.elementFromPoint = () => destination.querySelector('.gsc-head__title');
    dispatchPointer(w, source, 'pointerdown', 475, 90);
    dispatchPointer(w, d, 'pointermove', x, 100);
    assert.ok(d.querySelector('[data-widget-drop-zone="' + side + '"].is-widget-drop-target'));
    dispatchPointer(w, d, 'pointerup', x, 100);
    assert.deepEqual(Array.from(slot.children, n => n.dataset.centralWidgetId), ['news-feed','schedule','dollar-index']);
    assert.equal(d.querySelector('[data-central-widget-id="news-feed"]').parentElement, slot);
    assert.ok(!d.body.classList.contains('gaemi-widget-dragging'));
    dom.window.close();
  }
});


test('broadcast release with a transient missing hit only uses the last visible highlighted panel within its bounds', () => {
  for (const releaseX of [900, 892]) {
    const dom = openNewsPageTest('https://example.test/broadcast', {
      [NEWS_PAGE_STATE_KEY]: JSON.stringify(['news-feed', 'schedule']),
      [NEWS_PAGE_PLACEMENT_KEY]: JSON.stringify({ 'news-feed': 'center', schedule: 'right' }),
      gaemiGTP_trading_value_widget_added_v1: 'true'
    });
    const w = dom.window, d = w.document;
    const source = d.querySelector('[data-widget-drag-handle="news-feed"]');
    const panel = d.getElementById('rightPanel');
    panel.getBoundingClientRect = () => ({ left: 896, top: 0, right: 1200, bottom: 700 });
    const schedule = d.querySelector('[data-central-widget-id="schedule"]');
    const captures = [];
    d.documentElement.setPointerCapture = pointerId => { captures.push(pointerId); };
    d.elementFromPoint = () => schedule;
    dispatchPointer(w, source, 'pointerdown', 475, 90);
    assert.equal(captures.length, 0, 'clicking alone does not capture the mouse');
    dispatchPointer(w, d, 'pointermove', 900, 100);
    assert.equal(captures.length, 1, 'desktop drag captures the mouse before release');
    assert.ok(panel.classList.contains('is-widget-drop-target'));
    d.elementFromPoint = () => null;
    dispatchPointer(w, d, 'pointerup', releaseX, 100);
    const card = d.querySelector('[data-central-widget-id="news-feed"]');
    assert.equal(card.parentElement, releaseX === 900
      ? d.querySelector('[data-portable-widget-slot="right"]') : d.getElementById('centralWidgetDockBody'));
    if (releaseX === 900) assert.equal(card.nextElementSibling, schedule);
    assert.equal(panel.classList.contains('is-widget-drop-target'), false);
    dom.window.close();
  }
});


test('broadcast drag release can place a widget in each of the three areas when the last native hit is unavailable', () => {
  for (const side of ['left','center','right']) {
    const positions = { 'news-feed': side === 'left' ? 'right' : 'left', schedule: side };
    const dom = openNewsPageTest('https://example.test/broadcast', {
      [NEWS_PAGE_STATE_KEY]: JSON.stringify(['news-feed', 'schedule']),
      [NEWS_PAGE_PLACEMENT_KEY]: JSON.stringify(positions),
      gaemiGTP_trading_value_widget_added_v1: 'true'
    });
    const w = dom.window, d = w.document;
    const main = d.getElementById('mainContent');
    main.classList.add('is-news-view');
    const x = {left:120, center:520, right:900}[side];
    const destination = d.querySelector('[data-central-widget-id="schedule"]');
    const target = destination.parentElement;
    const zone = d.querySelector('[data-widget-drop-zone="' + side + '"]');
    const rect = () => ({left:x-50, right:x+60, top:80, bottom:180, width:110, height:100});
    zone.getBoundingClientRect = rect;
    target.getBoundingClientRect = rect;
    destination.getBoundingClientRect = rect;
    const source = d.querySelector('[data-widget-drag-handle="news-feed"]');
    d.elementFromPoint = () => destination;
    dispatchPointer(w, source, 'pointerdown', x + 95, 100);
    dispatchPointer(w, d, 'pointermove', x, 105);
    assert.ok(zone.classList.contains('is-widget-drop-target'));
    d.elementFromPoint = () => null;
    dispatchPointer(w, d, 'pointerup', x, 105);
    assert.equal(d.querySelector('[data-central-widget-id="news-feed"]').parentElement, target);
    assert.equal(d.querySelector('[data-central-widget-id="news-feed"]').nextElementSibling, destination);
    assert.ok(main.classList.contains('is-news-view'));
    dom.window.close();
  }
});


test('broadcast center market layout uses two, three, and four columns as it widens without touching saved placement', () => {
  const css = readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css', 'utf8');
  const layout = css.slice(css.indexOf('/* Desktop broadcast: preserve the two-column layout'));
  const widths = Array.from(layout.matchAll(/@container central-dock \(min-width: (\d+)px\) \{\s*:root\[data-broadcast-market-layout\][^{}]+\{\s*grid-template-columns: repeat\((\d+),/g),
    m => [Number(m[1]), Number(m[2])]);
  const columns = width => widths.filter(([min]) => width >= min).at(-1)?.[1];
  assert.deepEqual([columns(920), columns(1406), columns(1896)], [2, 3, 4]);
  assert.ok(layout.includes(':has(> .central-widget-card--industry)'), 'only the market cards plus industry scene changes');
  assert.ok(!layout.includes('grid-column: 1 / -1'), 'industry and other full-width spans stay in their existing rules');
  const index = readFileSync('frontend/index.html', 'utf8');
  assert.match(index, /GaemiGTPPageMode === 'broadcast'\) document.documentElement.setAttribute\('data-broadcast-market-layout'/);
});


test('the Nasdaq futures card remains two rows high at all adaptive broadcast widths', () => {
  const css = readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css', 'utf8');
  const adaptive = css.slice(css.indexOf('/* Desktop broadcast: preserve the two-column layout'));
  const narrow = adaptive.slice(0, adaptive.indexOf('@container central-dock (min-width: 1180px)'));
  const wide = adaptive.slice(narrow.length);
  assert.match(narrow, /> \.central-widget-card--tv-nasdaq-cfd \{\s*grid-row: span 2 !important;\s*height: 180px;\s*min-height: 180px;\s*grid-column: auto !important;/);
  assert.match(wide, /> \.central-widget-card--tv-nasdaq-cfd \{\s*grid-column: auto !important;\s*\}/);
  assert.doesNotMatch(wide, /height: 86px|\.gtp-perp-widget--large/);
});


test('broadcast shell hides only the panel seam and header line paint', () => {
  const css = readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css', 'utf8');
  const rules = css.slice(css.indexOf('/* Broadcast shell: hide the line paint'),css.indexOf('/* The two replacement index cards'));
  assert.match(rules, /:root\[data-broadcast-market-layout\][^{}]+\{\s*border-right-color: transparent !important;/);
  assert.match(rules, /#rightPanelResizer::after \{\s*background-color: transparent !important;/);
  assert.match(rules, /\.right-panel-header\) \{\s*border-bottom-color: transparent !important;/);
  assert.doesNotMatch(rules, /display:|pointer-events:|grid-|border-width:|\bwidth:|industry-map/);
});


test('cold domestic broadcast owns a nonzero board height without a rendered US map',()=>{
  const html='<main id="mainContent" class="is-news-view"><div id="centralWidgetDockBody"><article data-central-widget-id="industry"><div data-industry-widget-target class="industry-sector-domestic"><div id="marketIndustryMap" aria-hidden="true"></div></div></article></div></main>';
  const dom=new JSDOM(html,{url:'https://example.test/broadcast',runScripts:'outside-only',pretendToBeVisual:true});
  const w=dom.window,d=w.document,host=d.querySelector('[data-industry-widget-target]'),map=d.querySelector('#marketIndustryMap'),pane=d.getElementById('mainContent');
  w.GaemiGTPPageMode='broadcast';
  Object.defineProperty(w,'innerWidth',{value:1280});
  Object.defineProperty(w,'innerHeight',{value:720});
  Object.defineProperty(host,'clientWidth',{value:1000});
  Object.defineProperty(map,'clientWidth',{value:0});
  host.getBoundingClientRect=()=>({top:100,bottom:132});
  pane.getBoundingClientRect=()=>({top:0,bottom:720});
  map.getBoundingClientRect=()=>({top:0,bottom:0,height:0});
  const js=readFileSync('frontend/shell/left-market-sidebar/market-sidebar.js','utf8');
  const geometry=js.slice(js.indexOf('    const broadcastTreemapPane ='),js.indexOf('    const treemapSizeKey ='));
  const fit=w.eval('(()=>{let requestedIndustryHeight=0;const TREEMAP_MIN_WIDTH=900,TREEMAP_ASPECT=.6;'+geometry+';return (map,manual)=>{requestedIndustryHeight=manual;syncDomesticIndustryHeight(map);};})()');
  fit(map,0);
  assert.equal(host.style.getPropertyValue('--industry-kr-board-height'),'588px');
  fit(map,420);
  assert.equal(host.style.getPropertyValue('--industry-kr-board-height'),'420px','existing height grip preference is retained');
  assert.equal(pane.classList.contains('gaemi-industry-windowed-fill'),true);
  const css=readFileSync('frontend/widgets/industry/industry-widget.css','utf8');
  assert.match(css,/height:calc\(32px \+ var\(--industry-kr-board-height,/);
  assert.match(css,/\.industry-sector-domestic > #marketIndustryMap \{display:none!important/);
  dom.window.close();
});

test('industry height grip matches visible drag distance in combined and separate US boards',()=>{
  const dom=new JSDOM('<div data-industry-widget-target="center"><div id="marketIndustryMap"></div></div>',{url:'https://example.test/broadcast',runScripts:'outside-only'});
  const w=dom.window,d=w.document;w.GaemiGTPPageMode='broadcast';
  const heights=[];w.GaemiGTPMarketSidebar={syncIndustryLayout(){},setBroadcastIndustryHeight(h){heights.push(h);}};
  w.eval(readFileSync('frontend/widgets/industry/industry-widget.js','utf8'));w.GaemiGTPIndustryWidget.mount();
  const host=d.querySelector('[data-industry-widget-target]'),map=d.querySelector('#marketIndustryMap'),grip=d.querySelector('[data-industry-height-handle]');
  map.getBoundingClientRect=()=>({height:600});
  host.classList.add('industry-sector-us-board');
  dispatchPointer(w,grip,'pointerdown',0,900);dispatchPointer(w,grip,'pointerup',0,750);
  assert.equal(heights.at(-1),500);
  grip.dispatchEvent(new w.KeyboardEvent('keydown',{key:'ArrowDown'}));assert.equal(heights.at(-1),616);
  host.classList.add('industry-sector-us-board-separate');
  dispatchPointer(w,grip,'pointerdown',0,900);dispatchPointer(w,grip,'pointerup',0,750);
  assert.equal(heights.at(-1),450);
  grip.dispatchEvent(new w.KeyboardEvent('keydown',{key:'ArrowDown'}));assert.equal(heights.at(-1),624);
  dom.window.close();
});

test('domestic and US stock-only dropdown preserves original map and fold lifecycle',async()=>{
 const dom=new JSDOM('<div id="marketIndustryWidgetSlot"><div id="marketIndustryMap"><span id="usOriginal">반도체</span></div></div><div data-industry-widget-target="center"></div>',{url:'https://example.test/broadcast',runScripts:'outside-only',pretendToBeVisual:true});
 const w=dom.window,d=w.document;w.GaemiGTPPageMode='broadcast';w.GaemiGTPMarketSidebar={syncIndustryLayout(){}};w.HTMLElement.prototype.getClientRects=()=>[{}];w.HTMLCanvasElement.prototype.getContext=()=>null;
 w.matchMedia=()=>({matches:true});
 w.eval(readFileSync('frontend/widgets/industry/kr-broadcast-dashboard.js','utf8'));
 const data={ok:true,market:'kr',source:'kis:intstock-multprice:UN',fixed_quotes_mode:'live',fixed_quotes_as_of:'2026-12-30T10:00:00+09:00',fixed_quotes:Object.fromEntries(w.GaemiGTPKrBroadcastDashboard.groups.flatMap(g=>g[3].map(x=>[x[0],{price:1000,change_pct:1}])))};
 const calls=[];w.fetch=async url=>{calls.push(url);return {ok:true,json:async()=>data}};
 w.eval(readFileSync('frontend/widgets/industry/industry-widget.js','utf8'));w.GaemiGTPIndustryWidget.mount();
 const t=d.querySelector('[data-industry-widget-target]'),map=d.getElementById('marketIndustryMap'),old=d.getElementById('usOriginal');
 assert.equal(t.querySelector('[data-sector-market="us"]').getAttribute('aria-pressed'),'true');
 assert.equal(t.querySelector('[data-sector-market="kr"]'),null);assert.equal(t.querySelector('[data-sector-market="us-board"]'),null);
 t.querySelector('[data-sector-market="kr-stocks"]').click();await new Promise(r=>setTimeout(r,20));
 assert.deepEqual(calls,['/market/us-industries?view=kr-etf-ranks&part=stocks']);
 assert.equal(t.querySelectorAll('.krbd-stock-grid .krbd-tile').length,30);
 assert.equal(t.querySelectorAll('.krbd-markets,.krbd-side').length,0);
 assert.equal(map.inert,true);assert.equal(old.parentElement,map);
 const fold=t.querySelector('[data-sector-fold]');fold.click();assert.equal(t.querySelector('.kr-sector-panel').hidden,true);
 fold.click();await new Promise(r=>setTimeout(r,20));assert.equal(t.querySelector('.kr-sector-panel').hidden,false);
 t.querySelector('[data-sector-market="us"]').click();assert.equal(map.inert,false);assert.equal(old.parentElement,map);
 let closed;w.GaemiGTPWidgetDock={remove(id){closed=id}};t.querySelector('[data-sector-close]').click();assert.equal(closed,'industry');
 dom.window.close();
});


test('KR stock-only map retains verified quotes on error and recovers without a visible delay banner',async()=>{
 const dom=new JSDOM('<div id="marketIndustryWidgetSlot"><div id="marketIndustryMap"></div></div><div data-industry-widget-target="center"></div>',{url:'https://example.test/broadcast',runScripts:'outside-only',pretendToBeVisual:true});
 const w=dom.window,d=w.document;w.GaemiGTPPageMode='broadcast';w.GaemiGTPMarketSidebar={syncIndustryLayout(){}};w.HTMLElement.prototype.getClientRects=()=>[{}];
 w.localStorage.setItem('gaemiGTP_broadcast_sector_market_v1','kr');
 const data={ok:true,market:'kr',source:'kis:intstock-multprice:UN',fixed_quotes_as_of:'2026-12-24T15:30:00+09:00',fixed_quotes_mode:'close',fixed_quotes:{'005930':{change_pct:1}}};
 w.GaemiGTPKrBroadcastDashboard={readyStocks:()=>true,stop(){},paint(grid){grid.textContent='삼성전자'}};
 let fail=false,stale=true;w.fetch=async()=>{if(fail)throw Error('temporary');return {ok:true,json:async()=>({...data,dashboard_stale:stale})}};
 w.eval(readFileSync('frontend/widgets/industry/industry-widget.js','utf8'));w.GaemiGTPIndustryWidget.mount();await new Promise(r=>setTimeout(r,20));
 const panel=d.querySelector('.kr-sector-panel'),status=d.querySelector('[data-kr-sector-status]'),grid=d.querySelector('[data-kr-sector-grid]'),fold=d.querySelector('[data-sector-fold]');
 const check=()=>{assert.equal(status.hidden,true);assert.equal(status.textContent,'');assert.match(grid.textContent,/삼성전자/);assert.equal(panel.hasAttribute('data-quote-stale'),true);assert.match(panel.title,/2026-12-24T15:30:00/);};
 check();fail=true;fold.click();fold.click();await new Promise(r=>setTimeout(r,20));check();
 fail=false;stale=false;fold.click();fold.click();await new Promise(r=>setTimeout(r,20));
 assert.equal(status.hidden,true);assert.equal(panel.hasAttribute('data-quote-stale'),false);assert.match(grid.textContent,/삼성전자/);
 dom.window.close();
});


test('stock-only board refuses a rank-only response instead of resurrecting the full layout',async()=>{
 const dom=new JSDOM('<div id="marketIndustryWidgetSlot"><div id="marketIndustryMap"></div></div><div data-industry-widget-target="center"></div>',{url:'https://example.test/broadcast',runScripts:'outside-only',pretendToBeVisual:true});
 const w=dom.window,d=w.document;w.GaemiGTPPageMode='broadcast';w.GaemiGTPMarketSidebar={syncIndustryLayout(){}};w.localStorage.setItem('gaemiGTP_broadcast_sector_market_v1','kr');w.GaemiGTPKrBroadcastDashboard={readyStocks:()=>false,stop(){}};
 w.fetch=async()=>({ok:true,json:async()=>({ok:true,market:'kr',source:'kis:etf-multprice+component-stock-price',items:[]})});
 w.eval(readFileSync('frontend/widgets/industry/industry-widget.js','utf8'));w.GaemiGTPIndustryWidget.mount();await new Promise(r=>setTimeout(r,20));
 assert.equal(d.querySelector('[data-kr-sector-status]').hidden,false);assert.equal(d.querySelectorAll('.kr-sector-group,.krbd-side,.krbd-markets').length,0);
 dom.window.close();
});


test('broadcast industry map returns from left to the visible center blank area, even after left maximize', () => {
  for (const {maximized, populated, missingHit} of [
    {maximized:false,populated:false,missingHit:false},
    {maximized:false,populated:true,missingHit:false},
    {maximized:false,populated:true,missingHit:true},
    {maximized:true,populated:false,missingHit:false},
    {maximized:true,populated:false,missingHit:true}
  ]) {
    const ids = populated ? ['industry','schedule'] : ['industry'];
    const dom = openNewsPageTest('https://example.test/broadcast', {
      [BROADCAST_STATE_KEY]: JSON.stringify(ids),
      [NEWS_PAGE_PLACEMENT_KEY]: JSON.stringify({industry:'left', ...(populated ? {schedule:'center'} : {})}),
      gaemiGTP_trading_value_widget_added_v1:'true'
    });
    const w=dom.window,d=w.document, dock=w.GaemiGTPWidgetDock;
    w.GaemiGTPPageMode='broadcast';
    Object.defineProperty(w,'innerWidth',{value:1920});
    const main=d.getElementById('mainContent'), grid=d.getElementById('centralWidgetDockBody');
    const card=d.querySelector('[data-central-widget-id="industry"]');
    const target=card.querySelector('[data-industry-widget-target]');
    const map=d.createElement('div');map.id='marketIndustryMap';target.append(map);
    w.eval(readFileSync('frontend/widgets/industry/industry-widget.js','utf8'));
    w.GaemiGTPIndustryWidget.mount();
    const grip=target.querySelector('[data-widget-drag-handle="industry"]');
    assert.ok(grip);
    assert.equal(grip.querySelector('.industry-sector-drag-title')?.textContent,'');
    const previous=card.parentElement;
    d.body.classList.add('left-home-open','right-panel-open');
    if(maximized)d.body.classList.add('left-home-maximized');
    w.eval(readFileSync('frontend/shell/left-sidebar-home/left-sidebar-home.js','utf8'));
    const blank=d.createElement('div');main.append(blank);
    main.getBoundingClientRect=()=>({left:400,right:1450,top:10,bottom:1000,width:1050,height:990});
    grid.getBoundingClientRect=()=>({left:400,right:1450,top:10,bottom:populated?200:10,width:1050,height:populated?190:0});
    d.elementFromPoint=()=>d.body.classList.contains('left-home-maximized')?previous:blank;
    dispatchPointer(w,grip,'pointerdown',50,25);
    assert.equal(d.body.classList.contains('left-home-maximized'),maximized);
    dispatchPointer(w,d,'pointermove',800,500);
    assert.equal(d.body.classList.contains('left-home-maximized'),false);
    assert.ok(main.classList.contains('is-widget-drop-target'));
    if(missingHit)d.elementFromPoint=()=>null;
    dispatchPointer(w,d,'pointerup',800,500);
    assert.equal(card.parentElement,grid);
    assert.equal(dock.getPlacement('industry'),'center');
    assert.equal(target.querySelector('#marketIndustryMap'),map);
    assert.equal(JSON.parse(w.localStorage.getItem(NEWS_PAGE_PLACEMENT_KEY)).industry,'center');
    assert.ok(d.body.classList.contains('right-panel-open'));
    dom.window.close();
  }
});

test('fixed domestic dashboard has eleven stable groups, eight market tiles, one X and signed outer ranks', async () => {
  const dom=new JSDOM('<div id="grid"></div>',{url:'https://example.test/broadcast',runScripts:'outside-only'});
  const w=dom.window, d=w.document;
  w.HTMLCanvasElement.prototype.getContext=()=>({
    font:'700 20px sans-serif',
    measureText(text){const size=Number(this.font.match(/(\d+)px/)?.[1]||20);return {width:[...text].reduce((n,ch)=>n+(/[\u3131-\ud79d]/.test(ch)?size:size*.6),0)};}
  });
  Object.defineProperties(w.HTMLElement.prototype,{clientWidth:{get(){return 205;}},clientHeight:{get(){return this.classList.contains('krbd-side-head')?40:this.classList.contains('krbd-tile')&&this.closest('.krbd-side')?86:160;}}});
  w.fetch=async()=>({ok:false});
  w.matchMedia=()=>({matches:true});
  w.eval(readFileSync('frontend/widgets/industry/kr-broadcast-dashboard.js','utf8'));
  const dash=w.GaemiGTPKrBroadcastDashboard, root=d.getElementById('grid');
  const row=(rank,pct)=>({rank,name:'업종'+rank,code:String(rank),market_name:'코스피',change_pct:pct,
    stocks:[{symbol:'005930',name:'삼성전자',change_pct:pct}]});
  const data={items:[row(1,4),row(2,3),row(3,2),row(44,-3)],weak_items:[row(44,-3),row(43,-2),row(42,-1)],
    benchmarks:[{id:'kospi',price:4000,change_pct:1},{id:'kosdaq',price:900,change_pct:-1}],
    fixed_quotes:{'005930':{price:100000,change_pct:2},'000660':{price:500000,change_pct:-2}}};
  assert.equal(dash.ready(data),true);
  assert.equal(dash.ready({...data,weak_items:[]}),false);
  dash.paint(root,data);
  assert.equal(root.dataset.layout,'broadcast-dashboard');
  assert.equal(root.querySelectorAll('.krbd-group').length,11);
  assert.equal(root.classList.contains('krbd-compact'),true);
  assert.ok([...root.querySelectorAll('.krbd-group-head')].some(h=>h.textContent==='AI·소프트웨어'&&h.title==='AI·소프트웨어'));
  const boardCss=readFileSync('frontend/widgets/industry/industry-widget.css','utf8');
  assert.doesNotMatch(boardCss,/\.kr-sector-grid\[data-layout="broadcast-dashboard"\]\{min-width:900px/);
  assert.equal(root.querySelectorAll('.krbd-markets .krbd-tile').length,9);
  assert.ok(root.querySelector('.krbd-markets [data-quote-id="copper"]'));assert.equal(root.querySelector('.krbd-market-placeholder'),null);
  assert.equal(root.querySelector('.krbd-markets [data-quote-id="us-10y"]'),null);
  assert.equal(root.querySelectorAll('.krbd-side-group').length,6);
  assert.ok(parseFloat(root.querySelector('.krbd-side-head').style.fontSize)>23,'side heading uses available cell height');
  assert.deepEqual([...root.querySelectorAll('.krbd-side-head')].map(x=>x.textContent),['업종1 +4.00%','업종2 +3.00%','업종3 +2.00%','업종44 -3.00%','업종43 -2.00%','업종42 -1.00%']);
  assert.equal(root.querySelector('[data-quote-id="sox"] .krbd-name').textContent,'반도체');
  for(const market of root.querySelectorAll('.krbd-markets .krbd-tile')){
    const price=parseFloat(market.querySelector('.krbd-price').style.fontSize);
    const rate=parseFloat(market.querySelector('.krbd-rate').style.fontSize);
    assert.ok(rate>price*1.8);
  }
  assert.equal(root.querySelectorAll('.krbd-stock-grid .krbd-tile').length,30);
  for(const tile of root.querySelectorAll('.krbd-side .krbd-tile,.krbd-stock-grid .krbd-tile')){
    assert.equal(tile.querySelector('.krbd-name').style.fontSize,tile.querySelector('.krbd-rate').style.fontSize,'name and return have exactly the same size');
  }
  const leader=root.querySelector('.krbd-side [data-rank-key]');
  assert.ok(parseFloat(leader.querySelector('.krbd-rate').style.fontSize)>=24,'first ranked return uses available tile space');
  const sequence=()=>[...root.querySelectorAll('.krbd-stock-grid [data-quote-id]')].map(x=>x.dataset.quoteId);
  const before=sequence();
  assert.equal(root.querySelector('[data-quote-id="005930"] .krbd-rate').textContent,'+2.00%');
  assert.equal(root.querySelector('[data-quote-id="000660"] .krbd-rate').textContent,'-2.00%');
  assert.equal(root.querySelector('[data-quote-id="064400"] .krbd-rate').textContent,'—');
  const retained=root.querySelector('[data-quote-id="005930"]'), retainedSide=root.querySelector('.krbd-side-head');
  data.fixed_quotes['005930'].change_pct=-3;
  assert.equal(dash.updateFixedQuotes(root,data),true);
  assert.equal(root.querySelector('[data-quote-id="005930"]'),retained);
  assert.equal(root.querySelector('.krbd-side-head'),retainedSide);
  assert.deepEqual(sequence(),before);
  assert.equal(root.querySelector('[data-quote-id="005930"] .krbd-rate').textContent,'-3.00%');
  // The new idle motion is on text only, sequentially down the two sides.
  const animated=[];let rollTick,cleared=false;
  Object.defineProperty(d,'hidden',{configurable:true,value:false});
  w.matchMedia=()=>({matches:false});
  w.setInterval=(fn,ms)=>{assert.equal(ms,5000);rollTick=fn;return 99;};
  w.clearInterval=id=>{if(id===99)cleared=true;};
  w.HTMLElement.prototype.animate=function(frames,options){animated.push({target:this,frames,options})};
  dash.paint(root,data);
  assert.ok(rollTick);
  const unchanged=[...root.querySelectorAll('.krbd-side')].map(side=>side.textContent);
  rollTick();
  assert.equal(animated.length,6,'one entire rank group per side including header/name/rate');
  assert.ok(animated.every(x=>x.target.closest('.krbd-side')&&x.target.closest('.krbd-side-group')===x.target.closest('.krbd-side').firstElementChild));
  assert.equal(animated.filter(x=>x.target.classList.contains('krbd-side-heading-text')).length,2);
  animated.length=0;rollTick();
  assert.equal(animated.length,6);
  assert.ok(animated.every(x=>x.target.closest('.krbd-side-group')===x.target.closest('.krbd-side').children[1]));
  assert.deepEqual([...root.querySelectorAll('.krbd-side')].map(side=>side.textContent),unchanged);
  assert.ok(animated.every(x=>x.frames.every(f=>!('backgroundColor' in f))));
  dash.stop();assert.equal(cleared,true);
  assert.equal(root.querySelectorAll('.krbd-stock-grid .krbd-rate-float').length,2,'only valid central rates float');
  assert.equal(root.querySelectorAll('.krbd-side .krbd-rate-float').length,0,'side rates use group roll only');
  assert.ok([...root.querySelectorAll('.krbd-stock-grid .krbd-rate-float')].every(rate=>rate.parentElement.style.getPropertyValue('--krbd-float-delay')!==''),'both central labels inherit the exact same phase');
  assert.match(boardCss,/\.krbd-stock-grid \.krbd-tile:has\(>\.krbd-rate-float\)>\.krbd-name/);
  assert.match(boardCss,/\bkrbd-center-rate-float\b/);
  assert.match(boardCss,/prefers-reduced-motion:reduce/);
  await new Promise(resolve=>setTimeout(resolve,0));
  dom.window.close();
});


test('saved domestic board bootstraps on cold reload before layout is measurable',async()=>{
  const dom=new JSDOM('<div id="marketIndustryWidgetSlot"><div id="marketIndustryMap"></div></div><div data-industry-widget-target="center"></div>',{url:'https://example.test/broadcast',runScripts:'outside-only',pretendToBeVisual:true});
  const w=dom.window,d=w.document;
  w.GaemiGTPPageMode='broadcast';w.GaemiGTPMarketSidebar={syncIndustryLayout(){}};
  w.HTMLElement.prototype.getClientRects=()=>[];
  w.localStorage.setItem('gaemiGTP_broadcast_sector_market_v1','kr');
  let requests=0,painted=0;
  w.GaemiGTPKrBroadcastDashboard={readyStocks:data=>!!data,stop(){},paint(){painted++},prefetch(){},updateFixedQuotes(){return false}};
  w.fetch=async()=>{requests++;return {ok:true,json:async()=>({ok:true,market:'kr',source:'kis:intstock-multprice:UN',fixed_quotes_as_of:'2026-12-28T09:10:00+09:00',fixed_quotes_mode:'live',items:[{rank:1,name:'반도체',market_name:'코스피',change_pct:2,stocks:[{name:'삼성전자',change_pct:1}]}]})}};
  try{
    w.eval(readFileSync('frontend/widgets/industry/industry-widget.js','utf8'));
    w.GaemiGTPIndustryWidget.mount();
    await new Promise(r=>setTimeout(r,20));
    assert.equal(requests,1,'saved domestic selection requests data without a tab switch');
    assert.equal(painted,1,'verified first response paints without layout measurements');
    assert.equal(d.querySelector('.kr-sector-panel').hidden,false);
  }finally{dom.window.close();}
});

test('KR stock refresh uses 30 seconds and never requests full board or market feeds',async()=>{
  const dom=new JSDOM('<div id="marketIndustryWidgetSlot"><div id="marketIndustryMap"></div></div><div data-industry-widget-target="center"></div>',{url:'https://example.test/broadcast',runScripts:'outside-only',pretendToBeVisual:true});
  const w=dom.window,d=w.document;
  w.GaemiGTPPageMode='broadcast';w.GaemiGTPMarketSidebar={syncIndustryLayout(){}};
  w.HTMLElement.prototype.getClientRects=()=>[{}];
  w.localStorage.setItem('gaemiGTP_broadcast_sector_market_v1','kr');
  let now=100000,painted=0,prefetched=0,partial=0,requests=0,mode='live';
  w.Date.now=()=>now;
  const timers=[];
  w.setInterval=(fn,ms)=>{timers.push({fn,ms});return timers.length};
  w.GaemiGTPKrBroadcastDashboard={readyStocks:data=>!!data,stop(){},paint(){painted++},prefetch(){prefetched++},updateFixedQuotes(){partial++;return painted>0}};
  w.fetch=async()=>{requests++;return {ok:true,json:async()=>({ok:true,market:'kr',source:'kis:intstock-multprice:UN',fixed_quotes_as_of:'2026-12-28T09:10:00+09:00',fixed_quotes_mode:mode,items:[{rank:1,name:'반도체',market_name:'코스피',change_pct:2,stocks:[{name:'삼성전자',change_pct:1}]}]})}};
  try{
    w.eval(readFileSync('frontend/widgets/industry/industry-widget.js','utf8'));
    w.GaemiGTPIndustryWidget.mount();
    await new Promise(r=>setTimeout(r,20));
    const tick=timers.find(t=>t.ms===30000);
    assert.ok(tick,'stock refresh timer is thirty seconds');
    const before={painted,prefetched,requests};
    now+=30000;await tick.fn();
    assert.equal(partial,2);
    assert.equal(requests,before.requests+1);
    assert.equal(painted,before.painted);assert.equal(prefetched,before.prefetched);
    now+=30000;await tick.fn();
    assert.equal(painted,before.painted);assert.equal(prefetched,0);
    mode='close';now+=30000;await tick.fn();
    const after=requests;now+=30000;await tick.fn();assert.equal(requests,after,'closed stocks skip fast polling');
  }finally{dom.window.close();}
});

test('domestic market feeds paint independently and retain verified values across refresh failure', async () => {
  const dom=new JSDOM('<div id="grid"></div>',{url:'https://example.test/broadcast',runScripts:'outside-only',pretendToBeVisual:true});
  const w=dom.window,d=w.document,root=d.getElementById('grid');
  w.matchMedia=()=>({matches:true});
  w.HTMLCanvasElement.prototype.getContext=()=>null;
  let now=Date.now();w.Date.now=()=>now;
  let resolveSlow, rejectFx=false, fxCalls=0;
  const marketUrls=[];
  const slow=new Promise(resolve=>{resolveSlow=resolve});
  const quote=(mid,dayDiffPercent)=>({mid,dayDiffPercent,marketState:'closed',stale:true,timestamp:new Date(now-120000).toISOString()});
  w.fetch=async url=>{
    marketUrls.push(url);
    if(url.includes('biquote.io')) {
      if(url.includes('USDKRW')){
        fxCalls++;
        assert.ok(url.includes('XAUUSDT')&&url.includes('COPPERUSDT'));
        assert.ok(!url.includes('USOIL')&&!url.includes('CLUSDT'),'FX and metal quotes use existing shared batch');
        if(rejectFx)return {ok:false};
        return {ok:true,json:async()=>({USDKRW:quote(1333.55,-.31),XAUUSDT:quote(3636.67,.84),COPPERUSDT:quote(6.009,-.431)})};
      }
      assert.ok(url.includes('CLUSDT'));
      return {ok:true,json:async()=>({CLUSDT:quote(91.115,12.758)})};
    }
    if(url.includes('indicator=sox'))return slow;
    return {ok:false};
  };
  w.eval(readFileSync('frontend/widgets/market-quotes/market-quotes-widget.js','utf8'));
  w.eval(readFileSync('frontend/widgets/market-indicators/market-indicators-widget.js','utf8'));
  w.eval(readFileSync('frontend/widgets/industry/kr-broadcast-dashboard.js','utf8'));
  const dash=w.GaemiGTPKrBroadcastDashboard;
  const row=(rank,pct)=>({rank,name:'업종'+rank,code:String(rank),market_name:'코스피',change_pct:pct,stocks:[]});
  const data={items:[row(1,4),row(2,3),row(3,2),row(44,-3)],weak_items:[row(44,-3),row(43,-2),row(42,-1)],
    benchmarks:[{id:'kospi',price:4000,change_pct:1},{id:'kosdaq',price:900,change_pct:-1}],fixed_quotes:{'005930':{price:100000,change_pct:2}}};
  try{
    const pending=dash.prefetch(root);dash.paint(root,data);
    await new Promise(resolve=>setTimeout(resolve,20));
    const rate=id=>root.querySelector('[data-quote-id="'+id+'"] .krbd-rate').textContent;
    assert.equal(rate('usdkrw'),'-0.31%');
    assert.equal(rate('wti'),'+12.76%');
    assert.equal(rate('gold'),'+0.84%');
    assert.equal(rate('copper'),'-0.43%');
    assert.equal(rate('gold'), '+'+w.GaemiGTPMarketQuoteWidgets.broadcastSnapshot().gold.changePct.toFixed(2)+'%');
    assert.equal(rate('wti'), '+'+w.GaemiGTPMarketIndicators.wtiSnapshot().changePct.toFixed(2)+'%');
    assert.ok(root.querySelector('[data-quote-id="gold"]').title.includes('마감 시세'));
    assert.equal(rate('sox'),'—','slow feed has not finished');
    assert.equal(fxCalls,1,'prefetch and paint share one request');
    resolveSlow({ok:true,json:async()=>({ok:true,indicator:'sox',price:9743.25,change_pct:-.9,as_of:'2026-12-24'})});
    await pending;
    assert.ok(!marketUrls.some(url=>url.includes('indicator=us-10y')),'blank domestic slot must not request US 10-year quotes');
    assert.equal(rate('sox'),'-0.90%');
    rejectFx=true;now+=60000;
    await dash.prefetch(root);
    assert.equal(rate('usdkrw'),'-0.31%','failed refresh must not clear last verified quote');
  }finally{dom.window.close();}
});

test('saved US full board migrates to stock-only without changing independent widgets; news ranking remains',async()=>{
 const dom=new JSDOM('<aside id="leftMarketSidebar"><div id="marketIndustryWidgetSlot"><div id="marketIndustryMap"><div id="original-us">기존 종목</div></div></div></aside><main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main><aside id="rightPanel"><div id="rightPanelContent"></div></aside>',{url:'https://example.test/broadcast',runScripts:'outside-only',pretendToBeVisual:true});
 const w=dom.window,d=w.document;w.GaemiGTPPageMode='broadcast';w.setInterval=()=>0;w.HTMLElement.prototype.getClientRects=()=>[{}];w.GaemiGTPMarketSidebar={syncIndustryLayout(){}};
 const active=['qqq','btc-usd','wti','industry'],places={qqq:'left','btc-usd':'center',wti:'right',industry:'center'};
 w.localStorage.setItem('gaemiGTP_broadcast_sector_market_v1','us-board');w.localStorage.setItem('gaemiGTP_central_widget_dock_broadcast_v2',JSON.stringify(active));w.localStorage.setItem('gaemiGTP_widget_placements_v1',JSON.stringify(places));w.localStorage.setItem('gaemiGTP_trading_value_widget_added_v1','true');
 const calls=[];w.fetch=async url=>{calls.push(String(url));return {ok:false}};
 for(const p of ['frontend/widgets/catalog/catalog.js','frontend/widgets/industry/industry-widget.js','frontend/shell/center-chat/widget-dock/widget-dock.js','frontend/widgets/news/news-data.js','frontend/shell/center-chat/home-topics.js'])w.eval(readFileSync(p,'utf8'));
 const dock=w.GaemiGTPWidgetDock;dock.initialize();await new Promise(r=>setTimeout(r,20));
 const root=d.querySelector('[data-industry-widget-target]'),map=d.querySelector('#marketIndustryMap'),original=d.querySelector('#original-us');
 assert.equal(w.localStorage.getItem('gaemiGTP_broadcast_sector_market_v1'),'us');assert.equal(root.classList.contains('industry-sector-us-standard'),true);
 assert.equal(root.querySelector('[data-us-industry-market-strip],[data-us-rank-side],[data-sector-market="us-board"]'),null);
 assert.equal(d.querySelector('[data-central-widget-id="nasdaq-futures"]'),null);
 const check=()=>{for(const id of ['qqq','btc-usd','wti']){assert.equal(dock.getPlacement(id),places[id]);assert.equal(d.querySelectorAll('[data-central-widget-id="'+id+'"]').length,1)}assert.equal(d.querySelector('#original-us'),original);};
 check();assert.deepEqual(Array.from(dock.getActiveIds()),active);
 const now=new Date().toISOString();w.GaemiGTPNewsData.registerReader(()=>[0,1,2].map(i=>({id:'topic-'+i,published_at:now,related_sectors:['반도체'],related_themes:['HBM'],tickers:['NVDA'],stock_name:'엔비디아'})));
 root.querySelector('[data-sector-market="news-topics"]').click();assert.equal(root.querySelector('.industry-news-topics').hidden,false);assert.equal(map.inert,true);
 root.querySelector('[data-sector-fold]').click();assert.equal(root.querySelector('.industry-news-topics').hidden,true);
 root.querySelector('[data-sector-fold]').click();assert.equal(root.querySelector('.industry-news-topics').hidden,false);
 root.querySelector('[data-sector-market="us"]').click();assert.equal(map.inert,false);check();
 assert.equal(calls.filter(x=>x.includes('us-etf-ranks')).length,0);
 dock.remove('industry');check();assert.equal(map.parentElement.id,'marketIndustryWidgetSlot');dom.window.close();
});


test('gaemi navigation and default news playback have no separate voice or bottom mode controls', () => {
  const html = readFileSync('frontend/index.html','utf8');
  const css = readFileSync('frontend/shell/center-chat/news-feed.css','utf8');
  for (const [url, isNews] of [['https://example.test/',true],['https://example.test/broadcast',false]]) {
    const dom = new JSDOM(html, {url, runScripts:'outside-only'});
    const w = dom.window;
    w.eval(readFileSync('frontend/widgets/catalog/catalog.js','utf8'));
    w.eval(readFileSync('frontend/shell/center-chat/news-feed.js','utf8'));
    const d=w.document;
    const idle=d.querySelector('#mainHeroView .gaemi-home-search > .fm-gaemi-mascot');
    const floating=d.querySelector('#mainContent > .fm-gaemi-news-top');
    const logos=d.querySelectorAll('.gaemi-center-brand .fm-gaemi-floating-picture');
    assert.equal(Boolean(idle),isNews);
    assert.equal(floating,null);
    assert.equal(logos.length,isNews?2:0);
    assert.equal(d.querySelectorAll('[data-chat-play]').length,isNews?2:1);
    const player=d.querySelector(isNews ? '.gaemi-chat-bottom [data-chat-play]' : '.gaemi-chat-top [data-chat-play]');
    assert.ok(player);
    if (isNews) {
      assert.equal(idle.querySelectorAll('.fm-gaemi-eye').length,2);
      assert.equal(idle.tagName,'BUTTON');
      assert.equal(idle.getAttribute('aria-label'),'전체 뉴스 열기');
      assert.equal(d.querySelector('#mainContent > .gaemi-chat-bottom .fm-gaemi-mascot'),null);
      // No selectable voice features; both players share one engine.
      w.speechSynthesis={getVoices:()=>[],addEventListener(){},speak(){},cancel(){}};
      w.SpeechSynthesisUtterance=function(){};
      w.eval(readFileSync('frontend/js/reply-speech.js','utf8'));
      d.dispatchEvent(new w.Event('DOMContentLoaded'));
      assert.equal(d.querySelector('[data-news-voice-picker]'),null);
      assert.equal(d.querySelector('.fm-voice-toggle'),null);
      assert.equal(d.querySelector('.gaemi-chat-top [data-chat-play]'),null);
      assert.equal(player.parentElement.tagName,'FORM');
      assert.equal(player.nextElementSibling.id,'bottomStockInput');
      assert.ok(d.querySelector('.gaemi-home-toolbar__left [data-home-chat-play]'));
      assert.equal(player.classList.contains('fm-news-bottom-play'),true);
      assert.equal(d.getElementById('bottomModeBtn').hidden,true);
      assert.equal(d.getElementById('bottomModeMenu').hidden,true);
      let opened=0;
      w.GaemiGTPApp={getNewsArticlesForPlay:()=>[],showAllNews(options){opened++;if(opened===1)assert.equal(options.thinking,true);}};
      w.eval(readFileSync('frontend/js/news-play.js','utf8'));
      idle.click();
      assert.equal(opened,1);
      assert.equal(w.GaemiGTPNewsPlay.isPlaying(),false);
      player.click();
      assert.equal(opened,2);
      player.click();
      assert.equal(w.GaemiGTPNewsPlay.isPlaying(),false);
    }
    dom.window.close();
  }
  assert.doesNotMatch(css,/\.fm-gaemi-mascot\[aria-pressed|\.fm-gaemi-active/);
  assert.doesNotMatch(css,/\.fm-gaemi-news-top/);
  assert.match(css,/\.fm-gaemi-float-body \{[^}]*width: 36px/);
  assert.match(css,/fmGaemiRoundBlink 5s steps\(1, end\) infinite/);
  assert.match(css,/fmGaemiBlink 5s/);
  assert.match(css,/\.gaemi-news-page #bottomModeBtn, \.gaemi-news-page #bottomModeMenu \{ display: none !important; \}/);
  assert.match(css,/\.gaemi-news-page :is\(\.fm-news-home-play,\.fm-news-bottom-play\) \{[^}]*width: 36px !important;[^}]*height: 36px !important;[^}]*border-radius: 50% !important;/);
  assert.match(css,/\.gaemi-news-page \.gaemi-chat-bottom \.fm-news-bottom-play \{[^}]*left: 8px;/);
  assert.match(css,/\.gaemi-news-page #bottomStockInput \{ padding-right: 56px; \}/);
  assert.doesNotMatch(readFileSync('frontend/js/reply-speech.js','utf8'),/mountVoicePicker|gaemiGTP_news_reader_voice_v1/);
});

test('Reuters company subject is the same in each related stock watchlist keyword', t=>{
  const dom=new JSDOM('<div id="gwlBody"><div class="gwl-list"></div><div class="gwl-empty"></div></div>',{url:'https://example.test',runScripts:'outside-only'});
  const w=dom.window,d=w.document;
  t.after(()=>w.close());
  w.GaemiGTPPageMode='news';w.setInterval=()=>0;
  w.fetch=async url=>{assert.equal(url,'/news/ai/us/market?include=kr');return {ok:false};};
  const now=Date.now();
  const article={id:'kr-reuters',provider:'Reuters',source:'개미지티피',main_category:'종목',category:'수급',title:'SK하이닉스, HBM4E 칩 양산 개시',keyword:'HBM4E 양산',issues:['HBM4E 양산'],tickers:['000660','005930','NVDA'],published_at:new Date(now-1000).toISOString()};
  let rows=[article];
  w.GaemiGTPUsMacroNews={rows:()=>rows};
  w.eval(readFileSync('frontend/widgets/news/us-news-ai.js','utf8'));
  w.eval(readFileSync('frontend/widgets/news/news-widget.js','utf8'));
  const ai=w.GaemiGTPUsNewsAi;
  const names=[['005930','삼성전자'],['000660','SK하이닉스'],['NVDA','엔비디아']];
  for(const [symbol] of names)assert.deepEqual(Array.from(ai.keywordsFor(symbol,now)),['SK하이닉스 HBM4E 양산']);
  assert.equal(w.GaemiGTPNewsWidget.captionOf({...article,tickers:['005930','NVDA','000660']}),'SK하이닉스 HBM4E 양산');
  assert.equal(w.GaemiGTPNewsWidget.captionOf({...article,keyword:'SK하이닉스 HBM4E 양산'}),'SK하이닉스 HBM4E 양산');
  assert.equal(w.GaemiGTPNewsWidget.captionOf({...article,keyword:'하이닉스 HBM4E 양산'}),'SK하이닉스 HBM4E 양산');
  assert.equal(w.GaemiGTPNewsWidget.captionOf({...article,title:'하이닉스, HBM4E 양산 개시'}),'SK하이닉스 HBM4E 양산');
  assert.equal(w.GaemiGTPNewsWidget.captionOf({...article,main_category:'시장'}),'HBM4E 양산');
  assert.equal(w.GaemiGTPNewsWidget.captionOf({...article,title:'업계 전망',tickers:['005930','000660']}),'HBM4E 양산');
  rows=[article,{...article,id:'alpaca',provider:'Alpaca',title:'삼성전자 계약',keyword:'신규 계약',tickers:['005930'],published_at:new Date(now-2000).toISOString()}];
  assert.deepEqual(Array.from(ai.keywordsFor('005930',now)),['SK하이닉스 HBM4E 양산','신규 계약']);
  rows=[article];
  w.localStorage.setItem('gaemiGTP_watchlist_v1',JSON.stringify(names.map(([symbol,name])=>({symbol,name}))));
  w.eval(readFileSync('frontend/widgets/watchlist/watchlist.js','utf8'));
  w.GaemiGTPWatchlistWidget.refresh();
  assert.deepEqual([...d.querySelectorAll('.gwl-row .ai-stock-keyword-text')].map(x=>x.textContent),
    ['SK하이닉스 HBM4E 양산','SK하이닉스 HBM4E 양산','SK하이닉스 HBM4E 양산']);
});

test('US broadcast paired float is scoped to the central stock labels',()=>{
  const css=readFileSync('frontend/widgets/industry/industry-widget.css','utf8');
  const js=readFileSync('frontend/shell/left-market-sidebar/market-sidebar.js','utf8');
  assert.ok(css.includes('.industry-sector-us-board #marketIndustryMap .us-board-paired-float>:is(.industry-map-stock-name,.industry-map-stock-change)'));
  assert.ok(js.includes("if(board&&label.mode==='full'&&!tile.classList.contains('industry-map-stock-rate-only')&&Number.isFinite(stockPctFor(cell.item.stock)))"));
  assert.ok(js.includes("tile.style.setProperty('--us-board-float-low',h<70?'-1.5px':'-3px')"));
});

test('US broadcast live board keeps geometry and does not replace its stock tiles on quote changes',()=>{
 const js=readFileSync('frontend/shell/left-market-sidebar/market-sidebar.js','utf8');
 assert.ok(js.includes('list.dataset.usBoardGeometryKey===boardGeometryKey&&existing.length===boardRoster.length'));
 assert.ok(js.includes('if(rate)rate.textContent=formatChange(pct)'));
 assert.ok(js.includes('if(broadcastBoard)list.dataset.usBoardGeometryKey=boardGeometryKey'));
});

test('optional rising-sector widget uses the existing ETF snapshot, keeps positive ranks only, and leaves other widgets in place', () => {
  const dom=new JSDOM('<aside id="leftMarketSidebar"><div class="flex-1 overflow-y-auto"></div></aside><main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main><aside id="rightPanel"><div id="rightPanelContent"></div></aside>', {url:'https://example.test/broadcast',runScripts:'outside-only',pretendToBeVisual:true});
  const w=dom.window,timers=new Map(),requests=[];
  let sequence=0;w.setInterval=(fn,delay)=>{const id=++sequence;timers.set(id,{fn,delay});return id;};w.clearInterval=id=>timers.delete(id);
  let finishRoll;const nativeTimeout=w.setTimeout.bind(w);w.setTimeout=(fn,ms)=>{if(ms===780){finishRoll=fn;return 99;}return nativeTimeout(fn,ms);};
  w.fetch=async url=>{requests.push(url);return {ok:false};};
  w.HTMLElement.prototype.getClientRects=function(){return [{}];};
  w.localStorage.setItem('gaemiGTP_rising_sector_market_v1','kr');
  const snapshot={ok:true,market:'kr',source:'kis:industry-etf-registered-v1',sector_count:33,valid_count:33,fetched_at:new Date().toISOString(),as_of:new Date().toISOString(),items:[
    {rank:1,name:'헬스케어',change_pct:2.09,stocks:['삼성에피스홀딩스','삼천당제약','셀트리온'].map(name=>({name,change_pct:1}))},
    {rank:2,name:'2차전지',change_pct:0.87,stocks:['포스코퓨처엠','에코프로비엠','엘앤에프'].map(name=>({name,change_pct:1}))},
    {rank:3,name:'에너지화학',change_pct:-0.45,stocks:['금호석유화학','OCI홀딩스','LG화학'].map(name=>({name,change_pct:1}))},
  ]};
  w.GaemiGTPIndustryWidget={mount(){},peekRank:()=>snapshot,rankPolling:()=>true};
  w.eval(readFileSync('frontend/widgets/catalog/catalog.js','utf8'));
  w.eval(readFileSync('frontend/widgets/industry/rising-sector-widget.js','utf8'));
  w.eval(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js','utf8'));
  const dock=w.GaemiGTPWidgetDock;dock.initialize();
  const turnover=w.document.querySelector('[data-central-widget-id="trading-value"]');
  assert.ok(turnover);
  dock.add('rising-sector');
  const card=w.document.querySelector('[data-central-widget-id="rising-sector"]');
  assert.equal(card.parentElement.dataset.portableWidgetSlot,'left');
  assert.equal(card.querySelector('.gswr-name').textContent,'헬스케어');
  assert.equal(card.querySelector('.gswr-strong').textContent,'강세 업종');
  assert.deepEqual([...card.querySelectorAll('.gswr-rate')].map(x=>x.textContent),['+2.09%','+1.00%','+1.00%','+1.00%']);
  snapshot.items[0].stocks[1].change_pct=-1.23;
  [...timers.values()].find(x=>x.delay===5000).fn();
  assert.equal(card.querySelectorAll('.gswr-rate')[2].textContent,'-1.23%');
  assert.equal(card.querySelectorAll('.gswr-rate')[2].dataset.direction,'down');
  assert.ok(Number(card.querySelectorAll('.gswr-rate')[2].parentElement.style.getPropertyValue('--rank-rate-units'))>=3.5);
  assert.match(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css','utf8'),/--side-rate-font:var\(--side-name-font\)/);
  assert.equal(card.querySelectorAll('.gswr-stock').length,3);
  const roll=[...timers.values()].find(x=>x.delay===10000);
  assert.ok(roll);const advance=()=>{roll.fn();if(finishRoll){const finish=finishRoll;finishRoll=null;finish();}};advance();assert.equal(card.querySelector('.gswr-name').textContent,'2차전지');
  advance();assert.equal(card.querySelector('.gswr-name').textContent,'헬스케어');
  assert.equal(requests.filter(u=>String(u).includes('etf-ranks')).length,0);
  assert.equal(dock.isActive('trading-value'),true);
  dock.move('rising-sector','center',{preserveWorkspace:true});
  assert.equal(card.parentElement.id,'centralWidgetDockBody');
  assert.equal(card.querySelector('.gswr-name').textContent,'헬스케어');
  assert.equal(w.document.querySelector('[data-central-widget-id="trading-value"]'),turnover);
  assert.match(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css','utf8'),/#centralWidgetDockBody > \.central-widget-card--rising-sector:not\(\[data-gswr-folded="true"\]\)\s*\{\s*height:auto; min-height:0; align-self:start;/);
  dock.move('rising-sector','left',{preserveWorkspace:true});
  card.querySelector('[data-gswr-menu-toggle]').click();
  assert.equal(card.querySelector('[data-gswr-menu]').hidden,false);
  card.querySelector('[data-gswr-market="kr"]').click();
  assert.equal(card.querySelector('[data-gswr-menu]').hidden,true);
  card.querySelector('[data-gswr-fold]').click();
  assert.equal(card.querySelector('[data-gswr-content]').hidden,true);
  roll.fn();assert.equal(card.querySelector('.gswr-name').textContent,'헬스케어');
  card.querySelector('[data-gswr-fold]').click();
  assert.equal(card.querySelector('[data-gswr-content]').hidden,false);
  dock.remove('rising-sector');
  assert.equal(card.isConnected,false);assert.equal(w.document.querySelector('[data-central-widget-id="trading-value"]'),turnover);
  assert.equal([...timers.values()].filter(x=>x.delay===10000).length,0);
  dom.window.close();
});


test('legacy news recording projection keeps individual news, exact taxonomy and newest order without requesting popularity', async () => {
 const dom=new JSDOM('<html data-recording-snapshot><body><aside id="rightPanel"><div data-kr-popular-target></div></aside></body></html>',{url:'https://example.test/broadcast',runScripts:'outside-only',pretendToBeVisual:true});
 const w=dom.window,d=w.document;w.GaemiGTPPageMode='broadcast';
 w.localStorage.setItem('gaemiGTP_broadcast_popular_market_v1','us');w.HTMLElement.prototype.getClientRects=()=>[{}];
 let roll,ageTick,calls=0;w.setInterval=(fn,ms)=>{if(ms===10000)roll=fn;if(ms===30000)ageTick=fn;return 1;};w.clearInterval=()=>{};
 w.fetch=async()=>{calls++;throw Error('unexpected request');};
 const now=Date.now(),rows=Array.from({length:22},(_,i)=>({id:'story'+i,source:'개미지티피',category:'실적',main_category:'종목',tickers:['X'+i],stock_name:i===0?'회사0(ADR)':i===1?'회사1 ADR':'회사'+i,title:'기사 제목 '+i,keyword:'기사 '+i,published_at:new Date(now-61000-i*1000).toISOString(),related_sectors:['사이버보안'],related_themes:['AI 가속기','팹리스'],related_classifications:{sectors:['정보기술'],industries:['반도체']},stock_classifications:[{symbol:'X'+i,sector:'금융',industry:'주요 은행'}]}));
 rows.unshift({...rows[0],id:'story-repeat',title:'두 번째 실제 기사 제목',keyword:'두 번째 실제 기사',published_at:new Date(now-61000).toISOString()});
 rows.push({...rows[21],id:'feature',tickers:['EXTRA'],stock_name:'특집회사',article_format:'us_popular_close',category:'왜 올랐어?',keyword:'특집 원인'});
 rows.push({...rows[0],id:'fake',article_format:'us_popular_surge',keyword:'급등 알림'});
 w.eval(readFileSync('frontend/widgets/news/news-data.js','utf8'));
 const news=w.GaemiGTPNewsData;news.registerReader(()=>rows);
 news.setUsMajorCompanyRoster(Array.from({length:22},(_,i)=>({symbol:'X'+i,name:'회사'+i,market_cap_usd:100-i,sector:'반도체'})),now);
 const data=news.getUsMajorCompanyNews();assert.equal(data.items.length,22);assert.ok(data.items.some(x=>x.id==='feature'));assert.ok(!data.items.some(x=>['fake','story20','story21'].includes(x.id)));
 w.GaemiGTPTradingValueNames={nameFor:s=>s==='X2'?'짧은 이름':''};
 w.eval(readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8'));
 const host=d.querySelector('[data-kr-popular-target]');const render=()=>w.GaemiGTPPopularWidgetSnapshot.render(host,news.getLatestBroadcastNews(),'us');render();
 const cards=()=>[...d.querySelectorAll('#krPopularRows > li')];
 assert.equal(cards().length,10);assert.equal(cards()[0].querySelector('.market-stock-name').textContent,'회사0');assert.equal(cards()[1].querySelector('.market-stock-name').textContent,'회사0');
 assert.equal(cards()[0].querySelector('.kr-popular__issue').textContent,'두 번째 실제 기사 제목');
 assert.ok(cards()[0].querySelector('.kr-popular__first-line').contains(cards()[0].querySelector('.kr-popular__issue')));
 assert.ok(cards()[0].querySelector('.kr-popular__first-line').contains(cards()[0].querySelector('.kr-popular__news-category')));
 assert.equal(cards()[0].querySelector('.kr-popular__article-track').firstElementChild.className,'market-stock-issue kr-popular__issue');
 assert.equal(cards()[0].querySelector('.kr-popular__issue').nextElementSibling.className,'kr-popular__taxonomy');
 assert.equal(cards()[0].querySelector('.kr-popular__first-line').firstElementChild.className,'kr-popular__article-age');
 assert.equal(cards()[0].querySelector('.kr-popular__left-group').firstElementChild.className,'kr-popular__news-category');
 assert.equal(cards()[2].querySelector('.market-stock-name').textContent,'회사1');
 assert.equal(cards()[3].querySelector('.market-stock-name').textContent,'짧은 이름');
 assert.equal(cards()[0].querySelector('.kr-popular__article-age').textContent,'1분전');
 assert.equal(cards()[0].querySelector('.kr-popular__article-age').hidden,false);
 const originalNow=w.Date.now;

 assert.equal(cards()[0].querySelector('.kr-popular__taxonomy-sector').textContent,'정보기술');
 assert.equal(cards()[0].querySelector('.kr-popular__taxonomy-themes').textContent,'반도체');
 assert.equal(d.querySelectorAll('#krPopularRows .market-stock-rank').length,0);assert.equal(cards()[0].querySelector('.kr-popular__ticker').textContent,'X0');
 assert.equal(d.querySelectorAll('#krPopularRows .kr-popular__rate').length,0);
 assert.equal(cards()[0].querySelector('.kr-popular__ticker').title,'X0');
 assert.equal(d.querySelector('[data-kr-popular-title]').textContent,'최신 뉴스');
 assert.equal(d.querySelector('.kr-popular__group-label').textContent,'인기 종목');
 assert.equal(d.querySelector('[data-kr-popular-group-news-label]').textContent,'뉴스');
 assert.equal(d.querySelector('[data-kr-popular-group-head]').hidden,true);
 assert.equal(cards()[0].classList.contains('kr-popular__hero'),true);
 assert.equal(cards().slice(1).some(x=>x.classList.contains('kr-popular__hero')),false);
 const css=readFileSync('frontend/widgets/kr-popular/kr-popular.css','utf8');
 assert.match(css,/\.kr-popular--typography \.kr-popular__group-end,\.kr-popular--typography \.kr-popular__group-news-label\{color:var\(--gtp-faint\);font-size:clamp\(16px,5cqi,26px\)/);
 assert.match(css,/kr-popular--us-news #krPopularRows > \.kr-popular__hero \.kr-popular__left-group\{justify-content:center\}/);
 assert.match(css,/kr-popular--us-news #krPopularRows > \.kr-popular__hero \.kr-popular__issue\{text-align:center\}/);
 assert.match(css,/kr-popular--us-news #krPopularRows > \.market-stock-row:not\(\.kr-popular__hero\)\{--side-max-font:9\.6cqi;--rank-rate-units:4\.2;\}/);
 assert.match(css,/kr-popular--us-news #krPopularRows > \.kr-popular__hero\{--rank-reserve:[^;]+;--rank-rate-units:0;\}/);
 assert.doesNotMatch(css,/kr-popular--us-news #krPopularRows > \.market-stock-row\{--rank-reserve:/);
 assert.match(css,/\.gtv\.kr-popular--us-news \.kr-popular__group-head\{display:none!important\}/);
 assert.match(css,/kr-popular--us-news #krPopularRows > \.kr-popular__hero \.market-stock-name\{font-size:21px!important;line-height:24px!important\}/);
 assert.match(css,/kr-popular--us-news #krPopularRows > \.kr-popular__hero \.kr-popular__taxonomy\{grid-column:2;grid-row:1;justify-content:flex-start/);
 assert.match(css,/grid-row:2;min-height:20px;text-align:left;white-space:normal;[^}]*-webkit-line-clamp:2/);
 assert.match(css,/kr-popular--us-news #krPopularRows\{gap:8px;padding:8px 12px 8px;[^}]*align-content:space-between;min-height:var\(--us-news-fill-height,0px\)/);
 assert.equal(roll,undefined);assert.equal(cards().length,10);assert.equal(calls,0);
 rows.unshift({...rows[0],id:'newest',keyword:'새 기사',published_at:new Date(now).toISOString()});news.notify();render();
 assert.equal(cards()[0].dataset.popularStock,'newest');assert.equal(cards()[0].querySelector('.kr-popular__ticker').textContent,'X0');assert.equal(cards()[0].querySelector('.kr-popular__article-age').textContent,'방금');
 w.eval(readFileSync('frontend/js/ticker-marks.js','utf8'));
 w.eval(readFileSync('frontend/shell/left-market-sidebar/stock-marks.js','utf8'));
 // Four actual categories from the same feed; no roster or quote dependency.
 const mixedAt=new Date(now+1).toISOString();
 w.Date.now=()=>now+10;
 rows.push({id:'wti-new',main_category:'시장',display_category:'원자재',markets:['국제유가'],keyword:'유가 공급 전망',published_at:mixedAt},
  {id:'sector-new',main_category:'업종',sector_name:'사이버보안',sector_code:'CIBR',keyword:'보안주 강세',published_at:new Date(now+2).toISOString()},
  {id:'wire-new',main_category:'속보',display_category:'외신',title:'새로운 외신 제목',published_at:new Date(now+3).toISOString()},
  {id:'mixed-market',main_category:'시장',ai:{asset:'nasdaq'},markets:['나스닥','국제유가'],keyword:'나스닥 분석',published_at:new Date(now+4).toISOString()},
  {id:'wire-policy',main_category:'속보',source:'FinancialJuice',rule_category:'정책',markets:['나스닥100','S&P500'],keyword:'백악관 관세 뉴스',published_at:new Date(now+5).toISOString()},
  {id:'kr-stock',main_category:'종목',stock_name:'삼성전자',tickers:['005930'],stock_classifications:[{symbol:'005930',sector:'정보기술',industry:'반도체'}],related_classifications:{sectors:['경기소비재'],industries:['자동차']},related_sectors:['자동차'],keyword:'국내 종목 뉴스',published_at:new Date(now+6).toISOString()},
  {id:'kr-market',main_category:'시장',markets:['코스피'],keyword:'국장 뉴스',published_at:new Date(now+7).toISOString()},
  {id:'untagged-stock',main_category:'종목',keyword:'태그 없는 기업',published_at:new Date(now+8).toISOString()},
  {id:'untagged-market',main_category:'시장',keyword:'태그 없는 시장',published_at:new Date(now+9).toISOString()});
 news.notify();render();
 const latest=news.getLatestBroadcastNews(now+10);
 assert.ok(latest.items.some(x=>x.id==='story21'),'latest feed no longer tied to cap roster');
 assert.ok(!latest.items.some(x=>['fake','wire-new','untagged-stock','untagged-market'].includes(x.id)),'untagged and raw surge alerts do not appear');
 assert.deepEqual(cards().slice(0,6).map(x=>x.querySelector('.kr-popular__ticker').title),['KOSPI','005930','NDX','NDX','CIBR','WTI']);
 assert.equal(cards()[1].querySelector('.kr-popular__taxonomy-sector').textContent,'경기소비재');
 assert.equal(cards()[1].querySelector('.kr-popular__taxonomy-themes').textContent,'자동차');
 assert.equal(cards()[2].querySelector('.market-stock-name').textContent,'나스닥100');
 assert.equal(cards()[2].querySelector('.kr-popular__news-category').textContent,'정책');
 assert.equal(cards()[2].querySelector('.kr-popular__taxonomy').hidden,true);
 assert.equal(cards()[5].querySelector('.market-stock-name').textContent,'유가');
 assert.equal(cards()[5].querySelector('.kr-popular__ticker').querySelector('svg'),null);
 assert.equal(cards()[5].querySelector('.kr-popular__ticker').style.backgroundColor,'rgb(55, 65, 81)');
 assert.equal(cards()[5].querySelector('.kr-popular__issue').textContent,'유가 공급 전망');
 assert.equal(cards()[0].querySelector('.kr-popular__ticker').title,'KOSPI');
 w.Date.now=originalNow;
 assert.match(css,/\.kr-popular__article-age \{\s*float:none;display:inline-block;margin:0 6px 0 0;vertical-align:baseline/);
 assert.equal(d.querySelector('[data-kr-popular-group-head]').hidden,true);
 dom.window.close();
});

test('broadcast US popularity uses verified 1–20 rank, exact own tags and article title in order, switching once per strong/weak industry phase', async()=>{
 const dom=new JSDOM('<aside id="rightPanel"><div id="rightPanelContent"><div data-kr-popular-target></div></div></aside>',{url:'https://example.test/broadcast',runScripts:'outside-only',pretendToBeVisual:true});
 const w=dom.window,d=w.document;w.GaemiGTPPageMode='broadcast';w.localStorage.setItem('gaemiGTP_broadcast_popular_market_v1','us');
 w.HTMLElement.prototype.getClientRects=()=>[{}];Object.defineProperty(w,'innerHeight',{value:1080,writable:true});
 let panelHeight=550,direction='up',tick,calls=0,animations=0;const motion=[];
 const rect=(height,top=0)=>({x:0,y:top,top,left:0,bottom:top+height,right:460,width:460,height});
 w.HTMLElement.prototype.getBoundingClientRect=function(){
  if(this.id==='rightPanelContent'||this.id==='rightPanel')return rect(panelHeight);
  if(this.hasAttribute('data-kr-popular-target'))return rect(40+this.querySelectorAll('#krPopularRows>li').length*53,340);
  if(this.id==='krPopularRows')return rect(this.children.length*53,380);
  if(this.classList.contains('market-stock-row'))return rect(49,380+[...this.parentElement.children].indexOf(this)*53);
  return rect(0);
 };
 w.HTMLElement.prototype.animate=function(frames,options){animations++;motion.push({rank:Number(this.dataset.popularRank),frames,delay:options.delay});return {cancel(){}}};
 w.GaemiGTPBroadcastSideRoll={subscribe:fn=>{tick=fn;return ()=>{}},animate(){}};
 w.GaemiGTPRisingSectorWidget={currentDirection:()=>direction};
 const now=Date.now(),items=Array.from({length:20},(_,i)=>({rank:i+1,name:'회사'+i,symbol:'FIX'+i,change_pct:i===0?2.25:-1.5,sector:'금융',themes:['주요 은행']}));
 const articles=[{id:'own',main_category:'종목',tickers:['FIX0'],title:'실제 기사 제목',keyword:'다른 키워드',published_at:new Date(now-61000).toISOString(),related_classifications:{sectors:['정보기술'],industries:['반도체']}},
 {id:'wrong',main_category:'종목',tickers:['FIX01'],title:'다른 종목 기사',published_at:new Date(now-1000).toISOString()},
 {id:'surge',main_category:'종목',tickers:['FIX0'],title:'급등 알림',article_format:'us_popular_surge',published_at:new Date(now-1000).toISOString()}];
 w.eval(readFileSync('frontend/widgets/news/news-data.js','utf8'));w.GaemiGTPNewsData.registerReader(()=>articles);
 w.fetch=async url=>{assert.equal(url,'/broadcast-data/popular/us');calls++;return {ok:true,json:async()=>({ok:true,market:'us',rank_as_of:new Date(now).toISOString(),items})}};
 w.eval(readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8'));
 await new Promise(r=>setTimeout(r,20));d.querySelector('[data-kr-popular-toggle]').click();
 await new Promise(r=>setTimeout(r,20));
 const list=d.querySelector('#krPopularRows'),ranks=()=>[...list.children].map(r=>Number(r.dataset.popularRank));
 assert.deepEqual(ranks(),Array.from({length:10},(_,i)=>i+1));assert.equal(calls,1);
 const first=list.firstElementChild;
 assert.equal(d.querySelector('[data-kr-popular-title]').textContent,'인기종목');
 assert.deepEqual([...first.querySelector('.kr-popular__left-group').children].map(n=>n.textContent),['1위','FIX0회사0','+2.25%']);
 const css=readFileSync('frontend/widgets/kr-popular/kr-popular.css','utf8');
 assert.match(css,/\.gtv\.kr-popular--typography\.kr-popular--us-news\.kr-popular--us-popular-rank #krPopularRows > \.market-stock-row :is\(\.market-stock-name,\.kr-popular__rate\)\s*\{\s*font-size:var\(--popular-quote-font\)!important;line-height:var\(--popular-quote-line\)!important;\s*font-weight:var\(--gtp-quote-weight,700\)!important;letter-spacing:-\.3px/);
 assert.match(css,/--popular-quote-font:var\(--gtp-quote-size,16px\);--popular-quote-line:20px/);
 assert.match(css,/--popular-quote-font:21px;--popular-quote-line:24px/);
 assert.match(css,/display:inline-grid;grid-template-columns:2\.1em minmax\(0,1fr\) 4\.9em/);
 assert.match(css,/width:clamp\(260px,66cqi,304px\);max-width:100%/);
 assert.match(css,/display:block;justify-self:end;text-align:right;white-space:nowrap;vertical-align:baseline;font-variant-numeric:tabular-nums/);
 assert.equal(first.querySelector('.kr-popular__taxonomy-sector'),null);
 assert.match(css,/\.gtv\.kr-popular--us-popular-rank #krPopularRows \.kr-popular__rate\[data-direction="up"\]\{color:var\(--gtp-market-up,#26a69a\)\}/);
 assert.match(css,/\.gtv\.kr-popular--us-popular-rank #krPopularRows \.kr-popular__rate\[data-direction="down"\]\{color:var\(--gtp-market-down,#ef5350\)\}/);
 assert.equal(first.querySelector('.kr-popular__taxonomy-themes').textContent,'주요 은행');
 assert.deepEqual([...first.querySelector('.kr-popular__article-track').children].map(n=>n.className),['kr-popular__taxonomy']);
 assert.deepEqual([...first.querySelector('.kr-popular__headline').children].map(n=>n.className),['kr-popular__first-line','kr-popular__related-news']);
 assert.equal(first.querySelector('.kr-popular__first-line .kr-popular__issue'),null);
 assert.deepEqual([...first.querySelector('.kr-popular__related-news').children].map(n=>n.className),['market-stock-issue kr-popular__issue','kr-popular__article-age']);
 assert.equal(first.querySelector('.kr-popular__related-news').hidden,false);
 assert.equal(first.querySelector('.kr-popular__issue').textContent,'실제 기사 제목');assert.equal(first.querySelector('.kr-popular__article-age').textContent,'1분전');
 assert.equal(list.children[1].querySelector('.kr-popular__issue').hidden,true);assert.equal(list.children[1].querySelector('.kr-popular__related-news').hidden,true);
 assert.equal(list.style.getPropertyValue('--us-news-fill-height'),'');
 list.style.setProperty('--us-news-fill-height','596px');
 panelHeight=1000;w.dispatchEvent(new w.Event('resize'));assert.equal(list.style.getPropertyValue('--us-news-fill-height'),'');
 assert.match(css,/kr-popular--us-popular-rank #krPopularRows\{\s*gap:8px;padding:8px 12px 8px;align-content:start;min-height:0/);
 tick('in');tick('in');assert.deepEqual(ranks(),Array.from({length:10},(_,i)=>i+1));assert.equal(animations,0);
 direction='down';w.dispatchEvent(new w.CustomEvent('gaemi:industry-rank-direction',{detail:{direction}}));assert.deepEqual(ranks(),Array.from({length:10},(_,i)=>i+11));assert.equal(animations,10);
 assert.deepEqual(motion.map(x=>x.rank),Array.from({length:10},(_,i)=>i+11));
 assert.deepEqual(motion.map(x=>x.delay),Array.from({length:10},(_,i)=>(9-i)*35));
 assert.ok(motion.every(x=>x.frames[0].transform==='translateY(30px)'&&x.frames[1].transform==='translateY(0)'));
 tick('in');tick('in');assert.equal(animations,10);assert.equal(calls,1);
 direction='up';tick('in');assert.deepEqual(ranks(),Array.from({length:10},(_,i)=>i+1));assert.equal(animations,20);
 articles.unshift({...articles[0],id:'new',title:'새 관련 기사',published_at:new Date(now).toISOString()});w.GaemiGTPNewsData.notify();
 assert.equal(list.firstElementChild.querySelector('.kr-popular__issue').textContent,'새 관련 기사');
 assert.equal(d.querySelector('[data-kr-popular-more]').hidden,true);assert.equal(calls,1);
 dom.window.close();
});

test('US article cards recover the existing verified heatmap cache without mounting or requesting map data',()=>{
 const dom=new JSDOM('',{url:'https://example.test/editorial',runScripts:'outside-only'});
 const w=dom.window,now=Date.now(),symbols='NVDA MU SNDK AMD AVGO INTC TSM MRVL ASML LRCX AMAT SKHY ANT AAPL MSFT PANW ORCL CSCO PLTR SPCX META GOOGL TSLA AMZN HD BKNG MSTR COIN HOOD BE UBER CAT VRT GEV XOM CVX JPM V BRKB MA LLY GILD MRNA UNH WMT COST KO PEP'.split(' ');
 let calls=0;w.fetch=async()=>{calls++;throw Error('unexpected fetch');};
 const stocks=symbols.map((symbol,i)=>({symbol,name:'회사 '+symbol,market_cap_usd:100-i,change_pct:1}));
 stocks.push({symbol:'CRWD',name:'숨김 회사',market_cap_usd:10000,change_pct:2});
 w.localStorage.setItem('gaemiGTP_us_heatmap_last_verified_v1',JSON.stringify({savedAt:now,data:{ok:true,items:[{stocks}]}}));
 w.eval(readFileSync('frontend/widgets/news/news-data.js','utf8'));
 w.GaemiGTPNewsData.registerReader(()=>stocks.map((r,i)=>({id:r.symbol,main_category:'종목',tickers:[r.symbol],keyword:'기사 '+r.symbol,published_at:new Date(now-i).toISOString()})));
 const got=w.GaemiGTPNewsData.getUsMajorCompanyNews();
 assert.equal(got.roster_available,true);assert.equal(got.items.length,20);assert.ok(!got.items.some(r=>r.symbol==='CRWD'));
 assert.equal(got.items[0].symbol,'NVDA');assert.equal(calls,0);
 dom.window.close();
});

test('strong sector keeps constituent names and rates but never duplicates constituent news', () => {
  const dom=new JSDOM('<div class="card"><div data-gswr-content></div></div>',{url:'https://example.test/broadcast',runScripts:'outside-only',pretendToBeVisual:true});
  const w=dom.window,d=w.document;w.localStorage.setItem('gaemiGTP_rising_sector_market_v1','kr');w.HTMLElement.prototype.getClientRects=()=>[{}];
  const now=Date.now(),rows=[{published_at:new Date(now-2000).toISOString(),tickers:['005930'],keyword:'반도체 공급 계약'},{published_at:new Date(now-1000).toISOString(),stock_name:'SK하이닉스',keyword:'HBM 양산 확대'},{published_at:new Date(now-86400001).toISOString(),tickers:['000270'],keyword:'오래된 뉴스'}];
  w.GaemiGTPNewsData={subscribe:()=>()=>{},getItems:()=>rows};
  const stock=(symbol,name)=>({symbol,name,change_pct:1});
  const data={ok:true,market:'kr',source:'kis:industry-etf-registered-v1',sector_count:33,valid_count:33,fetched_at:new Date(now).toISOString(),items:[1,2,3].map(i=>({rank:i,name:'반도체',change_pct:4-i,stocks:[stock('005930','삼성전자'),stock('000660','SK하이닉스'),stock('000270','기아')]}))};
  w.GaemiGTPIndustryWidget={peekRank:()=>data,rankPolling:()=>true};w.fetch=()=>{throw Error('existing rank snapshot must be reused')};
  w.eval(readFileSync('frontend/widgets/industry/rising-sector-widget.js','utf8'));
  w.GaemiGTPRisingSectorWidget.mount(d.querySelector('.card'));
  assert.equal(d.querySelectorAll('.gswr-stock-issue').length,0);
  assert.equal(d.querySelectorAll('.gswr-stock').length,3);
  assert.equal(d.querySelectorAll('.gswr-rate').length,4);
  w.GaemiGTPRisingSectorWidget.mount(null);dom.window.close();
});

test('US rising sector accepts only its own dated upward sector analysis, never individual stock news',()=>{
  const dom=new JSDOM('<aside><div class="card"><div data-gswr-content></div></div></aside><div id="marketIndustryMap"><div class="industry-map-row"><span class="industry-map-sector-name" title="에너지">에너지</span><button class="industry-map-stock" data-industry-symbol="XOM"><span class="industry-map-stock-name">엑손모빌</span></button></div></div>',{url:'https://example.test/broadcast',runScripts:'outside-only',pretendToBeVisual:true});
  const w=dom.window,d=w.document;w.fetch=()=>{throw Error('must not request news or prices')};
  const now=Date.now(),at=ms=>new Date(now-ms).toISOString(),day='2026-12-29';
  const own={source:'개미지티피',main_category:'업종',category:'왜 올랐어?',market:'us',sector_code:'XLE',industries:['에너지'],session_date:day};
  const articles=[
    {source:'개미지티피',main_category:'종목',category:'왜 올랐어?',tickers:['XOM'],published_at:at(100),keyword:'종목뉴스 제외'},
    {source:'개미지티피',main_category:'종목',category:'계약',tickers:['VLO'],published_at:at(200),keyword:'발레로 실제 뉴스'},
    {source:'개미지티피',main_category:'종목',category:'제품',tickers:['VLO'],published_at:at(250),keyword:'발레로 두 번째 뉴스'},
    {...own,session_date:'2026-12-28',published_at:at(300),keyword:'다른 거래일 분석 제외'},
    {...own,category:'왜 떨어졌어?',published_at:at(400),keyword:'하락 분석 제외'},
    {...own,sector_code:'SOXX',industries:['반도체'],published_at:at(500),keyword:'다른 업종 제외'},
    {...own,source:'FinancialJuice',published_at:at(600),keyword:'외신 제외'},
    {...own,published_at:at(1000),keyword:'유가 상승과 공급 우려'},
    {...own,published_at:at(1200),keyword:'유가 상승과 공급 우려'},
    {...own,category:'업종',sub_category:'왜 올랐을까?',published_at:at(2000),keyword:'정제 수요 확대 기대'},
    {...own,published_at:at(3000),keyword:'세 번째 분석 제외'},
    {...own,published_at:at(86400001),keyword:'지난 뉴스 제외'}
  ];
  const stock=(symbol,name)=>({symbol,name,change_pct:1});
  const data={ok:true,market:'us',source:'kis:regular-etf+registered-cap-holdings',sector_count:22,valid_count:22,session_date:day,fetched_at:at(0),items:[
    {rank:1,code:'XLE',name:'에너지',change_pct:3,stocks:[stock('VLO','발레로'),stock('PSX','필립스66'),stock('MPC','마라톤석유')]},
    {rank:2,code:'XLF',name:'금융',change_pct:2,stocks:[stock('JPM','JP모건'),stock('MA','마스터카드'),stock('V','비자')]},
    {rank:3,code:'SOXX',name:'반도체',change_pct:1,stocks:[stock('MU','마이크론'),stock('ASML','ASML'),stock('AMD','AMD')]}
  ]};
  w.eval(readFileSync('frontend/widgets/industry/rising-sector-widget.js','utf8'));
  const card=d.querySelector('.card'),widget=w.GaemiGTPRisingSectorWidget;
  assert.equal(widget.renderSnapshot(card,data,'us',0,articles),true);
  const block=card.querySelector('.gswr-sector-news');
  assert.equal(block.previousElementSibling.className,'gswr-sector-line');assert.equal(block.nextElementSibling.className,'gswr-stocks');
  assert.deepEqual([...block.querySelectorAll('.gswr-sector-news-text')].map(x=>x.textContent),['유가 상승과 공급 우려']);
  assert.equal(block.querySelectorAll('.gswr-sector-news-check').length,1);
  assert.equal(block.querySelector('.gswr-sector-news-age').textContent,'방금');
  assert.equal(block.querySelector('.gswr-sector-news-age').dateTime,articles[7].published_at);
  assert.equal(card.querySelectorAll('.gswr-stock-issue').length,0);
  const css=readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css','utf8');
  assert.match(css,/\.gswr-sector-line \{[^}]*margin-top:clamp\(10px,1\.5vh,18px\)/);
  assert.match(css,/\.gswr-shared-roll \.gswr-sector-news:not\(\[hidden\]\) \+ \.gswr-stocks\{margin-top:clamp\(24px,3\.6vh,40px\)/);
  assert.equal(card.querySelector('.gswr-rank').parentElement,card.querySelector('.gswr-label').parentElement);
  assert.equal(widget.renderSnapshot(card,data,'us',1,articles),true);
  assert.equal(card.querySelector('.gswr-sector-news').hidden,true);assert.equal(card.querySelectorAll('.gswr-stock').length,3);
  assert.equal(widget.renderSnapshot(card,{...data,members_partial:true,items:data.items.map(r=>({...r,stocks:[]}))},'us',0,articles),true);
  dom.window.close();
});

test('both broadcast typography sides use one clock for synchronized exit and next group',async()=>{
  const dom=new JSDOM('<aside id="leftMarketSidebar"><div class="card"><div data-gswr-content></div></div></aside><aside id="rightPanel"><div data-kr-popular-target></div></aside>',{url:'https://example.test/broadcast',runScripts:'outside-only',pretendToBeVisual:true});
  const w=dom.window,d=w.document;w.GaemiGTPPageMode='broadcast';
  w.localStorage.setItem('gaemiGTP_rising_sector_market_v1','kr');w.localStorage.setItem('gaemiGTP_broadcast_popular_market_v1','kr');
  w.HTMLElement.prototype.getClientRects=()=>[{}];
  const intervals=new Map(),animations=[];let id=0,finishTransition;
  w.setInterval=(fn,delay)=>{intervals.set(++id,{fn,delay});return id;};w.clearInterval=n=>intervals.delete(n);
  const nativeTimeout=w.setTimeout.bind(w);w.setTimeout=(fn,ms)=>{if(ms===780){finishTransition=fn;return 99;}return nativeTimeout(fn,ms);};
  w.HTMLElement.prototype.animate=function(frames,options){animations.push({node:this.className,frames,options});return {cancel(){}};};
  const data={ok:true,market:'kr',source:'kis:industry-etf-registered-v1',sector_count:33,valid_count:33,fetched_at:new Date().toISOString(),items:[1,2,3].map(i=>({rank:i,name:'섹터'+i,change_pct:4-i,stocks:['회사A','회사B','회사C'].map(name=>({name,change_pct:1}))}))};
  w.GaemiGTPIndustryWidget={peekRank:()=>data,rankPolling:()=>true};
  const items=Array.from({length:20},(_,i)=>({rank:i+1,name:'종목'+(i+1),symbol:'X'+(i+1),change_pct:i+1}));let calls=0;
  w.fetch=async url=>{assert.equal(url,'/broadcast-data/popular/kr');calls++;return {ok:true,json:async()=>({ok:true,market:'kr',items})};};
  w.GaemiGTPUsMacroNews={load:async()=>[]};
  w.eval(readFileSync('frontend/widgets/industry/rising-sector-widget.js','utf8'));
  w.GaemiGTPRisingSectorWidget.mount(d.querySelector('.card'));
  w.eval(readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8'));
  await new Promise(r=>setTimeout(r,20));d.querySelector('[data-kr-popular-toggle]').click();await new Promise(r=>setTimeout(r,20));
  const roll=[...intervals.values()].filter(x=>x.delay===10000);assert.equal(roll.length,1);
  assert.equal(d.querySelector('.gswr-name').textContent,'섹터1');assert.equal(d.querySelector('#krPopularRows').children.length,10);assert.equal(d.querySelector('#krPopularRows').firstElementChild.dataset.popularRank,'1');
  assert.equal(d.querySelector('[data-kr-popular-group-head]').hidden,true);
  roll[0].fn();assert.ok(animations.some(a=>a.node==='gswr-rank'&&a.frames[1].transform==='translateY(-115%)'));
  assert.equal(typeof finishTransition,'function');finishTransition();
  assert.equal(d.querySelector('.gswr-name').textContent,'섹터2');assert.equal(d.querySelector('#krPopularRows').firstElementChild.dataset.popularRank,'1');
  assert.ok(animations.some(a=>a.node==='gswr-rank'&&a.frames[0].transform==='translateY(115%)'));
  w.dispatchEvent(new w.CustomEvent('gaemi:industry-rank-direction',{detail:{direction:'down'}}));
  assert.equal(d.querySelector('#krPopularRows').firstElementChild.dataset.popularRank,'11');
  assert.equal(calls,1,'the shared visual roll makes no extra quote request');
  d.querySelector('[data-kr-popular-toggle]').click();w.GaemiGTPRisingSectorWidget.mount(null);
  assert.equal([...intervals.values()].filter(x=>x.delay===10000).length,0);
  dom.window.close();
});

test('domestic recording option uses the same 30 stock cells, no markets or ranks, and retires the full mode',async()=>{
  const dom=new JSDOM('<div id="marketIndustryWidgetSlot"><div id="marketIndustryMap"></div></div><div data-industry-widget-target="center"></div>',{url:'https://example.test/broadcast',runScripts:'outside-only',pretendToBeVisual:true});
  const w=dom.window,d=w.document;
  w.GaemiGTPPageMode='broadcast';w.GaemiGTPMarketSidebar={syncIndustryLayout(){}};
  w.HTMLElement.prototype.getClientRects=()=>[{}];
  w.HTMLCanvasElement.prototype.getContext=()=>null;
  w.matchMedia=()=>({matches:true});
  const row=(rank,pct)=>({rank,name:'업종'+rank,code:String(rank),market_name:'코스피',change_pct:pct,stocks:[{symbol:'005930',name:'삼성전자',change_pct:pct}]});
  const data={ok:true,market:'kr',source:'kis:intstock-multprice:UN',fixed_quotes_as_of:'2026-12-29T13:30:00+09:00',sector_count:17,valid_count:17,layout_version:2,as_of:'2026-12-29T13:30:00+09:00',fixed_quotes_mode:'live',items:[row(1,4),row(2,3),row(3,2),row(17,-3)],weak_items:[row(17,-3),row(16,-2),row(15,-1)],benchmarks:[{id:'kospi',change_pct:1},{id:'kosdaq',change_pct:-1},{id:'krx300',change_pct:0}],fixed_quotes:{'005930':{change_pct:2},'000660':{change_pct:-2}}};
  const calls=[];w.fetch=async url=>{calls.push(String(url));return String(url)==='/market/us-industries?view=kr-etf-ranks&part=stocks'?{ok:true,json:async()=>data}:{ok:false};};
  try{
    w.eval(readFileSync('frontend/widgets/industry/kr-broadcast-dashboard.js','utf8'));
    w.eval(readFileSync('frontend/widgets/industry/industry-widget.js','utf8'));
    w.GaemiGTPIndustryWidget.mount();
    const target=d.querySelector('[data-industry-widget-target]'),grid=target.querySelector('[data-kr-sector-grid]');
    target.querySelector('[data-sector-market="kr-stocks"]').click();
    await new Promise(r=>setTimeout(r,25));
    assert.equal(target.querySelector('[data-sector-market="kr-stocks"]').getAttribute('aria-pressed'),'true');
    assert.equal(w.localStorage.getItem('gaemiGTP_broadcast_sector_market_v1'),'kr');
    assert.equal(w.localStorage.getItem('gaemiGTP_broadcast_kr_stock_only_v1'),'true');
    assert.equal(grid.querySelectorAll('.krbd-stock-grid .krbd-tile').length,30);
    assert.equal(grid.querySelectorAll('.krbd-markets,.krbd-side').length,0);
    assert.equal(grid.querySelectorAll('.krbd-group-head').length,11);
    assert.ok([...grid.querySelectorAll('.krbd-group-head')].some(h=>h.textContent==='반도체'));
    assert.deepEqual(calls,['/market/us-industries?view=kr-etf-ranks&part=stocks'],'no separate market feed for stock-only mode');
    const symbols=[...grid.querySelectorAll('[data-quote-id]')].map(x=>x.dataset.quoteId);
    data.fixed_quotes['005930'].change_pct=3;
    assert.equal(w.GaemiGTPKrBroadcastDashboard.updateFixedQuotes(grid,data),true);
    assert.equal(grid.querySelector('[data-quote-id="005930"] .krbd-rate').textContent,'+3.00%');
    assert.equal(target.querySelector('[data-sector-market="kr"]'),null);
    assert.equal(grid.classList.contains('krbd-stocks-only'),true);
    assert.equal(grid.querySelectorAll('.krbd-markets,.krbd-side').length,0);
    assert.deepEqual([...grid.querySelectorAll('.krbd-stock-grid [data-quote-id]')].map(x=>x.dataset.quoteId),symbols);
    // The weekly snapshot changes the membership/order once; the same existing
    // batch drives both board variants, without changing the market/side ranks.
    const current=JSON.parse(JSON.stringify(w.GaemiGTPKrBroadcastDashboard.groups));
    data.fixed_groups=current.map(g=>({label:g[0],stocks:g[3].map(x=>({ticker:x[0],name:x[1],market_cap:100}))}));
    const last=data.fixed_groups.at(-1).stocks;
    last[2]={ticker:'005490',name:'POSCO홀딩스',market_cap:100};
    data.fixed_groups[2].stocks.reverse();
    data.fixed_quotes=Object.fromEntries(data.fixed_groups.flatMap(g=>g.stocks.map(s=>[s.ticker,{change_pct:1}])));
    assert.equal(w.GaemiGTPKrBroadcastDashboard.updateFixedQuotes(grid,data),false);
    w.GaemiGTPKrBroadcastDashboard.paint(grid,data,true);
    assert.equal(grid.querySelectorAll('.krbd-stock-grid [data-quote-id]').length,30);
    assert.ok(grid.querySelector('.krbd-stock-grid [data-quote-id="005490"]'));
    assert.equal(grid.querySelector('.krbd-stock-grid [data-quote-id="003550"]'),null);
    assert.equal(grid.querySelectorAll('.krbd-side-group').length,0);
    w.GaemiGTPKrBroadcastDashboard.paint(grid,data,true);
    assert.equal(grid.querySelectorAll('.krbd-group-head').length,11);
    assert.ok(grid.querySelector('.krbd-stock-grid [data-quote-id="005490"]'));
    assert.equal(grid.querySelectorAll('.krbd-markets,.krbd-side').length,0);
    assert.equal(w.GaemiGTPKrBroadcastDashboard.updateFixedQuotes(grid,data),true);
  }finally{w.GaemiGTPKrBroadcastDashboard.stop();dom.window.close();}
});

test('popular rank routes reuse exact registered sector and theme metadata in both markets',async()=>{
 const {serveKoreanPopularity}=await import('../functions/broadcast-data/popular/kr.js');
 const {serveUnitedStatesPopularity}=await import('../functions/broadcast-data/popular/us.js');
 const at='2026-12-29T03:30:00Z',now=Date.parse(at)+1000;
 const krNames=['삼성전자','LS에코에너지','미등록',...Array.from({length:7},(_,i)=>'미등록'+i)];
 const kr={ok:true,market:'kr',window:'1m',rank_as_of:at,items:krNames.map((name,i)=>({rank:i+1,name,change_pct:i}))};
 const krProfile={ok:true,taxonomy_version:'0.1.0-review',items:{'229640':{ticker:'229640',name:'LS에코에너지',intro:'전력 케이블을 제조한다.',sector_id:'power',sector_label:'전력·전기설비',theme_ids:['power_cable'],theme_labels:['전력 케이블']}}};
 const fixed={schema_version:1,taxonomy_version:'registered',groups:[{sector:'정보기술',industry:'반도체',KR:['005930'],US:['NVDA']},{sector:'산업재',industry:'전기 제품',KR:['229640'],US:[]},{sector:'금융',industry:'금융/렌탈/리스',KR:[],US:['FLD']}]};
 const reads=[];const krEnv={DATA_R2:{get:async key=>{reads.push(key);return {size:3000,json:async()=>key.includes('stock-classifications-v2')?fixed:key.endsWith('kr-company-profiles.json')?krProfile:kr}}}};
 const krRes=await serveKoreanPopularity({request:new Request('https://example.test/broadcast-data/popular/kr'),env:krEnv},async()=>true,now);
 const kd=await krRes.json();assert.equal(krRes.status,200);assert.deepEqual(kd.items[0].themes,['반도체']);assert.deepEqual(kd.items[1].themes,['전기 제품']);assert.equal(kd.items[2].themes,undefined);assert.equal(kd.items[0].symbol,'005930');assert.equal(kd.items[1].symbol,'229640');assert.equal(kd.items[2].symbol,undefined);assert.equal(reads.length,4);assert.ok(reads.includes('private/broadcast-popular/kr-company-profiles-v2.json'));
 const syms=['NVDA','FLD','UNKNOWN',...Array.from({length:17},(_,i)=>'TEST'+i)];
 const us={ok:true,market:'us',window:'1m',rank_as_of:at,items:syms.map((symbol,i)=>({rank:i+1,name:symbol,symbol,price:100,change_pct:i,quote_at:at}))};
 const usProfile={version:1,items:{FLD:{name_ko:'폴드 홀딩스',intro:'디지털 자산 관련 서비스를 제공한다.',source_url:'https://example.test/fld',taxonomy_version:'0.1.0-review',sector_id:'digital_assets',sector_label:'디지털자산·블록체인',theme_ids:['bitcoin'],theme_labels:['비트코인']}}};
 const ur=[];const usEnv={DATA_R2:{get:async key=>{ur.push(key);return {size:3000,json:async()=>key.includes('stock-classifications-v2')?fixed:key.endsWith('us-stock-profiles.json')?usProfile:us}}}};
 const usRes=await serveUnitedStatesPopularity({request:new Request('https://example.test/broadcast-data/popular/us'),env:usEnv},async()=>true,now);
 const ud=await usRes.json();assert.equal(usRes.status,200);assert.deepEqual(ud.items[0].themes,['반도체']);assert.deepEqual(ud.items[1].themes,['금융/렌탈/리스']);assert.equal(ud.items[2].themes,undefined);assert.equal(ur.length,3);
});

test('administrator recording preserves exact pixel dimensions, waits for voice, and captures only its audio',async t=>{
 const dom=new JSDOM('<section data-central-widget-id="editorial-shorts"><div id="host"></div></section>',{url:'https://example.test/editorial',runScripts:'outside-only',pretendToBeVisual:true});
 t.after(()=>dom.window.close());
 const w=dom.window,d=w.document;let callback,report,starts=0,stops=0,tts=0,downloaded=[],trackStops=0,streams=[],connects=0,painted=[],fontSamples=[],drawn=[],drawLog=[],translations=[],fills=[],lastDirect='',lastFull=false,lastStock=false;
 w.ResizeObserver=class{observe(){}};
 w.HTMLImageElement.prototype.decode=async()=>{};
 w.HTMLCanvasElement.prototype.getContext=function(){return {wordSpacing:'0px',filter:'none',globalAlpha:1,save(){(this.filters??=[]).push([this.filter,this.globalAlpha]);},restore(){const [filter,alpha]=this.filters.pop();this.filter=filter;this.globalAlpha=alpha;},beginPath(){},rect(){},clip(){},translate(x,y){translations.push([x,y]);},scale(){},createLinearGradient(){return {addColorStop(){}}},fillRect(x,y,width,height){fills.push({fill:this.fillStyle,x,y,width,height});},fillText(t,x,y){painted.push(t);fontSamples.push({t,font:this.font,x,y,wordSpacing:this.wordSpacing,fill:this.fillStyle,filter:this.filter,alpha:this.globalAlpha,shadowColor:this.shadowColor||'rgba(0,0,0,0)',shadowBlur:this.shadowBlur||0,shadowOffsetY:this.shadowOffsetY||0});},drawImage(image,...args){drawn.push(image);drawLog.push({image,args,filter:this.filter,alpha:this.globalAlpha});},measureText(t){return {width:t.length*30};}}};
 const v={kind:'video',stop(){trackStops++;}},a={kind:'audio',stop(){trackStops++;}};
 w.HTMLCanvasElement.prototype.captureStream=function(fps){assert.equal(fps,30);streams.push([this.width,this.height]);return {getVideoTracks:()=>[v]};};
 w.MediaStream=class{constructor(tracks){this.tracks=tracks;}getTracks(){return this.tracks;}};
 w.AudioContext=class{
   constructor(){this.destination={};}
   resume(){return Promise.resolve();}
   close(){return Promise.resolve();}
   createMediaStreamDestination(){return {stream:{getAudioTracks:()=>[a]}};}
   createMediaElementSource(audio){assert.equal(audio.id,'existing-local-tts');return {connect(){connects++;}};}
 };
 w.MediaRecorder=class extends w.EventTarget{
  static isTypeSupported(type){return type==='video/mp4';}
  constructor(stream,opts){super();assert.deepEqual(Array.from(stream.getTracks(),x=>x.kind),['video','audio']);this.mimeType=opts.mimeType;this.state='inactive';}
  start(){starts++;this.state='recording';this.dispatchEvent(new w.Event('start'));}
  stop(){stops++;this.state='inactive';this.ondataavailable({data:new w.Blob(['fake mp4 bytes'])});this.onstop();}
 };
 w.URL.createObjectURL=()=>'blob:recording';w.URL.revokeObjectURL=()=>{};
 w.HTMLAnchorElement.prototype.click=function(){downloaded.push(this.download);};
 w.GaemiGTPNewsWidget={playEditorialShort(article,cb,opts){tts++;assert.equal(article.id,'real-article');lastDirect=opts.directText;lastFull=opts.fullSpeechEffects;lastStock=opts.stockEffects;report=cb;callback=opts.prepareAudio;cb('loading');return {stop:()=>cb('stopped')};}};
 w.eval(readFileSync('frontend/editorial-shorts.js','utf8'));
 w.GaemiGTPEditorialShorts.mount(d.querySelector('#host'));
 assert.equal(painted.includes('개미 FM'),false);
 w.GaemiGTPEditorialShorts.select({id:'real-article'},{subject:'현우산업',main:'종목',sub:'왜 올랐을까?',direction:'up',keyword:'공급망 진입 기대감',sectors:['전자부품·디스플레이'],themes:['전자 PCB','자동차 전장']});
 const sel=d.querySelector('[data-esh-size]'),canvas=d.querySelector('[data-esh-canvas]'),rec=d.querySelector('[data-esh-record]');
 const menu=d.querySelector('#editorialVideoMenu'),toggle=d.querySelector('[data-esh-size-toggle]');
 assert.equal(menu.hidden,true);assert.equal(d.querySelector('.esh-controls'),null);assert.equal(sel.hidden,true);assert.equal(menu.querySelectorAll('button').length,2);
 assert.equal(canvas.width,1080);assert.equal(canvas.height,1920);assert.equal(d.querySelector('[data-esh-full]'),null,'capture screen button removed');
 toggle.click();assert.equal(menu.hidden,false);menu.querySelector('[data-esh-size-choice="1920"]').click();assert.equal(menu.hidden,true);assert.equal(canvas.width,1920);assert.equal(canvas.height,1080);
 assert.ok(painted.some(x=>x.includes('현우산업')));assert.ok(painted.some(x=>x.includes('왜 올랐을까?')));
 const caption=fontSamples.filter(x=>x.t==='공급망 진입 기대감').at(-1);assert.ok(parseFloat(caption.font.split(' ')[1])>=120);assert.ok(Math.abs(caption.y-1080*.84)<1);
 const source=readFileSync('frontend/editorial-shorts.js','utf8');assert.match(source,/ctx\.drawImage\(img,x\+\(w-iw\)\/2,y\+\(h-ih\)\/2,iw,ih\)/);assert.doesNotMatch(source,/drawImage[^\n]*float/);
 rec.click();assert.equal(tts,1);assert.equal(starts,0);assert.equal(toggle.disabled,true);assert.match(d.querySelector('[data-esh-status]').textContent,/음성 준비 중/);
 await callback({id:'existing-local-tts'});assert.equal(starts,1);assert.deepEqual(streams,[[1920,1080]]);assert.equal(connects,2);
 let now=10000;w.Date.now=()=>now;
 const sample=t=>fontSamples.filter(x=>x.t===t).at(-1);
 const initial=['현우산업','왜 올랐을까?','공급망 진입 기대감','섹터','업종','전자부품·디스플레이','전자 PCB'].map(sample);
 report('speaking');now+=800;report('mouth','open');
 const moving=['현우산업','왜 올랐을까?','공급망 진입 기대감','섹터','업종','전자부품·디스플레이','전자 PCB'].map(sample);
 assert.equal(moving[0].y,initial[0].y,'PC subject remains static');
 assert.equal(moving[1].y,initial[1].y);
 assert.equal(moving[2].y,initial[2].y);assert.equal(moving[2].x,initial[2].x);
 for(const i of [3,4])assert.deepEqual([moving[i].x,moving[i].y],[initial[i].x,initial[i].y],'PC headings are static');
 for(const i of [5,6]){assert.ok(Math.abs(moving[i].y-initial[i].y)>0.1);assert.ok(Math.abs(moving[i].y-initial[i].y)<=5);assert.ok(Math.abs(moving[i].x-initial[i].x)<=4);}
 // A full PC cycle returns to the starting displacement rather than bobbing every 3 seconds.
 now+=2400;report('mouth','open');const mid=sample('전자부품·디스플레이');assert.ok(Math.abs(mid.y-initial[5].y-3)<.01);now+=3200;report('mouth','open');assert.ok(Math.abs(sample('전자부품·디스플레이').y-initial[5].y+5)<.01);
 assert.equal(moving[0].font,initial[0].font);assert.equal(moving[2].font,initial[2].font);
 report('finished');await new Promise(r=>setTimeout(r,20));
 assert.equal(sample('공급망 진입 기대감').y,initial[2].y);
 const script=d.querySelector('[data-esh-script]');let before=painted.length;
 script.value='야그들아! 오늘의 인기종목을 알려줄게.';script.dispatchEvent(new w.Event('input'));
 assert.equal(d.querySelector('[data-esh-subject]').hidden,true);assert.ok(!painted.slice(before).some(t=>t==='개미 FM'||t==='현우산업'));
 const directFields=d.querySelector('[data-esh-custom-fields]');assert.equal(directFields.hidden,false);
 const directSet=(name,value)=>{const el=d.querySelector('[data-esh-custom-'+name+']');el.value=value;el.dispatchEvent(new w.Event('input'));};
 before=painted.length;
 directSet('subject','미국 국채금리');directSet('main','경제상식');directSet('sub','나스닥');
 directSet('left-heading','원인');directSet('right-heading','영향');
 directSet('left','채권\n금리\n채권');directSet('right','기술주\n현재 가치');directSet('keyword','금리 상승');
 assert.equal(d.querySelector('[data-esh-subject]').textContent,'미국 국채금리');
 assert.equal(d.querySelector('[data-esh-keyword]').textContent,'금리 상승');
 for(const label of ['미국 국채금리','경제상식','나스닥','원인','영향','채권','금리','기술주','현재 가치','금리 상승'])assert.ok(painted.slice(before).includes(label),label);
 assert.equal(sample('원인').fill,sample('섹터').fill);assert.equal(sample('영향').fill,sample('업종').fill);
 assert.equal(sample('금리 상승').font,sample('공급망 진입 기대감').font);
 assert.equal(sample('미국 국채금리').fill,'#E0E0E0');assert.equal(sample('금리 상승').fill,'#909090');

 script.value='';script.dispatchEvent(new w.Event('input'));assert.equal(d.querySelector('[data-esh-subject]').textContent,'현우산업');
 assert.equal(directFields.hidden,true);assert.equal(d.querySelector('[data-esh-custom-subject]').value,'미국 국채금리');
 assert.equal(stops,1);assert.equal(trackStops,2);assert.equal(downloaded.length,1);assert.match(downloaded[0],/현우산업_1920x1080.*\.mp4$/);
 toggle.click();menu.querySelector('[data-esh-size-choice="1080"]').click();assert.equal(canvas.width,1080);assert.equal(canvas.height,1920);
 const portraitInitial=['현우산업','섹터','업종','공급망 진입 기대감'].map(sample);
 for(const p of [...portraitInitial,sample('전자'),sample('종목'),sample('왜 올랐을까?')]){assert.equal(p.shadowColor,'rgba(0,0,0,0)');assert.equal(p.shadowBlur,0);assert.equal(p.shadowOffsetY,0);}
 assert.equal(initial[0].shadowBlur,0,'landscape unchanged');
 assert.equal(parseFloat(portraitInitial[0].font.split(' ')[1]),200,'only the foreground subject is enlarged above existing background type');
 assert.equal(parseFloat(portraitInitial[3].font.split(' ')[1]),170,'portrait lower keyword uses one fixed font size');assert.equal(portraitInitial[3].x,0);assert.ok(parseFloat(portraitInitial[3].wordSpacing)>0,'short keyword is justified to both edges');
 // The label edges match the PC reference, not independent mascot columns.
 const categoryMain=sample('종목'),categoryQuestion=sample('왜 올랐을까?');
 assert.ok(Math.abs(categoryQuestion.x+15-540)<.01,'first glyph centered over the mascot');
 assert.equal(parseFloat(portraitInitial[1].font.split(' ')[1]),96);
 assert.equal(parseFloat(portraitInitial[2].font.split(' ')[1]),96);
 const titlePx=parseFloat(portraitInitial[0].font.split(' ')[1]),subPx=parseFloat(categoryQuestion.font.split(' ')[1]);
 assert.equal(titlePx,200,'foreground title enlarged independently to match PC preview scale');assert.equal(parseFloat(categoryMain.font.split(' ')[1]),100);assert.equal(subPx,136);
 assert.ok(Math.abs(categoryMain.y-portraitInitial[0].y-(titlePx*1.1/2+subPx*1.15/2+28))<.01,'headline uses widened fixed margin');
 const mascotHalf=1920*.30*470/1080/2;
 assert.ok(portraitInitial[1].x<=540-mascotHalf-28+.01,'sector stays clear of mascot');assert.ok(portraitInitial[2].x>=540+mascotHalf+28-.01,'theme stays clear of mascot');
 const pxOf=s=>parseFloat(s.font.split(' ')[1]);
 const sameFont=sample('전자'),pcb=sample('PCB'),sectorFirst=sample('전자부품'),sectorSecond=sample('디스플레이');
 assert.ok(sameFont&&pcb&&sectorFirst&&sectorSecond,'compound names split at their word boundaries');
 assert.ok(pxOf(sameFont)>80&&pxOf(sameFont)<=200,'portrait side names enlarged');
 assert.ok(Math.abs(sectorFirst.y-portraitInitial[1].y-(96*1.15-96/2+32+pxOf(sectorFirst)*1.12/2))<.01,'fixed heading clearance');
 assert.ok(Math.abs(sameFont.y-portraitInitial[2].y-(96*1.15-96/2+32+pxOf(sameFont)*1.12/2))<.01);
 assert.ok(Math.abs(pcb.y-sameFont.y-(pxOf(pcb)+pxOf(sameFont))*1.12/2)<.01,'split lines grouped');
 const car=sample('자동차');assert.ok(Math.abs(car.y-pcb.y-(pxOf(car)+pxOf(pcb))*1.12/2-16)<.01,'separate names preserve 16px gap');
 const locked=['현우산업','섹터','업종','전자'].map(sample);
 w.GaemiGTPEditorialShorts.select({id:'real-article'},{subject:'현우산업',main:'종목',sub:'왜 올랐을까?',direction:'up',keyword:'아일리아 바이오시밀러 임상 자금조달 기대감 상승 아주 긴 뉴스의 원인 설명 추가',sectors:['전자부품·디스플레이'],themes:['전자 PCB','자동차 전장']});
 ['현우산업','섹터','업종','전자'].forEach((s,i)=>{const p=sample(s);assert.deepEqual([p.x,p.y,p.font],[locked[i].x,locked[i].y,locked[i].font],'caption line count does not shift foreground');});
 // Mock measurements use 30px per character, so these cases require two and three fixed lines.
 for(const [count,keyword] of [[2,'가나다라마바사아자차 가나다라마바서아자차 가나다라바사아자차 가나다라마바서아자차'],[3,Array(8).fill('가나다라마바사아자차').join(' ')]]) {
  const at=fontSamples.length;
  w.GaemiGTPEditorialShorts.select({id:'real-article'},{subject:'현우산업',main:'종목',sub:'왜 올랐을까?',direction:'up',keyword,sectors:['전자부품·디스플레이'],themes:['전자 PCB','자동차 전장']});
  const samples=fontSamples.slice(at).filter(x=>parseFloat(x.font.split(' ')[1])===170);
  const lines=new Map(samples.map(x=>[x.y,x]));assert.equal(lines.size,count);
  for(const x of lines.values()){assert.equal(x.x,0);assert.ok(x.y>=1920*.705&&x.y<1920);}
  assert.equal([...lines.values()].map(x=>x.t).join(' '),keyword,'all caption words preserved');
  ['현우산업','섹터','업종','전자'].forEach((s,i)=>{const p=sample(s);assert.deepEqual([p.x,p.y,p.font],[locked[i].x,locked[i].y,locked[i].font]);});
 }
 const five=['바이오시밀러','비만치료제','장기테마이름이아주길어도폭에딱맞춰서표시하기','전자부품·디스플레이','데이터센터'];
 w.GaemiGTPEditorialShorts.select({id:'real-article'},{subject:'현우산업',main:'종목',sub:'왜 올랐을까?',direction:'up',keyword:'공급망 진입 기대감',sectors:['전자부품·디스플레이'],themes:five});
 const fiveSamples=five.map(sample);assert.ok(fiveSamples.every(Boolean),'dense list keeps each full name');
 assert.equal(new Set(fiveSamples.map(s=>s.y)).size,5);
 for(const s of fiveSamples)assert.ok(pxOf(s)<=200);
 for(let i=1;i<fiveSamples.length;i++)assert.ok(Math.abs(fiveSamples[i].y-fiveSamples[i-1].y-(pxOf(fiveSamples[i])+pxOf(fiveSamples[i-1]))*1.12/2-16)<.01);
 assert.ok(fiveSamples.at(-1).y+pxOf(fiveSamples.at(-1))*1.12/2+6<=1920*.705,'five names stay above fixed caption');
 assert.ok(pxOf(fiveSamples[2])<pxOf(fiveSamples[0]),'long name fits its available width');
 w.GaemiGTPEditorialShorts.select({id:'real-article'},{subject:'현우산업',main:'종목',sub:'투자의견',keyword:'공급망 진입 기대감',sectors:['전자부품·디스플레이'],themes:['전자 PCB']});
 assert.equal(parseFloat(sample('투자의견').font.split(' ')[1]),100);
 assert.equal(parseFloat(sample('종목').font.split(' ')[1]),100);
 w.GaemiGTPEditorialShorts.select({id:'real-article'},{subject:'현우산업',main:'종목',sub:'왜 올랐을까?',direction:'up',keyword:'공급망 진입 기대감',sectors:['전자부품·디스플레이'],themes:['전자 PCB','자동차 전장']});
 d.querySelector('[data-esh-play]').click();assert.equal(tts,2);report('speaking');now+=800;report('mouth','half');
 // Real portrait canvas draw path: the same callback drives preview and recording.
 w.GaemiGTPTickerMarks={stock:symbol=>({label:symbol,color:'#548b16'})};
 assert.equal(d.querySelector('[data-esh-stock-effects]'),null);
 assert.equal(d.querySelector('[data-esh-full-speech]').checked,true);
 assert.equal(lastFull,true);assert.equal(lastStock,undefined);
 let effectAt=painted.length;
 report('mouth','half',{symbol:'NVDA',name:'엔비디아',age:.12,remaining:.8,interrupted:true});
 assert.ok(painted.slice(effectAt).includes('엔비디아'));assert.ok(!painted.slice(effectAt).includes('NVDA'),'stock name only, no logo or ticker chip');
 assert.ok(parseFloat(sample('엔비디아').font.split(' ')[1])>=250,'short name is substantially enlarged');assert.ok(translations.some(([x,y])=>x===540&&y>1920*.605&&y<=1920*.615),'pop raised above prior 64.5% height');
 effectAt=painted.length;
 report('mouth','half',{symbol:'AMD',name:'AMD',age:.12,remaining:1.8,interrupted:false});
 assert.ok(painted.slice(effectAt).includes('AMD'));assert.ok(!painted.slice(effectAt).includes('엔비디아'));
 effectAt=painted.length;report('mouth','half',null);
 assert.ok(!painted.slice(effectAt).includes('AMD')&&!painted.slice(effectAt).includes('엔비디아'));

 const portraitMoving=['현우산업','섹터','업종','공급망 진입 기대감'].map(sample);
 const dx=portraitMoving[0].x-portraitInitial[0].x,dy=portraitMoving[0].y-portraitInitial[0].y;
 assert.ok(Math.abs(dx-16*Math.sin(Math.PI/6))<.01&&Math.abs(dy)<.01,'portrait headline drifts horizontally only');
 assert.deepEqual(sample('종목'),categoryMain,'main category remains stationary');
 const detail=sample('왜 올랐을까?');assert.ok(Math.abs(detail.x-categoryQuestion.x)<.01&&Math.abs(detail.y-categoryQuestion.y+8*Math.sin(800*Math.PI*2/7600))<.01,'detail drifts vertically on a different cycle');assert.equal(detail.font,categoryQuestion.font);
 assert.equal(portraitMoving[0].font,portraitInitial[0].font);
 const movingTag=sample('전자');assert.ok(Math.abs(movingTag.y-locked[3].y)<=10,'portrait motion is doubled without speeding up');
 now+=2400;report('mouth','open');const portraitMid=sample('전자');assert.ok(Math.abs(portraitMid.y-locked[3].y-6)<.01);now+=3200;report('mouth','open');assert.ok(Math.abs(sample('전자').y-locked[3].y+10)<.01);
 assert.equal(portraitMoving[1].y,portraitInitial[1].y);
 assert.equal(portraitMoving[2].y,portraitInitial[2].y);
 assert.equal(portraitMoving[1].y,portraitMoving[2].y,'portrait sector and theme labels stay aligned at the antenna');
 assert.equal(portraitMoving[3].y,portraitInitial[3].y);assert.equal(portraitMoving[3].x,portraitInitial[3].x);
 report('finished');
 rec.click();assert.equal(tts,3);rec.click();await new Promise(r=>setTimeout(r,20));assert.equal(starts,1);assert.equal(downloaded.length,1);
 
 // The recording background is one existing widget read, not new polling or AI.
 const backdrop=d.querySelector('[data-esh-background]'),backdropMarket=d.querySelector('[data-esh-background-market]');let backdropRequests=[];
 w.fetch=async(url)=>{backdropRequests.push(url);return {ok:true,json:async()=>({ok:true,rank_as_of:'2026-12-29T15:30:00+09:00',items:Array.from({length:20},(_,i)=>({rank:i+1,name:'실제순위'+(i+1),change_pct:i+1}))})};};
 const captured={width:880,height:1000},captureCalls=[];
 w.GaemiGTPNewsData={getLatestBroadcastNews:()=>({ok:true,market:'us',mode:'latest_news',items:[{id:'article1',name:'미국 실제기사',keyword:'실제 키워드'}]})};
 w.GaemiGTPEditorialWidgetSnapshot={capture:async(kind,market,raw,rows)=>{
  captureCalls.push([kind,market]);if(market==='kr'){assert.equal(raw.items.length,20);assert.equal(rows[0].name,'실제순위1');assert.equal(rows[0].change_pct,1);}else{assert.equal(raw.mode,'latest_news');assert.equal(rows[0].name,'미국 실제기사');assert.equal(rows[0].change_pct,undefined);}
  return Array.from({length:5},()=>({taxonomy:captured,news:captured}));
 }};
 backdrop.value='popular';await backdrop.onchange();assert.deepEqual(backdropRequests,['/broadcast-data/popular/kr']);assert.ok(drawn.includes(captured),'Canvas uses original DOM snapshot');assert.equal(painted.includes('실제순위1'),false,'No duplicate imitation text');assert.equal(rec.disabled,false);
 const offset=d.querySelector('[data-esh-widget-position]');assert.equal(offset.disabled,false);
 const initialTop=drawLog.filter(x=>x.image===captured).at(-1).args[1],captionBefore=sample('공급망 진입 기대감');
 offset.value='10';offset.dispatchEvent(new w.Event('input'));
 assert.ok(Math.abs(drawLog.filter(x=>x.image===captured).at(-1).args[1]-initialTop-192)<.001);
 assert.deepEqual(sample('공급망 진입 기대감'),captionBefore,'background shift preserves foreground caption');
 assert.equal(backdropRequests.length,1,'position changes never fetch additional data');
 offset.value='0';offset.dispatchEvent(new w.Event('input'));
 assert.ok(Math.abs(drawLog.filter(x=>x.image===captured).at(-1).args[1]-initialTop)<.001);
 const horizontal=d.querySelector('[data-esh-widget-position-x]');assert.equal(horizontal.disabled,false);
 const beforeX=translations.length;horizontal.value='10';horizontal.dispatchEvent(new w.Event('input'));
 assert.ok(translations.slice(beforeX).some(([x,y])=>x===108&&y===0),'background moves horizontally only');
 assert.deepEqual(sample('공급망 진입 기대감'),captionBefore,'horizontal shift preserves foreground caption');
 assert.equal(drawLog.filter(x=>x.image===captured).at(-1).args[2],1080,'full-width widget is never resized');assert.equal(backdropRequests.length,1);
 horizontal.value='0';horizontal.dispatchEvent(new w.Event('input'));
 const blur=d.querySelector('[data-esh-widget-blur]');assert.equal(blur.disabled,false);assert.equal(blur.value,'0');
 blur.value='12';blur.dispatchEvent(new w.Event('input'));
 assert.equal(drawLog.filter(x=>x.image===captured).at(-1).filter,'blur(12px)');assert.equal(sample('공급망 진입 기대감').filter,'none','foreground stays sharp');assert.equal(drawLog.filter(x=>x.image===captured).at(-1).args[2],1080);assert.equal(backdropRequests.length,1);
 blur.value='0';blur.dispatchEvent(new w.Event('input'));assert.equal(drawLog.filter(x=>x.image===captured).at(-1).filter,'none');
 const transparency=d.querySelector('[data-esh-widget-transparency]');assert.equal(transparency.disabled,false);assert.equal(transparency.value,'0');
 transparency.value='50';transparency.dispatchEvent(new w.Event('input'));assert.equal(drawLog.filter(x=>x.image===captured).at(-1).alpha,.5);assert.equal(sample('공급망 진입 기대감').alpha,1,'foreground remains opaque');assert.equal(backdropRequests.length,1);
 transparency.value='100';transparency.dispatchEvent(new w.Event('input'));assert.equal(drawLog.filter(x=>x.image===captured).at(-1).alpha,0,'100 percent transparency');
 transparency.value='0';transparency.dispatchEvent(new w.Event('input'));assert.equal(drawLog.filter(x=>x.image===captured).at(-1).alpha,1);
 backdropMarket.value='us';await backdropMarket.onchange();assert.deepEqual(backdropRequests,['/broadcast-data/popular/kr']);
 backdrop.value='none';await backdrop.onchange();assert.equal(backdropRequests.length,1);assert.deepEqual(captureCalls,[['popular','kr'],['popular','us']]);
 w.GaemiGTPEditorialWidgetSnapshot.capture=async()=>{throw Error('snapshot_blank');};
 backdrop.value='popular';await backdrop.onchange();assert.equal(rec.disabled,true,'blank original capture must never enable recording');assert.match(d.querySelector('[data-esh-background-status]').textContent,/PC 원본 위젯 영상/);
 backdrop.value='none';await backdrop.onchange();assert.equal(backdropRequests.length,1);
 const savedNow=w.Date.now;w.Date.now=()=>Date.parse('2026-12-29T08:00:00Z');
 const dates=[{time:'2026-12-29T09:00:00Z',title:'오늘 일정'},...Array.from({length:8},(_,i)=>({time:new Date(Date.parse('2027-01-04T01:00:00Z')+i*3600000).toISOString(),title:i?'경제지표 '+i:'경제지표 테스트'})),{time:'2027-01-15T04:00:00Z',title:'다음 일정'}];
 w.fetch=async(url)=>{backdropRequests.push(url);return {ok:true,json:async()=>({ok:true,items:dates})};};
 let scheduleCaptures=[];const tabs=['today','week','month','all'].map((value,i)=>({value,label:['오늘','주별','월별','전체'][i],rect:{x:i*220,y:60,width:220,height:64}}));
 w.GaemiGTPEditorialWidgetSnapshot.capture=async(kind,market,raw,rows,valid,tone,period)=>{assert.equal(kind,'schedule');scheduleCaptures.push([period,rows.length]);return [{taxonomy:captured,news:captured,geometry:{controls:{scheduleTabs:tabs},header:{x:0,y:0,width:880,height:50}}}];};
 backdrop.value='schedule';await backdrop.onchange();assert.equal(backdropRequests.at(-1),'/news/calendar/us');assert.equal(rec.disabled,false);assert.equal(painted.includes('경제지표 테스트'),false);assert.deepEqual(scheduleCaptures,[['week',8]]);
 const beforeTabs=backdropRequests.length;d.querySelector('[data-esh-schedule-period="all"]').click();await new Promise(r=>setTimeout(r,10));assert.deepEqual(scheduleCaptures.at(-1),['all',10]);assert.equal(backdropRequests.length,beforeTabs);assert.equal(d.querySelector('[data-esh-schedule-period="all"]').getAttribute('aria-pressed'),'true');
 d.querySelector('[data-esh-schedule-period="today"]').click();await new Promise(r=>setTimeout(r,10));assert.deepEqual(scheduleCaptures.at(-1),['today',1]);assert.equal(backdropRequests.length,beforeTabs);
 backdrop.value='none';await backdrop.onchange();w.Date.now=savedNow;
 // Local video is decoded and drawn as the muted background, never uploaded or mixed into audio.
 let videoPlay=0,videoPause=0;Object.defineProperties(w.HTMLVideoElement.prototype,{videoWidth:{get:()=>1080,configurable:true},videoHeight:{get:()=>1920,configurable:true},readyState:{get:()=>4,configurable:true},paused:{get(){return !this._playing;},configurable:true}});
 w.HTMLMediaElement.prototype.load=function(){if(this.getAttribute('src'))w.setTimeout(()=>this.onloadeddata?.(),0);};w.HTMLMediaElement.prototype.play=function(){this._playing=true;videoPlay++;return Promise.resolve();};w.HTMLMediaElement.prototype.pause=function(){this._playing=false;videoPause++;};
 const vf=d.querySelector('[data-esh-background-video]');Object.defineProperty(vf,'files',{value:[new w.File(['fixture'],'background.mp4',{type:'video/mp4'})]});
 const beforeVideo=backdropRequests.length;backdrop.value='video';await backdrop.onchange();const video=drawn.filter(x=>x instanceof w.HTMLVideoElement).at(-1);assert.ok(video&&video.muted&&video.loop&&video.volume===0);assert.ok(videoPlay>0);assert.equal(rec.disabled,false);assert.equal(backdropRequests.length,beforeVideo);assert.equal(d.querySelector('[data-esh-video-wrap]').hidden,false);
 backdrop.value='none';await backdrop.onchange();assert.ok(videoPause>0);assert.equal(video.hasAttribute('src'),false);
 // The original card header controls are functional in preview only;
 // switching tone does not alter the chosen colour semantics or article text.
 const tone=d.querySelector('[data-esh-tone]');
 assert.deepEqual(Array.from(tone.options,x=>x.value),['dark','gray','light']);
 tone.value='gray';tone.dispatchEvent(new w.Event('change'));assert.equal(fills.at(-1).fill,'#292b30');assert.equal(sample('공급망 진입 기대감').fill,'#909090');assert.equal(sample('현우산업').fill,'#f0818a');
 toggle.click();menu.querySelector('[data-esh-size-choice="1920"]').click();assert.equal(fills.at(-1).fill,'#292b30');assert.equal(fills.at(-1).width,1920);
 toggle.click();menu.querySelector('[data-esh-size-choice="1080"]').click();assert.equal(fills.at(-1).fill,'#292b30');assert.equal(fills.at(-1).height,1920);
 tone.value='light';tone.dispatchEvent(new w.Event('change'));
 assert.equal(sample('종목').fill,'#66686D');assert.equal(sample('왜 올랐을까?').fill,'#936800');assert.equal(sample('현우산업').fill,'#b94250');
 assert.equal(sample('공급망 진입 기대감').fill,'#35373a');assert.equal(fills.at(-1).fill,'#B4B0AD');
 assert.equal(tone.options[2].textContent,'웜그레이');
 toggle.click();menu.querySelector('[data-esh-size-choice="1920"]').click();assert.equal(fills.at(-1).fill,'#B4B0AD');assert.equal(fills.at(-1).width,1920);
 toggle.click();menu.querySelector('[data-esh-size-choice="1080"]').click();assert.equal(fills.at(-1).fill,'#B4B0AD');assert.equal(fills.at(-1).height,1920);
 tone.value='dark';tone.dispatchEvent(new w.Event('change'));
 assert.equal(sample('종목').fill,'#A9A9A9','dark main classification is gray');assert.equal(sample('왜 올랐을까?').fill,'#d4bd78','dark sub classification is yellow');assert.equal(sample('현우산업').fill,'#f0818a','dark portrait stock title matches broadcast pink');assert.equal(sample('공급망 진입 기대감').fill,'#909090','dark portrait caption returns to original gray');assert.equal(fills.at(-1).fill,'#0f1013');
 // Recording article titles use the same muted category palette in both aspect ratios.
 for (const [main,subject,fill] of [['시장','나스닥','#f0818a'],['업종','사이버보안','#6cc5a0'],['테마','AI 데이터센터','#80a9ef']]) {
  w.GaemiGTPEditorialShorts.select({id:'color-'+main},{subject,main,sub:'분석',keyword:'테스트 키워드',sectors:[],themes:[]});
  assert.equal(sample(subject).fill,fill,main+' portrait subject has no forced white');
  toggle.click();menu.querySelector('[data-esh-size-choice="1920"]').click();assert.equal(sample(subject).fill,fill,main+' landscape subject matches');
  toggle.click();menu.querySelector('[data-esh-size-choice="1080"]').click();
 }
 w.GaemiGTPEditorialShorts.select({id:'real-article'},{subject:'현우산업',main:'종목',sub:'왜 올랐을까?',direction:'up',keyword:'공급망 진입 기대감',sectors:['전자부품·디스플레이'],themes:['전자 PCB','자동차 전장']});
 let controlRequests=[];
 w.fetch=async url=>{controlRequests.push(url);return {ok:true,json:async()=>({ok:true,rank_as_of:'2026-12-29T15:30:00+09:00',items:Array.from({length:20},(_,i)=>({rank:i+1,name:'실제순위'+(i+1),change_pct:i+1}))})};};
 const geo={width:880,height:1000,header:{x:0,y:0,width:880,height:48},body:{x:0,y:48,width:880,height:952},controls:{market:{x:720,y:0,width:40,height:48},fold:{x:760,y:0,width:40,height:48},close:{x:800,y:0,width:40,height:48}},nodes:[]};
 w.GaemiGTPEditorialWidgetSnapshot.capture=async(kind,market,raw,rows,current,theme)=>{assert.equal(theme,tone.value);return [{taxonomy:captured,news:captured,geometry:geo}];};
 backdrop.value='popular';backdropMarket.value='kr';await backdrop.onchange();
 assert.equal(controlRequests.at(-1),'/broadcast-data/popular/kr');
 d.querySelector('[data-esh-widget-action="market"]').click();assert.ok(d.querySelector('[data-esh-widget-market-menu]'));
 d.querySelector('[data-esh-widget-market="us"]').click();await new Promise(r=>setTimeout(r,10));
 assert.equal(backdropMarket.value,'us');assert.equal(controlRequests.at(-1),'/broadcast-data/popular/kr');
 d.querySelector('[data-esh-widget-action="fold"]').click();assert.equal(d.querySelector('[data-esh-widget-action="fold"]').getAttribute('aria-expanded'),'false');
 d.querySelector('[data-esh-widget-action="fold"]').click();assert.equal(d.querySelector('[data-esh-widget-action="fold"]').getAttribute('aria-expanded'),'true');
 d.querySelector('[data-esh-widget-action="close"]').click();assert.equal(backdrop.value,'none');assert.equal(d.querySelector('[data-esh-widget-action="fold"]'),null);
 let topicSeen=false;w.GaemiGTPNewsData={getItems:()=>[{id:'topic_fixture'}]};
 const topicGeo={...geo,nodes:[{x:10,y:300,width:800,height:120},{x:10,y:530,width:800,height:100},{x:10,y:730,width:800,height:100}]};
 w.GaemiGTPEditorialWidgetSnapshot.capture=async(kind,market,raw,rows)=>{assert.equal(kind,'topics');assert.equal(raw,null);assert.equal(rows[0].id,'topic_fixture');topicSeen=true;return [{taxonomy:captured,news:captured,geometry:topicGeo}];};
 backdrop.value='topics';await backdrop.onchange();assert.equal(topicSeen,true);assert.equal(controlRequests.length,1,'topics uses current shared news data, never a new fetch');
 const topicDraw=drawLog.filter(x=>x.image===captured).at(-1).args;assert.equal(topicDraw[2],1080,'topic background retains original full-width scale');assert.ok(Math.abs(topicDraw[1]-1920*(.03-.08))<.001,'only topic background position changes');
 backdrop.value='none';await backdrop.onchange();
 
 const mode=d.querySelector('[data-esh-mode]'),gen=d.querySelector('[data-esh-generate]'),ai=d.querySelector('[data-esh-ai-script]'),playButton=d.querySelector('[data-esh-play]');
 let aiCalls=0;
 w.fetch=async(url,opts)=>{aiCalls++;assert.equal(url,'/admin/news?view=short-script');assert.equal(opts.method,'POST');assert.equal(JSON.parse(opts.body).title,'현우산업');return {ok:true,json:async()=>({ok:true,script:'야그들아, 현우산업은 공급망 진입 기대감이 있었어.',used:1,limit:50})};};
 script.value='내 멘트';script.dispatchEvent(new w.Event('input'));assert.equal(mode.value,'custom');
 assert.equal(d.querySelector('[data-esh-subject]').textContent,'미국 국채금리');assert.equal(directFields.hidden,false);
 assert.equal(sample('금리 상승').font, portraitInitial[3].font);assert.equal(sample('금리 상승').fill,'#909090');
 assert.equal(sample('미국 국채금리').fill,'#E0E0E0');assert.equal(sample('미국 국채금리').x,0);assert.ok(sample('미국 국채금리').y<sample('경제상식').y);
 assert.equal(parseFloat(sample('미국 국채금리').font.split(' ')[1]),170);
 const longQuestion='미국 국채금리가 오르면 왜 나스닥이 하락할까 그 이유를 쉽게 한 번 알아보자';
 before=fontSamples.length;directSet('subject',longQuestion);const questionLines=fontSamples.slice(before).filter(p=>p.fill==='#E0E0E0');
 assert.ok(questionLines.length>=2&&questionLines.length<=3);assert.equal(questionLines.map(p=>p.t).join(' '),longQuestion);assert.ok(questionLines.every(p=>p.y<sample('경제상식').y&&p.x===0));directSet('subject','미국 국채금리');
 playButton.click();assert.equal(lastDirect,'내 멘트');assert.ok([...directFields.querySelectorAll('input,textarea')].every(el=>el.disabled));report('finished');
 assert.ok([...directFields.querySelectorAll('input,textarea')].every(el=>!el.disabled));
 mode.value='article';mode.dispatchEvent(new w.Event('change'));assert.equal(script.value,'내 멘트');assert.equal(d.querySelector('[data-esh-subject]').textContent,'현우산업');assert.equal(aiCalls,0);
 playButton.click();assert.equal(lastDirect,'');report('finished');
 const full=d.querySelector('[data-esh-full-speech]');assert.equal(full.checked,true);
 full.checked=true;full.dispatchEvent(new w.Event('change'));
 playButton.click();assert.equal(lastFull,true);assert.equal(lastStock,undefined);assert.equal(full.disabled,true);
 report('speaking');let phraseAt=painted.length,positionAt=translations.length;report('mouth','open',{symbol:'word:0',name:'삼십',age:.12,remaining:1});
 assert.ok(painted.slice(phraseAt).includes('삼십'));assert.equal(sample('삼십').fill,'#b8b8b8','only full-word pop uses soft white');assert.ok(painted.slice(phraseAt).includes('공급망 진입 기대감'),'full word mode preserves the fixed lower caption');assert.ok(translations.slice(positionAt).some(([x,y])=>x===540&&Math.abs(y-1920*.615)<8),'word uses the existing stock pop position');
 report('mouth','open',{symbol:'word:1',name:'퍼센트',age:.12,remaining:1});assert.ok(painted.includes('퍼센트'));
 report('finished');assert.equal(full.disabled,false);assert.ok(painted.includes('공급망 진입 기대감'));
 full.checked=false;full.dispatchEvent(new w.Event('change'));
 playButton.click();assert.equal(lastFull,false);assert.equal(lastStock,undefined);report('speaking');
 const offAt=painted.length;report('mouth','open',{symbol:'word:0',name:'팝없음확인',age:.12,remaining:1});
 assert.ok(!painted.slice(offAt).includes('팝없음확인'),'disabling full pop never falls back to partial pop');report('finished');
 mode.value='gaemirong';mode.dispatchEvent(new w.Event('change'));assert.equal(playButton.disabled,true);assert.equal(aiCalls,0);
 await gen.onclick();assert.equal(aiCalls,1);assert.match(ai.value,/야그들아/);assert.equal(d.querySelector('[data-esh-subject]').textContent,'현우산업');assert.equal(d.querySelector('[data-esh-keyword]').textContent,'공급망 진입 기대감');
 playButton.click();assert.equal(lastDirect,ai.value);report('finished');assert.equal(aiCalls,1);
 mode.value='article';mode.dispatchEvent(new w.Event('change'));assert.equal(playButton.disabled,false);assert.equal(aiCalls,1);
 mode.value='gaemirong';mode.dispatchEvent(new w.Event('change'));assert.match(ai.value,/야그들아/);assert.equal(aiCalls,1);
 mode.value='article';mode.dispatchEvent(new w.Event('change'));
 const stationary=sample('전자'),staticHeading=sample('업종');
 await new Promise(r=>setTimeout(r,70));
 assert.notEqual(sample('전자').y,stationary.y,'visible idle preview animates even without local TTS');
 assert.equal(sample('업종').y,staticHeading.y,'idle animation leaves headings fixed');
 const marketArticle={id:'market-indicator-test',markets:['나스닥','미 국채','달러']};
 const marketMeta={subject:'나스닥 · 미 국채 · 달러',main:'시장',sub:'지표',keyword:'시카고 PMI 발표'};
 w.GaemiGTPEditorialShorts.select(marketArticle,marketMeta);
 assert.equal(d.querySelector('[data-esh-subject]').textContent,'나스닥');
 assert.deepEqual(marketArticle.markets,['나스닥','미 국채','달러']);
 assert.equal(marketMeta.subject,'나스닥 · 미 국채 · 달러');
 assert.equal(sample('시장').fill,'#A9A9A9');assert.equal(sample('지표').fill,'#d4bd78');
 w.GaemiGTPEditorialShorts.select({id:'market-close-test',markets:['나스닥','다우존스'],ai:{market:true,name:'미장 마감시황'}},{subject:'미장 마감시황',main:'시장',sub:'지수',keyword:'마감시황'});
 assert.equal(d.querySelector('[data-esh-subject]').textContent,'미장 마감시황');
 dom.window.close();
});

test('recording rank snapshot renders the same PC widget DOM without mounting or polling',()=>{
 const dom=new JSDOM('<html data-workspace-kind="editorial" data-recording-snapshot><body><div id="pop"></div><div id="sec"></div><div id="sched"></div></body></html>',{url:'https://example.test/editorial',runScripts:'outside-only',pretendToBeVisual:true});
 const w=dom.window,d=w.document;let requests=0,timers=0;
 w.fetch=async()=>{requests++;throw Error('should not request');};
 const oldInterval=w.setInterval;w.setInterval=(...args)=>{timers++;return oldInterval.apply(w,args);};
 w.GaemiGTPUsNewsAi={keywordsFor:()=>['AI 수요 증가']};
 w.eval(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js','utf8'));
 w.eval(readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8'));
 w.eval(readFileSync('frontend/widgets/industry/rising-sector-widget.js','utf8'));
 w.eval(readFileSync('frontend/widgets/schedule/schedule.js','utf8'));
 const markup=w.GaemiGTPWidgetDock.recordingWidgetCardMarkup;
 assert.equal(markup('missing'),null);
 d.querySelector('#pop').innerHTML=markup('kr-popular');d.querySelector('#sec').innerHTML=markup('rising-sector');d.querySelector('#sched').innerHTML=markup('schedule');
 const rows=Array.from({length:20},(_,i)=>({rank:i+1,name:'종목'+(i+1),symbol:'FIX'+i,change_pct:i+1,sector:'반도체',themes:['AI']}));
 const pop=d.querySelector('#pop [data-kr-popular-target]');
 const newsRows=rows.map((r,i)=>({id:'article'+i,name:r.name,symbol:r.symbol,keyword:'기사 '+i,sector:r.sector,themes:r.themes,published_at:new Date(Date.now()-61000-i*1000).toISOString()}));
 const newsData={mode:'company_news',items:newsRows};
 assert.equal(w.GaemiGTPPopularWidgetSnapshot.render(pop,newsData,'us',0,'taxonomy'),true);
 assert.ok(pop.classList.contains('kr-popular--typography'));assert.equal(pop.closest('[data-central-widget-id]').dataset.centralWidgetId,'kr-popular');assert.equal(pop.querySelector('.gtv-head').style.display,'');assert.equal(pop.querySelector('[data-kr-popular-title]').textContent,'미국 주요 종목 뉴스');assert.ok(pop.querySelector('[data-kr-popular-close]'));assert.equal(pop.querySelectorAll('#krPopularRows .market-stock-row').length,10);
 assert.equal(pop.querySelector('.kr-popular__rate'),null);assert.equal(pop.querySelectorAll('#krPopularRows .market-stock-rank').length,0);assert.deepEqual([...pop.querySelectorAll('#krPopularRows .kr-popular__ticker')].map(x=>x.textContent),Array.from({length:10},(_,i)=>'FIX'+i));assert.equal(pop.querySelector('.kr-popular__taxonomy').hidden,false);
 assert.equal(pop.querySelector('.kr-popular__group-label').textContent,'인기 종목');assert.equal(pop.querySelector('[data-kr-popular-group-head]').hidden,true);
 assert.equal(pop.querySelector('.kr-popular__article-age').textContent,'1분전');
 assert.ok(readFileSync('frontend/editorial-widget-snapshot.js','utf8').includes("kind==='popular'?(market==='us'?1:"));
 assert.equal(pop.querySelectorAll('#krPopularRows > .kr-popular__hero').length,1);
 assert.equal(w.GaemiGTPPopularWidgetSnapshot.render(pop,newsData,'us',4,'news'),true);
 assert.equal(pop.querySelector('.market-stock-name').textContent,'종목1');assert.equal(pop.querySelectorAll('#krPopularRows .kr-popular__ticker').length,10);assert.equal(pop.querySelector('.kr-popular__taxonomy').hidden,false);assert.equal(pop.querySelector('.kr-popular__issue').hidden,false);
 assert.equal(w.GaemiGTPPopularWidgetSnapshot.render(pop,newsData,'us',1,'taxonomy',5),true);
 assert.deepEqual([...pop.querySelectorAll('#krPopularRows .kr-popular__ticker')].map(x=>x.textContent),Array.from({length:10},(_,i)=>'FIX'+i));
 assert.equal(w.GaemiGTPPopularWidgetSnapshot.render(pop,newsData,'us',0,'taxonomy',11),true);
 assert.deepEqual([...pop.querySelectorAll('#krPopularRows .kr-popular__ticker')].map(x=>x.textContent),Array.from({length:10},(_,i)=>'FIX'+i));
 // Use the existing news-page logo data, not a newly invented ticker icon.
 w.eval(readFileSync('frontend/shell/left-market-sidebar/stock-marks.js','utf8'));
 w.eval(readFileSync('frontend/js/ticker-marks.js','utf8'));
 const logoData={...newsData,items:[{...newsRows[0],id:'tsla-logo',symbol:'TSLA'},...newsRows.slice(1)]};
 assert.equal(w.GaemiGTPPopularWidgetSnapshot.render(pop,logoData,'us'),true);
 const logo=pop.querySelector('.kr-popular__ticker');assert.equal(logo.title,'TSLA');assert.ok(logo.classList.contains('kr-popular__ticker--logo'));assert.equal(logo.querySelector('path').getAttribute('d'),w.GaemiGTPStockMarks.TSLA.path);
 const secData={ok:true,market:'us',source:'kis:regular-etf+registered-cap-holdings',sector_count:22,valid_count:22,fetched_at:new Date().toISOString(),as_of:new Date().toISOString(),items:[1,2,3].map(rank=>({rank,name:'섹터'+rank,change_pct:4-rank,stocks:rows.slice(0,3)}))};
 const sec=d.querySelector('#sec [data-central-widget-id]');assert.equal(w.GaemiGTPRisingSectorWidget.renderSnapshot(sec,secData,'us',2,[]),true);
 assert.ok(sec.querySelector('.gswr-shared-roll'));assert.equal(sec.querySelector('.gswr-head .gsc-head__title').textContent,'강세·약세 업종');assert.ok(sec.querySelector('[data-central-widget-remove]'));assert.equal(sec.querySelector('[data-gswr-market=us]').getAttribute('aria-pressed'),'true');assert.equal(sec.querySelector('.gswr-rank').textContent,'3위');assert.equal(sec.querySelector('.gswr-name').textContent,'섹터3');assert.equal(sec.querySelectorAll('.gswr-stock').length,3);
 assert.equal(w.GaemiGTPRisingSectorWidget.renderSnapshot(sec,{...secData,market:'kr'},'us',0,[]),false);
 const schedule=d.querySelector('#sched [data-schedule-root]');
 assert.equal(w.GaemiGTPSchedule.renderSnapshot(schedule,[{time:'2027-01-04T01:00:00Z',title:'경제지표 테스트',actual:'2.1%',forecast:'2.0%',previous:'1.9%'}],Date.parse('2027-01-04T01:00:00Z')),true);
 assert.equal(schedule.closest('[data-central-widget-id]').querySelector('.gsc-head__title').textContent,'주요일정');
 assert.equal(schedule.querySelector('.gsc-tab.is-active').textContent,'주별');
 assert.equal(schedule.querySelector('.gsc-name').textContent,'경제지표 테스트');
 assert.ok(schedule.textContent.includes('2.1%')&&schedule.textContent.includes('2.0%')&&schedule.textContent.includes('1.9%'));
 const allSchedule=Array.from({length:9},(_,i)=>({time:new Date(Date.parse('2027-01-04T01:00:00Z')+i*86400000).toISOString(),title:'실제일정'+i}));
 assert.equal(w.GaemiGTPSchedule.renderSnapshot(schedule,allSchedule,Date.parse('2027-01-04T01:00:00Z'),'all'),true);assert.equal(schedule.querySelectorAll('.gsc-name').length,9);assert.equal(schedule.querySelector('.gsc-tab.is-active').textContent,'전체');
 assert.equal(requests,0);assert.equal(timers,0);dom.window.close();
});

test('recording background keeps original header and uses staggered original roll transitions',()=>{
 const src=readFileSync('frontend/editorial-shorts.js','utf8');
 const api=Function(src.slice(src.indexOf('function bgFrameState('),src.indexOf('function renderCanvas('))+';return {bgFrameState,drawWidgetBackground};')();
 const a={width:100,height:200,id:'a'},b={width:100,height:200,id:'b'},base={width:100,height:200,id:'clean'};
 const motion={periodMs:10000,switchOffsetMs:780,out:{durationMs:550,delayStepMs:35,translateYPercent:-115,easing:'cubic-bezier(.4,0,.7,.3)'},in:{durationMs:850,delayStepMs:115,translateYPercent:115,easing:'cubic-bezier(.2,.8,.2,1)'}};
 const geo={width:100,height:200,header:{x:0,y:0,width:100,height:20},body:{x:0,y:20,width:100,height:180},nodes:[{x:0,y:50,width:100,height:30},{x:0,y:100,width:100,height:30}],motion};
 const frame=img=>({taxonomy:img,news:img,geometry:{taxonomy:geo,news:geo},base:{taxonomy:base,news:base}});
 const bg={kind:'sector',frames:[frame(a),frame(b)]};
 let draws=[];const ctx={save(){},restore(){},beginPath(){},rect(){},clip(){},drawImage(...args){draws.push({args,alpha:this.globalAlpha});}};
 api.drawWidgetBackground(ctx,bg,100,200,9000);
 assert.equal(draws.length,1);assert.equal(draws[0].args[0],a);
 draws=[];api.drawWidgetBackground(ctx,bg,100,200,10200);
 assert.equal(draws[0].args[0],base);assert.equal(draws[1].args[0],a);
 assert.ok(draws[1].args[6]<56);assert.ok(draws[2].args[6]<106);assert.ok(56-draws[1].args[6]>106-draws[2].args[6],'original staggered exit');
 draws=[];api.drawWidgetBackground(ctx,bg,100,200,11000);
 assert.equal(draws[0].args[0],base);assert.equal(draws[1].args[0],b);assert.ok(draws[1].args[6]>56);
 draws=[];api.drawWidgetBackground(ctx,bg,100,200,12500);
 assert.equal(draws.length,1);assert.equal(draws[0].args[0],b);
 draws=[];api.drawWidgetBackground(ctx,{...bg,folded:true},100,200,12500);
 assert.equal(draws[0].args[4],20,'folding draws only measured original header');
 const tall={width:100,height:450};const schedule={kind:'schedule',frames:[{taxonomy:tall,geometry:{header:{x:0,y:0,width:100,height:20},captureScale:1,controls:{scheduleTabs:[{value:'all',rect:{x:75,y:20,width:25,height:20}}]}}}]};
 draws=[];api.drawWidgetBackground(ctx,schedule,100,200,1200);assert.equal(draws.length,2);const originalHeader=draws[0].args.slice(),initialY=draws[1].args[2];draws=[];api.drawWidgetBackground(ctx,schedule,100,200,12000);assert.deepEqual(draws[0].args,originalHeader);assert.ok(draws[1].args[2]>initialY,'long calendar scrolls beneath fixed tabs');
});

test('all original recording widgets mask header and calendar tabs without altering edit controls or rows',()=>{
 const src=readFileSync('frontend/editorial-shorts.js','utf8');
 const api=Function(src.slice(src.indexOf('function bgFrameState('),src.indexOf('function renderCanvas('))+';return {drawWidgetBackground};')();
 const image={width:200,height:400,id:'original'},geo={header:{x:0,y:4,width:200,height:20},body:{x:0,y:24,width:200,height:376},nodes:[]};
 let calls=[];const ctx={save(){calls.push(['save']);},restore(){calls.push(['restore']);},beginPath(){},rect(...r){calls.push(['clipRect',...r]);},clip(){},drawImage(...a){calls.push(['draw',...a]);}};
 for(const market of ['kr','us']){
  for(const kind of ['popular','sector','topics','schedule']){
   const geometry=kind==='schedule'?{...geo,controls:{scheduleTabsBar:{x:0,y:24,width:200,height:24},scheduleTabs:[{value:'all',rect:{x:0,y:26,width:40,height:20}}]}}:geo;
   const bg={kind,market,frames:[{taxonomy:image,news:image,geometry:{taxonomy:geometry,news:geometry}}]};
   calls=[];api.drawWidgetBackground(ctx,bg,100,200,1000,false);const edit=calls.slice();assert.ok(edit.length>=1);
   calls=[];api.drawWidgetBackground(ctx,bg,100,200,1000,true);
   const y=kind==='schedule'?30:18;
   assert.deepEqual(calls,[['save'],['clipRect',0,y,100,200-y],...edit,['restore']],kind+' preserves row coordinates');
   calls=[];api.drawWidgetBackground(ctx,{...bg,folded:true},100,200,1000,true);assert.equal(calls.length,0);
   calls=[];api.drawWidgetBackground(ctx,{...bg,folded:true},100,200,1000,false);assert.ok(calls.length>0);
  }
 }
 // Long calendar scroll geometry is unchanged, but neither header nor period tabs appear.
 const tall={width:100,height:450},schedule={kind:'schedule',frames:[{taxonomy:tall,geometry:{header:{x:0,y:0,width:100,height:20},captureScale:1,controls:{scheduleTabsBar:{x:0,y:20,width:100,height:20},scheduleTabs:[{value:'all',rect:{x:75,y:20,width:25,height:20}}]}}}]};
 calls=[];api.drawWidgetBackground(ctx,schedule,100,200,12000,false);const edit=calls.slice();assert.equal(edit.length,2);
 calls=[];api.drawWidgetBackground(ctx,schedule,100,200,12000,true);assert.deepEqual(calls,[['save'],['clipRect',0,46,100,154],...edit,['restore']]);
 assert.ok(src.includes("hideWidgetChrome:phase==='loading'||phase==='speaking'||Boolean(recording)||finalizing"));
 assert.ok(readFileSync('frontend/editorial-widget-snapshot.js','utf8').includes("controls.scheduleTabsBar=rect(host.querySelector('.gsc-tabs'))"));
});

test('recorded center news ranking uses the same actual card width as popularity',()=>{
 const src=readFileSync('frontend/editorial-widget-snapshot.js','utf8');
 const body=src.slice(src.indexOf('function pcWidth('),src.indexOf('function contents('));
 for(const width of [360,420,480]){
  const layout=Function('localStorage','const VIEWPORT_WIDTH=1920,PC_PANEL_DEFAULT=360;'+body+';return cardLayout;')({getItem:()=>String(width)});
  assert.equal(layout('topics').width-24,layout('popular').width-16,'same inner card width after original center and side-slot padding');
  assert.equal(layout('topics').where,'center','keep original center widget markup and responsive styles');
 }
});

test('recording news-topic snapshot reuses original center card, ranker and three-category question without polling',()=>{
 const dom=new JSDOM('<html data-workspace-kind="editorial" data-recording-snapshot><body><div id="centralWidgetDockBody"></div></body></html>',{url:'https://example.test/editorial',runScripts:'outside-only',pretendToBeVisual:true});
 const w=dom.window,d=w.document;let requests=0,timers=0;
 w.fetch=async()=>{requests++;throw Error('unexpected request');};
 const oldInterval=w.setInterval;w.setInterval=(...args)=>{timers++;return oldInterval.apply(w,args);};
 w.eval(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js','utf8'));
 w.eval(readFileSync('frontend/shell/center-chat/home-topics.js','utf8'));
 w.eval(readFileSync('frontend/widgets/industry/industry-widget.js','utf8'));
 d.querySelector('#centralWidgetDockBody').innerHTML=w.GaemiGTPWidgetDock.recordingWidgetCardMarkup('industry');
 const target=d.querySelector('[data-industry-widget-target]');
 const now=new Date().toISOString(),rows=[0,1,2].map(i=>({id:'topic-'+i,published_at:now,related_sectors:['반도체','반도체',i===2?'전력·전기설비':'AI·소프트웨어'],related_themes:['HBM',i===2?'전력망':'AI 가속기'],tickers:[i===2?'AAPL':'NVDA'],stock_name:i===2?'애플':'엔비디아'}));
 const ranked=w.GaemiGTPNewsTopicRanking.rank(rows,Date.now());
 for(const [kind,label] of [['sector','섹터'],['theme','업종'],['stock','종목']]){
  assert.equal(w.GaemiGTPIndustryWidget.renderNewsTopicSnapshot(target,ranked,kind),true);
  assert.equal(target.querySelector('.industry-news-topic-question').textContent,'어떤 '+label+' 뉴스가 가장 많았나요?');
  assert.equal(target.querySelectorAll('.industry-news-topic-line').length,ranked[kind].length);
  assert.deepEqual([...target.querySelectorAll('.industry-news-topic-word')].map(x=>x.textContent),Array.from(ranked[kind],x=>x.label));
  assert.ok(target.querySelector('.industry-sector-control'));assert.equal(target.querySelector('[data-sector-fold]').getAttribute('aria-expanded'),'true');
  assert.equal(target.querySelector('[data-sector-market="news-topics"]').getAttribute('aria-pressed'),'true');
 }
 assert.equal(target.querySelectorAll('.industry-news-topics').length,1);assert.equal(requests,0);assert.equal(timers,0);
 dom.window.close();
});

test('editorial short script is isolated, free model only, and reserves at most 50 requests per UTC day',async()=>{
 const { makeShortScript, shortScriptStatus, SHORT_MODEL }=await import('../functions/_lib/editorial-short-script.js');
 const { onRequest }=await import('../functions/admin/news.js');
 const auth=await onRequest({request:new Request('https://example.test/admin/news?view=short-script',{method:'POST'}),env:{}});
 assert.equal(auth.status,403);
 let state=null,etag=0,requests=0;
 const env={OPENROUTER_API_KEY:'test-key',DATA_R2:{
  get:async key=>{assert.equal(key,'private/editorial/short-script-quota.json');return state?{etag:String(etag),json:async()=>({...state})}:null;},
  put:async(key,value,opts)=>{assert.equal(key,'private/editorial/short-script-quota.json');assert.deepEqual(opts.onlyIf,state?{etagMatches:String(etag)}:{etagDoesNotMatch:'*'});state=JSON.parse(value);etag++;return {etag:String(etag)};}
 }};
 const body={title:'현우산업',text:'공급망 진입 기대감으로 상승했다.'},now=new Date('2026-12-29T08:00:00Z');
 const fetcher=async(url,opts)=>{requests++;assert.equal(url,'https://openrouter.ai/api/v1/chat/completions');const v=JSON.parse(opts.body);assert.equal(v.model,SHORT_MODEL);assert.equal(SHORT_MODEL,'nvidia/nemotron-3.5-super-vl:free');assert.equal(v.provider.allow_fallbacks,false);assert.equal(v.reasoning.enabled,false);assert.equal(v.reasoning.exclude,true);assert.deepEqual(v.provider.max_price,{prompt:0,completion:0,request:0});assert.equal(v.models,undefined);assert.equal(v.stream,false);assert.match(v.messages[1].content,/공급망 진입 기대감/);return Response.json({choices:[{finish_reason:'stop',message:{content:'야그들아, 공급망 진입 기대감으로 올랐어.'}}]});};
 assert.equal((await makeShortScript(body,{},fetcher,now)).status,503);assert.equal(requests,0);assert.equal(state,null);
 let result=await makeShortScript(body,env,fetcher,now);assert.equal(result.status,200);assert.equal((await result.json()).used,1);assert.equal(requests,1);
 state.count=49;result=await makeShortScript(body,env,async()=>{requests++;return new Response('',{status:429});},now);assert.equal(result.status,429);assert.equal(state.count,50);
 result=await makeShortScript(body,env,fetcher,now);assert.equal(result.status,429);assert.equal((await result.json()).error,'short_daily_limit');assert.equal(requests,2);
 result=await makeShortScript(body,env,fetcher,new Date('2026-12-30T00:00:00Z'));assert.equal(result.status,200);assert.equal(state.count,1);assert.equal(requests,3);
 result=await makeShortScript(body,env,async()=>new Response('',{status:404}),new Date('2026-12-30T00:00:00Z'));assert.equal(result.status,503);const rejected=await result.json();assert.equal(rejected.error,'short_model_unavailable');assert.equal(rejected.provider_status,404);
 const before=state.count;
 const status=await shortScriptStatus(env,async(url,opts)=>{assert.equal(url,'https://openrouter.ai/api/v1/key');assert.equal(opts.method,'GET');return Response.json({data:{label:'private',is_free_tier:true,limit:0,usage:0,free_model_daily_requests:{used:3,limit:50,remaining:47}}});});
 const statusData=await status.json();assert.equal(statusData.daily_remaining,47);assert.equal(statusData.credit_limit,0);assert.equal(statusData.usage,0);assert.equal(statusData.label,undefined);assert.equal(state.count,before);
 const limited=await makeShortScript(body,env,async()=>Response.json({error:{metadata:{limit_source:'openrouter_new_account',provider_code:429,raw:'secret'}}},{status:429,headers:{'Retry-After':'30'}}),new Date('2026-12-30T00:00:00Z'));let ld=await limited.json();assert.equal(ld.limit_source,'openrouter_new_account');assert.equal(ld.retry_after_seconds,30);assert.equal(ld.raw,undefined);
 const truncated=await makeShortScript(body,env,async(_url,opts)=>{const req=JSON.parse(opts.body);assert.equal(req.max_tokens,2000);assert.equal(req.reasoning.exclude,true);return Response.json({model:'free-test',choices:[{finish_reason:'length',message:{content:''}}]});},new Date('2026-12-30T00:00:00Z'));assert.equal((await truncated.json()).error,'short_output_truncated');
 const empty=await makeShortScript(body,env,async()=>Response.json({model:'free-test',choices:[{finish_reason:'stop',message:{content:'<think>private</think>'}}]}),new Date('2026-12-30T00:00:00Z'));assert.equal((await empty.json()).error,'short_output_empty');
 const parts=await makeShortScript(body,env,async()=>Response.json({model:'free-test',choices:[{finish_reason:'stop',message:{content:[{type:'reasoning',text:'private'},{type:'text',text:'야그들아, 공급망 진입 기대감으로 올랐어.'}]}}]}),new Date('2026-12-30T00:00:00Z'));assert.equal((await parts.json()).script,'야그들아, 공급망 진입 기대감으로 올랐어.');
});


test('only the two replacement KRX cards get Nasdaq-sized headline typography',()=>{
 const css=readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css','utf8');
 const rules=css.slice(css.indexOf('/* The two replacement index cards'),css.indexOf('/* Broadcast market cards: all smaller market headlines'));
 assert.match(rules,/\[data-central-widget-id="kospi-index"\],\[data-central-widget-id="kosdaq-index"\]/);
 assert.match(rules,/font-size:21px!important;line-height:24px!important/);
 assert.match(rules,/> \[data-market-tags\]\{font-size:21px;line-height:24px;font-weight:400/);
 assert.match(rules,/grid-template-rows:24px 24px 24px!important/);
 assert.doesNotMatch(rules,/\[data-central-widget-id="qqq"\]|--gtp-quote-size:/);
});


test('Nasdaq only: four central headlines fit the existing two-cell card',()=>{
 const css=readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css','utf8');
 const block=css.slice(css.indexOf('/* QQQ broadcast market news:'),css.indexOf('/* Broadcast shell: hide'));
 assert.match(block,/\[data-central-widget-id="qqq"\] > \[data-market-tags="nasdaq-list"\]\{\s*display:grid;grid-template-rows:repeat\(3,max-content\);gap:4px;align-content:end;align-self:stretch;/);
 assert.match(block,/\.us-board-news-row\{font-size:21px;line-height:24px;font-weight:400\}/);
 assert.match(block,/height:180px;min-height:180px;grid-template-rows:24px 24px minmax\(0,1fr\)/);
 assert.match(block,/grid-template-rows:repeat\(4,max-content\);gap:2px/);
 assert.ok(4*24+3*2 <= 180-2*10-2*24-2*4,'four full-size rows fit the existing card after padding and quote rows');
});

test('broadcast market single headlines share Nasdaq 21px regular typography in all three placements',()=>{
 const css=readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css','utf8');
 const block=css.slice(css.indexOf('/* Broadcast market cards: all smaller market headlines'));
 assert.match(block,/^@media \(min-width: 768px\)/m);
 assert.match(block,/:root\[data-broadcast-market-layout\] :is\(#centralWidgetDockBody, #leftMarketSidebar \[data-portable-widget-slot="left"\], #rightPanelContent > \[data-portable-widget-slot="right"\]\) > \.central-widget-card--kospi\[data-central-widget-id\]:not\(\[data-industry-market-embedded\]\)/);
 assert.match(block,/:is\(\.central-widget-card__kospi-title, \.central-widget-card__kospi-change\)\s*\{\s*font-size: 21px !important;\s*line-height: 24px !important;/);
 assert.match(block,/> :is\(\[data-market-tags\]:not\(\[data-market-tags="nasdaq-list"\]\), \[data-qqq-reason\]\)\s*\{\s*font-size: 21px !important;\s*line-height: 24px !important;\s*font-weight: 400 !important;/);
 assert.match(block,/:not\(:has\(> \[data-market-tags="nasdaq-list"\]\)\)\s*\{\s*grid-template-rows: 24px 24px 24px !important;\s*row-gap: 0 !important;\s*padding-block: 7px !important;/);
 assert.doesNotMatch(block,/__kospi-market strong|--gtp-quote-size:|\.ai-stock-keyword-age|font-weight: 700|grid-template-columns:|^\s*height:/m);
 assert.equal(3*24+2*7,86,'all three lines fit existing card height without shrinking');
});


test('US standard map floats only readable stock name and return pairs with a continuous phase',()=>{
  const css=readFileSync('frontend/widgets/industry/industry-widget.css','utf8');
  const js=readFileSync('frontend/shell/left-market-sidebar/market-sidebar.js','utf8');
  assert.match(js,/const standardUsMap = Boolean\(list\.parentElement\?\.classList\?\.contains\('industry-sector-us-standard'\)\)/);
  const start=js.indexOf("else if(standardUsMap&&label.mode==='full'");
  const end=js.indexOf("tile.setAttribute('aria-label', tile.title)",start);
  assert.ok(start>0&&end>start);
  const dom=new JSDOM('<section class="industry-sector-us-standard"><div id="marketIndustryMap"><button class="industry-map-stock"><span class="industry-map-stock-name">엔비디아</span><span class="industry-map-stock-change">+1.02%</span><span class="industry-map-stock-logo"></span></button></div></section>',{runScripts:'outside-only'});
  const w=dom.window,d=w.document,tile=d.querySelector('button');
  const mark=w.eval('(tile,standardUsMap,label,h,cell,stockPctFor,performance)=>{'+js.slice(start,end).replace(/^else if/,'if')+'}');
  const stock={item:{stock:{symbol:'NVDA'}}};
  mark(tile,true,{mode:'full'},100,stock,()=>1.02,{now:()=>1000});
  const selector='.industry-sector-us-standard #marketIndustryMap .us-standard-paired-float>:is(.industry-map-stock-name,.industry-map-stock-change)';
  assert.equal(d.querySelectorAll(selector).length,2);
  assert.equal(tile.matches(selector),false);
  assert.equal(tile.querySelector('.industry-map-stock-logo').matches(selector),false);
  assert.equal(tile.style.getPropertyValue('--us-board-float-low'),'-3px');
  const first=parseFloat(tile.style.getPropertyValue('--us-board-float-delay'));
  mark(tile,true,{mode:'full'},100,stock,()=>1.02,{now:()=>1200});
  const next=parseFloat(tile.style.getPropertyValue('--us-board-float-delay'));
  assert.ok(Math.abs(((first-next+3.6)%3.6)-.2)<1e-8,'repaint phase advances with elapsed time');
  tile.classList.remove('us-standard-paired-float');
  for(const [standard,mode,pct,rateOnly] of [[false,'full',1,false],[true,'none',1,false],[true,'full',null,false],[true,'full',1,true]]){
    tile.classList.toggle('industry-map-stock-rate-only',rateOnly);
    mark(tile,standard,{mode},50,stock,()=>pct,{now:()=>1000});
    assert.equal(tile.classList.contains('us-standard-paired-float'),false);
  }
  assert.ok(css.includes(selector+' {'));
  assert.match(css.slice(css.indexOf('/* Standard US stock map: drift')), /animation: us-board-center-pair-float 3\.6s ease-in-out infinite;[\s\S]*@media\(prefers-reduced-motion:reduce\)[\s\S]*\{animation:none\}/);
  dom.window.close();
});

test('KR sector news matches own Korean sector and date only',()=>{
 const dom=new JSDOM('<div class="card"><div data-gswr-content></div></div>',{url:'https://example.test/broadcast',runScripts:'outside-only',pretendToBeVisual:true}),w=dom.window,d=w.document;
 w.fetch=()=>{throw Error('must reuse data')};
 const now=Date.now(),at=new Date(now-1000).toISOString(),day='2026-12-30',stock=(symbol,name)=>({symbol,name,change_pct:1});
 const data={ok:true,market:'kr',source:'kis:etf-multprice+component-stock-price',sector_count:17,valid_count:17,session_date:day,fetched_at:at,items:[
 {rank:1,code:'305720',name:'2차전지',change_pct:3,stocks:[stock('373220','LG에너지솔루션'),stock('247540','에코프로비엠'),stock('450080','에코프로머티')]},
 {rank:2,code:'091160',name:'반도체',change_pct:2,stocks:[stock('005930','삼성전자'),stock('000660','SK하이닉스'),stock('042700','한미반도체')]},
 {rank:3,code:'445290',name:'로봇',change_pct:1,stocks:[stock('108490','로보티즈'),stock('466100','클로봇'),stock('277810','레인보우로보틱스')]}]};
 const own={source:'개미지티피',main_category:'업종',category:'왜 올랐어?',market:'kr',sector_code:'305720',industries:['2차전지'],session_date:day,published_at:at};
 const news=[{...own,keyword:'전기차 수요 관련 상승'},{...own,market:'us',keyword:'미국 기사는 제외'},{...own,sector_code:'091160',keyword:'다른 업종 제외'},{...own,session_date:'2026-12-29',keyword:'전일 제외'},{...own,main_category:'종목',keyword:'개별 회사 제외'}];
 w.eval(readFileSync('frontend/widgets/industry/rising-sector-widget.js','utf8'));
 const card=d.querySelector('.card');assert.equal(w.GaemiGTPRisingSectorWidget.renderSnapshot(card,data,'kr',0,news),true);
 assert.deepEqual([...card.querySelectorAll('.gswr-sector-news-text')].map(x=>x.textContent),['전기차 수요 관련 상승']);
 assert.equal(card.querySelectorAll('.gswr-stock').length,3);dom.window.close();
});


test('KR rising sector polls one-minute rank-only data and reads one asynchronous refresh, US stays two-minute frontend polling', async t=>{
 const dom=new JSDOM('<aside id="leftMarketSidebar"><div class="flex-1 overflow-y-auto"></div></aside><main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main><aside id="rightPanel"><div id="rightPanelContent"></div></aside>',{url:'https://example.test/broadcast',runScripts:'outside-only',pretendToBeVisual:true});
 const w=dom.window;t.after(()=>w.close());
 let now=Date.now(),initial=now,seq=0;w.Date.now=()=>now;
 const timers=new Map(),calls=[];w.setInterval=(fn,delay)=>{const id=++seq;timers.set(id,{fn,delay});return id;};w.clearInterval=id=>timers.delete(id);
 w.HTMLElement.prototype.getClientRects=()=>[{}];
 w.localStorage.setItem('gaemiGTP_rising_sector_market_v1','kr');
 const rows=[1,2,3].map(rank=>({rank,name:'섹터'+rank,change_pct:5-rank,stocks:[1,2,3].map(i=>({name:'종목'+i,change_pct:1}))}));
 const krURL='/market/us-industries?view=kr-industry-etf-ranks',usURL='/market/us-industries?view=us-industry-etf-ranks';
 w.fetch=async url=>{
  if(url!==krURL&&url!==usURL)return {ok:false};
  calls.push(url);const kr=url===krURL,n=calls.filter(x=>x===url).length;
  const stale=kr&&n===1;
  return {ok:true,json:async()=>({ok:true,market:kr?'kr':'us',source:'kis:industry-etf-registered-v1',sector_count:kr?33:36,valid_count:kr?33:36,fetched_at:new Date(stale?initial-60000:kr&&n===2?initial:now).toISOString(),stale,items:rows})};
 };
 for(const p of ['frontend/widgets/catalog/catalog.js','frontend/widgets/industry/rising-sector-widget.js','frontend/shell/center-chat/widget-dock/widget-dock.js'])w.eval(readFileSync(p,'utf8'));
 const dock=w.GaemiGTPWidgetDock;dock.initialize();dock.add('rising-sector');
 const flush=()=>new Promise(r=>setTimeout(r,5));await flush();
 const tick=timers.values();const poll=[...tick].find(x=>x.delay===5000);assert.ok(poll);
 assert.deepEqual(calls,[krURL]);now+=5000;await poll.fn();assert.deepEqual(calls,[krURL,krURL]);
 now=initial+55000;await poll.fn();assert.equal(calls.length,2);
 now=initial+60000;await poll.fn();assert.deepEqual(calls,[krURL,krURL,krURL]);
 const card=w.document.querySelector('[data-central-widget-id="rising-sector"]');
 card.querySelector('[data-gswr-market="us"]').click();await flush();assert.equal(calls.at(-1),usURL);
 const n=calls.length;now+=60000;await poll.fn();assert.equal(calls.length,n,'US cadence remains unchanged');
 now+=60000;await poll.fn();assert.equal(calls.length,n+1);assert.equal(calls.at(-1),usURL);
 dock.remove('rising-sector');
});

test('rising sector shares existing registered taxonomy, preserves rank/news and includes weak stocks using the same registry',async()=>{
 const {onRequestGet}=await import('../functions/market/us-industries.js');
 const now=new Date().toISOString(),calls=[],reads=[];
 const profileKR={ok:true,taxonomy_version:'0.1.0-review',items:{'229640':{ticker:'229640',name:'LS에코에너지',intro:'전력 케이블을 제조한다.',sector_id:'power',sector_label:'전력·전기설비',theme_ids:['power_cable'],theme_labels:['전력 케이블']}}};
 const profileUS={version:1,items:{FLD:{name_ko:'폴드 홀딩스',intro:'디지털 자산 관련 서비스를 제공한다.',source_url:'https://example.test/fld',taxonomy_version:'0.1.0-review',sector_id:'digital_assets',sector_label:'디지털자산·블록체인',theme_ids:['bitcoin'],theme_labels:['비트코인']}}};
 const data={};for(const market of ['kr','us']){
  const stocks=(market==='kr'?[['005930','삼성전자'],['229640','LS에코에너지'],['999999','미등록']]:[['NVDA','엔비디아'],['FLD','폴드 홀딩스'],['UNKNOWN','미등록']]).map(([symbol,name],i)=>({symbol,name,change_pct:3-i}));
  data[market]={ok:true,market,source:market==='kr'?'kis:etf-multprice+component-stock-price':'kis:regular-etf+registered-cap-holdings',sector_count:market==='kr'?17:22,valid_count:market==='kr'?17:22,fetched_at:now,items:[{rank:1,name:'테스트',change_pct:2,stocks},{rank:2,name:'보합',change_pct:0,stocks},{rank:3,name:'약세',change_pct:-1,stocks}],weak_items:[{rank:17,name:'약세',change_pct:-2,stocks}]};
 }
 const fixed={schema_version:1,taxonomy_version:'registered',groups:[{sector:'정보기술',industry:'반도체',KR:['005930'],US:['NVDA']},{sector:'산업재',industry:'전기 제품',KR:['229640'],US:[]},{sector:'금융',industry:'금융/렌탈/리스',KR:[],US:['FLD']}]};
 const env={DATA_R2:{get:async key=>{reads.push(key);return {size:3000,json:async()=>key.includes('stock-classifications-v2')?fixed:key.endsWith('kr-company-profiles.json')?profileKR:profileUS};}},NEWS_QUOTES:{fetch:async request=>{calls.push(request.url);const u=new URL(request.url);return Response.json(data[u.searchParams.get('view').startsWith('kr')?'kr':'us'],{headers:{'Cache-Control':'no-store'}});}}};
 const get=(market,part='')=>onRequestGet({request:new Request('https://example.test/market/us-industries?view='+market+'-etf-ranks'+part),env});
 for(const market of ['kr','us']){
  const response=await get(market);assert.equal(response.status,200);assert.equal(response.headers.get('Cache-Control'),'no-store');const result=await response.json();
  const stocks=result.items[0].stocks;
  assert.deepEqual(stocks[0].own_themes,['반도체']);
  assert.deepEqual(stocks[1].own_themes,market==='kr'?['전기 제품']:['금융/렌탈/리스']);
  assert.equal(stocks[2].own_sector,undefined);assert.equal(stocks[2].own_themes,undefined);
  assert.deepEqual(result.items[1],data[market].items[1]);assert.deepEqual(result.weak_items[0].stocks,stocks);
  assert.deepEqual(stocks.map(({own_sector,own_themes,...s})=>s),data[market].items[0].stocks);
  const dom=new JSDOM('<div class="card"><div data-gswr-content></div></div>',{url:'https://example.test/broadcast',runScripts:'outside-only',pretendToBeVisual:true}),w=dom.window,d=w.document;
  w.fetch=()=>{throw Error('recording must not add fetches')};w.eval(readFileSync('frontend/widgets/industry/rising-sector-widget.js','utf8'));
  assert.equal(w.GaemiGTPRisingSectorWidget.renderSnapshot(d.querySelector('.card'),result,market,0),true);
  const rows=[...d.querySelectorAll('.gswr-stock')];assert.equal(rows.length,3);
  assert.equal(rows[0].querySelector('.gswr-stock-taxonomy-sector').textContent,stocks[0].own_sector);
  assert.equal(rows[0].querySelector('.gswr-stock-taxonomy-themes').textContent,stocks[0].own_themes.join(' · '));
  assert.equal(rows[1].querySelector('.gswr-stock-taxonomy').nextElementSibling,null);assert.equal(d.querySelectorAll('.gswr-stock-issue').length,0);
  assert.equal(rows[2].querySelector('.gswr-stock-taxonomy'),null);dom.window.close();
  await get(market);
 }
 assert.equal(reads.length,1,'both markets reuse exact same canonical registry cache');assert.equal(calls.length,4);
 const stockOnly=await get('kr','&part=stocks');assert.deepEqual(await stockOnly.json(),data.kr);assert.equal(reads.length,1);
});

test('rising sector rotates strong 1 to 3 and weak 1 to 3, matches direction-specific news',()=>{
 const dom=new JSDOM('<div class="card"><div data-gswr-content></div></div>',{url:'https://example.test/broadcast',runScripts:'outside-only'}),w=dom.window,d=w.document;
 w.fetch=()=>{throw Error('must reuse existing data')};
 const at=new Date().toISOString(),day='2026-12-30',stock={name:'테스트 기업',change_pct:1};
 for(const market of ['kr','us']){
  const count=market==='kr'?17:22;
  const row=(rank,change_pct,name,code)=>({rank,change_pct,name,code,stocks:[stock,stock,stock]});
  const data={ok:true,market,source:market==='kr'?'kis:etf-multprice+component-stock-price':'kis:regular-etf+registered-cap-holdings',sector_count:count,valid_count:count,session_date:day,fetched_at:at,items:[row(1,3,'강1','S1'),row(2,2,'강2','S2'),row(3,1,'강3','S3')],weak_items:[row(count,-3,'약1','W1'),row(count-1,-2,'약2','W2'),row(count-2,-1,'약3','W3')]};
  w.eval(readFileSync('frontend/widgets/industry/rising-sector-widget.js','utf8'));
  const widget=w.GaemiGTPRisingSectorWidget,card=d.querySelector('.card');
  const own={source:'개미지티피',main_category:'업종',market,sector_code:'W1',industries:['약1'],session_date:day,published_at:at};
  const news=[{...own,category:'왜 올랐어?',keyword:'상승 원인 제외'},{...own,category:'왜 하락했어?',keyword:'수요 둔화로 하락'}];
  for(let i=0;i<7;i++){
   assert.equal(widget.renderSnapshot(card,data,market,i,news),true);
   const j=i%6;assert.equal(card.querySelector('.gswr-strong').textContent,j<3?'강세 업종':'약세 업종');
   assert.equal(card.querySelector('.gswr-rank').textContent,(j%3+1)+'위');
   assert.equal(card.querySelector('.gswr-name').textContent,(j<3?'강':'약')+(j%3+1));
   assert.equal(card.querySelector('.gswr-sector-news').hidden,j!==3);
   if(j===3)assert.equal(card.querySelector('.gswr-sector-news-text').textContent,'수요 둔화로 하락');
  }
  assert.equal(widget.parse({...data,weak_items:data.weak_items.map(r=>({...r,change_pct:0}))},market).length,3);
 }
 dom.window.close();
});

test('recording snapshots apply only the chosen charcoal or warm-gray surfaces',()=>{
 const src=readFileSync('frontend/editorial-widget-snapshot.js','utf8');
 const make=Function('const indexCSS=[],scripts={sector:[]},captureScript="";'+src.slice(src.indexOf('function contents('),src.indexOf('function timed('))+';return contents;')();
 const layout={where:'left',width:360};
 for(const tone of ['gray','dark','light']){
  const markup=make('sector',layout,'<div></div>',tone);
  assert.equal(markup.includes('--gtp-bg:#292b30'),tone==='gray');
  assert.equal(markup.includes('--gtp-bg:#B4B0AD'),tone==='light');
  assert.equal(markup.includes('data-theme="light"'),tone==='light');
  assert.equal(markup.includes('class="dark"'),tone!=='light');
 }
 assert.match(src,/const limit=gray\?64:35/);
 assert.match(src,/pixels\[p\]>155&&pixels\[p\+1\]>155&&pixels\[p\+2\]>155/);
});

test('repeat mentions restart the large stock pop on each spoken occurrence',()=>{
 const sandbox={window:{}};require('node:vm').runInNewContext(readFileSync('frontend/js/editorial-stock-mentions.js','utf8'),sandbox);
 const api=sandbox.window.GaemiGTPEditorialStockMentions;
 const entries=[{symbol:'NVDA',name:'엔비디아',aliases:['엔비디아','NVDA']},{symbol:'AVGO',name:'브로드컴'}];
 const text='엔비디아와 브로드컴은 하락했다. 엔비디아가 다시 움직이면 엔비디아의 주가도 살펴보자.';
 const mentions=api.collect(text,entries);
 assert.deepEqual(Array.from(mentions,m=>m.symbol),['NVDA','AVGO','NVDA','NVDA']);
 const cues=api.cues(text,mentions,12);
 assert.equal(cues.length,4);
 for(const cue of cues){assert.equal(api.active(cues,cue.start).symbol,cue.symbol);assert.equal(api.active(cues,cue.start).age,0);assert.ok(cue.end-cue.start<=2.000001);}
 const adjacent='엔비디아 엔비디아';
 const quick=api.cues(adjacent,api.collect(adjacent,entries),1.9);
 assert.equal(quick.length,2);assert.equal(quick[0].end,quick[1].start);
 assert.equal(api.active(quick,quick[1].start).age,0);
 assert.equal(api.active(quick,1.9),null);
});

test('registered market, sector and theme words share the stock cue stream',()=>{
 const sandbox={window:{}};const vm=require('node:vm');
 for(const file of ['editorial-stock-mentions.js','editorial-mention-taxonomy.js','ticker-marks.js'])vm.runInNewContext(readFileSync('frontend/js/'+file,'utf8'),sandbox);
 const api=sandbox.window.GaemiGTPEditorialStockMentions;
 const taxonomy=JSON.parse(readFileSync('backend/data/sector_theme.json','utf8'));
 const expected=[...taxonomy.sectors.map(x=>({kind:'sector',label:x.label,aliases:x.aliases||[]})),...taxonomy.themes.map(x=>({kind:'theme',label:x.label,aliases:x.aliases||[]}))];
 assert.deepEqual(JSON.parse(JSON.stringify(sandbox.window.GaemiGTPMentionTaxonomy)),expected,'all and only registered vocabulary');
 const terms=[...sandbox.window.GaemiGTPTickerMarks.mentionTerms(),...sandbox.window.GaemiGTPMentionTaxonomy];
 const spoken='나스닥은 반도체와 HBM, 엔비디아, 브로드컴, 엔비디아. 투자액은 30억 달러. 달러가 약세다.';
 const matches=api.collect(spoken,[{symbol:'NVDA',name:'엔비디아'},{symbol:'AVGO',name:'브로드컴'}],terms);
 assert.deepEqual(Array.from(matches,m=>m.name),['나스닥','반도체','HBM','엔비디아','브로드컴','엔비디아','달러']);
 const overlaps=api.collect('AI 데이터센터와 데이터센터, 필라델피아 반도체',[],terms);
 assert.deepEqual(Array.from(overlaps,m=>m.name),['AI 데이터센터','데이터센터','필라델피아 반도체']);
 assert.ok(api.cues(spoken,matches,15).every(c=>c.end-c.start<=2.000001));
});

test('speech pop uses individual compound sector words and registered economic indicators',()=>{
 const sandbox={window:{}};const vm=require('node:vm');
 for(const file of ['editorial-stock-mentions.js','editorial-mention-taxonomy.js','ticker-marks.js'])vm.runInNewContext(readFileSync('frontend/js/'+file,'utf8'),sandbox);
 const api=sandbox.window.GaemiGTPEditorialStockMentions;
 const calendar=readFileSync('backend/us_econ_calendar.py','utf8');
 const calendarNames=JSON.parse(calendar.match(/\nNAMES = (\{[\s\S]*?\n\})/)[1].replace(/,\s*}/g,'}'));
 const expected=[...new Set(Object.values(calendarNames).map(x=>x.replace(/\s+\([^)]*\)$/,'').trim()))];
 assert.deepEqual(Array.from(sandbox.window.GaemiGTPMentionIndicators,x=>x.label),expected,'every existing indicator name is included');
 const terms=[...sandbox.window.GaemiGTPTickerMarks.mentionTerms(),...sandbox.window.GaemiGTPMentionTaxonomy,...sandbox.window.GaemiGTPMentionIndicators,{kind:'theme',label:'DRAM',aliases:['D램','디램','모바일 D램','모바일D램','모바일 디램','모바일 DRAM']},{kind:'sector',label:'AI 소프트웨어'},{kind:'keyword',label:'연준'},{kind:'keyword',label:'매파',aliases:['매파적']},{kind:'keyword',label:'비둘기파'},{kind:'keyword',label:'AI 투자'}];
 const spoken='AI 소프트웨어, 우주 항공, 전자부품·디스플레이, 우주항공, 관세가 올랐다. 모바일 D램과 디램, 시카고 PMI, CPI, 신규 실업수당, FOMC 의사록, 원·달러 환율. 연준의 매파적 기조와 비둘기파, AI 투자.';
 const found=api.collect(spoken,[],terms);
 assert.deepEqual(Array.from(found,m=>m.name),['AI','소프트웨어','우주','항공','전자부품','디스플레이','우주','항공','관세','모바일 D램','디램','시카고 PMI','CPI','신규 실업수당','FOMC 의사록','원·달러 환율','연준','매파적','비둘기파','AI 투자']);
 const timed=api.cues(spoken,found,22);
 assert.equal(timed.length,found.length);assert.ok(timed.every(c=>c.end-c.start<=2.000001));
});

test('rate news includes standalone interest rates and specific rate terms without changing market or indicator names',()=>{
 const sandbox={window:{}};const vm=require('node:vm');
 for(const file of ['editorial-stock-mentions.js','editorial-mention-taxonomy.js','ticker-marks.js'])vm.runInNewContext(readFileSync('frontend/js/'+file,'utf8'),sandbox);
 const api=sandbox.window.GaemiGTPEditorialStockMentions;
 const terms=[...sandbox.window.GaemiGTPTickerMarks.mentionTerms(),...sandbox.window.GaemiGTPMentionIndicators,{kind:'keyword',label:'금리',aliases:['기준금리','국채금리','국채 금리','기준 금리']}];
 assert.deepEqual(Array.from(api.collect('금리가 상승했다. 미국 국채금리와 기준금리, 금리 인하, 연준 기준금리 결정.',[],terms),m=>m.name),['금리','국채금리','기준금리','금리','연준 기준금리 결정']);
});

test('security and data headlines pop independent requested keywords without breaking registered longer names',()=>{
 const sandbox={window:{}};const vm=require('node:vm');
 for(const file of ['editorial-stock-mentions.js','editorial-mention-taxonomy.js'])vm.runInNewContext(readFileSync('frontend/js/'+file,'utf8'),sandbox);
 const api=sandbox.window.GaemiGTPEditorialStockMentions;
 const terms=[...sandbox.window.GaemiGTPMentionTaxonomy,{kind:'keyword',label:'보안'},{kind:'keyword',label:'해킹'},{kind:'keyword',label:'데이터'},{kind:'keyword',label:'투자'},{kind:'keyword',label:'트럼프'}];
 assert.deepEqual(Array.from(api.collect('보안 위협과 해킹 피해로 데이터 유출이 있었다. 데이터 보안과 사이버보안, 데이터센터에 투자했다. 투자 확대. 트럼프가 언급했다. 기업이 해킹당했다. 투자자는 기다렸다. 인증을 받고 인증·접근관리, 국방 사이버보안 인증.',[],terms),m=>m.name),['보안','해킹','데이터','데이터 보안','사이버보안','데이터센터','투자','투자','트럼프','해킹','접근관리','국방 사이버보안 인증']);
});

test('earnings pop words highlight actually spoken metrics and comparisons without generic 발표',()=>{
 const sandbox={window:{}};require('node:vm').runInNewContext(readFileSync('frontend/js/editorial-stock-mentions.js','utf8'),sandbox);
 const api=sandbox.window.GaemiGTPEditorialStockMentions;
 const terms=[{kind:'keyword',label:'실적',aliases:['실적 발표']},{kind:'keyword',label:'매출',aliases:['매출액']},{kind:'keyword',label:'영업이익',aliases:['영업 이익']},{kind:'keyword',label:'순이익'},{kind:'keyword',label:'EPS',aliases:['주당순이익','주당 순이익']},{kind:'keyword',label:'상회',aliases:['예상 상회','예상치를 상회']},{kind:'keyword',label:'하회',aliases:['예상 하회','예상치를 하회']},{kind:'keyword',label:'부합',aliases:['예상 부합']},{kind:'keyword',label:'가이던스'},{kind:'keyword',label:'전망 상향',aliases:['전망을 상향']},{kind:'keyword',label:'전망 하향'}];
 const text='실적 발표에서 매출액과 영업이익은 예상치를 상회했다. 순이익은 예상 하회, 주당 순이익은 예상 부합이었다. EPS와 가이던스, 전망을 상향했다. 전망 하향은 없었다. 별도 발표.';
 assert.deepEqual(Array.from(api.collect(text,[],terms),m=>m.name),['실적 발표','매출액','영업이익','예상치를 상회','순이익','예상 하회','주당 순이익','예상 부합','EPS','가이던스','전망을 상향','전망 하향']);
});

test('full article opt-in timeline displays individual words and preserves existing two-second keyword mode',()=>{
 const sandbox={window:{}};require('node:vm').runInNewContext(readFileSync('frontend/js/editorial-stock-mentions.js','utf8'),sandbox);
 const api=sandbox.window.GaemiGTPEditorialStockMentions;
 const voice='애플이 삼성전자의 모바일 D램 칩 구매 가격을 약 삼십 퍼센트 인상하는 데 합의했다고 전해졌다. 반도체 수요가 늘어났다.';
 const found=api.collect(voice,[{symbol:'AAPL',name:'애플',explicit:true},{symbol:'005930',name:'삼성전자'}],[{kind:'theme',label:'DRAM',aliases:['모바일 D램']}]);
 const phrases=api.fullSpeechMentions(voice,found);
 assert.deepEqual(Array.from(phrases,x=>x.name),['애플','삼성전자','모바일','D램','칩','구매','가격을','약','삼십','퍼센트','인상하는','데','합의했다고','전해졌다','반도체','수요가','늘어났다'],'display every spoken word; keep verified company spans');
 assert.equal(Array.from(phrases,p=>voice.slice(p.offset,p.offset+p.length)).join(' '),voice,'all original speech words have offsets');
 const ambiguous='주가 유가 평가 국가 매출은 가격을 인상은 삼성전자의 기업가는 인상하는 늘어나는 미래 거래소 Sigmaintell에 것으로 상승이라는 하이퍼스케일러와의';
 const detected=api.collect(ambiguous,[{symbol:'005930',name:'삼성전자'}]);
 assert.deepEqual(Array.from(api.fullSpeechMentions(ambiguous,detected),x=>x.name),['주가','유가','평가','국가','매출은','가격을','인상은','삼성전자','기업가는','인상하는','늘어나는','미래','거래소','Sigmaintell에','것으로','상승이라는','하이퍼스케일러와의']);
 const actions='심화되는 가운데 인상했다 전해졌다 상승하지 않았다 증가했다 것으로 하락했다';
 assert.deepEqual(Array.from(api.fullSpeechMentions(actions),x=>x.name),actions.split(' '));
 const alphabet='알파벳이 최근 발생한 해킹 캠페인의 표적으로 지목되었다. 이번 보안 위협은 앤트로픽을 포함한 다른 주요 기술 기업들에게도 유사하게 시도된 것으로 알려졌다. 알파벳은 이러한 사이버 위협에 대응하며 보안 문제를 관리하고 있다. 주요 기술 플랫폼을 겨냥한 광범위한 사이버 위협 환경 속에서 발생한 이번 사건은 기업의 보안 체계에 대한 우려를 불러일으킬 수 있으며, 이는 단기적으로 투자 심리에 부정적 영향을 미칠 가능성이 있다.';
 const nouns=Array.from(api.fullSpeechMentions(alphabet),x=>x.name);
 assert.deepEqual(nouns,alphabet.split(/\s+/).map(x=>x.replace(/[.,]$/,'')),'all spoken words, no noun dictionary');
 const ac=api.cues(actions,api.fullSpeechMentions(actions),10,null,.06,true);assert.ok(ac.every((cue,i)=>i===ac.length-1||cue.end===ac[i+1].start),'each word holds exactly until the next spoken word');
 assert.deepEqual(Array.from(phrases,x=>x.name).slice(7,10),['약','삼십','퍼센트']);
 const full=api.cues(voice,phrases,17,null,.06,true);
 assert.equal(full.length,phrases.length);assert.equal(full[0].start,0);assert.equal(full.at(-1).end,17);
 assert.ok(full.every((cue,i)=>i===full.length-1||cue.end===full[i+1].start));
 assert.equal(api.active(full,17),null);
 const stock=api.cues(voice,found,17);assert.ok(stock.every(c=>c.end-c.start<=2.000001),'production keyword timing unchanged');
});



test('full Shorts mode preserves observed company spans, middle-dot nouns and mixed amounts without touching regular pops',()=>{
 const sandbox={window:{}};require('node:vm').runInNewContext(readFileSync('frontend/js/editorial-stock-mentions.js','utf8'),sandbox);
 const api=sandbox.window.GaemiGTPEditorialStockMentions;
 const widget=readFileSync('frontend/widgets/news/news-widget.js','utf8');
 const begin=widget.indexOf('  function broadcastSpeechText(text)');
 const end=widget.indexOf('\n  function broadcastCategory(',begin);
 const speech=new Function(widget.slice(begin,end)+';return broadcastSpeechText')();
 const entries=[{symbol:'MSFT',name:'마이크로소프트',explicit:true},{symbol:'TSM',name:'TSMC',explicit:true},{symbol:'GEV',name:'GE 버노바'},{symbol:'ANT',name:'앤트로픽'},{symbol:'005930',name:'삼성전자'},{symbol:'AAPL',name:'애플'}];
 const sample=(text)=>{
  const spoken=speech(text),registered=api.collect(spoken,entries);
  const full=Array.from(api.fullSpeechMentions(spoken,registered,entries));
  assert.ok(full.every((x,i)=>x.offset>=0&&x.length>0&&x.offset+x.length<=spoken.length&&(!i||full[i-1].offset+full[i-1].length<=x.offset)));
  assert.ok(full.every(x=>spoken.slice(x.offset,x.offset+x.length).includes(x.name)), 'exact spoken slices, not invented substitutes');
  const a=api.cues(spoken,registered,20);
  assert.ok(a.every(x=>x.end-x.start<=2.000001));
  assert.deepEqual(Array.from(api.collect(spoken,entries)),Array.from(registered),'full mode does not mutate regular collection');
  return full.map(x=>x.name);
 };
 // Three actual stored news excerpts (ALPACAOWN 9d4eb2741863decc;
 // MACROFEED d2a696143bade3a2, dc26ba4388318a99).
 const data=sample('NexusTek의 서비스는 Azure 클라우드 준비도 및 데이터·AI 평가 등을 포함하며, 고객의 Azure Consumption Commitment(MACC) 계약과 정렬되도록 설계되었다.');
 assert.ok(data.includes('NexusTek의')&&data.includes('데이터')&&data.includes('AI'));
 const amounts=sample('한국의 12월 무역수지는 615억 8천만 달러로 11월 486억 5천만 달러 대비 증가했다');
 assert.ok(amounts.includes('8천만')&&amounts.includes('5천만')&&amounts.includes('무역수지는'));
 const taiwan=sample('라이칭더 대만 총통은 TSMC의 미국 투자가 대만과 중국의 별개성을 입증한다고 밝혔다');
 assert.deepEqual(taiwan,['라이칭더','대만','총통은','TSMC','미국','투자가','대만과','중국의','별개성을','입증한다고','밝혔다']);
 const company='GE 버노바의 GE버노바가 앤스로픽은 Anthropic의 앤트로픽에게도 삼성전자와 삼성전자주가를 애플이 애플이 대만과';
 assert.deepEqual(sample(company),['GE 버노바','GE버노바','앤스로픽','Anthropic','앤트로픽','삼성전자','삼성전자','주가','애플','애플','대만과']);
 assert.deepEqual(sample('약 30% 증가했다 전해졌다 밝혔다 가운데 모호하게'),['약','삼십','퍼센트','증가했다','전해졌다','밝혔다','가운데','모호하게']);
 assert.deepEqual(sample('시간당 15.629달러 비용으로'),['시간당','십오','점','육','이','구','달러','비용으로']);
 assert.deepEqual(sample('대만과 미국의 관계, 양안 평화 희망을 밝혔다'),['대만과','미국의','관계','양안','평화','희망을','밝혔다']);
 const generic=sample('아무렇게나 모르는 단어인데 되는 가운데 말했습니다 전해졌다');
 assert.deepEqual(generic,['아무렇게나','모르는','단어인데','되는','가운데','말했습니다','전해졌다']);
 assert.deepEqual(sample('계약 분쟁 잠정 합의 청구 거절 건수를 둘러싼 양사 간 갈등을 해소하는 것을'),['계약','분쟁','잠정','합의','청구','거절','건수를','둘러싼','양사','간','갈등을','해소하는','것을']);
});

// Actual article forms seen on 2027-01-02: XOM Korean spelling and JPM English notice.
test('stock pop handles verified spacing and company names; full mode preserves speech without filtering',()=>{
 const sandbox={window:{}};require('node:vm').runInNewContext(readFileSync('frontend/js/editorial-stock-mentions.js','utf8'),sandbox);
 const api=sandbox.window.GaemiGTPEditorialStockMentions;
 const entries=[{symbol:'XOM',name:'엑슨모빌',aliases:['엑손모빌'],explicit:true},{symbol:'JPM',name:'JP모건',explicit:true},{symbol:'005930',name:'삼성전자'}];
 const xom='엑슨 모빌, 일억 달러 규모 STEM 교육 지원 프로그램 발표. 엑슨 모빌이 과학·기술·공학·수학(STEM) 교육 지원 및 기술 분야 인력 양성 강화를 위해 일억 달러 규모의 신규 이니셔티브를 발표했다.';
 const jpm='JPMorgan, Siltronic Voting Rights 오 점 영 오 퍼센트 Reached. JPMorgan Chase & Co. has filed a regulatory disclosure regarding its voting rights in the German semiconductor company Siltronic AG.';
 const regular=api.collect(xom,entries);assert.deepEqual(Array.from(regular,x=>x.name),['엑슨모빌','엑슨모빌']);
 const full=api.fullSpeechMentions(xom,regular,entries);assert.equal(full.filter(x=>x.name==='엑슨 모빌').length,2);
 const recorded=api.collect(jpm,entries);assert.deepEqual(Array.from(recorded,x=>x.name),['JP모건','JP모건']);
 const jpmWords=Array.from(api.fullSpeechMentions(jpm,recorded,entries),x=>x.name);
 assert.deepEqual(jpmWords,['JPMorgan','Siltronic','Voting','Rights','오','점','영','오','퍼센트','Reached','JPMorgan Chase & Co.','has','filed','a','regulatory','disclosure','regarding','its','voting','rights','in','the','German','semiconductor','company','Siltronic','AG']);
 const other='삼성 전자는 엑슨 모빌의 엑손 모빌과 엑슨 모빌홀딩스';
 assert.deepEqual(Array.from(api.collect(other,entries),x=>x.symbol),['005930','XOM','XOM']);
 // A spelling shared by different companies cannot silently assign an identity.
 assert.equal(api.collect('삼성 전자는',[{symbol:'AAA',name:'삼성전자'},{symbol:'BBB',name:'삼성 전자'}]).length,0);
 for(const [text,found] of [[xom,regular],[jpm,recorded]])for(const hit of found)assert.ok(hit.offset>=0&&hit.offset+hit.length<=text.length);
});

test('cue onset leads the estimated speech by 150ms without changing duration limits or skipping fast initial words',()=>{
 const sandbox={window:{}};require('node:vm').runInNewContext(readFileSync('frontend/js/editorial-stock-mentions.js','utf8'),sandbox);
 const api=sandbox.window.GaemiGTPEditorialStockMentions;
 const text='애플 엔비디아 테슬라';const entries=[{symbol:'AAPL',name:'애플'},{symbol:'NVDA',name:'엔비디아'},{symbol:'TSLA',name:'테슬라'}];
 const mentions=api.collect(text,entries);const timed=api.cues(text,mentions,10);
 const weights=Array.from(text,c=>c===' '?.22:1),total=weights.reduce((a,b)=>a+b,0);
 const originalStart=10*weights.slice(0,mentions[1].offset).reduce((a,b)=>a+b,0)/total;
 assert.ok(Math.abs(originalStart-timed[1].start-.15)<.000001);
 assert.equal(timed[0].start,0);assert.ok(timed.every(c=>c.end-c.start<=2.000001));
 const short=api.cues(text,mentions,.3,null,.06,true);assert.equal(short.length,3);
 assert.ok(short.every((x,i)=>!i||x.start>short[i-1].start&&x.start===short[i-1].end));
 assert.equal(short.at(-1).end,.3);assert.equal(api.active(short,.3),null);
});

test('new industry rank routes read only the independently verified R2 snapshots',async()=>{
 const {onRequestGet}=await import('../functions/market/us-industries.js');
 for(const market of ['kr','us']){
  const count=market==='kr'?33:36,now=Date.now(),data={ok:true,market,source:'kis:industry-etf-registered-v1',sector_count:count,valid_count:count,fetched_at:new Date(now).toISOString(),valid_until_ms:now+60000,items:[],weak_items:[]};
  const keys=[],env={DATA_R2:{get:async k=>{keys.push(k);return {json:async()=>data}}},NEWS_QUOTES:{fetch:()=>{throw Error('must not call old rank provider')}}};
  const request=new Request('https://example.test/market/us-industries?view='+market+'-industry-etf-ranks');
  const response=await onRequestGet({request,env});assert.equal(response.status,200);assert.deepEqual(keys,['private/broadcast-industry-ranks/'+market+'.json']);assert.equal((await response.json()).stale,false);
  data.valid_until_ms=now-1;assert.equal((await (await onRequestGet({request,env})).json()).stale,true);
  data.valid_count=count-1;assert.equal((await onRequestGet({request,env})).status,503);
 }
});


test('registered HTS-style cap map fills narrow and wide rectangles without losing the 11 sectors or stocks',()=>{
 const dom=new JSDOM('',{runScripts:'outside-only'});const w=dom.window;
 try{w.eval(readFileSync('frontend/widgets/industry/registered-sector-layout.js','utf8'));
 const layout=w.GaemiGTPRegisteredSectorLayout,registry=JSON.parse(readFileSync('backend/data/sector_map_representatives_v2.json','utf8'));
 for(const market of ['KR','US']){
   const groups=registry.groups.map(g=>({label:g.label,stocks:g[market].map(s=>({...s}))}));
   const count=market==='KR'?30:33;
   for(const width of [960,464,320]){
     const height=width<700?layout.compactHeight(width):580;
     const weighted=layout.weightedGroups(groups,market.toLowerCase(),s=>s.market_cap,width);
     const rects=layout.treemapRects(weighted,width,height);
     assert.equal(rects.length,11);assert.equal(rects.reduce((sum,r)=>sum+r.item.stocks.length,0),count);
     assert.ok(Math.abs(rects.reduce((sum,r)=>sum+r.width*r.height,0)-width*height)<1e-3);
     for(const r of rects){assert.ok(r.width>0&&r.height>0&&r.x>=0&&r.y>=0&&r.x+r.width<=width+1e-5&&r.y+r.height<=height+1e-5);const stocks=layout.treemapRects(r.item.stocks,r.width,Math.max(0,r.height-layout.headerHeight(r.height)));assert.equal(stocks.length,r.item.stocks.length);assert.ok(stocks.every(s=>s.width>0&&s.height>0));}
     assert.ok(weighted.every(g=>g.stocks.every((s,i)=>i===0||s.market_cap<=g.stocks[i-1].market_cap)));
   }
 }
 }finally{dom.window.close();}
});

test('HTS domestic sample restores the exact thirty displayed stocks and original group headings without changing classification',()=>{
 const {JSDOM}=require('jsdom');
 const sample=JSON.parse(readFileSync('backend/data/kr_hts_cap30_presentation_20270102.json','utf8'));
 const dom=new JSDOM('<main><div id="map"></div></main>',{url:'https://example.test/broadcast',runScripts:'outside-only'});
 const w=dom.window;
 w.eval(readFileSync('frontend/widgets/industry/registered-sector-layout.js','utf8'));
 w.eval(readFileSync('frontend/widgets/industry/kr-broadcast-dashboard.js','utf8'));
 const root=w.document.querySelector('#map');
 const wanted=sample.groups.flatMap(g=>g.stocks.map(s=>s.ticker)).sort();
 w.GaemiGTPKrBroadcastDashboard.paint(root,{fixed_selection_view:sample.view,fixed_groups:sample.groups,fixed_quotes:{}},true);
 assert.equal(root.querySelectorAll('.krbd-cap-center .krbd-group').length,10);
 const actual=[...root.querySelectorAll('.krbd-cap-center [data-quote-id]')].map(x=>x.dataset.quoteId).sort();
 assert.deepEqual(actual,wanted);
 assert.deepEqual([...root.querySelectorAll('.krbd-cap-center .krbd-group-head')].map(x=>x.querySelector('.krbd-group-label').textContent).sort(),sample.groups.map(g=>g.label).sort());
 assert.ok([...root.querySelectorAll('.krbd-cap-center .krbd-rate')].every(x=>x.textContent==='—'));
 assert.equal(JSON.parse(readFileSync('backend/data/sector_map_representatives_v2.json','utf8')).groups.length,11);
 dom.window.close();
});

test('provider branding is absent from public quote status, widget labels and chart tooltips',()=>{
 const catalog=readFileSync('frontend/widgets/catalog/catalog.js','utf8');
 const flow=readFileSync('frontend/shell/center-chat/analysis-flow.js','utf8');
 const dock=readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js','utf8');
 const indicators=readFileSync('frontend/widgets/market-indicators/market-indicators-widget.js','utf8');
 const engine=readFileSync('backend/services/engine.py','utf8');
 assert.ok(!catalog.includes('키움 최근 1분'));
 assert.ok(!flow.includes("' 키움 실시간 현재가 확인 중'"));
 assert.ok(!flow.includes("'현재 키움 실시간 시세 수신 대기 중'"));
 assert.ok(!dock.includes("'키움 실시간 체결가 차트'"));
 assert.ok(!indicators.includes("'키움 국내 지수"));
 assert.ok(!engine.includes('키움 실시간 시세를 확인하지 못했어'));
});

test('narrow HTS domestic presentation uses four cap-weighted bands and retains all thirty stocks',()=>{
 const {JSDOM}=require('jsdom');
 const sample=JSON.parse(readFileSync('backend/data/kr_hts_cap30_presentation_20270102.json','utf8'));
 const dom=new JSDOM('<main><div id="map"></div></main>',{url:'https://example.test/broadcast',runScripts:'outside-only'});
 const w=dom.window;
 w.eval(readFileSync('frontend/widgets/industry/registered-sector-layout.js','utf8'));
 w.eval(readFileSync('frontend/widgets/industry/kr-broadcast-dashboard.js','utf8'));
 const root=w.document.querySelector('#map');
 Object.defineProperty(w.HTMLElement.prototype,'clientWidth',{get(){return 464},configurable:true});
 Object.defineProperty(w.HTMLElement.prototype,'clientHeight',{get(){return 965},configurable:true});
 const wanted=sample.groups.flatMap(g=>g.stocks.map(s=>s.ticker)).sort();
 w.GaemiGTPKrBroadcastDashboard.paint(root,{fixed_selection_view:sample.view,fixed_groups:sample.groups,fixed_quotes:{}},true);
 assert.equal(root.querySelectorAll('.krbd-cap-center .krbd-group').length,10);
 assert.deepEqual([...new Set([...root.querySelectorAll('.krbd-cap-center .krbd-group')].map(x=>x.dataset.htsBand))].sort(),['1','2','3','4']);
 const actual=[...root.querySelectorAll('.krbd-cap-center [data-quote-id]')].map(x=>x.dataset.quoteId).sort();
 assert.deepEqual(actual,wanted);
 assert.deepEqual([...root.querySelectorAll('.krbd-cap-center .krbd-group-head')].map(x=>x.querySelector('.krbd-group-label').textContent).sort(),sample.groups.map(g=>g.label).sort());
 assert.ok([...root.querySelectorAll('.krbd-cap-center .krbd-rate')].every(x=>x.textContent==='—'));
 assert.equal(JSON.parse(readFileSync('backend/data/sector_map_representatives_v2.json','utf8')).groups.length,11);
 dom.window.close();
});


test('domestic HTS map headers use all existing cap-weighted quotes and live color updates',()=>{
 const sample=JSON.parse(readFileSync('backend/data/kr_hts_cap30_presentation_20270102.json','utf8'));
 const dom=new JSDOM('<main><div id="map"></div></main>',{url:'https://example.test/broadcast',runScripts:'outside-only'});
 const w=dom.window;
 try{
 w.eval(readFileSync('frontend/widgets/industry/registered-sector-layout.js','utf8'));
 w.eval(readFileSync('frontend/widgets/industry/kr-broadcast-dashboard.js','utf8'));
 const root=w.document.querySelector('#map'),data={fixed_selection_view:sample.view,fixed_groups:sample.groups,fixed_quotes:{}};
 const group=sample.groups[0];
 for(const g of sample.groups)for(const s of g.stocks)data.fixed_quotes[s.ticker]={change_pct:2};
 data.fixed_quotes[group.stocks[0].ticker].change_pct=4;
 w.GaemiGTPKrBroadcastDashboard.paint(root,data,true);
 const h=root.querySelector('[data-sector-name="'+group.label+'"] .krbd-group-head');
 const expected=group.stocks.reduce((a,s)=>a+s.market_cap*data.fixed_quotes[s.ticker].change_pct,0)/group.stocks.reduce((a,s)=>a+s.market_cap,0);
 assert.equal(h.querySelector('.krbd-group-rate').textContent,'+'+expected.toFixed(2)+'%');
 const positive=h.style.backgroundColor;
 assert.equal(positive,'rgb(110, 142, 101)','domestic positive heat matches US high green');
 for(const s of group.stocks)data.fixed_quotes[s.ticker]={change_pct:-3};
 assert.equal(w.GaemiGTPKrBroadcastDashboard.updateFixedQuotes(root,data),true);
 assert.equal(h.querySelector('.krbd-group-rate').textContent,'-3.00%');
 assert.equal(h.style.backgroundColor,'rgb(154, 85, 92)','domestic negative heat matches US high red');
 assert.notEqual(h.style.backgroundColor,positive);
 delete data.fixed_quotes[group.stocks[0].ticker];
 assert.equal(w.GaemiGTPKrBroadcastDashboard.updateFixedQuotes(root,data),true);
 assert.equal(h.querySelector('.krbd-group-rate').textContent,'—');
 assert.equal(root.querySelectorAll('.krbd-stock-grid [data-quote-id]').length,30);
 }finally{dom.window.close();}
});


test('US popular compact display shortens known issuers only, preserves full names and hides broad sectors',()=>{
 const dom=new JSDOM('<html data-recording-snapshot><body><div id="p"></div></body></html>',{url:'https://example.test/broadcast',runScripts:'outside-only'});
 const w=dom.window,d=w.document;w.eval(readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8'));
 const host=d.querySelector('#p'),items=[
 {rank:1,symbol:'CDTG',name:'CDT 인바이런멘틀 테크놀로지 인베스트먼',change_pct:1,sector:'산업재',themes:['산업용 기계']},
 {rank:2,symbol:'WNW',name:'메이우 테크놀로지',change_pct:-1,sector:'경기소비재',themes:['인터넷 소매']},
 {rank:3,symbol:'SOXL',name:'미국 반도체 3배 디렉시온 ETF',change_pct:1,sector:'반도체',themes:[]},
 {rank:4,symbol:'AAPL',name:'애플',change_pct:1,sector:'정보기술',themes:['통신 장비']}];
 w.GaemiGTPPopularWidgetSnapshot.render(host,{items},'us',0);
 const rows=[...host.querySelectorAll('#krPopularRows > li')];
 assert.deepEqual(rows.map(r=>r.querySelector('.market-stock-name').textContent),['CDT','메이우','SOXL','애플']);
 assert.deepEqual(rows.map(r=>r.querySelector('.market-stock-name').title),items.map(r=>r.name));
 assert.deepEqual(rows.map(r=>r.dataset.popularStock),items.map(r=>r.symbol));
 assert.equal(host.querySelectorAll('.kr-popular__taxonomy-sector').length,0);
 assert.equal(rows[0].querySelector('.kr-popular__taxonomy-themes').textContent,'산업용 기계');
 assert.equal(rows[2].querySelector('.kr-popular__taxonomy').hidden,true);
 dom.window.close();
});


test('display industry vocabulary preserves exact registered data and resolves verified commodity groups',()=>{
 const dom=new JSDOM('<html data-recording-snapshot><body><div id="p"></div><div id="sec"><div data-gswr-content></div></div></body></html>',{url:'https://example.test/broadcast',runScripts:'outside-only'});
 const w=dom.window,d=w.document;
 w.eval(readFileSync('frontend/js/industry-display-labels.js','utf8'));
 const api=w.GaemiGTPIndustryDisplayNames,registry=JSON.parse(readFileSync('backend/data/industry_etf_rank_registry.json','utf8'));
 for(const group of registry.markets.us)assert.deepEqual(Array.from(api.labelsForStock(group.code,[])),[api.labelFor(group.name)]);
 for(const s of registry.markets.us.find(g=>g.code==='COPX').members)assert.deepEqual(Array.from(api.labelsForStock(s,['기타 금속/광물'])),['구리']);
 const gold=new Set(registry.markets.us.find(g=>g.code==='GDX').members),silver=new Set(registry.markets.us.find(g=>g.code==='SIL').members);
 for(const s of new Set([...gold,...silver]))assert.deepEqual(Array.from(api.labelsForStock(s,['귀금속'])),[...(gold.has(s)?['금광']:[]),...(silver.has(s)?['은광']:[])]);
 assert.deepEqual(Array.from(api.labelsForStock('COPR',['기타 금속/광물'])),['구리']);
 assert.deepEqual(Array.from(api.labelsForStock('UNKNOWN',['기타 금속/광물'])),['금속·광물']);
 assert.deepEqual(Array.from(api.labelsForStock('SPCX',['특수 통신'])),['통신']);
 assert.deepEqual(Array.from(api.labelsForStock('ANT',['패키지 소프트웨어'])),['소프트웨어']);
 assert.deepEqual(Array.from(api.labelsForStock('IONQ',['컴퓨터 프로세싱 하드웨어'])),['양자컴퓨터']);
 assert.deepEqual(Array.from(api.labelsForStock('SOXL',[])),['반도체']);
 w.eval(readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8'));
 const rows=[{rank:1,symbol:'COPR',name:'아이다호 코퍼',change_pct:2,sector:'기초소재',themes:['기타 금속/광물']},{rank:2,symbol:'ANT',name:'앤트로픽',change_pct:-1,sector:'정보기술',themes:['패키지 소프트웨어']}];
 const frozen=JSON.stringify(rows);w.GaemiGTPPopularWidgetSnapshot.render(d.querySelector('#p'),{items:rows},'us');
 assert.deepEqual([...d.querySelectorAll('#p .kr-popular__taxonomy-themes')].map(n=>n.textContent),['구리','소프트웨어']);
 assert.equal(JSON.stringify(rows),frozen);
 w.eval(readFileSync('frontend/widgets/industry/rising-sector-widget.js','utf8'));
 const stocks=['NEM','AU','GFI'].map(symbol=>({symbol,name:symbol,change_pct:1,own_sector:'기초소재',own_themes:['귀금속']}));
 const rank={ok:true,market:'us',source:'kis:industry-etf-registered-v1',sector_count:36,valid_count:36,fetched_at:new Date().toISOString(),
 items:[1,2,3].map(rank=>({rank,name:rank===1?'금광':'테스트',code:rank===1?'GDX':'TEST',change_pct:4-rank,stocks}))};
 const before=JSON.stringify(rank);assert.equal(w.GaemiGTPRisingSectorWidget.renderSnapshot(d.querySelector('#sec'),rank,'us',0),true);
 assert.equal(d.querySelector('#sec .gswr-name').textContent,'금광');
 assert.deepEqual([...d.querySelectorAll('#sec .gswr-stock-taxonomy-themes')].map(n=>n.textContent),['금광','금광','금광']);
 assert.equal(JSON.stringify(rank),before);dom.window.close();
});


test('KR and US broadcast quote and sector rate colors share Nasdaq palette, and related news stays on its own unchecked second line',()=>{
 const theme=readFileSync('frontend/theme/theme.css','utf8'),dock=readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css','utf8'),pop=readFileSync('frontend/widgets/kr-popular/kr-popular.css','utf8');
 assert.match(theme,/--gtp-market-up: #26a69a;/);assert.match(theme,/--gtp-market-down: #ef5350;/);
 for(const [direction,color] of [['up','#26a69a'],['down','#ef5350']]){
  const token='var(--gtp-market-'+direction+','+color+')';
  assert.ok(dock.includes('central-widget-card__kospi-change--'+direction+'{color:'+token));
  assert.ok(dock.includes('.gswr-group .gswr-rate[data-direction="'+direction+'"]{color:'+token));
  assert.ok(dock.includes('.gswr-group[data-direction="'+direction+'"] :is(.gswr-strong,.gswr-rank)'));
  assert.ok(dock.includes('.gtp-perp-widget__change{color:'+token));
  assert.ok(pop.includes('.kr-popular__rate[data-direction="'+direction+'"]{color:'+token));
 }
 assert.match(pop,/\.kr-popular__related-news\{\s*display:flex;align-items:baseline;justify-content:space-between/);
 assert.match(pop,/\.kr-popular__first-line\{\s*display:flex;align-items:center;justify-content:space-between/);
 assert.match(pop,/\.kr-popular__related-news\{[^}]*min-height:var\(--popular-quote-line\)/);
 assert.match(pop,/\.kr-popular__related-news \.kr-popular__issue:not\(\[hidden\]\)\{[^}]*white-space:nowrap!important;[^}]*overflow-x:auto!important/);
 assert.match(pop,/\.kr-popular__related-news \.kr-popular__article-age\{\s*margin:0;flex:0 0 auto;text-align:right/);
 assert.match(pop,/\.kr-popular__related-news \.kr-popular__issue:not\(\[hidden\]\)::before\{\s*content:none;display:none/);
});


test('unified broadcast sector tags use projected canonical labels and do not display old hierarchy',()=>{
 const dom=new JSDOM('<html data-recording-snapshot><body><div id="p"></div><div id="sec"><div data-gswr-content></div></div></body></html>',{url:'https://example.test/broadcast',runScripts:'outside-only'});
 const w=dom.window,d=w.document;w.eval(readFileSync('frontend/js/industry-display-labels.js','utf8'));
 w.eval(readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8'));
 w.eval(readFileSync('frontend/widgets/industry/rising-sector-widget.js','utf8'));
 const stocks=[{rank:1,symbol:'IONQ',name:'아이온큐',change_pct:3,sector:'정보기술',themes:['컴퓨터 프로세싱 하드웨어'],sector_labels:['양자컴퓨터','소프트웨어']},{rank:2,symbol:'QQQ',name:'QQQ',change_pct:-1,sector:'나스닥100',themes:['기타'],sector_labels:[]}];
 w.GaemiGTPPopularWidgetSnapshot.render(d.querySelector('#p'),{items:stocks},'us',0);
 assert.equal(d.querySelector('#p .kr-popular__taxonomy-themes').textContent,'양자컴퓨터');assert.equal(d.querySelector('#p .kr-popular__taxonomy').title,'양자컴퓨터 · 소프트웨어');assert.equal(d.querySelectorAll('#p .kr-popular__taxonomy')[1].hidden,true);
 const own={symbol:'NEM',name:'뉴몬트',change_pct:1,own_sector:'기초소재',own_themes:['귀금속'],sector_labels:['금광']};
 const data={ok:true,market:'us',source:'kis:industry-etf-registered-v1',sector_count:36,valid_count:36,fetched_at:new Date().toISOString(),items:[1,2,3].map(rank=>({rank,name:'금광',code:'GDX',sector_labels:['금광'],change_pct:4-rank,stocks:[own,{...own,symbol:'AU'},{...own,symbol:'GFI'}]}))};
 assert.equal(w.GaemiGTPRisingSectorWidget.renderSnapshot(d.querySelector('#sec'),data,'us',0),true);
 assert.equal(d.querySelector('#sec .gswr-strong').textContent,'강세 섹터');
 assert.ok([...d.querySelectorAll('#sec .gswr-stock-taxonomy-sector')].every(n=>n.hidden));
 assert.deepEqual([...d.querySelectorAll('#sec .gswr-stock-taxonomy-themes')].map(n=>n.textContent),['금광','금광','금광']);
 w.eval(readFileSync('frontend/shell/center-chat/home-topics.js','utf8'));
 const ranked=w.GaemiGTPNewsTopicRanking.rank([{id:'new',published_at:new Date().toISOString(),related_sectors:['기초소재'],related_themes:['귀금속'],related_classifications:{sector_labels:['금광']}}],Date.now());
 assert.equal(ranked.sector[0].label,'금광');assert.equal(ranked.theme.length,0);
 dom.window.close();
});


test('broadcast sector and popularity use compact content-sized ranks with the same typography and spacing',()=>{
 const css=readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.css','utf8');
 assert.match(css,/\.central-widget-card--rising-sector:not\(\[data-gswr-folded="true"\]\)\{\s*height:auto;min-height:0;align-self:start;\s*--gswr-compact-font:var\(--gtp-quote-size,16px\)/);
 assert.match(css,/--gswr-compact-font:21px;--gswr-compact-line:24px/);
 assert.match(css,/\.gswr-group\{\s*display:grid;grid-template-columns:minmax\(0,1fr\) max-content max-content minmax\(0,1fr\);gap:8px/);
 assert.match(css,/\.gswr-strong\{\s*grid-row:1;grid-column:2;text-align:center/);
 assert.match(css,/\.gswr-rank-line\{\s*grid-row:1;grid-column:3;justify-content:center/);
 assert.match(css,/\.gswr-sector-line\{\s*grid-column:1\/-1;display:flex;justify-content:center/);
 assert.match(css,/\.gswr-sector-news:not\(\[hidden\]\) \+ \.gswr-stocks\{\s*grid-column:1\/-1;margin-top:0;gap:8px/);
 assert.match(css,/\[data-broadcast-market-layout\] \.central-widget-card--rising-sector \.gswr-stock-taxonomy\{display:none\}/);
 assert.match(css,/\.gswr-sector-news\[hidden\]\{\s*display:grid!important;visibility:hidden/);
 assert.match(css,/\.gswr-sector-news-line\{\s*min-height:var\(--gswr-compact-line\);justify-content:space-between/);
 assert.match(css,/\.gswr-sector-news-age\{\s*display:inline;flex:0 0 auto/);
});

test('broadcast grouped market quotes preserve exactly one adapter and the saved layout',async()=>{
  const dom=new JSDOM('<html data-broadcast-market-layout><body><aside id="leftMarketSidebar"><div class="flex-1 overflow-y-auto"></div></aside><main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main><aside id="rightPanel"><div id="rightPanelContent"></div></aside></body></html>',{url:'https://example.test/broadcast',runScripts:'outside-only',pretendToBeVisual:true});
  const w=dom.window,d=w.document;w.GaemiGTPPageMode='broadcast';w.setInterval=()=>0;
  const requests=[];w.fetch=async url=>{requests.push(String(url));return {ok:false}};
  const active=['us-10y','qqq','usdkrw','kospi-index','gold'],places={ 'us-10y':'center',qqq:'center',usdkrw:'right','kospi-index':'right',gold:'center'};
  w.localStorage.setItem('gaemiGTP_central_widget_dock_broadcast_v2',JSON.stringify(active));
  w.localStorage.setItem('gaemiGTP_widget_placements_v1',JSON.stringify(places));
  w.localStorage.setItem('gaemiGTP_trading_value_widget_added_v1','true');
  for(const p of ['frontend/widgets/catalog/catalog.js','frontend/shell/center-chat/widget-dock/widget-dock.js'])w.eval(readFileSync(p,'utf8'));
  const dock=w.GaemiGTPWidgetDock;dock.initialize();
  const card=id=>d.querySelector('[data-central-widget-id="'+id+'"]');
  const cells=id=>Array.from(card(id).querySelectorAll('[data-market-group-cell]')).map(n=>n.dataset.marketGroupCell);
  assert.deepEqual(cells('us-10y'),['us-2y','us-10y']);
  assert.deepEqual(cells('qqq'),['qqq','spy','dia']);
  assert.deepEqual(Array.from(card('qqq').querySelectorAll('.gtp-market-group-title span'),n=>n.textContent),['QQQ','SPY','DIA']);
  assert.deepEqual(cells('usdkrw'),['dollar-index','usdkrw']);
  assert.deepEqual(cells('kospi-index'),['kospi-index','kosdaq-index','night-futures']);
  assert.equal(d.querySelector('[data-market-group-cell="night-futures"] .gtp-market-group-title span').textContent,'야간');
  for(const id of ['us-2y','spy','dia','dollar-index','kosdaq-index','night-futures']){
    assert.equal(d.querySelectorAll('[data-central-widget-id="'+id+'"]').length,1);
    assert.equal(card(id).parentElement.hidden,true);assert.equal(dock.isActive(id),true);
  }
  assert.deepEqual(Array.from(dock.getActiveIds()),active);
  assert.deepEqual(cells('gold'),['gold','copper']);
  assert.equal(card('copper').parentElement.hidden,true);assert.equal(dock.isActive('copper'),true);
  assert.deepEqual(Array.from(card('gold').querySelectorAll('.gtp-market-group-title span'),n=>n.textContent),['금 USDT','구리 USDT']);
  const mirrored=id=>d.querySelector('[data-market-group-cell="'+id+'"] .gtp-market-group-values');
  w.dispatchEvent(new w.CustomEvent('gaemi:qqq-quote',{detail:{quote:{symbol:'QQQ',price:661.93,change_pct:-1.15,received_at_ms:Date.now(),stale:false}}}));
  w.dispatchEvent(new w.CustomEvent('gaemi:market-etf-quotes',{detail:{items:[{symbol:'SPY',price:660.05,change_pct:0.42,received_at_ms:Date.now(),stale:false},{symbol:'DIA',price:440.50,change_pct:-0.24,received_at_ms:Date.now(),stale:false}]}}));
  dock.setNightFuturesQuote({price:630.05,change_pct:0.3,received_at_ms:Date.now(),source:'kis:rest-night'});
  await Promise.resolve();assert.match(mirrored('qqq').textContent,/661.93-1.15%/);
  assert.match(mirrored('spy').textContent,/660.05\+0.42%/);assert.match(mirrored('night-futures').textContent,/630.05\+0.30%/);
  dock.setNightFuturesQuote({price:620,change_pct:1,received_at_ms:Date.now(),source:'kis:rest-day'});
  await Promise.resolve();assert.equal(mirrored('night-futures').textContent,'——');
  assert.equal(dock.move('qqq','left'),true);assert.equal(card('qqq').parentElement.dataset.portableWidgetSlot,'left');assert.deepEqual(cells('qqq'),['qqq','spy','dia']);
  assert.equal(dock.add('spy'),true);assert.equal(dock.move('spy','left'),true);assert.equal(card('spy').parentElement.dataset.portableWidgetSlot,'left');
  dock.remove('qqq');assert.equal(card('qqq'),null);assert.equal(card('dia'),null);assert.equal(card('spy').parentElement.dataset.portableWidgetSlot,'left');
  assert.equal(requests.filter(x=>x==='/market/us-etf-quotes').length,1,'shared ETF snapshot, not one fetch per group member');
  dom.window.close();
});

test('domestic live popularity uses the overseas compact rows, verified codes, title and 10-row phase',async()=>{
 const dom=new JSDOM('<aside id="rightPanel"><div id="rightPanelContent"><div data-kr-popular-target></div></div></aside>',{url:'https://example.test/broadcast',runScripts:'outside-only',pretendToBeVisual:true});
 const w=dom.window,d=w.document;w.GaemiGTPPageMode='broadcast';w.localStorage.setItem('gaemiGTP_broadcast_popular_market_v1','kr');
 w.HTMLElement.prototype.getClientRects=()=>[{}];let direction='up',tick,calls=0,loads=0;
 w.GaemiGTPBroadcastSideRoll={subscribe:fn=>{tick=fn;return ()=>{}},animate(){}};
 w.GaemiGTPRisingSectorWidget={currentDirection:()=>direction};
 const now=Date.now(),at=new Date(now-61000).toISOString();
 const items=Array.from({length:20},(_,i)=>({rank:i+1,name:i===0?'삼성전자':'국내종목'+i,...(i===1?{}:{symbol:i===0?'005930':String(100000+i)}),change_pct:i===0?2.25:-1.5,sector_labels:['반도체','정보기술']}));
 const articles=[{id:'own',main_category:'종목',tickers:['005930'],title:'삼성전자 실제 기사 제목',keyword:'제목 아닌 키워드',published_at:at},{id:'wrong',main_category:'종목',tickers:['005931'],title:'다른 종목 기사',published_at:new Date(now-1000).toISOString()}];
 w.eval(readFileSync('frontend/widgets/news/news-data.js','utf8'));w.GaemiGTPNewsData.registerReader(()=>articles);
 w.GaemiGTPUsMacroNews={load:async()=>{loads++;return []},rows:()=>[]};
 w.fetch=async url=>{assert.equal(url,'/broadcast-data/popular/kr');calls++;return {ok:true,json:async()=>({ok:true,market:'kr',rank_as_of:at,items})}};
 w.eval(readFileSync('frontend/widgets/kr-popular/kr-popular.js','utf8'));
 await new Promise(r=>setTimeout(r,20));d.querySelector('[data-kr-popular-toggle]').click();await new Promise(r=>setTimeout(r,20));
 const host=d.querySelector('[data-kr-popular-target]'),list=d.querySelector('#krPopularRows'),ranks=()=>[...list.children].map(r=>Number(r.dataset.popularRank));
 assert.ok(host.classList.contains('kr-popular--us-popular-rank'));assert.equal(d.querySelector('[data-kr-popular-title]').textContent,'인기종목');
 assert.deepEqual(ranks(),Array.from({length:10},(_,i)=>i+1));assert.equal(calls,1);assert.equal(loads,1);
 const first=list.firstElementChild;
 assert.deepEqual([...first.querySelector('.kr-popular__left-group').children].map(n=>n.textContent),['1위','005930삼성전자','+2.25%']);
 assert.equal(first.querySelector('.kr-popular__taxonomy-themes').textContent,'반도체');
 assert.equal(first.querySelector('.kr-popular__issue').textContent,'삼성전자 실제 기사 제목');assert.equal(first.querySelector('.kr-popular__article-age').textContent,'1분전');
 assert.equal(list.children[1].querySelector('.kr-popular__ticker').hidden,true);assert.equal(list.children[1].querySelector('.kr-popular__related-news').hidden,true);
 assert.equal(host.querySelector('[data-kr-popular-group-head]').hidden,true);assert.equal(list.style.getPropertyValue('--us-news-fill-height'),'');
 tick('in');assert.deepEqual(ranks(),Array.from({length:10},(_,i)=>i+1));
 direction='down';w.dispatchEvent(new w.CustomEvent('gaemi:industry-rank-direction',{detail:{direction}}));assert.deepEqual(ranks(),Array.from({length:10},(_,i)=>i+11));tick('in');assert.equal(calls,1);
 dom.window.close();
});

test('domestic popularity falls back to an exact legacy name only when canonical registration has no name match',async()=>{
 const {serveKoreanPopularity}=await import('../functions/broadcast-data/popular/kr.js');
 const at='2026-12-30T11:00:00Z',now=Date.parse(at)+1000;
 const rank={ok:true,market:'kr',window:'1m',rank_as_of:at,items:Array.from({length:10},(_,i)=>({rank:i+1,name:i===0?'LS에코에너지':i===1?'삼성전자':'미등록'+i,change_pct:i}))};
 const record=(ticker,name,sector_label)=>({ticker,name,intro:'기존 종목 설명',sector_id:'power',sector_label,theme_ids:['power_cable'],theme_labels:['전력 케이블']});
 const canonical={ok:true,schema_version:2,taxonomy_version:'tv-20270102-11-sector',items:{'005930':record('005930','삼성전자','정보기술')}};
 const legacy={ok:true,taxonomy_version:'0.1.0-review',items:{'229640':record('229640','LS에코에너지','전력·전기설비')}};
 const fixed={schema_version:1,taxonomy_version:'registered',groups:[{sector:'산업재',industry:'전기 제품',KR:['229640'],US:[]}]};
 const reads=[];const env={DATA_R2:{get:async k=>{reads.push(k);return {size:3000,json:async()=>k.endsWith('kr-company-profiles-v2.json')?canonical:k.endsWith('kr-company-profiles.json')?legacy:k.includes('stock-classifications-v2')?fixed:rank}}}};
 const res=await serveKoreanPopularity({request:new Request('https://example.test/broadcast-data/popular/kr'),env},async()=>true,now);const data=await res.json();
 assert.equal(res.status,200);assert.equal(data.items[0].symbol,'229640');assert.deepEqual(data.items[0].themes,['전기 제품']);assert.equal(data.items[2].symbol,undefined);assert.equal(reads.filter(k=>k.endsWith('kr-company-profiles.json')).length,1);
});
