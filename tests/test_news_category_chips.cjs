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
  assert.deepEqual(rows[0], ['#전체', '#외신', '#시장', '#섹터', '#테마', '#종목']);
  assert.equal(rows.length, 1);
  const calls = [];
  w.GaemiGTPApp = { showAllNews: () => calls.push('all'), showNewsCategory: c => calls.push(c) };
  nav.querySelector('[data-news-category="외신"]').click();
  nav.querySelector('[data-news-category="섹터"]').click();
  nav.querySelector('[data-news-category="전체"]').click();
  assert.deepEqual(calls, ['외신', '섹터', 'all']);
  news.window.close();

  const broadcast = await open('https://example.test/broadcast');
  assert.equal(broadcast.window.document.querySelector('.gaemi-news-categories'), null);
  broadcast.window.close();

  const css = readFileSync('frontend/shell/center-chat/news-feed.css', 'utf8');
  assert.match(css, /\.gaemi-news-page \.gaemi-news-categories \{[^}]*position: absolute; left: 0; right: 0; top: calc\(100% \+ 18px\);/);
  const html = readFileSync('frontend/index.html', 'utf8');
  assert.match(html, /category-chips\.js\?v=20261219-category-one-row-v1/);
  assert.match(html, /news-app\.js\?v=20261220-editorial-desk-v1/);
});

test('news categories follow the news widget tabs exactly: wire news = 외신 (+ its rule tab), own news = 시장/종목/섹터/테마 with 소분류', () => {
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
  assert.deepEqual(of({ source: '개미지티피', category: 'ETF', related_sectors: ['반도체'] }), ['ETF', '섹터', '전체'].sort());
  assert.deepEqual(of({ source: '개미지티피', category: 'ETF', related_themes: ['AI 반도체'] }), ['ETF', '섹터', '전체', '테마'].sort());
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
  assert.match(readFileSync('frontend/index.html', 'utf8'), /news-feed\.css\?v=20261221-home-buttons-centered-v1/);
});

test('news page (/) 주요일정 has its X again like the other widgets; a removed widget comes back from the plugin list (민재 2026-12-19)', () => {
  const html = '<aside id="leftSidebarHome"><div id="leftSidebarHomeDefault"><div class="left-sidebar-home__sections"></div></div></aside><aside id="leftMarketSidebar"><div class="flex-1 overflow-y-auto"></div></aside><main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main><aside id="rightPanel"><div id="rightPanelContent"></div></aside><div id="leftPluginContent"></div>';
  const dom = new JSDOM(html, { url: 'https://example.test/', runScripts: 'outside-only' });
  const w = dom.window;
  w.setInterval = () => 0;
  w.fetch = async () => ({ ok: false });
  w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
  w.eval(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js', 'utf8'));
  w.eval(readFileSync('frontend/shell/left-plugin-sidebar/plugin-sidebar.js', 'utf8'));
  w.GaemiGTPWidgetDock.initialize();
  w.document.dispatchEvent(new w.Event('DOMContentLoaded'));
  assert.ok(w.document.querySelector('[data-central-widget-id="schedule"] [data-schedule-close]'));
  assert.equal(w.GaemiGTPWidgetDock.remove('schedule'), true);
  w.GaemiGTPPluginSidebar.render();
  const item = w.document.querySelector('[data-plugin-widget-id="schedule"]');
  assert.equal(item.querySelector('.plugin-widget-status').textContent, '추가');
  item.click();
  assert.equal(w.GaemiGTPWidgetDock.isActive('schedule'), true);
  assert.equal(w.GaemiGTPWidgetDock.getPlacement('schedule'), 'left');
  dom.window.close();
  assert.ok(!readFileSync('frontend/shell/left-plugin-sidebar/plugin-sidebar.js', 'utf8').includes("'기본'"));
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
  assert.match(html, /pages\/watchlist\/watchlist\.js\?v=20261219-left-order-v1/);
  const widget = readFileSync('frontend/widgets/watchlist/watchlist.js', 'utf8');
  assert.match(widget, /window\.GaemiGTPWatchlistWidget = \{/);
  assert.ok(!/window\.GaemiGTPWatchlist = /.test(widget));
});

test('news page (/) 관심종목 card drops the dock card background, padding and height like 주요일정 and 거래대금 (민재 2026-12-19)', () => {
  const rule = s => s.match(/\.central-widget-card\.central-widget-card--(?:schedule|watchlist) \{([^}]*)\}/)[1].trim();
  const schedule = rule(readFileSync('frontend/widgets/schedule/schedule.css', 'utf8'));
  const watchlist = rule(readFileSync('frontend/widgets/watchlist/watchlist.css', 'utf8'));
  assert.equal(watchlist, schedule);
  assert.match(readFileSync('frontend/widgets/watchlist/watchlist.css', 'utf8'), /\.central-widget-card--watchlist \.gsc-head:has\(\[aria-expanded="false"\]\) \{ margin-bottom: 0; \}/);
  assert.match(readFileSync('frontend/index.html', 'utf8'), /watchlist\.css\?v=20261219-watchlist-style-v1/);
});

test('news page (/) widgets in the 일정 menu start folded (head only) on every load; /broadcast folds 주요일정 too (민재 2026-12-19)', () => {
  const html = '<aside id="leftSidebarHome"><div id="leftSidebarHomeDefault"><div class="left-sidebar-home__sections"></div></div></aside><aside id="leftMarketSidebar"><div class="flex-1 overflow-y-auto"></div></aside><main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main><aside id="rightPanel"><div id="rightPanelContent"></div></aside>';
  for (const [url, folded] of [['https://example.test/', true], ['https://example.test/broadcast', true]]) {
    const dom = new JSDOM(html, { url, runScripts: 'outside-only' });
    const w = dom.window;
    w.setInterval = () => 0;
    w.fetch = async () => ({ ok: false });
    w.localStorage.setItem('gaemiGTP_central_widget_dock_v1', JSON.stringify(['schedule', 'watchlist']));
    w.localStorage.setItem('gaemiGTP_news_layout_v2', 'true');
    w.localStorage.setItem('gaemiGTP_trading_value_widget_added_v1', 'true');
    w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
    w.eval(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js', 'utf8'));
    w.GaemiGTPWidgetDock.initialize();
    const toggle = w.document.querySelector('[data-schedule-toggle]');
    assert.equal(toggle.getAttribute('aria-expanded'), folded ? 'false' : 'true', url);
    assert.equal(w.document.getElementById('scheduleWidgetBody').hidden, folded, url);
    assert.equal(toggle.getAttribute('aria-label'), '주요일정 펼치기');
    if (!url.endsWith('/broadcast')) {
      assert.equal(w.document.querySelector('[data-watchlist-toggle]').getAttribute('aria-expanded'), 'false');
      assert.equal(w.document.getElementById('gwlBody').hidden, true);
    }
    dom.window.close();
  }
  assert.match(readFileSync('frontend/index.html', 'utf8'), /widget-dock\.js\?v=20261219-broadcast-folded-v1/);
});

test('거래대금 widget head reads just "거래대금" on both pages (민재 2026-12-19)', () => {
  for (const url of ['https://example.test/', 'https://example.test/broadcast']) {
    const dom = new JSDOM(readFileSync('frontend/index.html', 'utf8'), { url, runScripts: 'outside-only' });
    assert.equal(dom.window.document.getElementById('rightListTitle').textContent, '거래대금', url);
    dom.window.close();
  }
  const src = readFileSync('frontend/shell/left-market-sidebar/market-sidebar.js', 'utf8');
  assert.match(src, /const titleText = \(\) => '거래대금';/);
  assert.ok(!src.includes("'거래대금 TOP 100'"));
  assert.match(readFileSync('frontend/index.html', 'utf8'), /market-sidebar\.js\?v=20261220-mobile-semis-row-v1/);
});

test('widget heads (주요일정·관심종목·거래대금) follow the theme: dark stays #202228, white mode gets the light surface (민재 2026-12-19)', () => {
  const schedule = readFileSync('frontend/widgets/schedule/schedule.css', 'utf8');
  const tv = readFileSync('frontend/widgets/trading-value/trading-value.css', 'utf8');
  assert.match(schedule, /\.gsc-head \{[^}]*background: var\(--gtp-surface-2\);/);
  assert.match(tv, /\.gtv-head \{[^}]*background: var\(--gtp-surface-2\);/);
  const theme = readFileSync('frontend/theme/theme.css', 'utf8');
  assert.match(theme, /\.dark \{[^}]*--gtp-surface-2: #202228;/s);
  assert.match(readFileSync('frontend/index.html', 'utf8'), /schedule\.css\?v=20261219-head-theme-v1/);
});

test('뉴스 페이지 FM NEWS는 좁은 화면에서도 가운데(왼쪽 16px 당김 덮어씀)', () => {
  const css = readFileSync('frontend/shell/center-chat/news-feed.css', 'utf8');
  assert.match(css, /\.gaemi-news-page \.gaemi-app-header \.gaemi-center-mode-nav\.is-fm-brand \{ left: 50% !important; \}/);
});

test('종목 소분류 기술적(실적 옆)·경영 칸, 경영 알파카 기사는 사이트 피드를 통과 (민재 2026-12-19)', () => {
  const fn = readFileSync('functions/news/macro/us.js', 'utf8');
  assert.match(fn, /ALPACA_CATEGORIES = new Set\(\[[^\]]*'경영'/);
  const src = readFileSync('frontend/widgets/news/news-widget.js', 'utf8');
  assert.match(src, /'종목': \['일정','투자의견','실적','기술적',AI_CATEGORY,'수급','계약','제품','재무','인수합병','경영','법률'\]/);
});
