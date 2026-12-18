const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { JSDOM } = require('jsdom');

const HTML = '<aside id="leftMarketSidebar"><div class="flex-1 overflow-y-auto"></div></aside><main id="mainContent"><section id="centralWidgetDock"><div id="centralWidgetDockBody"></div></section></main><aside id="rightPanel"><div id="rightPanelContent"></div></aside>';
const STATE_KEY = 'gaemiGTP_central_widget_dock_v1';
const PLACEMENT_KEY = 'gaemiGTP_widget_placements_v1';

function open(url, saved) {
  const dom = new JSDOM(HTML, { url, runScripts: 'outside-only' });
  const w = dom.window;
  w.setInterval = () => 0;
  w.fetch = async () => ({ ok: false });
  for (const [key, value] of Object.entries(saved)) w.localStorage.setItem(key, value);
  w.eval(readFileSync('frontend/widgets/catalog/catalog.js', 'utf8'));
  w.eval(readFileSync('frontend/shell/center-chat/widget-dock/widget-dock.js', 'utf8'));
  w.GaemiGTPWidgetDock.initialize();
  return dom;
}

const broadcastLayout = {
  [STATE_KEY]: JSON.stringify(['qqq', 'news-feed', 'spy', 'schedule', 'trading-value']),
  [PLACEMENT_KEY]: JSON.stringify({ qqq: 'center', 'news-feed': 'center', spy: 'left', schedule: 'right', 'trading-value': 'left' }),
  gaemiGTP_trading_value_widget_added_v1: 'true'
};

test('news page (/) offers only the news, schedule and trading-value widgets', () => {
  const dom = open('https://example.test/', broadcastLayout);
  const w = dom.window;
  assert.equal(w.GaemiGTPPageMode, 'news');
  assert.deepEqual(Object.keys(w.GaemiGTPWidgetCatalog).sort(), ['news-feed', 'schedule', 'trading-value']);
  assert.deepEqual(Array.from(w.GaemiGTPWidgetDock.getActiveIds()), ['news-feed', 'schedule', 'trading-value']);
  assert.equal(w.document.querySelector('[data-central-widget-id="qqq"]'), null);
  assert.equal(w.document.querySelector('[data-central-widget-id="spy"]'), null);
  assert.equal(w.GaemiGTPWidgetDock.add('qqq'), false);
  assert.equal(w.GaemiGTPWidgetDock.isActive('qqq'), false);
  dom.window.close();
});

test('changes on the news page keep the broadcast widgets saved for /broadcast', () => {
  const news = open('https://example.test/', broadcastLayout);
  news.window.GaemiGTPWidgetDock.remove('schedule');
  news.window.dispatchEvent(new news.window.Event('pagehide'));
  const saved = {
    [STATE_KEY]: news.window.localStorage.getItem(STATE_KEY),
    [PLACEMENT_KEY]: news.window.localStorage.getItem(PLACEMENT_KEY),
    gaemiGTP_trading_value_widget_added_v1: 'true'
  };
  news.window.close();
  assert.deepEqual(JSON.parse(saved[STATE_KEY]).sort(), ['news-feed', 'qqq', 'spy', 'trading-value']);
  assert.equal(JSON.parse(saved[PLACEMENT_KEY]).spy, 'left');

  const broadcast = open('https://example.test/broadcast', saved);
  const w = broadcast.window;
  assert.equal(w.GaemiGTPPageMode, 'broadcast');
  assert.ok(w.GaemiGTPWidgetCatalog.qqq);
  assert.equal(w.GaemiGTPWidgetDock.isActive('qqq'), true);
  assert.equal(w.GaemiGTPWidgetDock.isActive('spy'), true);
  assert.equal(w.GaemiGTPWidgetDock.getPlacement('spy'), 'left');
  assert.ok(w.document.querySelector('[data-central-widget-id="qqq"]'));
  broadcast.window.close();
});
