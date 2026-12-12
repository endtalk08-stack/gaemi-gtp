/* Bitget public USDT-perpetual market widgets for Nasdaq-100 and SK Hynix.
   Public market data only: no account credentials, no order/trading actions. */
(function () {
  'use strict';

  const REST_BASE = 'https://api.bitget.com';
  const CANDLE_INTERVAL = '5m';
  const CANDLE_LIMIT = 60;
  const CANDLE_MS = 5 * 60 * 1000;
  const DAY_MS = 24 * 60 * 60 * 1000;
  const SEOUL_TIME_ZONE = 'Asia/Seoul';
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
    record: null, candles: [], historyLoaded: false, historyAt: 0,
    dailyOpen: null, dailyOpenAt: 0, dailyOpenBusy: false,
    lastWsAt: 0, lastKlineWsAt: 0,
    tickerSubscribed: false, klineSubscribed: false, wsError: '',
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

  const NEW_YORK_TIME_ZONE = 'America/New_York';
  const NXT_PREMARKET_HOUR_KST = 8;
  const CME_NASDAQ_SESSION_OPEN_HOUR_ET = 18;

  function zonedParts(now, timeZone) {
    const parts = new Intl.DateTimeFormat('en-US', {
      timeZone,
      year: 'numeric', month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit', second: '2-digit',
      hourCycle: 'h23'
    }).formatToParts(new Date(now));
    return Object.fromEntries(parts.map(part => [part.type, part.value]));
  }

  // Convert a wall-clock time in an IANA time zone to its UTC timestamp.
  // Iteration handles EST/EDT automatically, without hard-coded UTC offsets.
  function zonedHourToUtc(year, month, day, hour, timeZone) {
    const targetWallTime = Date.UTC(year, month - 1, day, hour);
    let guess = targetWallTime;
    for (let attempt = 0; attempt < 4; attempt += 1) {
      const parts = zonedParts(guess, timeZone);
      const representedWallTime = Date.UTC(
        Number(parts.year), Number(parts.month) - 1, Number(parts.day),
        Number(parts.hour), Number(parts.minute), Number(parts.second)
      );
      const adjustment = targetWallTime - representedWallTime;
      guess += adjustment;
      if (adjustment === 0) break;
    }
    return guess;
  }

  function nxtSessionStart(now = Date.now()) {
    const parts = zonedParts(now, SEOUL_TIME_ZONE);
    const year = Number(parts.year);
    const month = Number(parts.month);
    const dayOfMonth = Number(parts.day);
    const hour = Number(parts.hour);
    const weekday = new Date(Date.UTC(year, month - 1, dayOfMonth)).getUTCDay();
    let daysBack = 0;

    // NXT is closed on weekends. Before the 08:00 KST pre-market, retain
    // the previous trading day's 08:00 KST reference point.
    if (weekday === 6) daysBack = 1;
    else if (weekday === 0) daysBack = 2;
    else if (hour < NXT_PREMARKET_HOUR_KST) daysBack = weekday === 1 ? 3 : 1;

    const sessionDate = new Date(Date.UTC(year, month - 1, dayOfMonth - daysBack));
    return zonedHourToUtc(
      sessionDate.getUTCFullYear(),
      sessionDate.getUTCMonth() + 1,
      sessionDate.getUTCDate(),
      NXT_PREMARKET_HOUR_KST,
      SEOUL_TIME_ZONE
    );
  }

  function nasdaqFuturesSessionStart(now = Date.now()) {
    const parts = zonedParts(now, NEW_YORK_TIME_ZONE);
    const year = Number(parts.year);
    const month = Number(parts.month);
    const dayOfMonth = Number(parts.day);
    const hour = Number(parts.hour);
    const weekday = new Date(Date.UTC(year, month - 1, dayOfMonth)).getUTCDay();
    let daysBack;

    // CME E-mini Nasdaq-100 reopens at 18:00 New York time after its
    // daily 17:00-18:00 maintenance break. Skip the Friday close/weekend.
    if (weekday === 6) daysBack = 2; // Saturday -> Thursday 18:00 ET.
    else if (weekday === 0) daysBack = hour >= CME_NASDAQ_SESSION_OPEN_HOUR_ET ? 0 : 3;
    else if (weekday === 5 && hour >= 17) daysBack = 1; // Friday close -> Thursday session.
    else daysBack = hour >= CME_NASDAQ_SESSION_OPEN_HOUR_ET ? 0 : 1;

    const sessionDate = new Date(Date.UTC(year, month - 1, dayOfMonth - daysBack));
    return zonedHourToUtc(
      sessionDate.getUTCFullYear(),
      sessionDate.getUTCMonth() + 1,
      sessionDate.getUTCDate(),
      CME_NASDAQ_SESSION_OPEN_HOUR_ET,
      NEW_YORK_TIME_ZONE
    );
  }

  function sessionStartFor(id, now = Date.now()) {
    return id === 'nasdaq-cfd-chart'
      ? nasdaqFuturesSessionStart(now)
      : nxtSessionStart(now);
  }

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

  function parseCandle(row, source, messageTimestamp) {
    const time = num(row?.start ?? row?.[0]);
    const open = num(row?.open ?? row?.[1]);
    const high = num(row?.high ?? row?.[2]);
    const low = num(row?.low ?? row?.[3]);
    const close = num(row?.close ?? row?.[4]);
    if (time === null || time <= 0 || open === null || high === null || low === null || close === null
        || open <= 0 || high <= 0 || low <= 0 || close <= 0) return null;
    return {
      time: Math.floor(time / CANDLE_MS) * CANDLE_MS,
      open, high, low, close,
      volume: num(row?.volume ?? row?.[5]),
      turnover: num(row?.turnover ?? row?.[6]),
      source,
      updatedAt: num(messageTimestamp) || Date.now()
    };
  }

  function mergeCandleValues(existing, incoming, source) {
    if (source === 'ws' && existing) {
      return {
        time: incoming.time,
        open: existing.open ?? incoming.open,
        high: Math.max(existing.high, incoming.high),
        low: Math.min(existing.low, incoming.low),
        close: incoming.close,
        volume: incoming.volume ?? existing.volume,
        turnover: incoming.turnover ?? existing.turnover,
        source: 'ws',
        updatedAt: incoming.updatedAt
      };
    }
    return { ...incoming, source };
  }

  function mergeCandles(id, incoming, source, replaceHistory, preserveWebSocket = false) {
    const item = state[id];
    const byTime = new Map();
    const retained = replaceHistory
      ? (preserveWebSocket ? item.candles.filter(candle => candle.source === 'ws') : [])
      : item.candles;
    for (const candle of retained) byTime.set(candle.time, candle);
    for (const candle of incoming) {
      const existing = byTime.get(candle.time);
      if (source === 'ws') {
        byTime.set(candle.time, mergeCandleValues(existing, candle, 'ws'));
      } else if (!existing || existing.source !== 'ws') {
        byTime.set(candle.time, mergeCandleValues(existing, candle, 'rest'));
      }
    }
    item.candles = [...byTime.values()]
      .sort((a, b) => a.time - b.time)
      .slice(-CANDLE_LIMIT);
  }

  function draw(id, root) {
    const spec = SPECS[id];
    const candles = state[id].candles;
    const line = root.querySelector('[data-perp-line]');
    const area = root.querySelector('[data-perp-area]');
    root.dataset.candleInterval = CANDLE_INTERVAL;
    root.dataset.candleCount = String(candles.length);
    if (!line || !area) return;
    if (candles.length < 2) {
      line.setAttribute('d', '');
      area.setAttribute('d', '');
      return;
    }
    const values = candles.map(candle => candle.close);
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
    // Use the live ticker only for the current price. Daily change uses the
    // relevant exchange-session open (CME Nasdaq reopen or NXT pre-market),
    // not Bitget's rolling 24h field.
    const price = num(row?.lastPrice ?? row?.lastPr);
    if (price === null || price <= 0) return null;
    return {
      price,
      timestamp: num(row?.ts) || num(messageTimestamp) || Date.now()
    };
  }

  function applyTicker(id, row, source, messageTimestamp) {
    const record = parseTicker(row, messageTimestamp);
    if (!record) return;
    const item = state[id];
    const current = item.record;
    if (current && record.timestamp + 1000 < current.timestamp) return;
    const sessionOpen = item.dailyOpenAt === sessionStartFor(id) ? item.dailyOpen : null;
    const changePct = sessionOpen > 0 ? ((record.price / sessionOpen) - 1) * 100 : null;
    item.record = { price: record.price, changePct, ts: record.timestamp };
    if (source === 'ws') item.lastWsAt = Date.now();
    paint(id);
  }

  function applyCandle(id, row, source, messageTimestamp) {
    const candle = parseCandle(row, source, messageTimestamp);
    if (!candle) return;
    mergeCandles(id, [candle], source, false);
    if (source === 'ws') state[id].lastKlineWsAt = Date.now();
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

  async function refreshDailyOpen(id) {
    const item = state[id];
    const sessionStart = sessionStartFor(id);
    if (item.dailyOpenAt !== sessionStart && item.dailyOpen !== null) {
      item.dailyOpen = null;
      item.dailyOpenAt = 0;
      if (item.record) {
        item.record.changePct = null;
        paint(id);
      }
    }
    if (item.dailyOpenAt === sessionStart && item.dailyOpen > 0) return;
    if (item.dailyOpenBusy) return;
    item.dailyOpenBusy = true;
    try {
      const symbol = SPECS[id].symbol;
      const query = 'productType=USDT-FUTURES&symbol=' + encodeURIComponent(symbol)
        + '&granularity=' + encodeURIComponent(CANDLE_INTERVAL)
        + '&startTime=' + (sessionStart - CANDLE_MS)
        + '&endTime=' + (sessionStart + CANDLE_MS * 2)
        + '&limit=5';
      const payload = await fetchJson(REST_BASE + '/api/v2/mix/market/candles?' + query);
      const rows = Array.isArray(payload.data) ? payload.data : [];
      const baseline = rows.map(row => parseCandle(row, 'rest')).find(candle => candle?.time === sessionStart);
      if (!baseline || sessionStartFor(id) !== sessionStart) return;
      item.dailyOpen = baseline.open;
      item.dailyOpenAt = sessionStart;
      if (item.record) {
        item.record.changePct = ((item.record.price / item.dailyOpen) - 1) * 100;
        paint(id);
      }
    } catch (_) {
      // Retry on the next fallback tick; never substitute a rolling 24-hour percentage.
    } finally {
      item.dailyOpenBusy = false;
    }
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
      const query = 'productType=USDT-FUTURES&symbol=' + encodeURIComponent(symbol)
        + '&granularity=' + encodeURIComponent(CANDLE_INTERVAL) + '&limit=' + CANDLE_LIMIT;
      const payload = await fetchJson(REST_BASE + '/api/v2/mix/market/candles?' + query);
      const rows = Array.isArray(payload.data) ? payload.data : [];
      const candles = rows.map(row => parseCandle(row, 'rest')).filter(Boolean);
      if (candles.length) {
        const preserveWebSocket = item.lastKlineWsAt > 0 && Date.now() - item.lastKlineWsAt <= 12000;
        mergeCandles(id, candles, 'rest', true, preserveWebSocket);
        item.historyLoaded = true;
        item.historyAt = Date.now();
        paint(id);
      }
    } catch (_) {
      // Keep the last valid bars. The 5-second fallback will retry while the kline stream is stale.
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
        item.tickerSubscribed = false;
        item.klineSubscribed = false;
        item.wsError = '';
      }
      ws.onopen = () => {
        if (socket !== ws || !active) { ws.close(); return; }
        // UTA v3: ticker and 5-minute K-line subscriptions share one public connection.
        const args = [];
        for (const spec of Object.values(SPECS)) {
          args.push({ instType: 'usdt-futures', topic: 'ticker', symbol: spec.symbol });
          args.push({ instType: 'usdt-futures', topic: 'kline', symbol: spec.symbol, interval: CANDLE_INTERVAL });
        }
        ws.send(JSON.stringify({ op: 'subscribe', args }));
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
        const topic = arg.topic || arg.channel || '';
        const idFromArg = ID_BY_SYMBOL[symbolFromArg];
        if (message?.event === 'subscribe' && idFromArg) {
          if (topic === 'ticker') state[idFromArg].tickerSubscribed = true;
          if (topic === 'kline') state[idFromArg].klineSubscribed = true;
          state[idFromArg].wsError = '';
          return;
        }
        if (message?.event === 'error') {
          if (idFromArg) state[idFromArg].wsError = String(message?.msg || message?.code || 'subscription error');
          return;
        }
        if (!Array.isArray(message?.data)) return;
        for (const row of message.data) {
          const symbol = row?.symbol || row?.instId || symbolFromArg;
          const id = ID_BY_SYMBOL[symbol];
          if (!id) continue;
          if (topic === 'kline' || row?.start !== undefined) {
            applyCandle(id, row, 'ws', message?.ts);
          } else if (topic === 'ticker' || row?.lastPrice !== undefined || row?.lastPr !== undefined) {
            applyTicker(id, row, 'ws', message?.ts);
          }
        }
      };
      ws.onerror = () => { try { ws.close(); } catch (_) {} };
      ws.onclose = () => {
        if (socket === ws) socket = null;
        for (const item of Object.values(state)) {
          item.tickerSubscribed = false;
          item.klineSubscribed = false;
        }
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
          const item = state[id];
          void refreshDailyOpen(id);
          if (!item.lastWsAt || now - item.lastWsAt > 12000) void refreshTicker(id);
          const klineStale = !item.lastKlineWsAt || now - item.lastKlineWsAt > 12000;
          if (!item.historyLoaded || (klineStale && now - item.historyAt >= 5000)
              || now - item.historyAt >= 60000) void refreshHistory(id);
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
      void refreshDailyOpen(id);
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
      for (const id of activeIds()) {
        void refreshDailyOpen(id);
        void refreshTicker(id);
        void refreshHistory(id);
      }
    }
  });
  document.addEventListener('DOMContentLoaded', sync);

  window.GaemiGTPPerpetualWidgets = { mount, sync, stop };
}());
