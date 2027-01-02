'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const test = require('node:test');

const sidebarSource = fs.readFileSync('frontend/shell/left-market-sidebar/market-sidebar.js', 'utf8');
const stockMarksSource = fs.readFileSync('frontend/shell/left-market-sidebar/stock-marks.js', 'utf8');
const sidebarCss = fs.readFileSync('frontend/shell/left-market-sidebar/market-sidebar.css', 'utf8');
const themeCss = fs.readFileSync('frontend/theme/theme.css', 'utf8');
const analysisSource = fs.readFileSync('frontend/shell/center-chat/analysis-flow.js', 'utf8');

class Element {
  constructor(tagName = 'div') {
    this.tagName = tagName;
    this.dataset = {};
    this.children = [];
    this.listeners = {};
    this.classList = {
      values: () => String(this.className || '').split(/\s+/).filter(Boolean),
      contains: name => this.classList.values().includes(name),
      add: (...names) => { this.className = [...new Set([...this.classList.values(), ...names])].join(' '); },
      remove: (...names) => { this.className = this.classList.values().filter(name => !names.includes(name)).join(' '); },
      toggle: (name, force) => {
        const shouldAdd = force === undefined ? !this.classList.contains(name) : Boolean(force);
        if (shouldAdd) this.classList.add(name); else this.classList.remove(name);
        return shouldAdd;
      }
    };
    this.animations = [];
    this.style = {};
    // CSS custom properties and !important boxes (market-cap treemap) go through setProperty.
    Object.defineProperty(this.style, 'setProperty', { value(name, value) { this[name] = value; } });
    Object.defineProperty(this.style, 'removeProperty', { value(name) { delete this[name]; } });
    this.hidden = false;
    this.isConnected = true;
    this.parentElement = null;
    this.textContent = '';
    this.innerHTML = '';
  }
  addEventListener(name, handler) { (this.listeners[name] ||= []).push(handler); }
  click() { for (const fn of this.listeners.click || []) fn(); }
  setAttribute() {}
  append(...nodes) { for (const node of nodes) this.appendChild(node); }
  appendChild(child) {
    if (child.parentElement) {
      child.parentElement.children = child.parentElement.children.filter((node) => node !== child);
    }
    this.children = this.children.filter((node) => node !== child);
    this.children.push(child);
    child.parentElement = this;
    return child;
  }
  insertBefore(child, sibling) {
    if (child.parentElement) {
      child.parentElement.children = child.parentElement.children.filter((node) => node !== child);
    }
    this.children = this.children.filter((node) => node !== child);
    const index = this.children.indexOf(sibling);
    if (index < 0) this.children.push(child);
    else this.children.splice(index, 0, child);
    child.parentElement = this;
    return child;
  }
  replaceWith(...nodes) {
    const parent = this.parentElement;
    if (!parent) return;
    const index = parent.children.indexOf(this);
    parent.children.splice(index, 1, ...nodes);
    this.parentElement = null;
    nodes.forEach(node => { node.parentElement = parent; });
  }
  focus() {}
  replaceChildren(...nodes) {
    this.children.forEach((node) => { if (node.parentElement === this) node.parentElement = null; });
    this.children = [...nodes];
    this.children.forEach((node) => { node.parentElement = this; });
  }
  contains(child) { return this.children.some((node) => node === child || node.contains?.(child)); }
  getBoundingClientRect() {
    return { top: this.parentElement ? this.parentElement.children.indexOf(this) * 40 : 0 };
  }
  animate(keyframes, options) { this.animations.push({ keyframes, options }); }
  getClientRects() {
    let current = this;
    while (current) {
      if (current.hidden) return [];
      current = current.parentElement;
    }
    return [1];
  }
  querySelectorAll(selector) {
    if (selector === ':scope > button[data-original-index]') {
      return this.children.filter((item) => item.tagName === 'button' && 'originalIndex' in item.dataset);
    }
    const classMatch = selector.match(/^\.([a-z0-9_-]+)(?:\[data-([a-z0-9_-]+)\])?$/i);
    if (!classMatch) return [];
    const [, className, dataName] = classMatch;
    const dataKey = dataName ? dataName.replace(/-([a-z])/g, (_, letter) => letter.toUpperCase()) : '';
    const found = [];
    const visit = node => {
      for (const child of node.children || []) {
        if (child.classList?.contains(className) && (!dataKey || Object.prototype.hasOwnProperty.call(child.dataset, dataKey))) {
          found.push(child);
        }
        visit(child);
      }
    };
    visit(this);
    return found;
  }
  querySelector(selector) {
    const key = selector === '[data-market-rank]' ? 'marketRank' :
      selector === '[data-stock-issue]' ? 'stockIssue' : null;
    if (key) {
      const search = (node) => {
        if (node.dataset[key]) return node;
        for (const child of node.children) {
          const found = search(child);
          if (found) return found;
        }
        return null;
      };
      return search(this);
    }
    return this.querySelectorAll(selector)[0] || null;
  }
}

const flush = () => new Promise((resolve) => setImmediate(resolve));

function setup({ deferred = false, initialOrder = [], sidebarOpen = true, featuredSix = false, newsAi = null, valueRows: initialValueRows = null, calendar = null, sectors = null, industries = null, proxyEtfs = [], sectorHeader = null, initialHeatmapCache = null, deferHeatmap = false } = {}) {
  let mockNow = 1_000_000;
  const storage = new Map([[
    'gaemiGTP_market_sidebar_order_us_value_v1', JSON.stringify(initialOrder)
  ]]);
  if(initialHeatmapCache)storage.set('gaemiGTP_us_heatmap_last_verified_cap30_v2',JSON.stringify(initialHeatmapCache));
  const localStorage = {
    getItem(key) { return storage.get(key) || null; },
    setItem(key, value) { storage.set(key, value); }
  };
  const list = new Element('div');
  const industryMap = new Element('div');
  const industrySlot = new Element('div');
  industrySlot.hidden = true;
  industrySlot.appendChild(industryMap);
  const title = new Element();
  const metric = new Element();
  const rankingSection = new Element();
  rankingSection.append(title, metric, list);
  const subtitle = new Element();
  const realtimeTab = new Element('button'); realtimeTab.dataset.infoTabAction = 'realtime';
  const industryTab = new Element('button'); industryTab.dataset.infoTabAction = 'industry';
  const valueTab = new Element('button'); valueTab.dataset.infoTabAction = 'value';
  const gainTab = new Element('button'); gainTab.dataset.infoTabAction = 'gain';
  const lossTab = new Element('button'); lossTab.dataset.infoTabAction = 'loss';
  const sidebar = new Element();
  sidebar.querySelector = (selector) => ({
    '#marketRankingList': list,
    '#marketIndustryMap': industryMap,
    '#marketIndustryWidgetSlot': industrySlot,
    '#rightListTitle': title,
    '#rightListMetric': metric,
    '.market-sidebar-subtitle': subtitle
  })[selector] || null;
  sidebar.querySelectorAll = (selector) =>
    selector === '[data-info-tab-action]' ? [realtimeTab, industryTab, valueTab, gainTab, lossTab] : [];
  const documentListeners = {};
  const logoImages = [];
  const document = {
    visibilityState: 'visible',
    body: { classList: { contains(name) { return sidebarOpen && name === 'left-market-open'; }, remove() {}, toggle() {} } },
    documentElement: { style: { setProperty() {} } },
    getElementById(id) {
      return ({ leftMarketSidebar: sidebar, marketRankingList: list, rightListTitle: title })[id] || null;
    },
    createElement(tagName) {
      const element = new Element(tagName);
      if (tagName === 'img') logoImages.push(element);
      return element;
    },
    createElementNS(_namespace, tagName) { return new Element(tagName); },
    addEventListener(name, fn) { documentListeners[name] = fn; }
  };
  const listeners = {};
  const sockets = [];
  class MockWebSocket {
    static CLOSING = 2;
    constructor(url) { this.url = url; this.readyState = 1; sockets.push(this); }
    close() { this.readyState = 3; this.onclose?.(); }
  }
  // The tabs are gone: these fake buttons stand for which widget is on screen.
  const shown = { value: sidebarOpen, industry: false };
  rankingSection.hidden = !shown.value;
  const window = {
    GaemiGTPWidgetDock: {
      isActive: id => (id === 'industry' ? shown.industry : false),
      getPlacement: () => 'left', syncLeftTabs() {}
    },
    WebSocket: MockWebSocket,
    GaemiGTPUsNewsAi: newsAi,
    innerWidth: 1200,
    location: { hostname: 'gaemi-gtp.onrender.com', origin: 'https://gaemi-gtp.onrender.com' },
    // Fake browser: acknowledge polling without starting a background timer.
    setInterval() { return 1; },
    setTimeout() { return 1; },
    clearTimeout() {},
    addEventListener(name, fn) { (listeners[name] ||= []).push(fn); },
    dispatchEvent(event) { for (const fn of listeners[event.type] || []) fn(event); }
  };
  const calls = [];
  let valueRows = initialValueRows || [
    { name: '일라이 릴리', symbol: 'LLY', mark_ticker: 'LLY', identity_status: 'verified', issue_headline: '' },
    { name: '테슬라', symbol: 'TSLA.O', mark_ticker: 'TSLA', identity_status: 'verified', issue_headline: '기존 이슈' }
  ];
  let resolveDeferred = null;
  let resolveHeatmap = null;
  const fetch = async (url, opts) => {
    calls.push({ url, opts });
    if (url === '/market/us-top100') {
      return { ok: true, json: async () => ({ ok: true, captured_at: '2026-12-03T23:10:00Z', items: valueRows }) };
    }
    if (url === '/stocks/us/instruments.json') {
      return { ok: true, json: async () => ({ ok: true, items: [] }) };
    }
    if (url === '/market/us-industries?include_stocks=1&view=heatmap' && industries) {
      if(deferHeatmap) await new Promise(resolve=>{resolveHeatmap=resolve;});
      return { ok: true, json: async () => ({ ok: true, source: 'kiwoom:usa10101+usa23000', items: industries, proxy_etf_quotes: proxyEtfs, sector_etf_header: sectorHeader }) };
    }
    if (url === '/market/us-industries?include_stocks=1&view=heatmap') {
      return { ok: true, json: async () => ({
        ok: true, source: 'kiwoom:usa10101+usa23000', sort: 'marketcap',
        items: [
          { key: 'semiconductors', name: '반도체', change_pct: 1.8, stocks: [
            { name: 'AMD', symbol: 'AMD.O', change_pct: 5, market_cap_usd: 100, trading_value: 300 },
            { name: '엔비디아', symbol: 'NVDA.O', rank: 1, change_pct: 2.5, market_cap_usd: 1000 },
            { name: '브로드컴', symbol: 'AVGO.O', change_pct: 1.5, market_cap_usd: 500, trading_value: 100 },
            { name: '마이크론', symbol: 'MU.O', change_pct: 20, market_cap_usd: 50 },
          ], featured_stocks: featuredSix ? [
            { name: '엔비디아', symbol: 'NVDA.O', change_pct: 2.5 },
            { name: 'TSMC', symbol: 'TSM.N', change_pct: 4 },
            { name: '브로드컴', symbol: 'AVGO.O', change_pct: 1.5 },
            { name: 'AMD', symbol: 'AMD.O', change_pct: 5 },
            { name: '마이크론', symbol: 'MU.O', change_pct: 20 },
            { name: 'SK하이닉스 ADR', symbol: 'SKHY.O', change_pct: 2 },
          ] : [] },
          { key: 'software', name: '소프트웨어', stocks: [
            { name: '앤스로픽', symbol: 'ANT.O', change_pct: 3, market_cap_usd: 30, trading_value: 200 },
            { name: '애플', symbol: 'AAPL.O', change_pct: 1 },
            { name: '마이크로소프트', symbol: 'MSFT.O', change_pct: 2 },
            { name: '오라클', symbol: 'ORCL.N', change_pct: -1 },
            { name: '팔란티어', symbol: 'PLTR.O', change_pct: 4 },
            { name: '팔로 알토 네트웍스', symbol: 'PANW.O', change_pct: 9 },
          ], featured_stocks: featuredSix ? [
            { name: '앤스로픽', symbol: 'ANT.O', change_pct: 3 },
            { name: '마이크로소프트', symbol: 'MSFT.O', change_pct: 2 },
            { name: '애플', symbol: 'AAPL.O', change_pct: 1 },
            { name: '팔란티어', symbol: 'PLTR.O', change_pct: 4 },
            { name: '오라클', symbol: 'ORCL.N', change_pct: -1 },
            { name: '세일즈포스', symbol: 'CRM.N', change_pct: 0 },
          ] : [] },
          { key: 'healthcare', name: '헬스케어', change_pct: -0.8, stocks: [
            { name: '일라이 릴리', symbol: 'LLY.N', rank: 1, change_pct: -1.25, market_cap_usd: 900 },
            { name: '애브비', symbol: 'ABBV.N', change_pct: 1, market_cap_usd: 800 },
          ] },
          { key: 'biotech', name: '바이오', stocks: [
            { name: '모더나', symbol: 'MRNA.O', market_cap_usd: 700 },
            { name: '애브비', symbol: 'ABBV.N', market_cap_usd: 800 },
            { name: '길리어드', symbol: 'GILD.O', market_cap_usd: 600 },
            { name: '리제네론', symbol: 'REGN.O', market_cap_usd: 500 },
          ] },
          { key: 'bitcoin_related', name: '비트코인 관련 종목', stocks: [
            { name: '코인베이스', symbol: 'COIN.O', market_cap_usd: 600 },
          ] },
          { key: 'communication', name: '커뮤니케이션', stocks: [
            { name: '알파벳 Class A', symbol: 'GOOGL.O', issuer_key: 'US:ALPHABET', market_cap_usd: 850 },
            { name: '메타', symbol: 'META.O', issuer_key: 'US:META', market_cap_usd: 800 },
            { name: '알파벳 Class C', symbol: 'GOOG.O', issuer_key: 'US:ALPHABET', market_cap_usd: 900 },
            { name: '넷플릭스', symbol: 'NFLX.O', issuer_key: 'US:NETFLIX', market_cap_usd: 700 },
          ] },
          ...[
            ['energy','에너지'],['finance','금융'],['consumer_staples','필수소비재'],
            ['industrials','산업재'],['internet_platforms','인터넷플랫폼'],
            ['consumer_discretionary','경기소비재'],['it_hardware','IT하드웨어']
          ].map(([key,name]) => ({ key, name, stocks: [] })),

        ]
      }) };
    }
    if (url.endsWith('/market/issue-headlines')) {
      const request = JSON.parse(opts.body);
      assert.deepEqual(request, { market: 'us', items: [{ name: '일라이 릴리', symbol: 'LLY' }] });
      if (deferred) {
        await new Promise((resolve) => { resolveDeferred = resolve; });
      }
      return { ok: true, json: async () => ({ ok: true, items: [
        { name: '일라이 릴리', symbol: 'LLY', headline: '사업 제휴 이슈' }
      ] }) };
    }
    if (url === '/news/calendar/us' && calendar) {
      return { ok: true, json: async () => ({ ok: true, items: calendar }) };
    }
    if (url === '/news/sectors/us' && sectors) {
      return { ok: true, json: async () => ({ ok: true, ...sectors }) };
    }
    if (url.endsWith('/market/us-live-quotes')) {
      return { ok: true, json: async () => ({ ok: true, items: [] }) };
    }
    throw new Error('unexpected request: ' + url);
  };
  vm.runInNewContext(stockMarksSource, { window });
  vm.runInNewContext(sidebarSource, {
    AbortController,
    window, document, fetch, console, localStorage,
    Date: class extends Date { static now() { return mockNow; } },
    CustomEvent: class { constructor(type, options) { this.type = type; this.detail = options?.detail; } }
  });
  documentListeners.DOMContentLoaded();
  const showWidget = (value, industry) => {
    shown.value = value; shown.industry = industry;
    rankingSection.hidden = !value;
    window.dispatchEvent({ type: 'gaemi:widget-placement' });
  };
  realtimeTab.addEventListener('click', () => showWidget(false, false));
  industryTab.addEventListener('click', () => showWidget(false, true));
  valueTab.addEventListener('click', () => showWidget(true, false));
  return {
    window, list, industryMap, industrySlot, rankingSection,
    realtimeTab, industryTab, valueTab, gainTab, lossTab, calls, storage, logoImages, sockets,
    industryQuotes(items) { sockets.at(-1).onmessage({ data: JSON.stringify({ type: 'industry-quotes', items }) }); },
    marketEtfQuotes(items) { sockets.at(-1).onmessage({ data: JSON.stringify({ type: 'market-etf-quotes', items }) }); },
    onMarketEtfQuotes(fn) { (listeners['gaemi:market-etf-quotes'] ||= []).push(fn); },
    replaceValueRows(rows) { mockNow += 61_000; valueRows = rows; valueTab.click(); },
    advanceTime(milliseconds) { mockNow += milliseconds; },
    event(detail) { for (const handler of listeners['gaemi:analysis-issues-ready'] || []) handler({ detail }); },
    dispatchNewsAi() { window.dispatchEvent({ type: 'gaemi:us-news-ai' }); },
    resolvePost() { assert.ok(resolveDeferred); resolveDeferred(); },
    resolveMap() {assert.ok(resolveHeatmap);resolveHeatmap();}
  };
}

test('US trading-value sidebar removes hashtag prefixes and preserves AI issue spacing', async () => {
  const app = setup({ newsAi: {
    load: async () => {},
    renderKeyword: (element, symbol) => {
      element.textContent = symbol === 'LLY' ? '엔비디아 CEO 반도체 우회 반출 증언' : '';
    }
  } });
  await flush();
  const rows = app.list.querySelectorAll(':scope > button[data-original-index]');
  assert.equal(rows[0].dataset.stockSymbol, 'LLY');
  assert.equal(rows[0].querySelector('[data-stock-issue]').textContent,
    '엔비디아 CEO 반도체 우회 반출 증언');
  assert.equal(rows[0].querySelector('[data-stock-issue]').textContent.includes('#'), false);
});

test('GOOG and GOOGL appear as one Alphabet trading-value row without merging the quote ticker', async () => {
  const app = setup({ valueRows: [
    { rank: 1, name: '엔비디아', symbol: 'NVDA', exchange: 'ND' },
    { rank: 2, name: '알파벳 Class C', symbol: 'GOOG', exchange: 'ND' },
    { rank: 3, name: '알파벳 Class A', symbol: 'GOOGL', exchange: 'ND' },
    { rank: 4, name: '브로드컴', symbol: 'AVGO', exchange: 'ND' }
  ] });
  await flush();
  const rows = app.list.querySelectorAll(':scope > button[data-original-index]');
  assert.equal(rows.length, 3);
  assert.equal(rows[1].dataset.stockName, '알파벳');
  assert.equal(rows[1].dataset.companyKey, 'US:ALPHABET');
  assert.equal(rows[1].dataset.displayTicker, 'GOOGL');
  assert.equal(rows[1].dataset.stockSymbol, 'GOOG',
    'keep the higher-ranked actual share-class ticker for its live quote and chart');
  assert.equal(rows[1].dataset.originalRank, '2');
  assert.equal(rows[1].querySelector('[data-market-rank]').textContent, '02');
  assert.equal(rows[1].children[2].children[0].title, '알파벳 Class C / 알파벳 Class A',
    'the combined Alphabet row keeps both full source share-class names in its tooltip');
  assert.match(rows[1].children[1].title, /GOOGL/,
    'show the canonical Class A ticker label for the combined company');
  assert.equal(rows[2].dataset.stockSymbol, 'AVGO');
});

test('trading-value TOP100 aliases shorten names without changing source identity', async () => {
  const app = setup({ valueRows: [
    { rank: 1, name: '메타 플랫폼스(페이스북)', symbol: 'META', exchange: 'ND' },
    { rank: 2, name: '아마존닷컴', symbol: 'AMZN', exchange: 'ND' },
    { rank: 3, name: '팔로 알토 네트웍스', symbol: 'PANW', exchange: 'ND' },
    { rank: 4, name: '마벨 테크놀로지 그룹', symbol: 'MRVL', exchange: 'ND' },
    { rank: 5, name: '크라우드스트라이크 홀딩스', symbol: 'CRWD', exchange: 'ND' },
    { rank: 6, name: '모덱서스 솔루션스', symbol: 'MOD', exchange: 'NY' }
  ] });
  await flush();
  const rows = app.list.querySelectorAll(':scope > button[data-original-index]');
  const names = rows.map(row => row.children[2].children[0]);
  assert.deepEqual(names.map(name => name.textContent), [
    '메타', '아마존', '팔로알토', '마벨', '크라우드스트라이크', '모딘'
  ]);
  assert.equal(names[0].title, '메타 플랫폼스(페이스북)',
    'hovering the short label must reveal the full source company name');
  assert.equal(rows[0].dataset.stockName, '메타 플랫폼스(페이스북)');
  assert.equal(rows[0].dataset.stockSymbol, 'META');
  assert.equal(rows[2].dataset.stockSymbol, 'PANW');
  assert.equal(rows[5].dataset.stockSymbol, 'MOD');
});

test('trading-value display alias map covers 100 distinct ticker symbols', () => {
  const block = sidebarSource.match(/const TRADING_VALUE_DISPLAY_NAMES = Object\.freeze\(\{([\s\S]*?)\n  \}\);/);
  assert.ok(block, 'the explicit TOP100 display-name map must exist');
  const symbols = [...block[1].matchAll(/(?:^|,)\s*([A-Z0-9]+):\s*'/g)].map(match => match[1]);
  assert.equal(symbols.length, 100);
  assert.equal(new Set(symbols).size, 100);
});

test('news reads the same TOP100 short names by ticker', () => {
  const app = setup();
  const names = app.window.GaemiGTPTradingValueNames;
  assert.equal(names.nameFor('META'), '메타');
  assert.equal(names.nameFor('$META'), '메타');
  assert.equal(names.nameFor('PANW'), '팔로알토');
  assert.equal(names.nameFor('GOOG'), '알파벳');
  assert.equal(names.nameFor('BRK.B'), '버크셔');
  assert.equal(names.nameFor('ZZZZ'), '', 'stocks outside the list keep their existing names');
});

test('industry tab uses the dedicated Kiwoom industry market-cap endpoint, never TOP20', async () => {
  const aiCalls = [];
  const app = setup({ newsAi: {
    load: async () => {},
    keywordsFor: symbol => {
      aiCalls.push(['keywords', symbol]);
      return symbol === 'GOOGL' ? ['제미나이 광고 확대'] : [];
    },
    renderKeyword: (element, symbol) => {
      aiCalls.push(['render', symbol]);
      element.textContent = '제미나이 광고 확대';
    }
  } });
  await flush();
  const callsBeforeTab = app.calls.length;
  app.industryTab.click();
  await flush();
  assert.ok(app.calls.slice(callsBeforeTab).some((call) =>
    call.url === '/market/us-industries?include_stocks=1&view=heatmap'));
  assert.equal(app.calls.slice(callsBeforeTab).some((call) =>
    call.url === '/market/us-top100'), false);
  // 유틸리티·부동산·소재 removed: no stock in the trading-value TOP100.
  assert.equal(app.industryMap.children.length, 10);
  assert.equal(app.industryMap.children.some((row) =>
    ['유틸리티', '부동산', '소재'].includes(row.children[0]?.children[0]?.textContent)), false);
  const rowFor = (name) => app.industryMap.children.find((row) =>
    row.children[0]?.children[0]?.textContent === name);
  const technology = rowFor('정보기술');
  assert.equal(technology.children[0].children[1].textContent, '—');
  assert.equal(technology.children[0].children.length, 3);
  assert.equal(technology.children[0].children[2].textContent, 'XLK');
  // No earnings today: no sector line, and stock keywords are never borrowed for it.
  assert.doesNotMatch(technology.children[0].className, /industry-map-sector-with-note/);
  assert.equal(rowFor('커뮤니케이션').children[0].children.length, 3);
  assert.deepEqual(technology.children[1].children.map((tile) => tile.children[0].textContent),
    ['앤트로픽', '애플', '마이크로소프트', '팔로알토', '크라우드스트라이크', '오라클', '시스코', '팔란티어']);
  assert.equal(technology.children[1].children[0].children[1].textContent, '+3.00%');
  assert.equal(technology.children[1].children[3].children[0].title, '팔로 알토 네트웍스',
    'the shortened industry label keeps the full source name in its tooltip');
  assert.deepEqual(technology.children[1].children.map(tile => tile.dataset.industrySymbol),
    ['ANT','AAPL','MSFT','PANW','CRWD','ORCL','CSCO','PLTR']);
  assert.equal(technology.children[1].children[3].children[1].textContent, '+9.00%');
  for (const index of [4,6]) assert.equal(technology.children[1].children[index].children[1].textContent, '—');
  const healthcare = rowFor('헬스케어');
  assert.equal(healthcare.children[0].children[1].textContent, '—');
  assert.deepEqual(healthcare.children[1].children.map((tile) => tile.children[0].textContent),
    ['일라이 릴리', '길리어드', '모더나', '유나이티드헬스']);
  assert.equal(healthcare.children[1].children[0].children[1].textContent, '-1.25%');
  const approvedRows = [
    ['에너지', ['GEV','LNG','XOM','CVX'], ['GEV','LNG']],
    ['커뮤니케이션', ['SPCX','META','GOOG','APP'], ['APP']],
    ['금융', ['JPM','V','BRKB','MA'], ['V','MA']],
    ['필수소비재', ['WMT','COST','KO','PEP'], ['WMT']],
    ['산업재', ['BE','UBER','VRT'], ['VRT']],
    ['경기소비재', ['TSLA','AMZN','HD','BKNG'], ['AMZN','HD','BKNG']]
  ];
  for (const [name, symbols, pending] of approvedRows) {
    const tiles = rowFor(name).children[1].children;
    assert.deepEqual(tiles.map(tile => tile.dataset.industrySymbol), symbols);
    for (const symbol of pending) {
      assert.equal(tiles.find(tile => tile.dataset.industrySymbol === symbol).children[1].textContent, '—');
    }
  }
  const communication = rowFor('커뮤니케이션');
  const alphabetCell = communication.children[1].children.find(tile => tile.dataset.industrySymbol === 'GOOG');
  assert.ok(alphabetCell, 'the industry roster must match the GOOG Class C source row to the approved Alphabet company slot');
  assert.equal(alphabetCell.dataset.industryNewsSymbol, 'GOOGL');
  const alphabetTile = alphabetCell.classList.contains('industry-map-stock-cell-with-issue')
    ? alphabetCell.children[0] : alphabetCell;
  assert.equal(alphabetTile.children[0].textContent, '알파벳');
  assert.equal(alphabetTile.children[0].title, '알파벳 Class C',
    'the shared company label keeps the selected share-class source name available on hover');
  const metaCell = communication.children[1].children.find(tile => tile.dataset.industrySymbol === 'META');
  assert.equal(metaCell.children[0].textContent, '메타');
  assert.ok(aiCalls.some(([kind, symbol]) => kind === 'render' && symbol === 'GOOGL'),
    'a GOOG/Class C AI news item must be rendered against the unified Alphabet keyword identity');
  assert.equal(alphabetCell.children[1]?.textContent, '제미나이 광고 확대');
  const allTiles = app.industryMap.children.flatMap(row => row.children[1].children);
  assert.equal(allTiles.length, 50);
  assert.equal(new Set(allTiles.map(tile => tile.dataset.industrySymbol)).size, 50);
  assert.ok(app.industryMap.children.every(row => ['산업재','비트코인'].includes(row.children[0]?.children[0]?.textContent) ? row.children[1].children.length === 3 : row.children[1].children.length % 4 === 0));
  const themeRows = app.industryMap.children.filter((row) =>
    ['반도체', '비트코인'].includes(row.children[0]?.children[0]?.textContent));
  assert.deepEqual(themeRows.map((row) => row.children[0].children[0].textContent), ['반도체', '비트코인']);
  assert.ok(app.industryMap.children.every((row) =>
    row.children[0].children.some((child) => child.className === 'industry-map-sector-name')
      && row.children[0].children.some((child) => child.className === 'industry-map-sector-change')));
  assert.equal(themeRows[0].children[1].children.length, 12);
  // Stock tiles show the Korean name only; no ticker text is rendered.
  themeRows.forEach((row) => row.children[1].children.forEach((tile) =>
    assert.ok(!tile.children.some((c) => c.className === 'industry-map-stock-symbol'))));
  const semiconductorCells = themeRows[0].children[1].children;
  assert.deepEqual(semiconductorCells.map(tile => tile.dataset.industrySymbol),
    ['NVDA','MU','SNDK','AMD','AVGO','INTC','TSM','MRVL','ASML','LRCX','AMAT','SKHY']);
  for (const ticker of ['SNDK','INTC','MRVL','ASML','LRCX','AMAT']) {
    assert.equal(semiconductorCells.find(tile => tile.dataset.industrySymbol === ticker).children[1].textContent, '—');
  }
  // No hard-coded sample headline: the row stays compact until a real AI story loads.
  assert.ok(!themeRows[0].className.includes('industry-map-row-has-news'));
  assert.ok(!themeRows[0].querySelector('.industry-map-stock-issue'));
  assert.equal(app.industryMap.children.some(row => row.children[0]?.children[0]?.textContent === '바이오'), false);
  assert.deepEqual(themeRows[1].children[1].children.map(tile => tile.dataset.industrySymbol), ['MSTR','COIN','IREN']);
  assert.equal(themeRows[1].children[1].children[2].children[1].textContent, '—');
});

test('featured industries expand only from complete Kiwoom stock lists and reuse live quotes', async () => {
  const app = setup({ featuredSix: true });
  await flush();
  app.industryTab.click();
  await flush();
  const rowFor = (name) => app.industryMap.children.find(row =>
    row.children[0]?.children[0]?.textContent === name);
  const names = row => row.children[1].children.map(tile => tile.children[0].textContent).sort();
  assert.deepEqual(names(rowFor('반도체')), ['AMD','SK하이닉스','TSMC','마이크론','브로드컴','엔비디아','샌디스크','인텔','마벨','ASML','램리서치','어플라이드'].sort());
  assert.deepEqual(names(rowFor('정보기술')), ['앤트로픽', '애플', '마이크로소프트', '팔로알토', '크라우드스트라이크', '오라클', '시스코', '팔란티어'].sort());
  assert.match(rowFor('반도체').className, /industry-map-row-featured/);
  assert.match(rowFor('정보기술').className, /industry-map-row-featured/);
  assert.equal(rowFor('헬스케어').children[1].children.length, 4);
  assert.doesNotMatch(rowFor('헬스케어').className, /industry-map-row-featured/);
  app.industryQuotes([{symbol: 'SKHY.O', price: 120, change_pct: 7.5,
    received_at_ms: 1_000_000, stale: false},
    {symbol: 'SNDK.O', price: 100, change_pct: 9,
      received_at_ms: 1_000_000, stale: false},
    {symbol: 'PANW.O', price: 100, change_pct: 9,
    received_at_ms: 1_000_000, stale: false}]);
  assert.equal(rowFor('정보기술').children[1].children[3].children[1].textContent, '+9.00%');
  const pending = rowFor('반도체').children[1].children.find(tile => tile.dataset.industrySymbol === 'SNDK');
  assert.equal(pending.children[1].textContent, '+9.00%');
  const hynix = rowFor('반도체').children[1].children.find(tile => tile.children[0].textContent === 'SK하이닉스');
  assert.equal(hynix.children[1].textContent, '+7.50%');
});

test('SPY and DIA use their own message on the existing quote socket', async () => {
  const app = setup();
  await flush();
  app.industryTab.click();
  await flush();
  const received = [];
  app.onMarketEtfQuotes(event => received.push(event.detail.items));
  const reads = app.calls.length;
  const quotes = [
    { symbol: 'SPY', price: 600, change_pct: 0.5, received_at_ms: 1_000_000, stale: false },
    { symbol: 'DIA', price: 450, change_pct: -0.4, received_at_ms: 1_000_000, stale: false },
    { symbol: 'XLK', price: 100, change_pct: 1, received_at_ms: 1_000_000, stale: false }
  ];
  app.industryQuotes(quotes);
  assert.equal(received.length, 0);
  const firstSector = app.industryMap.children[0];
  assert.ok(firstSector);
  app.marketEtfQuotes(quotes);
  assert.deepEqual(Array.from(received.at(-1), quote => quote.symbol), ['SPY', 'DIA']);
  assert.equal(app.industryMap.children[0], firstSector);
  assert.equal(app.calls.length, reads);
});

test('industry map consumes fresh Kiwoom websocket quotes for its selected stock', async () => {
  const app = setup();
  await flush();
  app.industryTab.click();
  await flush();
  assert.equal(app.sockets.length, 1);
  app.industryQuotes([
    { symbol: 'NVDA.O', price: 120, change_pct: -3.2,
      received_at_ms: 1_000_000, stale: false },
    { symbol: 'XLK', price: 150, change_pct: 1.75,
      received_at_ms: 1_000_000, stale: false },
  ]);
  const technology = app.industryMap.children.find((row) => row.children[0]?.children[0]?.textContent === '정보기술');
  assert.deepEqual(technology.children[1].children.map((tile) => tile.children[0].textContent),
    ['앤트로픽', '애플', '마이크로소프트', '팔로알토', '크라우드스트라이크', '오라클', '시스코', '팔란티어']);
  assert.equal(technology.children[1].children[0].children[1].textContent, '+3.00%');
  assert.equal(technology.children[0].children.length, 3);
  assert.equal(technology.children[0].children[2].textContent, 'XLK');
  assert.equal(technology.children[0].children[1].textContent, '+1.75%');
  const semiconductor = app.industryMap.children.find((row) => row.children[0]?.children[0]?.textContent === '반도체');
  const nvidiaTile = semiconductor.children[1].children.find((tile) => tile.dataset.industrySymbol === 'NVDA');
  assert.ok(nvidiaTile);
  assert.equal(nvidiaTile.children[0].textContent, '엔비디아');
  assert.equal(nvidiaTile.children[1].textContent, '-3.20%');
  assert.equal(nvidiaTile.children[2].textContent, 'NVDA');
  assert.equal(nvidiaTile.children[2].children.length, 0);
});

// Kiwoom market caps (billion USD) read on the server 2026-12-16; roster names as the API sends them.
const TREEMAP_CAPS = {
  semiconductors: [['NVDA', 2851], ['AVGO', 1677], ['TSM', 1652], ['MU', 966], ['SKHY', 821], ['AMD', 688],
    ['ASML', 493], ['INTC', 274], ['AMAT', 230], ['LRCX', 217], ['MRVL', 132], ['SNDK', 93]],
  software: [['AAPL', 4766], ['MSFT', 3135], ['ANT', 1751], ['CSCO', 469], ['PLTR', 431], ['PANW', 365],
    ['ORCL', 335], ['CRWD', 240]],
  communication: [['GOOGL', 3203], ['SPCX', 2026], ['META', 1683], ['APP', 143]],
  consumer_discretionary: [['AMZN', 2713], ['TSLA', 1446], ['HD', 329], ['BKNG', 109]],
  bitcoin_related: [['HOOD', 57.6], ['COIN', 23.8], ['MSTR', 23.7], ['IREN', 5.0]],
  industrials: [['CAT', 242], ['UBER', 118], ['VRT', 65], ['BE', 53]],
  energy: [['XOM', 599], ['CVX', 377], ['GEV', 187], ['LNG', 62]],
  finance: [['BRKB', 1177], ['V', 770], ['JPM', 770], ['MA', 557]],
  healthcare: [['LLY', 1269], ['UNH', 303], ['GILD', 193], ['MRNA', 88]],
  consumer_staples: [['WMT', 954], ['COST', 450], ['KO', 401], ['PEP', 187]],
};
const treemapIndustries = ({ withCaps = true } = {}) => Object.entries(TREEMAP_CAPS).map(([key, rows]) => ({
  key, name: key, stocks: [],
  featured_stocks: rows.map(([symbol, cap], index) => ({
    name: symbol, symbol: symbol + '.O', change_pct: index % 2 ? -1.5 : 2.5,
    ...(withCaps ? { market_cap_usd: cap * 1e9 } : {})
  }))
}));
const treemapBlocks = app => app.industryMap.children.filter(row =>
  String(row.className).includes('industry-map-treemap-sector'));
const treemapTiles = app => treemapBlocks(app).flatMap(row => row.children[1].children);

test('domestic selection prevents hidden US industry reads even when the old map has a rectangle', async () => {
  const app=setup({industries:treemapIndustries()});
  await flush();
  app.industryMap.inert=true;
  const before=app.calls.length;
  app.industryTab.click();
  await flush();
  assert.ok(!app.calls.slice(before).some(call=>call.url.startsWith('/market/us-industries')||call.url.startsWith('/market/us-industry-etf-quotes')));
  app.industryMap.inert=false;
  app.industryTab.click();
  await flush();
  assert.ok(app.calls.slice(before).some(call=>call.url.startsWith('/market/us-industries')));
});

test('wide industry map with Kiwoom market caps draws the treemap: 10 sector blocks, 50 sized tiles', async () => {
  const app = setup({ industries: treemapIndustries() });
  app.industryMap.clientWidth = 1156;
  await flush();
  app.industryTab.click();
  await flush();
  assert.equal(app.industryMap.classList.contains('industry-map-treemap'), true);
  assert.equal(app.industryMap.style.height, '662px', 'height follows the 1156x662 broadcast slot');
  const blocks = treemapBlocks(app);
  assert.equal(blocks.length, 10);
  assert.equal(treemapTiles(app).length, 50);
  // Largest sector first, at the top-left corner; every block carries its header strip.
  assert.equal(blocks[0].dataset.industrySectorKey, 'information_technology');
  assert.equal(blocks[0].style.left, '0px');
  assert.equal(blocks[0].style.top, '0px');
  for (const block of blocks) {
    assert.match(block.children[0].className, /industry-map-sector/);
    assert.equal(block.children[1].className, 'industry-map-stocks');
    const right = parseInt(block.style.left, 10) + parseInt(block.style.width, 10);
    const bottom = parseInt(block.style.top, 10) + parseInt(block.style.height, 10);
    assert.ok(right <= 1156 && bottom <= 662, block.dataset.industrySectorKey + ' stays inside the map');
  }
  const area = tile => parseInt(tile.style.width, 10) * parseInt(tile.style.height, 10);
  const tileFor = symbol => treemapTiles(app).find(tile => tile.dataset.industrySymbol === symbol);
  assert.ok(area(tileFor('AAPL')) > area(tileFor('ORCL')) * 8, 'tile area follows market cap');
  assert.ok(tileFor('AAPL').style['--industry-treemap-font'], 'big tiles get a sized font');
  // Bitcoin (about 0.2% of the caps) is raised to the minimum share so its header strip fits.
  const bitcoin = blocks.find(block => block.dataset.industrySectorKey === 'theme_bitcoin');
  assert.ok(parseInt(bitcoin.style.width, 10) * parseInt(bitcoin.style.height, 10) >= 1156 * 662 * 0.02);
  assert.ok(treemapTiles(app).some(tile => tile.classList.contains('industry-map-stock-no-text')),
    'tiles too small for text keep their colour without text');
  // Owner 2026-12-16: no squeezed labels. Every tile either has an 11px+ font or no text.
  for (const tile of treemapTiles(app)) {
    const font = parseInt(tile.style['--industry-treemap-font'] || '0', 10);
    assert.ok(tile.classList.contains('industry-map-stock-no-text') ? font === 0 : font >= 11,
      tile.dataset.industrySymbol + ' shows text only at 11px or more');
    assert.doesNotMatch(tile.className, /industry-map-stock-(compact|ticker)/);
  }
});

test('industry treemap draws the horizontal middle boundary as one line across all sectors', async () => {
  for (const width of [800, 916, 1000, 1156]) {
    const app = setup({ industries: treemapIndustries() });
    app.industryMap.clientWidth = width;
    await flush();
    app.industryTab.click();
    await flush();
    const tops = [...new Set(treemapBlocks(app).map(block => parseInt(block.style.top, 10)).filter(top => top > 0))]
      .sort((a, b) => a - b);
    for (let i = 1; i < tops.length; i += 1) {
      assert.ok(tops[i] - tops[i - 1] > 10, width + 'px: boundaries ' + tops[i - 1] + ' and ' + tops[i] + ' must be one line');
    }
    const bottom = Math.round(width * 662 / 1156);
    for (const block of treemapBlocks(app)) {
      const end = parseInt(block.style.top, 10) + parseInt(block.style.height, 10);
      assert.ok(end === bottom || tops.includes(end + 3), width + 'px: ' + block.dataset.industrySectorKey + ' ends on a shared boundary');
    }
  }
});

test('optional US board aligns the market band and two map halves to equal thirds', async () => {
  const app=setup({industries:treemapIndustries()});
  app.window.GaemiGTPPageMode='broadcast';app.window.innerWidth=1920;app.window.innerHeight=1080;
  const pane=new Element('main');pane.getBoundingClientRect=()=>({top:0,bottom:1080});
  const host=new Element('section');host.classList.add('industry-sector-us-board');host.getBoundingClientRect=()=>({top:0,bottom:1080});host.append(app.industryMap);
  app.industryMap.clientWidth=1490;app.industryMap.closest=selector=>['#centralWidgetDockBody','#mainContent'].includes(selector)?pane:null;
  await flush();app.industryTab.click();await flush();
  assert.equal(host.style['--us-board-row-height'],'349px');
  assert.equal(app.industryMap.style.height,'698px');
  const blocks=treemapBlocks(app),it=blocks.find(x=>x.dataset.industrySectorKey==='information_technology'),semi=blocks.find(x=>x.dataset.industrySectorKey==='theme_semiconductors');
  assert.equal(it.style.top,'0px');assert.equal(semi.style.top,'349px');
  assert.equal(parseInt(it.style.height)+3,349);assert.equal(parseInt(semi.style.height),349);
  assert.equal(blocks.length,10);assert.equal(treemapTiles(app).length,46);
  host.classList.add('industry-sector-us-board-separate');
  app.window.GaemiGTPMarketSidebar.setBroadcastIndustryHeight(2000);
  assert.equal(host.style['--us-board-row-height'],'524px');
  assert.equal(app.industryMap.style.height,'1048px','two-row board uses entire available height');
  app.window.GaemiGTPMarketSidebar.setBroadcastIndustryHeight(800);
  assert.equal(app.industryMap.style.height,'800px');
});

test('narrow US broadcast keeps the fixed treemap and all 46 stock tiles without a more button', async () => {
  for(const [width,viewport] of [[369,500],[620,1000],[500,1600]]){
    const app=setup({industries:treemapIndustries()});
    app.window.GaemiGTPPageMode='broadcast';app.window.innerWidth=viewport;app.window.innerHeight=907;
    const pane=new Element('main');pane.getBoundingClientRect=()=>({top:0,bottom:907});
    const host=new Element('section');host.classList.add('industry-sector-us-board');host.getBoundingClientRect=()=>({top:74,bottom:907});host.append(app.industryMap);
    app.industryMap.clientWidth=width;app.industryMap.closest=selector=>['#centralWidgetDockBody','#mainContent'].includes(selector)?pane:null;
    await flush();app.industryTab.click();await flush();
    assert.equal(app.industryMap.classList.contains('industry-map-treemap'),true);
    assert.equal(treemapBlocks(app).length,10);
    assert.equal(treemapTiles(app).length,46);
    assert.equal(app.industryMap.querySelector('.industry-map-mobile-semiconductor-toggle'),null);
    const blocks=treemapBlocks(app),it=blocks.find(x=>x.dataset.industrySectorKey==='information_technology'),semi=blocks.find(x=>x.dataset.industrySectorKey==='theme_semiconductors');
    assert.equal(it.style.top,'0px');
    assert.equal(parseInt(semi.style.top),parseInt(app.industryMap.style.height)/2);
    assert.equal(treemapTiles(app).filter(x=>parseFloat(x.style.width)<=0||parseFloat(x.style.height)<=0).length,0);
    const readable=treemapTiles(app).filter(tile=>tile.style['--industry-treemap-rate-font']&&!tile.classList.contains('industry-map-stock-rate-only'));
    assert.ok(readable.length>0);
    for(const tile of readable)assert.equal(tile.style['--industry-treemap-rate-font'],tile.style['--industry-treemap-font'],'broadcast stock label and return use the exact same size');
  }
});

test('central broadcast fits all treemap sectors and reserves the caption lane on height-only resize', async () => {
  const app = setup({ industries: treemapIndustries() });
  const pane = { getBoundingClientRect: () => ({ top: 0, bottom: app.window.innerHeight }) };
  app.window.GaemiGTPPageMode = 'broadcast';
  app.window.innerWidth = 1920;
  app.window.innerHeight = 1080;
  app.industryMap.clientWidth = 1896;
  app.industryMap.closest = selector => ['#centralWidgetDockBody','#mainContent'].includes(selector) ? pane : null;
  app.industryMap.getBoundingClientRect = () => ({ top: 74 });
  await flush();
  app.industryTab.click();
  await flush();
  function check() {
    const height = parseInt(app.industryMap.style.height, 10);
    assert.equal(treemapBlocks(app).length, 10);
    assert.equal(treemapTiles(app).length, 50);
    assert.equal(Math.max(...treemapBlocks(app).map(x => parseInt(x.style.top,10)+parseInt(x.style.height,10))), height);
    assert.ok(height + 74 + 211 <= app.window.innerHeight);
    return height;
  }
  const topology = () => treemapBlocks(app).map(row => [row.dataset.industrySectorKey, row.style.left, row.style.width,
    row.children[1].children.map(tile => [tile.dataset.industrySymbol, tile.style.left, tile.style.width])]);
  const nvidiaTop = () => {
    const semi = treemapBlocks(app).find(row => row.dataset.industrySectorKey === 'theme_semiconductors');
    return parseInt(semi.style.top,10) + parseInt(semi.children[1].children.find(t=>t.dataset.industrySymbol==='NVDA').style.top,10);
  };
  const large = check();
  const layout = topology(), nvLarge = nvidiaTop();
  app.window.innerHeight = 900;
  app.window.dispatchEvent({ type: 'resize' });
  assert.ok(check() < large);
  assert.deepEqual(topology(), layout);
  assert.ok(nvidiaTop() <= nvLarge);
  app.window.GaemiGTPPageMode = 'news';
  app.window.dispatchEvent({ type: 'resize' });
  const natural = Math.round(1896 * 662 / 1156);
  assert.equal(app.industryMap.style.height, natural + 'px');
  assert.deepEqual(topology(), layout, 'fitting height must not rearrange sector or stock columns');
  assert.ok(Math.abs(nvidiaTop() * large / natural - nvLarge) <= 5, 'Nvidia stays in the same vertical slot');
});

test('a solo desktop broadcast map retains controls in both a window and F11', async () => {
  const app = setup({ industries: treemapIndustries(), sidebarOpen: false });
  const pane = new Element('main');
  pane.classList.add('is-news-view');
  const dock = { children: [{ dataset: { centralWidgetId: 'industry' } }] };
  pane.getBoundingClientRect = () => ({ top: 0, bottom: app.window.innerHeight });
  app.window.GaemiGTPPageMode = 'broadcast';
  app.window.innerWidth = 1920;
  app.window.innerHeight = 953;
  app.window.outerWidth = 1920;
  app.window.outerHeight = 1080;
  app.window.screen = { width: 1920, height: 1080 };
  Object.defineProperty(app.industryMap, 'clientWidth', {
    get() { return pane.classList.contains('gaemi-industry-fullscreen') ? 1920 : 1896; }
  });
  app.industryMap.closest = selector => selector === '#centralWidgetDockBody' ? dock
    : selector === '#mainContent' ? pane : null;
  app.industryMap.getBoundingClientRect = () => ({ top: pane.classList.contains('gaemi-industry-fullscreen') ? 0 : 74 });
  await flush();
  app.industryTab.click();
  await flush();
  const before = app.industryMap.style.height;
  assert.equal(before, '879px');
  assert.equal(pane.classList.contains('gaemi-industry-fullscreen'), false);
  assert.equal(pane.classList.contains('gaemi-industry-windowed-fill'), true);
  assert.equal(Math.max(...treemapBlocks(app).map(x => parseInt(x.style.top) + parseInt(x.style.height))), 879);
  app.window.innerHeight = 840;
  app.window.dispatchEvent({ type: 'resize' });
  assert.equal(app.industryMap.style.height, '766px');

  app.window.innerHeight = 1080;
  app.window.dispatchEvent({ type: 'resize' });
  assert.equal(pane.classList.contains('gaemi-industry-fullscreen'), false);
  assert.equal(pane.classList.contains('gaemi-industry-windowed-fill'), true);
  assert.equal(app.industryMap.style.height, '1006px');
  assert.equal(treemapTiles(app).length, 50);
  assert.equal(Math.max(...treemapBlocks(app).map(x => parseInt(x.style.left) + parseInt(x.style.width))), 1896);
  assert.equal(Math.max(...treemapBlocks(app).map(x => parseInt(x.style.top) + parseInt(x.style.height))), 1006);

  dock.children.push({ dataset: { centralWidgetId: 'qqq' } });
  app.window.dispatchEvent({ type: 'gaemi:widget-change' });
  assert.equal(pane.classList.contains('gaemi-industry-fullscreen'), false);
  dock.children.pop();
  app.window.dispatchEvent({ type: 'gaemi:widget-change' });
  assert.equal(pane.classList.contains('gaemi-industry-fullscreen'), false);

  // Closing and reopening the map must not reactivate takeover even at F11 dimensions.
  app.industryMap.parentElement.classList.add('industry-sector-folded');
  app.window.dispatchEvent({ type: 'gaemi:widget-change' });
  assert.equal(pane.classList.contains('gaemi-industry-fullscreen'), false);
  app.industryMap.parentElement.classList.remove('industry-sector-folded');
  app.window.dispatchEvent({ type: 'gaemi:widget-change' });
  assert.equal(pane.classList.contains('gaemi-industry-fullscreen'), false);

  app.window.innerHeight = 953;
  app.window.dispatchEvent({ type: 'resize' });
  assert.equal(pane.classList.contains('gaemi-industry-fullscreen'), false);
  assert.equal(app.industryMap.style.height, before);
  assert.equal(pane.classList.contains('gaemi-industry-windowed-fill'), true);
  dock.children.push({ dataset: { centralWidgetId: 'qqq' } });
  app.window.dispatchEvent({ type: 'gaemi:widget-change' });
  assert.equal(pane.classList.contains('gaemi-industry-windowed-fill'), false);
  assert.equal(app.industryMap.style.height, '657px');
  dock.children.pop();

  app.window.GaemiGTPPageMode = 'news';
  app.window.innerHeight = 1080;
  app.window.dispatchEvent({ type: 'resize' });
  assert.equal(pane.classList.contains('gaemi-industry-fullscreen'), false);
  assert.equal(pane.classList.contains('gaemi-industry-windowed-fill'), false);
  assert.equal(app.industryMap.style.height, Math.round(1896 * 662 / 1156) + 'px');
});

test('industry treemap keeps every tile in place when live quotes cross', async () => {
  const app = setup({ industries: treemapIndustries() });
  app.industryMap.clientWidth = 1156;
  await flush();
  app.industryTab.click();
  await flush();
  const boxes = () => treemapTiles(app).map(tile => [tile.dataset.industrySymbol,
    tile.style.left, tile.style.top, tile.style.width, tile.style.height].join(' '));
  const before = boxes();
  app.industryQuotes([
    { symbol: 'ORCL.O', price: 100, change_pct: 25, received_at_ms: 1_000_000, stale: false },
    { symbol: 'AAPL.O', price: 100, change_pct: -20, received_at_ms: 1_000_000, stale: false },
  ]);
  assert.deepEqual(boxes(), before);
  const oracle = treemapTiles(app).find(tile => tile.dataset.industrySymbol === 'ORCL');
  assert.equal(oracle.children[1].textContent, '+25.00%');
  assert.match(oracle.className, /is-up/);
});

test('ordinary US broadcast mode stays a complete treemap on narrow screens',async()=>{
  for(const width of [390,500,620]){
    const app=setup({industries:treemapIndustries()});
    app.window.GaemiGTPPageMode='broadcast';app.window.innerWidth=width;app.industryMap.clientWidth=width;
    await flush();app.industryTab.click();await flush();
    assert.equal(app.industryMap.classList.contains('industry-map-compact-treemap'),true);
    assert.equal(treemapBlocks(app).length,10);
    assert.equal(treemapTiles(app).length,50);
    assert.equal(app.industryMap.querySelector('.industry-map-mobile-semiconductor-toggle'),null);
    const communication=treemapBlocks(app).find(x=>x.dataset.industrySectorKey==='communication_services');
    assert.equal(communication.children[0].children[0].textContent,'통신·미디어');
    assert.equal(communication.children[0].children[0].title,'커뮤니케이션');
  }
});

test('industry map keeps the row layout on narrow panels or before the market caps arrive', async () => {
  const narrow = setup({ industries: treemapIndustries() });
  narrow.industryMap.clientWidth = 600;
  await flush();
  narrow.industryTab.click();
  await flush();
  assert.equal(narrow.industryMap.classList.contains('industry-map-treemap'), false);
  assert.equal(treemapBlocks(narrow).length, 0);
  assert.equal(narrow.industryMap.children.length, 10);

  const noCaps = setup({ industries: treemapIndustries({ withCaps: false }) });
  noCaps.industryMap.clientWidth = 1156;
  await flush();
  noCaps.industryTab.click();
  await flush();
  assert.equal(noCaps.industryMap.classList.contains('industry-map-treemap'), false);
  assert.equal(noCaps.industryMap.style.height, undefined);
  assert.equal(noCaps.industryMap.children.length, 10);
});

test('mobile semiconductor strip keeps the original stock order and can show or fold the rest', async () => {
  const app = setup({ industries: treemapIndustries() });
  app.industryMap.clientWidth = 390;
  await flush();
  app.industryTab.click();
  await flush();
  const semis = app.industryMap.children.find(row => row.dataset.industrySectorKey === 'theme_semiconductors');
  const other = app.industryMap.children.find(row => row.dataset.industrySectorKey === 'information_technology');
  assert.ok(semis.classList.contains('industry-map-mobile-semiconductors'));
  assert.ok(!other.classList.contains('industry-map-mobile-semiconductors'));
  assert.deepEqual(semis.children[1].children.slice(0, 4).map(tile => tile.dataset.industrySymbol),
    ['NVDA', 'MU', 'SNDK', 'AMD']);
  const tracks = semis.style['--industry-mobile-semi-columns'];
  const weights = Array.from(tracks.matchAll(/([\d.]+)fr/g), m => Number(m[1]));
  assert.equal(weights.length, 4);
  assert.ok(weights[0] > weights[1] && weights[1] > weights[3] && weights[3] > weights[2]);
  assert.equal(other.style['--industry-mobile-semi-columns'], undefined);
  const more = semis.querySelector('.industry-map-mobile-semiconductor-toggle');
  assert.equal(more.textContent, '더 보기 +8');
  more.click();
  assert.ok(semis.classList.contains('industry-map-mobile-semiconductors-expanded'));
  assert.equal(semis.children[1].children.length, 12);
  assert.equal(more.textContent, '접기');
  more.click();
  assert.ok(!semis.classList.contains('industry-map-mobile-semiconductors-expanded'));
});

test('sector headings have no info line and the map reads neither calendar nor sector keywords', async () => {
  const hour = 3_600_000;
  // Removed 2026-12-15 (owner): earnings and keyword lines under the sector headings.
  const app = setup({
    calendar: [
      { id: 'er:ORCL:1970-01-01', kind: 'earnings', title: '오라클', time: new Date(1_000_000 + 10 * hour).toISOString() }
    ],
    sectors: {
      at: new Date(1_000_000 - 30 * 60_000).toISOString(),
      items: [{ key: 'healthcare', name: '헬스케어', keyword: '헬스케어 순위 급상승' }]
    }
  });
  await flush();
  app.industryTab.click();
  await flush(); await flush();
  const heading = name => app.industryMap.children.find(row => row.children[0]?.children[0]?.textContent === name).children[0];
  for (const name of ['정보기술', '헬스케어']) {
    assert.equal(heading(name).children.some(child => String(child.className).includes('industry-map-sector-note')), false);
    assert.doesNotMatch(heading(name).className, /industry-map-sector-with-note/);
  }
  assert.equal(app.calls.some(call => call.url === '/news/calendar/us' || call.url === '/news/sectors/us'), false);
});

test('industry stock positions stay fixed in initial trading-value order when returns cross', async () => {
  const app = setup();
  await flush();
  app.industryTab.click();
  await flush();
  const tiles = () => app.industryMap.children.find(row =>
    row.children[0]?.children[0]?.textContent === '정보기술').children[1].children;
  const names = () => tiles().map(tile => tile.children[0].textContent);
  assert.deepEqual(names(), ['앤트로픽', '애플', '마이크로소프트', '팔로알토', '크라우드스트라이크', '오라클', '시스코', '팔란티어']);
  app.industryQuotes([
    { symbol: 'ANT.O', price: 100, change_pct: -20, received_at_ms: 1_000_000, stale: false },
    { symbol: 'MSFT.O', price: 100, change_pct: 25, received_at_ms: 1_000_000, stale: false },
  ]);
  assert.deepEqual(names(), ['앤트로픽', '애플', '마이크로소프트', '팔로알토', '크라우드스트라이크', '오라클', '시스코', '팔란티어']);
  assert.equal(tiles()[0].children[1].textContent, '-20.00%');
  assert.equal(tiles()[2].children[1].textContent, '+25.00%');
});

test('industry tiles update their returns without flashing (owner 2026-12-15)', async () => {
  const app = setup();
  await flush();
  app.industryTab.click();
  await flush();
  const tiles = () => app.industryMap.children.find(row =>
    row.children[0]?.children[0]?.textContent === '정보기술').children[1].children;
  const rowFor = name => app.industryMap.children.find(row => row.children[0]?.children[0]?.textContent === name);
  const quote = (symbol, pct) => ({ symbol, price: 100, change_pct: pct,
    received_at_ms: 1_000_000, stale: false });
  assert.ok(tiles().every(tile => tile.animations.length === 0), 'initial render stays still');
  app.industryQuotes([quote('ANT.O', 6), quote('XLK', 1.5)]);
  app.industryQuotes([quote('ANT.O', -3), quote('XLK', -2)]);
  assert.equal(tiles()[0].children[1].textContent, '-3.00%');
  assert.match(tiles()[0].className, /is-down/);
  assert.equal(rowFor('정보기술').children[0].children[1].textContent, '-2.00%');
  assert.ok(tiles().every(tile => tile.animations.length === 0), 'stock tiles never flash');
  assert.equal(rowFor('정보기술').children[0].animations.length, 0, 'sector heading never flashes');
  assert.ok(!sidebarSource.includes('tile.animate'));
});

test('industry sectors stay fixed and stock heat follows displayed magnitude', async () => {
  const app = setup();
  await flush();
  app.industryTab.click();
  await flush();
  const quote = (symbol, change_pct, stale = false) =>
    ({ symbol, price: 100, change_pct, received_at_ms: 1_000_000, stale });
  const order = ['반도체','정보기술','커뮤니케이션','경기소비재','비트코인','산업재','에너지','금융','헬스케어','필수소비재'];
  const names = () => app.industryMap.children.map(row => row.children[0].children[0].textContent);
  const rowFor = name => app.industryMap.children.find(row => row.children[0]?.children[0]?.textContent === name);
  const handles = () => app.industryMap.children.filter(row => row.children[0].dataset.widgetDragHandle === 'industry').map(row => row.children[0].children[0].textContent);
  assert.deepEqual(names(), order);
  app.industryQuotes([quote('XLV', 3), quote('XLK', 1.75), quote('XLE', -2), quote('XLF', 9, true)]);
  assert.deepEqual(names(), order);
  assert.deepEqual(handles(), ['반도체']);
  assert.match(rowFor('에너지').children[0].className, /is-down/);
  assert.match(rowFor('에너지').children[0].className, /is-down heat-high/);
  app.industryQuotes([quote('XLE', 4), quote('XLV', 3), quote('XLK', 1.75)]);
  assert.deepEqual(names(), order);
  assert.deepEqual(handles(), ['반도체']);
  assert.match(rowFor('에너지').children[0].className, /is-up/);
  assert.equal(rowFor('에너지').animations.length, 0);
  assert.equal(rowFor('에너지').children[0].children[1].textContent, '+4.00%');
  for (const [pct, expected] of [[0,'is-flat'],[0.49,'is-up heat-low'],[0.5,'is-up heat-mid'],[0.99,'is-up heat-mid'],[1,'is-up heat-high'],[-0.49,'is-down heat-low'],[-0.5,'is-down heat-mid'],[-0.99,'is-down heat-mid'],[-1,'is-down heat-high']]) {
    app.industryQuotes([quote('XLE', pct)]);
    assert.ok(rowFor('에너지').children[0].className.includes(expected), String(pct));
    assert.deepEqual(names(), order);
  }
  for (const [pct, expected] of [[0,'is-flat'],[0.99,'is-up heat-low'],[1,'is-up heat-mid'],[2.99,'is-up heat-mid'],[3,'is-up heat-high'],[-0.99,'is-down heat-low'],[-1,'is-down heat-mid'],[-2.99,'is-down heat-mid'],[-3,'is-down heat-high']]) {
    app.industryQuotes([quote('ANT.O', pct)]);
    assert.ok(rowFor('정보기술').children[1].children[0].className.includes(expected), String(pct));
    assert.deepEqual(names(), order);
  }
});

test('US analysis refresh keeps AI keywords and never restores legacy issue headlines', async () => {
  let loads = 0;
  const app = setup({ newsAi: {
    load: async () => { loads += 1; },
    renderKeyword: (element, symbol) => { element.textContent = symbol === 'LLY' ? '사업 제휴' : ''; }
  } });
  await flush();
  const before = app.list.querySelectorAll(':scope > button[data-original-index]');
  const rankingCalls = app.calls.length;
  app.event({ name: '일라이 릴리', market: 'us', symbol: 'LLY' });
  await flush();
  assert.equal(app.calls.length, rankingCalls);
  assert.ok(loads > 1);
  const after = app.list.querySelectorAll(':scope > button[data-original-index]');
  assert.equal(after[0], before[0]);
  assert.equal(after[0].querySelector('[data-stock-issue]').textContent, '사업 제휴');
  assert.equal(after[1].querySelector('[data-stock-issue]').textContent, '');
});

test('unrelated analysis and wrong market do not make requests', async () => {
  const app = setup();
  await flush();
  const n = app.calls.length;
  app.event({ name: '없는 종목', market: 'us', symbol: 'NONE' });
  app.event({ name: '일라이 릴리', market: 'kr', symbol: 'LLY' });
  await flush();
  assert.equal(app.calls.length, n);
});

test('late AI load must not write to the market tab without QQQ', async () => {
  let resolveLoad;
  const pending = new Promise(resolve => { resolveLoad = resolve; });
  const app = setup({ newsAi: {
    load: () => pending,
    renderKeyword: element => { element.textContent = '사업 제휴'; }
  } });
  await flush();
  app.realtimeTab.click();
  await flush();
  resolveLoad();
  await flush();
  assert.equal(app.list.getClientRects().length, 0, 'a hidden 거래대금 widget shows nothing');
  assert.equal(app.list.getClientRects().length, 0, 'a hidden 거래대금 widget shows nothing');
});

test('central analysis announces only completed and populated briefs', () => {
  assert.match(analysisSource, /Array\.isArray\(result\.issue_briefs\) && result\.issue_briefs\.length > 0/);
  assert.match(analysisSource, /gaemi:analysis-issues-ready/);
  assert.match(analysisSource, /session\.marketSelection\?\.symbol/);
});

test('market cards show stock logo slot and allow keyboard reorder without changing source ranks', async () => {
  const app = setup();
  await flush();
  const before = app.list.querySelectorAll(':scope > button[data-original-index]');
  assert.equal(before[1].dataset.stockSymbol, 'TSLA.O');
  assert.equal(before[1].children[1].className, 'market-stock-logo');
  // One line, no price: rank, mark, name, AI keyword.
  assert.equal(before[1].children[0].textContent, '02');
  assert.equal(before[1].querySelector('[data-market-price]'), null);

  let prevented = false;
  before[1].listeners.keydown[0]({
    altKey: true,
    key: 'ArrowUp',
    preventDefault() { prevented = true; }
  });
  assert.equal(prevented, true);
  const reordered = app.list.querySelectorAll(':scope > button[data-original-index]');
  assert.equal(reordered[0].dataset.stockSymbol, 'TSLA.O');
  assert.equal(reordered[0].querySelector('[data-market-rank]').textContent, '02');
  assert.equal(reordered[1].querySelector('[data-market-rank]').textContent, '01');
  assert.deepEqual(JSON.parse(app.storage.get('gaemiGTP_market_sidebar_order_us_value_v1')),
    ['TSLA.O', 'LLY']);
});

test('switching from QQQ-free market tab immediately restores TOP20 without another Neon read', async () => {
  const app = setup();
  await flush();
  const originalRows = app.list.querySelectorAll(':scope > button[data-original-index]');
  const rankingRequests = () => app.calls.filter((call) =>
    call.url === '/market/us-top100').length;
  assert.equal(originalRows.length, 2);
  assert.equal(rankingRequests(), 1);

  app.realtimeTab.click();
  await flush();
  assert.equal(app.list.getClientRects().length, 0, 'a hidden 거래대금 widget shows nothing');
  assert.equal(app.list.getClientRects().length, 0, 'a hidden 거래대금 widget shows nothing');
  app.valueTab.click();
  await flush();
  const restoredRows = app.list.querySelectorAll(':scope > button[data-original-index]');
  assert.equal(restoredRows.length, 2);
  assert.equal(restoredRows[0], originalRows[0], 'reuse cached verified ranking nodes');
  assert.equal(rankingRequests(), 1, 'tab switch must not force another Neon ranking read');
});

test('fresh ranking ignores stale saved order before and after tab changes', async () => {
  const app = setup({ initialOrder: ['LLY', 'LLY'] });
  await flush();
  assert.equal(app.list.querySelectorAll(':scope > button[data-original-index]')[0].dataset.stockSymbol, 'LLY');
  app.realtimeTab.click();
  await flush();
  assert.equal(app.list.getClientRects().length, 0, 'a hidden 거래대금 widget shows nothing');
  app.advanceTime(61_000);
  app.valueTab.click();
  await flush();
  assert.equal(app.list.querySelectorAll(':scope > button[data-original-index]')[0].dataset.stockSymbol, 'LLY');
});

test('local company logos render as SVG even for .O symbols', async () => {
  const app = setup();
  await flush();
  const popular = app.list.querySelectorAll(':scope > button[data-original-index]');
  const teslaMark = popular[1].children[1];
  assert.equal(teslaMark.children[0].tagName, 'svg', 'TSLA.O must resolve to bundled TSLA logo');
  assert.equal(teslaMark.children[0].children[0].tagName, 'path');
  app.replaceValueRows([{ name: '엔비디아', symbol: 'NVDA.O', mark_ticker: 'NVDA', identity_status: 'verified' }]);
  await flush();
  const nvidiaMark = app.list.querySelectorAll(':scope > button[data-original-index]')[0].children[1];
  assert.equal(nvidiaMark.children[0].tagName, 'svg', 'NVDA must have an embedded logo');
});

test('ranked ticker identity automatically changes the mark and never borrows another logo', async () => {
  const app = setup();
  await flush();
  app.replaceValueRows([{ name: '신규 상장사', symbol: 'NEWT.O', mark_ticker: '', identity_status: 'pending' }]);
  await flush();
  const unknown = app.list.querySelectorAll(':scope > button[data-original-index]')[0].children[1];
  assert.equal(unknown.children[0].textContent, 'NEWT');
  assert.equal(unknown.children[0].tagName, 'span');

  app.replaceValueRows([{ name: '엔비디아', symbol: 'NVDA.O', mark_ticker: 'NVDA', identity_status: 'verified' }]);
  await flush();
  const verified = app.list.querySelectorAll(':scope > button[data-original-index]')[0].children[1];
  assert.equal(verified.children[0].tagName, 'svg');

  app.replaceValueRows([{ name: '다른 회사', symbol: 'AAPL.O', mark_ticker: 'NVDA', identity_status: 'verified' }]);
  await flush();
  const mismatched = app.list.querySelectorAll(':scope > button[data-original-index]')[0].children[1];
  assert.equal(mismatched.children[0].textContent, 'AAPL');
  assert.equal(mismatched.children[0].tagName, 'span');
});

test('AnyLogo loads automatically by the exact Neon-verified ticker and replaces existing logo', async () => {
  const app = setup();
  await flush();
  const rows = app.list.querySelectorAll(':scope > button[data-original-index]');
  assert.equal(app.logoImages.length, 2, 'one logo lookup per verified source ticker');
  const tesla = app.logoImages[1];
  assert.equal(tesla.src, 'https://img.anylogo.dev/ticker/TSLA?size=64&variant=icon');
  assert.equal(tesla.referrerPolicy, 'no-referrer');
  const before = rows[1].children[1];
  assert.equal(before.children[0].tagName, 'svg', 'local logo stays visible while loading');
  tesla.naturalWidth = 64;
  tesla.listeners.load[0]();
  assert.equal(before.children[0], tesla, 'verified logo replaces the fallback on load');

  const lily = app.logoImages[0];
  lily.listeners.error[0]();
  assert.equal(rows[0].children[1].children[0].tagName, 'span',
    'failed logo request keeps its ticker mark');
});

test('AnyLogo accepts source-listed pending tickers but rejects mismatched identities', async () => {
  const app = setup();
  await flush();
  const before = app.logoImages.length;
  app.replaceValueRows([
    { name: '버크셔 Class B', symbol: 'BRK.B', mark_ticker: 'BRK.B', identity_status: 'verified' },
    { name: '신규 종목', symbol: 'NEWT.O', mark_ticker: '', logo_lookup_ticker: 'NEWT', identity_status: 'pending' },
    { name: '다른 기업', symbol: 'AAPL.O', mark_ticker: 'NVDA', logo_lookup_ticker: 'AAPL', identity_status: 'verified' },
    { name: '검증 불가', symbol: '../INVALID', mark_ticker: '../INVALID', identity_status: 'verified' }
  ]);
  await flush();
  assert.equal(app.logoImages.length, before + 2, 'verified and source-listed pending tickers both load');
  assert.equal(app.logoImages.at(-2).src,
    'https://img.anylogo.dev/ticker/BRK.B?size=64&variant=icon');
  assert.equal(app.logoImages.at(-1).src,
    'https://img.anylogo.dev/ticker/NEWT?size=64&variant=icon');
  const rows = app.list.querySelectorAll(':scope > button[data-original-index]');
  assert.equal(rows.length, 4);
  assert.equal(rows[1].children[1].children[0].textContent, 'NEWT');
  assert.equal(rows[2].children[1].children[0].textContent, 'AAPL');
  assert.equal(rows[3].children[1].children[0].tagName, 'span');
});

test('pending tickers do not change their identity when an external logo fails', async () => {
  const app = setup();
  await flush();
  const prior = app.logoImages.length;
  app.replaceValueRows([
    { name: '램 리서치', symbol: 'LRCX.O', identity_status: 'pending',
      mark_ticker: '', logo_lookup_ticker: 'LRCX' },
    { name: '블룸 에너지', symbol: 'BE', identity_status: 'pending',
      mark_ticker: '', logo_lookup_ticker: 'BE' },
    { name: '어플라이드 머티어리얼즈', symbol: 'AMAT.O', identity_status: 'pending',
      mark_ticker: '', logo_lookup_ticker: 'AMAT' }
  ]);
  await flush();
  assert.deepEqual(Array.from(app.logoImages.slice(prior), (img) => img.src), [
    'https://img.anylogo.dev/ticker/LRCX?size=64&variant=icon',
    'https://img.anylogo.dev/ticker/BE?size=64&variant=icon',
    'https://img.anylogo.dev/ticker/AMAT?size=64&variant=icon'
  ]);
  const rows = app.list.querySelectorAll(':scope > button[data-original-index]');
  assert.deepEqual(Array.from(rows, (r) => r.dataset.stockSymbol), ['LRCX.O', 'BE', 'AMAT.O']);
  app.logoImages.at(-1).listeners.error[0]();
  assert.equal(rows[2].children[1].children[0].textContent, 'AMAT');
});

test('new side menus do not query a fake partial TOP20 ranking', async () => {
  const app = setup();
  await flush();
  const existingCalls = app.calls.length;
  app.gainTab.click();
  app.lossTab.click();
  app.realtimeTab.click();
  await flush();
  assert.equal(app.calls.length, existingCalls);
  assert.equal(app.list.getClientRects().length, 0, 'a hidden 거래대금 widget shows nothing');
});

test('market list keeps readable original font sizes', () => {
  assert.match(sidebarCss, /\.market-stock-name\s*\{\s*font-size:\s*13px/);
  assert.match(sidebarCss, /\.market-stock-price\s*\{[^}]*font-size:\s*13px/);
  assert.match(sidebarCss, /\.market-stock-third \[data-stock-issue\][\s\S]*font-size:\s*13px/);
});


test('industry map reuses shared AI news and expands only rows with stories', () => {
  assert.ok(sidebarSource.includes('const applyIndustryMapAiNews = (list) =>'));
  assert.ok(sidebarSource.includes('window.GaemiGTPUsNewsAi'));
  assert.ok(sidebarSource.includes('const newsSymbol = canonicalCompanyTicker(symbol) || symbol'));
  assert.ok(sidebarSource.includes('loader.keywordsFor(newsSymbol)'));
  assert.ok(sidebarSource.includes('loader.renderKeyword(issue, newsSymbol)'));
  assert.ok(sidebarSource.includes('gaemi:us-news-ai'));
  assert.ok(sidebarSource.includes("row.classList.toggle('industry-map-row-has-news'"));
  // A keyword expands only the stock cards sharing its visual row.
  assert.ok(sidebarCss.includes('.industry-map-stocks > .industry-map-stock.industry-map-stock-news-line'));
  assert.ok(!sidebarCss.includes('industry-map-row-has-news .industry-map-stocks > .industry-map-stock'));
  assert.ok(sidebarSource.includes('newsLines.has(visualRow(index))'));
  assert.ok(sidebarSource.includes('vertical ? index % rows : Math.floor(index / columns)'));
});

test('industry map adds a fourth stock column when its own width fits five market tiles', () => {
  const wide = sidebarCss.match(/@container \(min-width: 700px\) \{([\s\S]*?)\n\}/)?.[1] || '';
  assert.match(wide, /\.industry-map-row\s*\{\s*grid-template-columns:\s*repeat\(5, minmax\(0, 1fr\)\);/);
  assert.match(wide, /\.industry-map-row \.industry-map-stocks\s*\{\s*grid-column:\s*span 4;\s*grid-template-columns:\s*repeat\(4, minmax\(0, 1fr\)\);/);
  assert.match(sidebarCss, /#marketIndustryMap\.industry-map-list\s*\{\s*container-type:\s*inline-size;/);
  assert.match(sidebarCss, /\.industry-map-stocks\s*\{\s*display:\s*grid;\s*grid-template-columns:\s*repeat\(3, minmax\(0, 1fr\)\);/);
  assert.ok(sidebarSource.includes('(list.getBoundingClientRect?.().width || 0) >= 700 ? 4 : 3'));
  assert.ok(sidebarSource.includes('new window.ResizeObserver'));
});

test('industry rows use whole-row pulse and honor reduced motion', () => {
  assert.ok(sidebarCss.includes('.industry-map-row.industry-map-row-flash-up > .industry-map-sector'));
  assert.ok(sidebarCss.includes('.industry-map-row.industry-map-row-flash-down .industry-map-stock'));
  assert.match(sidebarCss, /#marketIndustryMap \.industry-map-stock-cell-with-issue\s*\{[^}]*grid-template-rows:\s*minmax\(32px,\s*auto\) 24px[\s\S]*gap:\s*0/);
  assert.match(sidebarCss, /#marketIndustryMap \.industry-map-stock-cell-with-issue\.is-down\s*\{[^}]*--industry-tile-bg:\s*#1C2434/);
  assert.match(sidebarCss, /#marketIndustryMap \.industry-map-stock-cell-with-issue > \.industry-map-stock\s*\{[\s\S]*background:\s*transparent[\s\S]*animation:\s*none !important/);
  assert.match(sidebarCss, /#marketIndustryMap \.industry-map-stock-issue\s*\{[\s\S]*background:\s*transparent/);
  assert.match(sidebarCss, /\.industry-map-row\.industry-map-row-flash-down \.industry-map-stock-cell-with-issue/);
  assert.match(sidebarCss, /#marketIndustryMap \.industry-map-stock-cell-with-issue\.flash-down\s*\{[^}]*animation:\s*gtp-industry-tile-flash-down/);
  assert.ok(sidebarSource.includes("cell.classList.add(pulse)"));
  assert.ok(sidebarSource.includes("tile.classList.remove(pulse)"));
  assert.ok(!sidebarCss.includes('industry-map-stock-has-note'));
  assert.ok(sidebarCss.includes('@media (prefers-reduced-motion: reduce)'));
  assert.ok(!sidebarSource.includes('previousRowTops'));
  for (const tone of ['heat-low', 'heat-mid', 'heat-high']) {
    assert.ok(sidebarCss.includes('.industry-map-stock-cell-with-issue.is-up.' + tone));
    assert.ok(sidebarCss.includes('.industry-map-stock-cell-with-issue.is-down.' + tone));
  }
  assert.ok(sidebarSource.includes('cell.classList.add(intensity)'));
  assert.match(sidebarCss, /industry-tile-flash-up 3\.5s ease-out/);
  assert.match(sidebarCss, /background-color: #56303B/);
  for (const tone of ['up', 'down', 'flat']) {
    const frames = sidebarCss.split('@keyframes gtp-industry-tile-flash-' + tone + ' {')[1].split('\n}')[0];
    const shadows = [...frames.matchAll(/box-shadow:\s*([^;]+);/g)].map(match => match[1]);
    assert.deepEqual(shadows, ['none', 'none', 'none'], 'pulse must not draw a border or glow');
  }
  assert.match(sidebarCss, /industry-tile-flash-down 3\.5s ease-out/);
  assert.ok(!sidebarSource.includes('industry-map-row-rank-'));
});


test('semiconductor and bitcoin sector headings never render market AI issue tags', async () => {
  const app = setup({newsAi:{load:async()=>{},keywordsFor:()=>[],renderKeyword:()=>{},
    marketKeywordEntriesFor:asset=>[{tag:asset+' 분석'}],renderRotating:(element,get)=>{element.textContent=get()[0].tag;}}});
  await flush(); app.industryTab.click(); await flush();
  for(const name of ['반도체','비트코인']) {
    const row=app.industryMap.children.find(r=>r.children[0]?.children[0]?.textContent===name);
    assert.ok(row);
    assert.ok(!row.children[0].children.some(child=>String(child.textContent).includes('분석')));
    assert.ok(!row.children[0].querySelector('.industry-map-sector-issue'));
  }
});


test('industry map removes stock ticker marks and gives the keyword line the full card width', () => {
  const css = fs.readFileSync('frontend/widgets/industry/industry-widget.css', 'utf8');
  assert.match(css, /#marketIndustryMap\.industry-map-list \.industry-map-row \.industry-map-sector\s*\{\s*grid-template-columns:\s*minmax\(0, 1fr\);\s*justify-content:\s*center;/);
  assert.match(css, /#marketIndustryMap\.industry-map-list \.industry-map-row \.industry-map-sector > \.industry-map-sector-logo\s*\{\s*display:\s*none;/);
  assert.match(css, /#marketIndustryMap\.industry-map-list \.industry-map-row \.industry-map-sector-name\s*\{\s*grid-column:\s*1;\s*grid-row:\s*1;\s*text-align:\s*center;/);
  assert.match(css, /#marketIndustryMap\.industry-map-list \.industry-map-row \.industry-map-sector-change\s*\{\s*grid-column:\s*1;\s*grid-row:\s*2;\s*justify-self:\s*center;/);
  assert.match(css, /#marketIndustryMap \.industry-map-stock \.industry-map-stock-logo\.market-stock-logo\s*\{\s*display:\s*none !important;/);
  assert.match(css, /#marketIndustryMap\.industry-map-list \.industry-map-row \.industry-map-stock,[\s\S]*?grid-template-columns:\s*minmax\(0, 1fr\) auto;/);
  assert.match(css, /#marketIndustryMap \.industry-map-stock-name\s*\{\s*grid-column:\s*1;/);
  assert.match(css, /#marketIndustryMap \.industry-map-stock-change\s*\{\s*grid-column:\s*2;/);
  assert.match(css, /inset:\s*auto 8px 4px 8px;/);
});


test('heatmap uses sector fills for strongest moves and lighter desaturated colors for smaller moves', () => {
  const palette = sidebarCss.slice(sidebarCss.indexOf('/* Fixed heatmap: shared palette'), sidebarCss.indexOf('/* Preserve roster'));
  // Seven steps: muted mustard / dull navy (owner 2026-12-17); flat stays #202228.
  const fill = {};
  for (const [, sels, color] of palette.matchAll(/([^{}]+)\{ --industry-tile-bg: (#[0-9A-F]{6}); \}/g)) {
    for (const sel of sels.split('*/').pop().split(',')) fill[sel.trim().replace(/^#marketIndustryMap /, '')] = color;
  }
  const expected = {
    'up.heat-low': '#514731', 'up.heat-mid': '#78633C', 'up.heat-high': '#A88B4F',
    'down.heat-low': '#2F3A52', 'down.heat-mid': '#3F5072', 'down.heat-high': '#566C96', 'flat': '#202228'
  };
  for (const [tone, color] of Object.entries(expected)) {
    for (const kind of ['sector', 'stock', 'stock-cell-with-issue']) assert.equal(fill['.industry-map-' + kind + '.is-' + tone], color, kind + ' ' + tone);
  }
  assert.ok(sidebarCss.includes('.industry-map-sector.is-up, .industry-map-stock.is-up { --industry-tile-bg: #302126; }'));
  assert.ok(sidebarCss.includes('.industry-map-sector.is-down, .industry-map-stock.is-down { --industry-tile-bg: #1C2434; }'));
  // One text colour (white) for names, changes and the news line.
  assert.match(palette, /\.industry-map-stock \.industry-map-stock-name,[\s\S]*\.industry-map-stock \.industry-map-stock-change,[\s\S]*\.industry-map-sector \.industry-map-sector-change,\s*#marketIndustryMap \.industry-map-stock-issue \{ color: #FFFFFF; \}/);
  for (const old of ['#A7AAB3', '#A47780', '#7185A3', '#8E919B', '#C8808A', '#C0D4F0', '#E4E4E7', '#414554', '#3D2128', '#1D2A3F', '#FF4D67', '#3B82F6', '#2C1F23', '#1C232F', '#DE9AA3', '#40262C', '#212F44', '#582C35', '#263C5E']) assert.ok(!palette.includes(old), old);
});


test('only semiconductor and technology fill their existing grids column-first', () => {
  const rules = sidebarCss.slice(sidebarCss.indexOf('/* Preserve roster/DOM order'));
  assert.equal((rules.match(/grid-auto-flow: column/g) || []).length, 2);
  for (const [key, narrow, wide] of [['theme_semiconductors',4,3],['information_technology',3,2]]) {
    const selector = '[data-industry-sector-key="' + key + '"] .industry-map-stocks';
    assert.ok(rules.includes(selector + ' {\n  grid-auto-flow: column;\n  grid-template-rows: repeat(' + narrow + ', minmax(32px, auto));'));
    assert.ok(rules.includes(selector + ' {\n    grid-template-rows: repeat(' + wide + ', minmax(32px, auto));'));
  }
  assert.ok(sidebarSource.includes("['theme_semiconductors', 'information_technology'].includes(row.dataset.industrySectorKey)"));
});


test('sector tiles show a larger name without changing the change size or tile height', () => {
  const css = fs.readFileSync('frontend/widgets/industry/industry-widget.css', 'utf8');
  const start = css.indexOf('/* Owner 2026-12-15: sector tiles show their name');
  assert.ok(start >= 0);
  const treemap = css.indexOf('/* Owner 2026-12-16: market-cap treemap');
  const rules = css.slice(start, treemap > start ? treemap : undefined);
  // Desktop: 4px padding + 24px name + 16px change + 4px padding = the existing 48px tile.
  assert.match(rules, /@media \(min-width: 768px\) \{\s*@container \(min-width: 720px\) \{\s*#marketIndustryMap\.industry-map-list \.industry-map-row \.industry-map-sector \{\s*grid-template-rows: 24px 16px;\s*row-gap: 0;/);
  assert.match(rules, /\.industry-map-sector-name \{\s*font-size: 24px;\s*line-height: 24px;/);
  // Phone: 8px padding + 20px line + 8px padding = the existing 36px bar.
  assert.match(rules, /@media \(max-width: 767px\) \{\s*#marketIndustryMap\.industry-map-list \.industry-map-row \.industry-map-sector-name \{\s*font-size: 20px;\s*line-height: 20px;/);
  // The change keeps its size (16px desktop, 15px phone) and stock tiles are untouched here.
  assert.ok(!/industry-map-sector-change \{[^}]*font-size/.test(rules));
  assert.ok(!/industry-map-stock/.test(rules));
  assert.match(css, /#marketIndustryMap\.industry-map-list \.industry-map-row \.industry-map-sector \{\s*display: grid;[\s\S]*?min-height: 48px;\s*padding: 4px 8px;/);
  assert.match(css, /min-height: 36px;\s*padding: 8px 12px;/);
});


test('wide industry map puts the sector tile in the middle column, two stocks on each side', () => {
  const css = fs.readFileSync('frontend/widgets/industry/industry-widget.css', 'utf8');
  const start = css.indexOf('/* Owner 2026-12-15: on the wide five-column map the sector tile sits in the middle column');
  assert.ok(start >= 0);
  const end = css.indexOf('/* Owner 2026-12-15: sector tiles show their name');
  assert.ok(end > start);
  const rules = css.slice(start, end);
  // Only wide desktop maps change; narrow maps and phones keep the sector tile first.
  assert.match(rules, /@media \(min-width: 768px\) \{\s*@container \(min-width: 700px\) \{/);
  // Stock tiles join the row grid and flow around the sector tile in column 3.
  assert.match(rules, /\.industry-map-row \.industry-map-stocks \{\s*display: contents;\s*\}/);
  assert.match(rules, /\.industry-map-row \.industry-map-sector \{\s*grid-column: 3;\s*grid-row: 1 \/ -1;\s*\}/);
  // 반도체 (12 stocks, 3 lines) and 정보기술 (8 stocks, 2 lines) still fill down each column.
  for (const [key, rows] of [['theme_semiconductors', 3], ['information_technology', 2]]) {
    assert.ok(rules.includes('.industry-map-row[data-industry-sector-key="' + key + '"] {\n      grid-auto-flow: column;\n      grid-template-rows: repeat(' + rows + ', minmax(32px, auto));'));
  }
  // Colors, text sizes and data stay as they were.
  assert.ok(!/color|font|background|padding|min-height/.test(rules.replace(/\/\*[\s\S]*?\*\//g, '')));
  // The stock order and the keyword-line rows are unchanged: four stock columns on wide maps.
  assert.ok(sidebarSource.includes("const columns = (list.getBoundingClientRect?.().width || 0) >= 700 ? 4 : 3;"));
  assert.ok(fs.readFileSync('frontend/index.html', 'utf8').includes('widgets/industry/industry-widget.css?v=20261220-broadcast-fill-v2'));
});


test('market-cap treemap fills the outer right and bottom edges while preserving inner gutters', () => {
  const source = fs.readFileSync('frontend/shell/left-market-sidebar/market-sidebar.js', 'utf8');
  assert.match(source, /const blockW = right - left - \(right < width \? 3 : 0\);/);
  assert.match(source, /const blockH = bottom - top - \(bottom < height \? 3 : 0\);/);
  assert.match(source, /squarify\(ranked\.map\(stock => \(\{ stock, value: cap30Rows \? groupCap\*\.45\/ranked\.length\+capOf\(stock\)\*\.55 : capOf\(stock\) \}\)\), 0, 0, blockW, referenceAreaH\)/);
  assert.match(source, /cellRight - x0 - \(cellRight < blockW \? 1 : 0\)/);
  assert.match(source, /cellBottom - y0 - \(cellBottom < areaH \? 1 : 0\)/);
});


test('broadcast market cards over the heatmap fill remaining height but leave the caption and bottom guard', async () => {
  const app = setup({ industries: treemapIndustries(), sidebarOpen: true });
  const pane = new Element('main');
  pane.classList.add('is-news-view');
  const quote = new Element('section'), mapCard = new Element('section');
  quote.classList.add('central-widget-card--kospi');
  quote.dataset.centralWidgetId = 'gold';
  mapCard.dataset.centralWidgetId = 'industry';
  const dock = { children: [quote, mapCard], get lastElementChild() { return this.children.at(-1); } };
  pane.getBoundingClientRect = () => ({ top: 0, bottom: app.window.innerHeight });
  app.window.GaemiGTPPageMode = 'broadcast';
  app.window.innerWidth = 1920;
  app.window.innerHeight = 1600;
  app.industryMap.clientWidth = 920;
  app.industryMap.getBoundingClientRect = () => ({ top: 300 });
  app.industryMap.closest = sel => sel === '#centralWidgetDockBody' ? dock
    : sel === '#mainContent' ? pane : sel === '[data-central-widget-id="industry"]' ? mapCard : null;
  await flush();
  app.industryTab.click();
  await flush();
  assert.equal(app.industryMap.style.height, '1078px');
  assert.equal(Math.max(...treemapBlocks(app).map(x => parseInt(x.style.top) + parseInt(x.style.height))), 1078);
  assert.equal(app.window.GaemiGTPMarketSidebar.setBroadcastIndustryHeight(2000), true);
  assert.equal(app.industryMap.style.height, '1276px', 'manual height preserves the bottom drop space');
  app.window.GaemiGTPMarketSidebar.setBroadcastIndustryHeight(620);
  assert.equal(app.industryMap.style.height, '620px');
  app.window.GaemiGTPMarketSidebar.setBroadcastIndustryHeight(null);
  assert.equal(app.industryMap.style.height, '1078px', 'reset restores the automatic caption lane');
  quote.classList.remove('central-widget-card--kospi');
  app.window.GaemiGTPMarketSidebar.setBroadcastIndustryHeight(620);
  assert.equal(app.industryMap.style.height, '620px', 'height works without a KOSPI market card');
  assert.equal(app.industryMap.style['--industry-domestic-height'], '620px', 'domestic fallback tracks the same manual height');
  app.industryMap.clientWidth = 600;
  app.window.GaemiGTPMarketSidebar.setBroadcastIndustryHeight(500);
  assert.equal(app.industryMap.style['--industry-domestic-height'], '500px', 'domestic narrow map also resizes');
  app.industryMap.clientWidth = 920;
  app.window.GaemiGTPMarketSidebar.setBroadcastIndustryHeight(null);
  quote.classList.add('central-widget-card--kospi');
  dock.children.push(new Element('section'));
  app.window.dispatchEvent({ type: 'gaemi:widget-change' });
  assert.equal(app.industryMap.style.height, Math.round(920 * 662 / 1156) + 'px');
});


test('restored broad broadcast map retains all 50 permitted stocks and stable geometry', async () => {
  const setupWide = async mode => {
    const app = setup({ industries: treemapIndustries() });
    const pane = { getBoundingClientRect: () => ({ top: 0, bottom: app.window.innerHeight }) };
    app.window.GaemiGTPPageMode = mode;
    app.window.innerWidth = 1920;
    app.window.innerHeight = 1600;
    app.industryMap.clientWidth = 1406;
    app.industryMap.closest = selector => ['#centralWidgetDockBody','#mainContent'].includes(selector) ? pane : null;
    app.industryMap.getBoundingClientRect = () => ({ top: 356 });
    await flush(); app.industryTab.click(); await flush();
    return app;
  };
  const app = await setupWide('broadcast'), original = await setupWide('news');
  const blocks = treemapBlocks(app);
  assert.equal(blocks.length,10);
  assert.equal(treemapTiles(app).length,50);
  assert.equal(new Set(treemapTiles(app).map(x=>x.dataset.industrySymbol)).size,50);
  const membership = app => treemapBlocks(app).map(row=>[row.dataset.industrySectorKey,row.children[1].children.map(tile=>tile.dataset.industrySymbol).sort()]);
  assert.deepEqual(membership(app),membership(original));
  const expected = {
    information_technology:['AAPL','ANT','CRWD','CSCO','MSFT','ORCL','PANW','PLTR'],
    communication_services:['APP','GOOGL','META','SPCX'],
    consumer_discretionary:['AMZN','BKNG','HD','TSLA'],
    energy:['CVX','GEV','LNG','XOM']
  };
  for (const [key,symbols] of Object.entries(expected)) {
    const row=blocks.find(x=>x.dataset.industrySectorKey===key);
    assert.ok(row,key);
    assert.deepEqual(row.children[1].children.map(x=>x.dataset.industrySymbol).sort(),symbols);
    assert.equal(row.dataset.industryParentKey,undefined);
  }
  const geo = () => treemapBlocks(app).map(row=>[row.dataset.industrySectorKey,row.style.left,row.style.top,row.style.width,row.style.height,row.children[1].children.map(tile=>[tile.dataset.industrySymbol,tile.style.left,tile.style.top,tile.style.width,tile.style.height])]);
  const prior=geo();
  app.industryQuotes([{symbol:'ORCL.O',price:100,change_pct:25,received_at_ms:1_000_000,stale:false}]);
  assert.deepEqual(geo(),prior);
  assert.equal(blocks[0].children[0].dataset.widgetDragHandle,'industry');
});

test('sector headers follow ETF changes outside the regular session and ignore the frozen close payload', async () => {
  const sectorHeader = {mode:'close',session_date:'2026-12-22',valid_until_ms:1_010_000,items:[
    {symbol:'XLK',price:116.94,change_pct:-.90,session_date:'2026-12-22',source:'kis:regular-session-close'},
    {symbol:'SOXX',price:140.61,change_pct:-4.68,session_date:'2026-12-22',source:'kis:regular-session-close'}
  ]};
  const proxyEtfs=[
    {symbol:'XLK',price:116.81,change_pct:-.11,received_at_ms:1_000_000,stale:false},
    {symbol:'SOXX',price:140,change_pct:-.45,received_at_ms:1_000_000,stale:false}
  ];
  const app = setup({industries:treemapIndustries(),proxyEtfs,sectorHeader});
  const pane={getBoundingClientRect:()=>({top:0,bottom:app.window.innerHeight})};
  app.window.GaemiGTPPageMode='broadcast';
  app.window.innerWidth=1920; app.window.innerHeight=1600;
  app.industryMap.clientWidth=1406;
  app.industryMap.closest=sel=>['#centralWidgetDockBody','#mainContent'].includes(sel)?pane:null;
  app.industryMap.getBoundingClientRect=()=>({top:356});
  await flush();app.industryTab.click();await flush();
  const header=key=>treemapBlocks(app).find(r=>r.dataset.industrySectorKey===key).children[0];
  assert.equal(header('information_technology').children[1].textContent,'-0.11%');
  assert.equal(header('theme_semiconductors').children[1].textContent,'-0.45%');
  assert.equal(header('information_technology').dataset.industryQuoteMode,'live');
  assert.ok(header('information_technology').title.includes('실시간 시세 기준'));
  app.industryQuotes([{symbol:'PANW.O',price:100,change_pct:9.01,received_at_ms:1_000_000,stale:false},
    {symbol:'SOXX',price:141,change_pct:.26,received_at_ms:1_000_000,stale:false},
    {symbol:'XLK',price:117.24,change_pct:.25,received_at_ms:1_000_000,stale:false}]);
  assert.equal(header('information_technology').children[1].textContent,'+0.25%');
  assert.equal(header('theme_semiconductors').children[1].textContent,'+0.26%');
  const stock=treemapTiles(app).find(s=>s.dataset.industrySymbol==='PANW');
  assert.equal(stock.querySelector('.industry-map-stock-change').textContent,'+9.01%');
  app.advanceTime(11_000);
  app.industryQuotes([{symbol:'SOXX',price:142,change_pct:.97,received_at_ms:1_011_000,stale:false},
    {symbol:'XLK',price:117.8,change_pct:.73,received_at_ms:1_011_000,stale:false}]);
  assert.equal(header('information_technology').children[1].textContent,'+0.73%');
  assert.equal(header('theme_semiconductors').children[1].textContent,'+0.97%');
  assert.equal(header('information_technology').dataset.industryQuoteMode,'live');
});


test('broadcast height grip is visible independent of whether the central dock has KOSPI or US treemap data', () => {
  const css = fs.readFileSync('frontend/widgets/industry/industry-widget.css', 'utf8');
  const rule = css.match(/#mainContent:not\(\.gaemi-industry-fullscreen\) #centralWidgetDockBody\s*> \.central-widget-card--industry \[data-industry-widget-target\]:is\(\.industry-sector-domestic,:has\(> \.industry-map-treemap\)\)\s*> \[data-industry-height-handle\] \{([^}]+)\}/);
  assert.ok(rule, 'domestic or US treemap, independent of market cards');
  assert.match(rule[1], /display: block/);
  assert.match(rule[1], /bottom: 0;/, 'grip lies inside the bottom edge rather than below the viewport');
  assert.match(css, /height: var\(--industry-domestic-height, auto\) !important/);
});

test('US broadcast center sector headings reserve domestic proportions and show only the name', async () => {
  const app=setup({industries:treemapIndustries()});
  const pane={getBoundingClientRect:()=>({top:0,bottom:1080})};
  app.window.GaemiGTPPageMode='broadcast';app.window.innerWidth=1920;app.window.innerHeight=1080;
  app.industryMap.clientWidth=1490;
  app.industryMap.parentElement.classList.add('industry-sector-us-board');
  app.industryMap.parentElement.getBoundingClientRect=()=>({top:0,bottom:1080});
  app.industryMap.closest=selector=>['#centralWidgetDockBody','#mainContent'].includes(selector)?pane:null;
  app.industryMap.getBoundingClientRect=()=>({top:381});
  await flush();app.industryTab.click();await flush();
  const rows=treemapBlocks(app);assert.equal(rows.length,10);assert.equal(treemapTiles(app).length,46);
  const symbols = new Set(treemapTiles(app).map(tile => tile.dataset.industrySymbol));
  for (const symbol of ['CRWD','APP','LNG','IREN']) assert.ok(!symbols.has(symbol), symbol);
  for (const symbol of ['AAPL','META','GEV','COIN','MSTR']) assert.ok(symbols.has(symbol), symbol);
  const semi=rows.find(r=>r.dataset.industrySectorKey==='theme_semiconductors');
  assert.ok(parseInt(semi.style['--industry-treemap-head'])>=38);
  assert.ok(parseInt(semi.children[0].style['--us-board-sector-head-font'])>=19);
  for(const row of rows){
    const h=parseInt(row.style.height),head=parseInt(row.style['--industry-treemap-head']);
    assert.ok(head>=20 && head<=h*.4);
    assert.ok(parseInt(row.children[0].style['--us-board-sector-head-font'])>=10);
    assert.ok(row.children[0].querySelector('.industry-map-sector-name'));
    assert.equal(row.children[0].querySelector('.industry-map-sector-change'), null);
    assert.equal(row.children[0].dataset.industryQuoteMode, 'label-only');
  }
  const before=app.calls.length;
  const beforeTiles=treemapTiles(app).map(t=>({tile:t,box:[t.style.left,t.style.top,t.style.width,t.style.height]}));
  app.industryQuotes([{symbol:'SOXX',price:141,change_pct:-.96,received_at_ms:1_000_000,stale:false},
    {symbol:'PANW.O',price:100,change_pct:9.01,received_at_ms:1_000_000,stale:false}]);
  const semiAfter=treemapBlocks(app).find(r=>r.dataset.industrySectorKey==='theme_semiconductors');
  assert.equal(semiAfter.children[0].querySelector('.industry-map-sector-change'), null);
  const stock=treemapTiles(app).find(s=>s.dataset.industrySymbol==='PANW');
  assert.equal(stock.querySelector('.industry-map-stock-change').textContent,'+9.01%');
  assert.ok(beforeTiles.every(({tile,box},i)=>treemapTiles(app)[i]===tile&&JSON.stringify([tile.style.left,tile.style.top,tile.style.width,tile.style.height])===JSON.stringify(box)),'live quotes preserve DOM and geometry');
  assert.ok(!app.calls.slice(before).some(call=>call.url.startsWith('/market/us-industry-etf-quotes')));
});

test('US narrow broadcast plain and news-wrapper tiles share desktop colors', () => {
  const css=fs.readFileSync('frontend/widgets/industry/industry-widget.css','utf8');
  const start=css.indexOf('@media(max-width:1023px)',css.indexOf('/* Narrow US broadcast uses the list fallback'));
  const rules=css.slice(start,css.indexOf('/* Keep ETF rankings',start));
  const prefix='.industry-sector-us-board #marketIndustryMap :is(.industry-map-stock,.industry-map-stock-cell-with-issue)';
  for(const [klass,color] of [
    ['is-up.heat-low','#35473d'],['is-up.heat-mid','#567556'],['is-up.heat-high','#6e8e65'],
    ['is-down.heat-low','#4c383e'],['is-down.heat-mid','#814951'],['is-down.heat-high','#9a555c'],['is-flat','#202228']
  ])assert.ok(rules.includes(prefix+'.'+klass+'{--industry-tile-bg:'+color+'}'), klass);
  assert.ok(rules.includes('> .industry-map-stock{background-color:transparent!important}'));
  assert.ok(!rules.includes('.krbd-'), 'domestic unchanged');
});

test('refresh restores verified map immediately and single-flights new snapshot', async () => {
  const industries=treemapIndustries();
  const app=setup({industries,initialHeatmapCache:{savedAt:880000,data:{ok:true,items:industries}},deferHeatmap:true});
  app.industryMap.clientWidth=1156;
  await flush();
  app.industryTab.click();
  assert.equal(treemapTiles(app).length,50,'cached verified quotes paint before network resolves');
  const first=treemapTiles(app)[0];
  app.industryTab.click();app.industryTab.click();
  await flush();
  assert.equal(app.calls.filter(c=>c.url==='/market/us-industries?include_stocks=1&view=heatmap').length,1);
  assert.equal(treemapTiles(app)[0],first,'unchanged widget checks do not replace tiles');
  app.resolveMap();await flush();
  assert.equal(treemapTiles(app).length,50);
  assert.ok(app.storage.get('gaemiGTP_us_heatmap_last_verified_cap30_v2'));
  const frame=[{symbol:'ORCL.O',price:100,change_pct:5,received_at_ms:1000000,stale:false}];
  app.industryQuotes(frame);const tile=treemapTiles(app)[0];
  app.industryQuotes(frame);assert.equal(treemapTiles(app)[0],tile,'identical live frame does not repaint map');
});


test('narrow vertical broadcast resizes regular US and domestic maps with the available window height',async()=>{
  const app=setup({industries:treemapIndustries()});
  const pane=new Element('main'),mapCard=new Element('section'),quote=new Element('section');
  mapCard.dataset.centralWidgetId='industry';quote.dataset.centralWidgetId='qqq';
  const dock={children:[quote,mapCard],get lastElementChild(){return this.children.at(-1)}};
  pane.getBoundingClientRect=()=>({top:0,bottom:app.window.innerHeight});
  app.window.GaemiGTPPageMode='broadcast';app.window.innerWidth=500;app.window.innerHeight=900;
  const host=new Element('section');host.clientWidth=390;host.style.getPropertyValue=(name)=>host.style[name]||'';host.getBoundingClientRect=()=>({top:68,bottom:app.window.innerHeight});host.append(app.industryMap);
  app.industryMap.clientWidth=390;app.industryMap.getBoundingClientRect=()=>({top:100});
  app.industryMap.closest=sel=>sel==='#centralWidgetDockBody'?dock:sel==='#mainContent'?pane:sel==='[data-central-widget-id="industry"]'?mapCard:null;
  await flush();app.industryTab.click();await flush();
  assert.equal(app.industryMap.style.height,'790px','normal US fills available portrait height');
  assert.equal(treemapTiles(app).length,50);
  app.window.innerHeight=700;app.window.dispatchEvent({type:'resize'});
  assert.equal(app.industryMap.style.height,'590px');
  app.window.innerHeight=1000;app.window.dispatchEvent({type:'resize'});
  assert.equal(app.industryMap.style.height,'890px');
  assert.equal(treemapTiles(app).length,50);
  host.classList.add('industry-sector-domestic');app.window.dispatchEvent({type:'gaemi:widget-change'});
  assert.equal(host.style['--industry-kr-board-height'],'890px','domestic board fills the same remaining height');
  app.window.innerHeight=740;app.window.dispatchEvent({type:'resize'});
  assert.equal(host.style['--industry-kr-board-height'],'840px','four readable domestic bands scroll rather than squash');
  host.classList.remove('industry-sector-domestic');app.window.dispatchEvent({type:'gaemi:widget-change'});
  dock.children.push(new Element('section'));app.window.dispatchEvent({type:'gaemi:widget-change'});
  assert.equal(app.industryMap.style.height,'340px','leave room for an existing widget below');
});
