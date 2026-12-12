/* Bitget public USDT-perpetual market widgets for Nasdaq-100 and SK Hynix.
   Public market data only: no account credentials, no order/trading actions. */
(function () {
  'use strict';

  const REST_BASE = 'https://api.bitget.com';
  // Current Bitget Unified Trading Account public feed. Public market data needs no API key.
  const WS_URL = 'wss://ws.bitget.com/v3/ws/public';
  const SPECS = Object.freeze({
    'nasdaq-cfd-chart': { symbol: 'NDX100USDT', title: '나스닥선물 100', precision: 1, layout: 'large', badge: '100', width: 320, height: 76 },
    'skhynix-chart': { symbol: 'SKHYNIXUSDT', title: 'SK하이닉스', precision: 2, layout: 'mini', badge: 'H', width: 142, height: 46 }
  });
  const ID_BY_SYMBOL = Object.freeze({
    NDX100USDT: 'nasdaq-cfd-chart',
    SKHYNIXUSDT: 'skhynix-chart'
  });
  const state = Object.fromEntries(Object.keys(SPECS).map(id => [id, {
    record: null, points: [], historyLoaded: false, historyAt: 0,
    lastWsAt: 0, wsSubscribed: false, wsError: '',
    tickerBusy: false, historyBusy: false
  }]));

  let active = false;
  let socket = null;
  let reconnectTimer = 0;
  let heartbeatTimer = 0;
  let fallbackTimer = 0;
  let fallbackStarted = false;

  const num = value => {
    const result = Number(value);
    return Number.isFinite(result) ? result : null;
  };

  function svgMarkup(id, width, height) {
    const safeId = id.replace(/[^a-z0-9-]/gi, '-');
    return `<svg class="gtp-perp-widget__chart" viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id="perp-${safeId}-up" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stop-color="#ff4d67" stop-opacity=".26"></stop>
          <stop offset="1" stop-color="#ff4d67" stop-opacity="0"></stop>
        </linearGradient>
        <linearGradient id="perp-${safeId}-down" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stop-color="#3b82f6" stop-opacity=".24"></stop>
          <stop offset="1" stop-color="#3b82f6" stop-opacity="0"></stop>
        </linearGradient>
        <linearGradient id="perp-${safeId}-flat" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stop-color="#aeb4bf" stop-opacity=".18"></stop>
          <stop offset="1" stop-color="#aeb4bf" stop-opacity="0"></stop>
        </linearGradient>
      </defs>
      <path data-perp-area fill="url(#perp-${safeId}-flat)" d=""></path>
      <path data-perp-line fill="none" stroke="#aeb4bf" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d=""></path>
    </svg>`;
  }

  function markup(id) {
    const spec = SPECS[id];
    if (spec.layout === 'large') {
      return `<div class="gtp-perp-widget gtp-perp-widget--large" data-perp-root data-perp-symbol="${spec.symbol}" data-direction="flat">
        <div class="gtp-perp-widget__heading">
          <span class="gtp-perp-widget__badge">${spec.badge}</span>
          <span>${spec.title}</span>
        </div>
        <div class="gtp-perp-widget__quote">
          <span class="gtp-perp-widget__price" data-perp-price>—</span>
          <span class="gtp-perp-widget__unit">USDT</span>
          <span class="gtp-perp-widget__change" data-perp-change>—</span>
        </div>
        ${svgMarkup(id, spec.width, spec.height)}
      </div>`;
    }
    return `<div class="gtp-perp-widget gtp-perp-widget--mini" data-perp-root data-perp-symbol="${spec.symbol}" data-direction="flat">
      <div class="gtp-perp-widget__info">
        <div class="gtp-perp-widget__heading">
          <span class="gtp-perp-widget__badge">${spec.badge}</span>
          <span>${spec.title}</span>
        </div>
        <div class="gtp-perp-widget__quote">
          <span class="gtp-perp-widget__price" data-perp-price>—</span>
          <span class="gtp-perp-widget__unit">USDT</span>
          <span class="gtp-perp-widget__change" data-perp-change>—</span>
        </div>
      </div>
      ${svgMarkup(id, spec.width, spec.height)}
    </div>`;
  }

  function formatPrice(value, precision) {
    return value.toLocaleString('ko-KR', {
      minimumFractionDigits: precision,
      maximumFractionDigits: precision
    });
  }

  function directionOf(value) {
    if (!Number.isFinite(value) || value === 0) return 'flat';
    return value > 0 ? 'up' : 'down';
  }

  function addPoint(id, price, timestamp) {
    const points = state[id].points;
    const minute = Math.floor((timestamp || Date.now()) / 60000) * 60000;
    const last = points[points.length - 1];
    if (!last || minute > last.time) {
      points.push({ time: minute, value: price });
    } else if (minute === last.time) {
      last.value = price;
    } else {
      const existing = points.find(point => point.time === minute);
      if (existing) existing.value = price;
    }
    if (points.length > 60) points.splice(0, points.length - 60);
  }

  function draw(id, root) {
    const spec = SPECS[id];
    const points = state[id].points;
    const line = root.querySelector('[data-perp-line]');
    const area = root.querySelector('[data-perp-area]');
    if (!line || !area) return;
    if (points.length < 2) {
      line.setAttribute('d', '');
      area.setAttribute('d', '');
      return;
    }
    const values = points.map(point => point.value);
    const low = Math.min(...values);
    const high = Math.max(...values);
    const span = high - low;
    const top = spec.layout === 'large' ? 3 : 2;
    const bottom = spec.height - (spec.layout === 'large' ? 4 : 3);
    const coords = values.map((value, index) => {
      const x = 1 + index / (values.length - 1) * (spec.width - 2);
      const y = span === 0 ? (top + bottom) / 2 : bottom - (value - low) / span * (bottom - top);
      return [x, y];
    });
    const path = coords.map((point, index) => (index ? 'L ' : 'M ') + point[0].toFixed(1) + ' ' + point[1].toFixed(1)).join(' ');
    const areaPath = path + ' L ' + (spec.width - 1) + ' ' + spec.height + ' L 1 ' + spec.height + ' Z';
    const direction = directionOf(state[id].record?.changePct);
    const color = direction === 'up' ? '#ff4d67' : direction === 'down' ? '#3b82f6' : '#aeb4bf';
    line.setAttribute('d', path);
    line.setAttribute('stroke', color);
    area.setAttribute('d', areaPath);
    area.setAttribute('fill', 'url(#perp-' + id + '-' + direction + ')');
  }

  function paint(id) {
    const card = document.querySelector('[data-central-widget-id="' + id + '"]');
    const root = card?.querySelector('[data-perp-root]');
    if (!root) return;
    const spec = SPECS[id];
    const record = state[id].record;
    const price = root.querySelector('[data-perp-price]');
    const change = root.querySelector('[data-perp-change]');
    if (price) price.textContent = record ? formatPrice(record.price, spec.precision) : '—';
    if (change) {
      change.textContent = Number.isFinite(record?.changePct)
        ? (record.changePct > 0 ? '+' : '') + record.changePct.toFixed(2) + '%'
        : '—';
    }
    root.dataset.direction = directionOf(record?.changePct);
    draw(id, root);
  }

  function parseTicker(row, messageTimestamp) {
    // Bitget v3 futures ticker fields: lastPrice, openPrice24h, price24hPcnt.
    // Keep v2 aliases as a defensive fallback while the REST endpoint remains v2.
    const price = num(row?.lastPrice ?? row?.lastPr);
    if (price === null || price <= 0) return null;
    const open = num(row?.openPrice24h ?? row?.open24h);
    const rawChange = num(row?.price24hPcnt ?? row?.change24h);
    const changePct = open !== null && open > 0
      ? ((price / open) - 1) * 100
      : rawChange !== null ? rawChange * 100 : null;
    return {
      price,
      changePct,
      timestamp: num(row?.ts) || num(messageTimestamp) || Date.now()
    };
  }

  function applyTicker(id, row, source, messageTimestamp) {
    const record = parseTicker(row, messageTimestamp);
    if (!record) return;
    const current = state[id].record;
    if (current && record.timestamp + 1000 < current.timestamp) return;
    state[id].record = { price: record.price, changePct: record.changePct, ts: record.timestamp };
    if (source === 'ws') state[id].lastWsAt = Date.now();
    addPoint(id, record.price, record.timestamp);
    paint(id);
  }

  function requestOptions() {
    const options = { cache: 'no-store' };
    if (typeof AbortSignal !== 'undefined' && typeof AbortSignal.timeout === 'function') {
      options.signal = AbortSignal.timeout(7000);
    }
    return options;
  }

  async function fetchJson(url) {
    const response = await fetch(url, requestOptions());
    if (!response.ok) throw new Error('Bitget market data HTTP ' + response.status);
    const payload = await response.json();
    if (payload?.code && payload.code !== '00000') throw new Error('Bitget market data ' + payload.code);
    return payload;
  }

  async function refreshTicker(id) {
    const item = state[id];
    if (item.tickerBusy) return;
    item.tickerBusy = true;
    try {
      const symbol = SPECS[id].symbol;
      const query = 'productType=USDT-FUTURES&symbol=' + encodeURIComponent(symbol);
      const payload = await fetchJson(REST_BASE + '/api/v2/mix/market/ticker?' + query);
      const row = Array.isArray(payload.data) ? payload.data[0] : null;
      if (row) applyTicker(id, row, 'rest');
    } catch (_) {
      // A failed REST fallback never replaces a previously received valid quote.
    } finally {
      item.tickerBusy = false;
    }
  }

  async function refreshHistory(id) {
    const item = state[id];
    if (item.historyBusy) return;
    item.historyBusy = true;
    item.historyAt = Date.now();
    try {
      const symbol = SPECS[id].symbol;
      const query = 'productType=USDT-FUTURES&symbol=' + encodeURIComponent(symbol) + '&granularity=1m&limit=60';
      const payload = await fetchJson(REST_BASE + '/api/v2/mix/market/candles?' + query);
      const rows = Array.isArray(payload.data) ? payload.data : [];
      const points = rows.map(row => {
        const time = num(row?.[0]);
        const close = num(row?.[4]);
        return time !== null && close !== null && close > 0 ? { time, value: close } : null;
      }).filter(Boolean).sort((a, b) => a.time - b.time);
      if (points.length) {
        item.points = points.slice(-60);
        if (item.record) addPoint(id, item.record.price, item.record.ts);
        item.historyLoaded = true;
        item.historyAt = Date.now();
        paint(id);
      }
    } catch (_) {
      // The live ticker remains usable even if historical candles are temporarily unavailable.
    } finally {
      item.historyBusy = false;
    }
  }

  function activeIds() {
    return Object.keys(SPECS).filter(id => document.querySelector('[data-central-widget-id="' + id + '"]'));
  }

  function connect() {
    if (!active || typeof window.WebSocket !== 'function') return;
    if (socket && (socket.readyState === window.WebSocket.CONNECTING || socket.readyState === window.WebSocket.OPEN)) return;
    try {
      const ws = new window.WebSocket(WS_URL);
      socket = ws;
      for (const item of Object.values(state)) {
        item.wsSubscribed = false;
        item.wsError = '';
      }
      ws.onopen = () => {
        if (socket !== ws || !active) { ws.close(); return; }
        // Bitget v3 uses topic/symbol and lowercase product type (not v2 channel/instId).
        ws.send(JSON.stringify({
          op: 'subscribe',
          args: Object.values(SPECS).map(spec => ({
            instType: 'usdt-futures',
            topic: 'ticker',
            symbol: spec.symbol
          }))
        }));
        if (heartbeatTimer) window.clearInterval(heartbeatTimer);
        heartbeatTimer = window.setInterval(() => {
          if (socket === ws && ws.readyState === window.WebSocket.OPEN) ws.send('ping');
        }, 25000);
      };
      ws.onmessage = event => {
        if (event.data === 'pong') return;
        let message;
        try { message = JSON.parse(event.data); } catch (_) { return; }
        const arg = message?.arg || {};
        const symbolFromArg = arg.symbol || arg.instId;
        const ackId = ID_BY_SYMBOL[symbolFromArg];
        if (message?.event === 'subscribe' && ackId) {
          state[ackId].wsSubscribed = true;
          state[ackId].wsError = '';
          return;
        }
        if (message?.event === 'error') {
          const errorId = ID_BY_SYMBOL[symbolFromArg];
          if (errorId) state[errorId].wsError = String(message?.msg || message?.code || 'subscription error');
          return;
        }
        if (!Array.isArray(message?.data)) return;
        for (const row of message.data) {
          const symbol = row?.symbol || row?.instId || symbolFromArg;
          const id = ID_BY_SYMBOL[symbol];
          if (id) applyTicker(id, row, 'ws', message?.ts);
        }
      };
      ws.onerror = () => { try { ws.close(); } catch (_) {} };
      ws.onclose = () => {
        if (socket === ws) socket = null;
        for (const item of Object.values(state)) item.wsSubscribed = false;
        if (heartbeatTimer) window.clearInterval(heartbeatTimer);
        heartbeatTimer = 0;
        if (active) {
          if (reconnectTimer) window.clearTimeout(reconnectTimer);
          reconnectTimer = window.setTimeout(connect, 4000);
        }
      };
    } catch (_) {
      if (active) reconnectTimer = window.setTimeout(connect, 5000);
    }
  }

  function start() {
    if (!active) active = true;
    connect();
    if (!fallbackStarted) {
      fallbackStarted = true;
      fallbackTimer = window.setInterval(() => {
        if (!active || document.hidden) return;
        const now = Date.now();
        for (const id of activeIds()) {
          if (!state[id].lastWsAt || now - state[id].lastWsAt > 12000) void refreshTicker(id);
          if (!state[id].historyLoaded || now - state[id].historyAt > 60000) void refreshHistory(id);
        }
      }, 5000);
    }
  }

  function stop() {
    active = false;
    if (reconnectTimer) window.clearTimeout(reconnectTimer);
    if (heartbeatTimer) window.clearInterval(heartbeatTimer);
    if (fallbackTimer) window.clearInterval(fallbackTimer);
    reconnectTimer = heartbeatTimer = fallbackTimer = 0;
    fallbackStarted = false;
    const ws = socket;
    socket = null;
    if (ws) { try { ws.close(); } catch (_) {} }
  }

  function mount(card) {
    const id = card?.dataset?.centralWidgetId;
    if (!SPECS[id]) return;
    const host = card.querySelector('[data-perp-widget-host]');
    if (!host) return;
    if (host.dataset.perpMounted !== 'true') {
      host.dataset.perpMounted = 'true';
      host.innerHTML = markup(id);
      void refreshTicker(id);
      void refreshHistory(id);
    }
    start();
  }

  function sync() {
    const ids = activeIds();
    if (!ids.length) { stop(); return; }
    for (const id of ids) {
      const card = document.querySelector('[data-central-widget-id="' + id + '"]');
      if (card) mount(card);
    }
    start();
  }

  window.addEventListener('gaemi:widget-change', sync);
  window.addEventListener('pagehide', stop);
  window.addEventListener('pageshow', sync);
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) {
      sync();
      for (const id of activeIds()) void refreshTicker(id);
    }
  });
  document.addEventListener('DOMContentLoaded', sync);

  window.GaemiGTPPerpetualWidgets = { mount, sync, stop };
}());
