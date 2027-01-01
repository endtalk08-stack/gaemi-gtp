const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { JSDOM } = require('jsdom');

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
  assert.deepEqual(of({source:'개미지티피',category:'왜 올랐어?',article_format:'kr_popular_published_summary'}), ['왜 올랐어?','전체','종목'].sort());
  assert.deepEqual(of({source:'개미지티피',category:'왜 떨어졌어?',article_format:'us_popular_close'}), ['왜 하락했어?','전체','종목'].sort());
  assert.deepEqual(of({source:'개미지티피',category:'왜 하락했어?',article_format:'us_popular_close'}), ['왜 하락했어?','전체','종목'].sort());
  assert.deepEqual(of({source:'개미지티피',category:'움직임'}), ['움직임','전체','종목'].sort());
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
  assert.match(readFileSync('frontend/index.html', 'utf8'), /news-feed\.css\?v=20261221-latest-gap-v1/);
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
  assert.match(src, /'종목': \['일정','투자의견','실적','어닝콜','기술적',WHY_UP,WHY_DOWN,AI_CATEGORY,'수급','계약','제품','재무','인수합병','경영','법률'\]/);
});

test('news shell hides only three header divider colors and redundant search shortcut', () => {
  const css=readFileSync('frontend/shell/center-chat/news-feed.css','utf8');
  assert.match(css,/\.gaemi-news-page :is\(#leftSidebarHome \.left-sidebar-home__header, #mainContent \.gaemi-app-header, #rightPanel \.right-panel-header\) \{ border-bottom-color: transparent !important; \}/);
  assert.match(css,/\.gaemi-news-page #leftSidebarHome \[data-left-home-search\] \{ display: none !important; \}/);
  const dom=new JSDOM(readFileSync('frontend/index.html','utf8'),{runScripts:'outside-only'});
  assert.equal(dom.window.document.querySelectorAll('#leftSidebarHome header [data-left-home-search]').length,1);
  assert.ok(dom.window.document.querySelector('#leftSidebarHome header button[onclick="closeLeftSidebarHome()"]'));
  assert.ok(dom.window.document.querySelector('#mainContent .gaemi-app-header [data-panel-header-toggle]'));
  assert.ok(dom.window.document.querySelector('#rightPanel .right-panel-header button[onclick="toggleRightPanel()"]'));
  dom.window.close();
});

test('home topics cycle three ranked entries per kind without extra data requests and preserve exact clicks',async()=>{
  const dom=new JSDOM('<div id="mainHeroView"><h1 class="gaemi-home-heading">어떤 뉴스를 듣고 싶으세요?</h1></div>',{url:'https://example.test',runScripts:'outside-only',pretendToBeVisual:true});
  const w=dom.window,d=w.document;
  w.GaemiGTPPageMode='news';w.fetch=()=>assert.fail('No independent API call');
  const now=Date.now(), at=offset=>new Date(now-offset).toISOString();
  const rows=[
    {id:'a',published_at:at(1000),tickers:['$SPCX','$SPCX'],related_sectors:['반도체','반도체'],related_themes:['HBM']},
    {id:'b',published_at:at(2000),tickers:['$SPCX'],related_sectors:['반도체'],related_themes:['자율주행']},
    {id:'c',published_at:at(3000),tickers:['$UBER'],related_sectors:['자동차·모빌리티'],related_themes:['HBM','자율주행']},
    {id:'d',published_at:at(4000),tickers:['$AAPL'],related_sectors:['전자부품'],related_themes:['스마트폰']},
    {id:'old',published_at:at(86400001),tickers:['$OLD'],related_sectors:['오래된 섹터'],related_themes:['오래된 테마']}
  ];
  let loads=0,cycle,finishRoll;const clicks=[];w.setInterval=(fn,ms)=>{assert.equal(ms,7600);cycle=fn;return 1};w.clearInterval=()=>{};w.setTimeout=(fn,ms)=>{assert.equal(ms,500);finishRoll=fn;return 2};w.clearTimeout=()=>{};
  w.GaemiGTPNewsData={getItems:()=>[...rows,rows[0]]};
  w.GaemiGTPUsMacroNews={load:()=>{loads++;return Promise.resolve();}};
  w.GaemiGTPNewsWidget={relatedStockName:x=>({SPCX:'스페이스X',UBER:'우버',AAPL:'애플'})[x]||''};
  w.GaemiGTPApp={requestStock:(name,selection)=>clicks.push({name,selection})};
  w.eval(readFileSync('frontend/shell/center-chat/home-topics.js','utf8'));
  w.eval(readFileSync('frontend/shell/center-chat/home-topics.js','utf8'));
  assert.equal(d.querySelectorAll('.fm-home-typography').length,1);
  assert.equal(d.querySelectorAll('.gaemi-home-heading').length,1);
  const words=()=>[...d.querySelectorAll('.fm-home-topic-word')].map(x=>x.textContent);
  const heading=()=>d.querySelector('.gaemi-home-heading').textContent;
  assert.deepEqual(words(),['반도체','자동차·모빌리티','전자부품']);
  assert.equal(heading(),'어떤 섹터를 듣고 싶으세요?');
  assert.equal(d.querySelector('.fm-home-topic-noun').textContent,'섹터');assert.equal(d.querySelector('.fm-home-topic-particle').textContent,'를');assert.ok(!d.querySelector('.fm-home-topic-slot').contains(d.querySelector('.fm-home-topic-particle')));
  assert.equal(d.querySelector('.fm-home-topic--sector').title,'섹터 1위 · 기사 2건');
  d.querySelector('.fm-home-topic--sector').click();
  cycle();assert.ok(d.querySelector('.is-rolling-out'));finishRoll();
  assert.deepEqual(words(),['스페이스X','우버','애플']);
  assert.equal(heading(),'어떤 종목을 듣고 싶으세요?');
  assert.equal(d.querySelector('.fm-home-topic-noun').textContent,'종목');assert.equal(d.querySelector('.fm-home-topic-particle').textContent,'을');
  d.querySelector('.fm-home-topic--stock').click();
  cycle();assert.ok(d.querySelector('.is-rolling-out'));finishRoll();
  assert.deepEqual(words(),['HBM','자율주행','스마트폰']);
  assert.equal(heading(),'어떤 테마를 듣고 싶으세요?');
  assert.equal(d.querySelector('.fm-home-topic-noun').textContent,'테마');assert.equal(d.querySelector('.fm-home-topic-particle').textContent,'를');
  d.querySelector('.fm-home-topic--theme').click();
  assert.equal(clicks[0].selection.newsTag.kind,'sector');assert.equal(clicks[0].selection.newsTag.value,'반도체');
  assert.equal(clicks[1].selection.symbol,'SPCX');
  assert.equal(clicks[2].selection.newsTag.kind,'theme');assert.equal(clicks[2].selection.newsTag.value,'HBM');
  assert.equal(loads,1);
  cycle();assert.ok(d.querySelector('.is-rolling-out'));finishRoll();assert.deepEqual(words(),['반도체','자동차·모빌리티','전자부품']);
  assert.equal(loads,1);
  await Promise.resolve();dom.window.close();
});
