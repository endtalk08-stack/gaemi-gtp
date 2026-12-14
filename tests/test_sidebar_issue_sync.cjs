'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const test = require('node:test');

const sidebarSource = fs.readFileSync('frontend/shell/left-market-sidebar/market-sidebar.js', 'utf8');
const stockMarksSource = fs.readFileSync('frontend/shell/left-market-sidebar/stock-marks.js', 'utf8');
const sidebarCss = fs.readFileSync('frontend/shell/left-market-sidebar/market-sidebar.css', 'utf8');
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

function setup({ deferred = false, initialOrder = [], sidebarOpen = true, featuredSix = false, newsAi = null, valueRows: initialValueRows = null, calendar = null, sectors = null } = {}) {
  let mockNow = 1_000_000;
  const storage = new Map([[
    'gaemiGTP_market_sidebar_order_us_value_v1', JSON.stringify(initialOrder)
  ]]);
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
  const fetch = async (url, opts) => {
    calls.push({ url, opts });
    if (url === '/market/us-top100') {
      return { ok: true, json: async () => ({ ok: true, captured_at: '2026-12-03T23:10:00Z', items: valueRows }) };
    }
    if (url === '/stocks/us/instruments.json') {
      return { ok: true, json: async () => ({ ok: true, items: [] }) };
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
    list, industryMap, industrySlot, rankingSection,
    realtimeTab, industryTab, valueTab, gainTab, lossTab, calls, storage, logoImages, sockets,
    industryQuotes(items) { sockets.at(-1).onmessage({ data: JSON.stringify({ type: 'industry-quotes', items }) }); },
    marketEtfQuotes(items) { sockets.at(-1).onmessage({ data: JSON.stringify({ type: 'market-etf-quotes', items }) }); },
    onMarketEtfQuotes(fn) { (listeners['gaemi:market-etf-quotes'] ||= []).push(fn); },
    replaceValueRows(rows) { mockNow += 61_000; valueRows = rows; valueTab.click(); },
    advanceTime(milliseconds) { mockNow += milliseconds; },
    event(detail) { for (const handler of listeners['gaemi:analysis-issues-ready'] || []) handler({ detail }); },
    dispatchNewsAi() { window.dispatchEvent({ type: 'gaemi:us-news-ai' }); },
    resolvePost() { assert.ok(resolveDeferred); resolveDeferred(); }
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
    ['산업재', ['BE','UBER','CAT','VRT'], ['VRT']],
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
  assert.equal(allTiles.length, 52);
  assert.equal(new Set(allTiles.map(tile => tile.dataset.industrySymbol)).size, 52);
  assert.ok(app.industryMap.children.every(row => row.children[1].children.length % 4 === 0));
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
  assert.deepEqual(themeRows[1].children[1].children.map(tile => tile.dataset.industrySymbol), ['MSTR','COIN','HOOD','IREN']);
  assert.equal(themeRows[1].children[1].children[2].children[1].textContent, '—');
  assert.equal(themeRows[1].children[1].children[3].children[1].textContent, '—');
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

test('sector line shows today\'s earnings from the calendar (no AI call)', async () => {
  const at = offsetMs => new Date(1_000_000 + offsetMs).toISOString();
  const hour = 3_600_000;
  // mockNow 1_000_000 ms = 09:16 KST; +10h is 19:16 KST the same Korean day.
  const app = setup({
    calendar: [
      { id: 'er:ORCL:1970-01-01', kind: 'earnings', title: '오라클', time: at(10 * hour), session: 'after' },
      { id: 'er:NVDA:1970-01-01', kind: 'earnings', title: '엔비디아', time: at(-hour), eps_actual: '1.50', eps_forecast: '1.20' },
      { id: 'er:AMD:1970-01-01', kind: 'earnings', title: 'AMD', time: at(20 * hour) },
      { id: 'er:GOOGL:1970-01-02', kind: 'earnings', title: '알파벳', time: at(23 * hour) },
      { id: 'er:WMT:1970-01-03', kind: 'earnings', title: '월마트', time: at(40 * hour) },
      { id: 'cpi', title: 'CPI', time: at(hour) }
    ],
    newsAi: { load: async () => {}, keywordsFor: symbol => (symbol === 'GOOGL' ? ['제미나이 광고 확대'] : []),
      renderKeyword: element => { element.textContent = '제미나이 광고 확대'; } }
  });
  await flush();
  app.industryTab.click();
  await flush(); await flush();
  const note = name => app.industryMap.children.find(row => row.children[0]?.children[0]?.textContent === name)
    .children[0].children.find(child => String(child.className).split(' ').includes('industry-map-sector-note'))?.textContent;
  assert.equal(note('정보기술'), '오라클 오늘밤 실적발표');
  assert.equal(note('반도체'), '엔비디아 실적 예상 상회 외 1');
  // GOOG source row maps to the GOOGL calendar entry; 23h ahead is 08:16 KST the next day.
  assert.equal(note('커뮤니케이션'), '알파벳 내일 새벽 실적발표');
  // An earnings date beyond 24 hours does not count, and moves alone never make a line.
  assert.equal(note('필수소비재'), undefined);
  assert.equal(note('헬스케어'), undefined);
  assert.equal(app.calls.filter(call => call.url === '/news/calendar/us').length, 1);
  app.industryQuotes([{ symbol: 'XLK', price: 150, change_pct: 1.75, received_at_ms: 1_000_000, stale: false }]);
  await flush();
  assert.equal(app.calls.filter(call => call.url === '/news/calendar/us').length, 1,
    'quote re-renders reuse the cached calendar');
  assert.equal(note('정보기술'), '오라클 오늘밤 실적발표');
  assert.ok(!sidebarSource.includes("fetch('/news/ai"), 'the sector line never calls AI');
});

test('sector line does not trust a stand-in earnings clock (time_tbd)', async () => {
  const hour = 3_600_000;
  // TradingView gave only the date: 19:16 KST is a stand-in, the report comes after the US close.
  const app = setup({
    calendar: [
      { id: 'er:ORCL:1970-01-01', kind: 'earnings', title: '오라클', time: new Date(1_000_000 + 10 * hour).toISOString(),
        session: 'after', time_tbd: true },
      { id: 'er:AAPL:1970-01-01', kind: 'earnings', title: '애플', time: new Date(1_000_000 + 10 * hour).toISOString(),
        time_tbd: true }
    ]
  });
  await flush();
  app.industryTab.click();
  await flush(); await flush();
  const note = name => app.industryMap.children.find(row => row.children[0]?.children[0]?.textContent === name)
    .children[0].children.find(child => String(child.className).split(' ').includes('industry-map-sector-note'))?.textContent;
  assert.equal(note('정보기술'), '오라클 내일 새벽 실적발표 외 1');
  // Once the stand-in clock has passed with no result, it is still upcoming, not "실적 발표".
  app.advanceTime(11 * hour);
  app.industryQuotes([{ symbol: 'XLK', price: 150, change_pct: 1.75, received_at_ms: 1_000_000 + 11 * hour, stale: false }]);
  await flush(); await flush();
  assert.equal(note('정보기술'), '오라클 내일 새벽 실적발표 외 1');
});

test('sector line with a stand-in clock and no session says only the day', async () => {
  const hour = 3_600_000;
  // ORCL 2026-12-14 came this way: 12:00 UTC (21:00 KST) and no 장 전/장 후.
  const app = setup({
    calendar: [
      { id: 'er:ORCL:1970-01-01', kind: 'earnings', title: '오라클', time: new Date(1_000_000 + 10 * hour).toISOString(),
        session: null, time_tbd: true }
    ]
  });
  await flush();
  app.industryTab.click();
  await flush(); await flush();
  const note = name => app.industryMap.children.find(row => row.children[0]?.children[0]?.textContent === name)
    .children[0].children.find(child => String(child.className).split(' ').includes('industry-map-sector-note'))?.textContent;
  assert.equal(note('정보기술'), '오라클 오늘 실적발표');
});

test('sector line falls back to the sector own-news keyword, earnings first, stale shows nothing', async () => {
  const hour = 3_600_000;
  const app = setup({
    calendar: [
      { id: 'er:ORCL:1970-01-01', kind: 'earnings', title: '오라클', time: new Date(1_000_000 + 10 * hour).toISOString() }
    ],
    sectors: {
      at: new Date(1_000_000 - 30 * 60_000).toISOString(),
      items: [
        { key: 'information_technology', name: '정보기술', keyword: '정보기술 업종 1위' },
        { key: 'healthcare', name: '헬스케어', keyword: '헬스케어 순위 급상승' },
        { key: 'consumer_staples', name: '필수소비재', keyword: '필수소비재 업종 꼴찌' }
      ]
    }
  });
  await flush();
  app.industryTab.click();
  await flush(); await flush();
  const note = name => app.industryMap.children.find(row => row.children[0]?.children[0]?.textContent === name)
    .children[0].children.find(child => String(child.className).split(' ').includes('industry-map-sector-note'))?.textContent;
  // Earnings win over the keyword; the heading already shows the sector name.
  assert.equal(note('정보기술'), '오라클 오늘밤 실적발표');
  assert.equal(note('헬스케어'), '순위 급상승');
  assert.equal(note('필수소비재'), '업종 꼴찌');
  // Keywords take the sector's up/down colour class; earnings lines use the brighter neutral one.
  const noteClass = name => app.industryMap.children.find(row => row.children[0]?.children[0]?.textContent === name)
    .children[0].children.find(child => String(child.className).split(' ').includes('industry-map-sector-note'))?.className;
  assert.equal(noteClass('정보기술'), 'industry-map-sector-note industry-map-sector-note-earnings');
  assert.equal(noteClass('헬스케어'), 'industry-map-sector-note industry-map-sector-note-keyword');
  // A sector with neither earnings nor a keyword shows nothing.
  assert.equal(note('금융'), undefined);
  assert.equal(app.calls.filter(call => call.url === '/news/sectors/us').length, 1);
  // Two hours after the keywords were made they are old: they disappear, earnings stay.
  app.advanceTime(2 * hour);
  app.industryQuotes([{ symbol: 'XLK', price: 150, change_pct: 1.75, received_at_ms: 1_000_000 + 2 * hour, stale: false }]);
  await flush(); await flush();
  assert.equal(note('헬스케어'), undefined);
  assert.equal(note('필수소비재'), undefined);
  assert.equal(note('정보기술'), '오라클 오늘밤 실적발표');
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

test('only changed displayed returns receive a subtle background pulse', async () => {
  const app = setup();
  await flush();
  app.industryTab.click();
  await flush();
  const tiles = () => app.industryMap.children.find(row =>
    row.children[0]?.children[0]?.textContent === '정보기술').children[1].children;
  assert.ok(tiles().every(tile => tile.animations.length === 0), 'initial render stays still');
  const quote = pct => ({ symbol: 'ANT.O', price: 100, change_pct: pct,
    received_at_ms: 1_000_000, stale: false });
  app.industryQuotes([quote(6)]);
  const pulse = tiles()[0].animations[0];
  assert.equal(pulse.options.duration, 600);
  assert.match(pulse.keyframes[1].backgroundColor, /72%, black/);
  assert.ok(pulse.keyframes.every(frame => Object.keys(frame).every(key =>
    key === 'backgroundColor' || key === 'offset')), 'text, opacity and position stay unchanged');
  assert.ok(tiles().slice(1).every(tile => tile.animations.length === 0));
  app.industryQuotes([quote(6)]);
  assert.ok(tiles().every(tile => tile.animations.length === 0), 'same value never pulses');
  app.industryQuotes([quote(6.001)]);
  assert.ok(tiles().every(tile => tile.animations.length === 0), 'invisible precision changes never pulse');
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
  assert.ok(sidebarSource.includes("window.matchMedia?.('(prefers-reduced-motion: reduce)').matches !== true"));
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
  const palette = sidebarCss.slice(sidebarCss.indexOf('/* Fixed heatmap: shared muted palette'));
  const colors = {
    'up.heat-low': '#383538', 'up.heat-mid': '#342C30', 'up.heat-high': '#302126',
    'down.heat-low': '#35383E', 'down.heat-mid': '#292E37', 'down.heat-high': '#1C2434'
  };
  for (const [tone, color] of Object.entries(colors)) {
    assert.ok(palette.includes('.industry-map-sector.is-' + tone + ','));
    assert.ok(palette.includes('.industry-map-stock.is-' + tone + ','));
    assert.ok(palette.includes('.industry-map-stock-cell-with-issue.is-' + tone + ' { --industry-tile-bg: ' + color + '; }'));
  }
  assert.ok(sidebarCss.includes('.industry-map-sector.is-up, .industry-map-stock.is-up { --industry-tile-bg: #302126; }'));
  assert.ok(sidebarCss.includes('.industry-map-sector.is-down, .industry-map-stock.is-down { --industry-tile-bg: #1C2434; }'));
  for (const color of ['#A7AAB3', '#A47780', '#7185A3', '#8E919B']) assert.ok(palette.includes(color));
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
