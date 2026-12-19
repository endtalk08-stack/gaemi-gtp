const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { JSDOM } = require('jsdom');

async function open(url) {
  const dom = new JSDOM(readFileSync('frontend/index.html', 'utf8'), { url, runScripts: 'outside-only' });
  const w = dom.window;
  w.setInterval = () => 0;
  w.fetch = async () => ({ ok: false, json: async () => ({}) });
  w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
  w.eval(readFileSync('frontend/shell/center-chat/category-chips.js', 'utf8'));
  if (w.document.readyState === 'loading') await new Promise(r => w.document.addEventListener('DOMContentLoaded', r, { once: true }));
  return dom;
}

test('news page (/) shows news category chips under the search box; a chip opens that category, #전체 opens all news; /broadcast has none (민재 2026-12-19)', async () => {
  const news = await open('https://example.test/');
  const w = news.window;
  const nav = w.document.querySelector('#mainHeroView .gaemi-home-center > .gaemi-news-categories');
  assert.ok(nav);
  const rows = Array.from(nav.querySelectorAll('.gaemi-news-categories__row'), row =>
    Array.from(row.querySelectorAll('button'), b => b.textContent));
  assert.deepEqual(rows[0], ['#전체', '#외신', '#시장', '#종목']);
  assert.equal(rows.length, 3);
  const calls = [];
  w.GaemiGTPApp = { showAllNews: () => calls.push('all'), showNewsCategory: c => calls.push(c) };
  nav.querySelector('[data-news-category="외신"]').click();
  nav.querySelector('[data-news-category="금리"]').click();
  nav.querySelector('[data-news-category="전체"]').click();
  assert.deepEqual(calls, ['외신', '금리', 'all']);
  news.window.close();

  const broadcast = await open('https://example.test/broadcast');
  assert.equal(broadcast.window.document.querySelector('.gaemi-news-categories'), null);
  broadcast.window.close();

  const css = readFileSync('frontend/shell/center-chat/news-feed.css', 'utf8');
  assert.match(css, /\.gaemi-news-page \.gaemi-news-categories \{[^}]*position: absolute; left: 0; right: 0; top: calc\(100% \+ 18px\);/);
  const html = readFileSync('frontend/index.html', 'utf8');
  assert.match(html, /category-chips\.js\?v=20261219-category-chips-v1/);
  assert.match(html, /news-app\.js\?v=20261219-category-chips-v1/);
});

test('news categories follow the news widget tabs: wire news = 외신 (+ its rule tab), own news = 시장/종목 with 소분류', () => {
  const dom = new JSDOM('<body></body>', { url: 'https://example.test/', runScripts: 'outside-only' });
  const w = dom.window;
  w.setInterval = () => 0;
  w.fetch = async () => ({ ok: false, json: async () => ({}) });
  w.eval(readFileSync('frontend/widgets/news/news-widget.js', 'utf8'));
  const of = item => Array.from(w.GaemiGTPNewsWidget.categoriesOf(item)).sort();
  assert.deepEqual(of({ source: 'FinancialJuice', rule_category: '연준' }), ['금리', '시장', '외신', '전체'].sort());
  assert.deepEqual(of({ source: 'FinancialJuice' }), ['외신', '전체'].sort());
  assert.deepEqual(of({ source: '개미지티피', category: '실적' }), ['실적', '전체', '종목'].sort());
  assert.deepEqual(of({ source: '개미지티피', category: '경제지표' }), ['시장', '전체', '지표'].sort());
  dom.window.close();
});

test('news app keeps only the picked category in the all-news view', () => {
  const src = readFileSync('frontend/js/news-app.js', 'utf8');
  assert.match(src, /function showNewsCategory\(category\) \{ return requestNews\('뉴스', null, \{record:false, all:true, category\}\); \}/);
  assert.match(src, /categoriesOf\?\.\(item\) \|\| \[\]\)\.includes\(category\)/);
  assert.match(src, /window\.GaemiGTPApp = \{ showAllNews, showNewsCategory,/);
});

test('news page (/) right panel header has no ··· menu and no maximize button; the close button stays; rules only with the news-page mark', () => {
  const css = readFileSync('frontend/shell/center-chat/news-feed.css', 'utf8');
  assert.match(css, /\.gaemi-news-page #rightPanel \.right-panel-workspace-menu-wrap,\n\.gaemi-news-page #rightPanel \[data-panel-maximize\] \{ display: none !important; \}/);
  assert.ok(!/#rightPanel [^{]*\[onclick="toggleRightPanel\(\)"\][^{]*\{ display: none/.test(css));
  assert.match(readFileSync('frontend/index.html', 'utf8'), /news-feed\.css\?v=20261219-right-header-v1/);
});

test('news page (/) brings 주요일정 back and keeps it (no X, plugin list says 기본); 거래대금 comes back once; /broadcast can still remove 주요일정 (민재 2026-12-19)', async () => {
  const html = '<aside id="leftSidebarHome"><div id="leftSidebarHomeDefault"><div class="left-sidebar-home__sections"></div></div></aside><aside id="leftMarketSidebar"><div class="flex-1 overflow-y-auto"></div></aside><main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main><aside id="rightPanel"><div id="rightPanelContent"></div></aside><div id="leftPluginContent"></div>';
  const openDock = (url, saved) => {
    const dom = new JSDOM(html, { url, runScripts: 'outside-only' });
    const w = dom.window;
    w.setInterval = () => 0;
    w.fetch = async () => ({ ok: false });
    for (const [k, v] of Object.entries(saved)) w.localStorage.setItem(k, v);
    w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
    w.eval(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js', 'utf8'));
    w.eval(readFileSync('frontend/shell/left-plugin-sidebar/plugin-sidebar.js', 'utf8'));
    w.GaemiGTPWidgetDock.initialize();
    w.GaemiGTPPluginSidebar?.render?.();
    return dom;
  };
  const emptied = { gaemiGTP_central_widget_dock_v1: '[]', gaemiGTP_trading_value_widget_added_v1: 'true' };
  const news = openDock('https://example.test/', emptied);
  let w = news.window;
  assert.deepEqual(Array.from(w.GaemiGTPWidgetDock.getActiveIds()), ['schedule', 'trading-value']);
  assert.equal(w.GaemiGTPWidgetDock.getPlacement('schedule'), 'left');
  assert.equal(w.GaemiGTPWidgetDock.remove('schedule'), false);
  assert.equal(w.GaemiGTPWidgetDock.isActive('schedule'), true);
  assert.equal(w.GaemiGTPWidgetDock.remove('trading-value'), true);
  w.dispatchEvent(new w.Event('pagehide'));
  const after = { gaemiGTP_central_widget_dock_v1: w.localStorage.getItem('gaemiGTP_central_widget_dock_v1'),
    gaemiGTP_news_widgets_restored_v1: w.localStorage.getItem('gaemiGTP_news_widgets_restored_v1'),
    gaemiGTP_trading_value_widget_added_v1: 'true' };
  news.window.close();
  const again = openDock('https://example.test/', after);
  w = again.window;
  assert.deepEqual(Array.from(w.GaemiGTPWidgetDock.getActiveIds()), ['schedule'], '거래대금 stays removed after the one-time restore');
  again.window.close();

  const broadcast = openDock('https://example.test/broadcast', after);
  assert.equal(broadcast.window.GaemiGTPWidgetDock.remove('schedule'), true);
  broadcast.window.close();

  const src = readFileSync('frontend/shell/left-plugin-sidebar/plugin-sidebar.js', 'utf8');
  assert.match(src, /\$\{fixed \? '기본' : used \? '삭제' : '추가'\}/);
  const css = readFileSync('frontend/widgets/schedule/schedule.css', 'utf8');
  assert.match(css, /\.gaemi-news-page \[data-schedule-close\] \{ display: none !important; \}/);
  assert.match(readFileSync('frontend/index.html', 'utf8'), /schedule\.css\?v=20261219-schedule-fixed-v1/);
});

test('관심종목 menu lists the names the 관심종목 widget saved ({symbol, name}) instead of "[object Object]", and × removes them (민재 2026-12-19)', () => {
  const dom = new JSDOM('<div id="leftContextContent"></div>', { url: 'https://example.test/', runScripts: 'outside-only' });
  const w = dom.window;
  w.localStorage.setItem('gaemiGTP_watchlist_v1', JSON.stringify([{ symbol: 'NVDA', name: '엔비디아' }, { symbol: 'TSLA' }, '애플']));
  w.eval(readFileSync('frontend/pages/watchlist/watchlist.js', 'utf8'));
  w.GaemiGTPWatchlist.initialize();
  const root = w.document.getElementById('leftContextContent');
  const names = Array.from(root.querySelectorAll('[data-watchlist-stock]'), b => b.textContent);
  assert.deepEqual(names, ['엔비디아', 'TSLA', '애플']);
  assert.ok(!root.textContent.includes('[object Object]'));
  root.querySelector('[data-watchlist-remove="NVDA"]').click();
  assert.deepEqual(JSON.parse(w.localStorage.getItem('gaemiGTP_watchlist_v1')), [{ symbol: 'TSLA' }, '애플']);
  dom.window.close();
  const html = readFileSync('frontend/index.html', 'utf8');
  assert.match(html, /pages\/watchlist\/watchlist\.js\?v=20261219-watchlist-objects-v1/);
  const widget = readFileSync('frontend/widgets/watchlist/watchlist.js', 'utf8');
  assert.match(widget, /window\.GaemiGTPWatchlistWidget = \{/);
  assert.ok(!/window\.GaemiGTPWatchlist = /.test(widget));
});
