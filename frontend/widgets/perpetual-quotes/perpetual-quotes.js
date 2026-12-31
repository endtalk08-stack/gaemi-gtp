/* Bitget public USDT-perpetual market widgets for Nasdaq-100 and SK Hynix.
   Public market data only: no account credentials, no order/trading actions. */
(function () {
  'use strict';

  const REST_BASE = 'https://api.bitget.com';
  const CANDLE_INTERVAL = '5m';
  const CANDLE_LIMIT = 60;
  const CANDLE_MS = 5 * 60 * 1000;
  const DAY_MS = 24 * 60 * 60 * 1000;
  const US_TIME_ZONE = 'America/New_York';
  const SEOUL_TIME_ZONE = 'Asia/Seoul';
  const KST_OFFSET_MS = 9 * 60 * 60 * 1000; // Korea has no daylight saving time.
  // KRX regular session closes at 15:30 KST.
  const KRX_CLOSE_KST_MS = (15 * 60 + 30) * 60 * 1000;
  // Weekday KRX full-day closures from 2026-12-25 onward: public holidays,
  // substitute holidays and the 12-31 year-end closure. Weekends are handled
  // separately. Unscheduled closures (e.g. election days) must be added here.
  const KRX_CLOSED_DATES = new Set([
    '2026-12-25', '2026-12-31',
    '2027-01-01', '2027-02-08', '2027-02-09', '2027-03-01', '2027-05-03',
    '2027-05-05', '2027-05-13', '2027-07-19', '2027-08-16', '2027-09-14',
    '2027-09-15', '2027-09-16', '2027-10-04', '2027-10-11', '2027-12-27',
    '2027-12-31'
  ]);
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

  // SK Hynix sessions start at 08:00 KST year-round; Nasdaq follows 18:00 New York time.
  function sessionStartFor(id, now = Date.now()) {
    if (id === 'skhynix-chart') {
      const parts = new Intl.DateTimeFormat('en-US', {
        timeZone: SEOUL_TIME_ZONE,
        year: 'numeric', month: '2-digit', day: '2-digit',
        hour: '2-digit', hourCycle: 'h23'
      }).formatToParts(new Date(now));
      const values = Object.fromEntries(parts.map(part => [part.type, part.value]));
      const todayAtEightKst = Date.UTC(Number(values.year), Number(values.month) - 1, Number(values.day), -1);
      return Number(values.hour) < 8 ? todayAtEightKst - DAY_MS : todayAtEightKst;
    }
    const formatter = new Intl.DateTimeFormat('en-US', {
      timeZone: US_TIME_ZONE,
      year: 'numeric', month: '2-digit', day: '2-digit',
      hour: '2-digit', hourCycle: 'h23'
    });
    const values = Object.fromEntries(formatter.formatToParts(new Date(now)).map(part => [part.type, part.value]));
    const candidate = Date.UTC(Number(values.year), Number(values.month) - 1, Number(values.day), 22)
      - (Number(values.hour) < 18 ? DAY_MS : 0);
    // Resolve the offset on the session date itself, including DST transition days.
    const candidateHour = formatter.formatToParts(new Date(candidate)).find(part => part.type === 'hour').value;
    return Number(candidateHour) === 18 ? candidate : candidate + 60 * 60 * 1000;
  }

  function isKrxTradingDay(dayUtcMs) {
    const date = new Date(dayUtcMs);
    const weekday = date.getUTCDay();
    if (weekday === 0 || weekday === 6) return false;
    return !KRX_CLOSED_DATES.has(date.toISOString().slice(0, 10));
  }

  // SK Hynix: Bitget price at 15:30 KST on the last KRX trading day before the
  // current 08:00 KST session, so the percentage follows the domestic change
  // against the previous KRX close (in USDT, so FX moves still differ). The new
  // baseline starts at 08:00 KST; weekends and KRX holidays keep the last
  // trading day's 15:30 close.
  function krxCloseBaselineFor(now = Date.now()) {
    const sessionStart = sessionStartFor('skhynix-chart', now);
    let day = Math.floor((sessionStart + KST_OFFSET_MS) / DAY_MS) * DAY_MS;
    for (let step = 0; step < 31; step += 1) {
      day -= DAY_MS;
      if (isKrxTradingDay(day)) return day + KRX_CLOSE_KST_MS - KST_OFFSET_MS;
    }
    return sessionStart;
  }

  // Daily-change baseline. SK Hynix uses the previous KRX close (above). Nasdaq uses
  // the Bitget price at 16:00 New York time, the moment CME settles E-mini
  // Nasdaq-100 (15:00 CT), so the percentage matches the real futures change
  // against the previous settlement. The switch to a new baseline still happens
  // at 18:00 New York time, when CME starts the next trading day; sessions that
  // open on a weekend keep Friday's 16:00 settlement.
  function baselineTimeFor(id, now = Date.now()) {
    if (id === 'skhynix-chart') return krxCloseBaselineFor(now);
    const sessionStart = sessionStartFor(id, now);
    const formatter = new Intl.DateTimeFormat('en-US', {
      timeZone: US_TIME_ZONE,
      year: 'numeric', month: '2-digit', day: '2-digit',
      hour: '2-digit', hourCycle: 'h23', weekday: 'short'
    });
    const values = Object.fromEntries(formatter.formatToParts(new Date(sessionStart)).map(part => [part.type, part.value]));
    const backDays = values.weekday === 'Sat' ? 1 : values.weekday === 'Sun' ? 2 : 0;
    const candidate = Date.UTC(Number(values.year), Number(values.month) - 1, Number(values.day) - backDays, 20);
    // 20:00 UTC is 16:00 in New York during DST and 15:00 otherwise.
    const candidateHour = formatter.formatToParts(new Date(candidate)).find(part => part.type === 'hour').value;
    return Number(candidateHour) === 16 ? candidate : candidate + 60 * 60 * 1000;
  }

  function svgMarkup(id, width, height) {
    if (id === 'nasdaq-cfd-chart') {
      const colors = { up: '#26a69a', down: '#ef5350', flat: '#aeb4bf' };
      return `<svg class="gtp-perp-widget__chart" viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" aria-hidden="true">
        ${Object.entries(colors).map(([direction, color]) => `<path data-perp-candle-wicks="${direction}" stroke="${color}" stroke-width="1" fill="none" d=""></path><path data-perp-candle-bodies="${direction}" fill="${color}" d=""></path>`).join('')}
      </svg>`;
    }
    const safeId = id.replace(/[^a-z0-9-]/gi, '-');
    return `<svg class="gtp-perp-widget__chart" viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id="perp-${safeId}-up" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stop-color="#C5A65C" stop-opacity=".26"></stop>
          <stop offset="1" stop-color="#C5A65C" stop-opacity="0"></stop>
        </linearGradient>
        <linearGradient id="perp-${safeId}-down" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stop-color="#7F9CD6" stop-opacity=".24"></stop>
          <stop offset="1" stop-color="#7F9CD6" stop-opacity="0"></stop>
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
        <div class="gtp-perp-widget__krw" aria-label="원화 추정가" title="USDT 가격 × 달러/원 환율 (국내 실제 주가 아님)">원화 추정가 <span data-perp-krw>—</span></div>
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

  // Use exactly the already-loaded 5-minute OHLC records. No history or subscription changes.
  function drawNasdaqCandles(root, candles, spec) {
    const groups = { up: {wicks:'', bodies:''}, down: {wicks:'', bodies:''}, flat: {wicks:'', bodies:''} };
    if (candles.length) {
      const min = Math.min(...candles.map(c => Math.min(c.low, c.open, c.close)));
      const max = Math.max(...candles.map(c => Math.max(c.high, c.open, c.close)));
      const top = 3, bottom = spec.height - 4, span = max - min;
      const y = value => span === 0 ? (top + bottom) / 2 : bottom - (value - min) / span * (bottom - top);
      const step = (spec.width - 4) / candles.length;
      const width = Math.max(0.8, Math.min(8, step * 0.62));
      const n = v => v.toFixed(2);
      candles.forEach((c, index) => {
        const x = 2 + (index + 0.5) * step;
        const high = y(Math.max(c.high, c.open, c.close));
        const low = y(Math.min(c.low, c.open, c.close));
        const open = y(c.open), close = y(c.close);
        const bodyTop = Math.min(open, close);
        const bodyBottom = Math.max(open, close, bodyTop + 0.9);
        const left = x - width / 2, right = x + width / 2;
        const direction = c.close > c.open ? 'up' : c.close < c.open ? 'down' : 'flat';
        const path = groups[direction];
        path.wicks += `M ${n(x)} ${n(high)} L ${n(x)} ${n(low)} `;
        path.bodies += `M ${n(left)} ${n(bodyTop)} H ${n(right)} V ${n(bodyBottom)} H ${n(left)} Z `;
      });
    }
    Object.entries(groups).forEach(([direction, paths]) => {
      root.querySelector('[data-perp-candle-wicks="' + direction + '"]')?.setAttribute('d', paths.wicks);
      root.querySelector('[data-perp-candle-bodies="' + direction + '"]')?.setAttribute('d', paths.bodies);
    });
  }

  function draw(id, root) {
    const spec = SPECS[id];
    const candles = state[id].candles;
    const line = root.querySelector('[data-perp-line]');
    const area = root.querySelector('[data-perp-area]');
    root.dataset.candleInterval = CANDLE_INTERVAL;
    root.dataset.candleCount = String(candles.length);
    if (id === 'nasdaq-cfd-chart') {
      drawNasdaqCandles(root, candles, spec);
      return;
    }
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
    const color = direction === 'up' ? '#C5A65C' : direction === 'down' ? '#7F9CD6' : '#aeb4bf';
    line.setAttribute('d', path);
    line.setAttribute('stroke', color);
    area.setAttribute('d', areaPath);
    area.setAttribute('fill', 'url(#perp-' + id + '-' + direction + ')');
  }

  function paintKrw() {
    const target = document.querySelector('[data-central-widget-id="skhynix-chart"] [data-perp-krw]');
    if (!target) return;
    const price = state['skhynix-chart'].record?.price;
    const fx = window.GaemiGTPMarketQuoteWidgets?.getUsdKrw?.()?.price;
    target.textContent = Number.isFinite(price) && price > 0 && Number.isFinite(fx) && fx > 0
      ? formatPrice(Math.round(price * fx), 0) + '원' : '—';
  }

  function paint(id) {
    if(id==='nasdaq-cfd-chart')paintNasdaqSummary();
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
    if (id === 'skhynix-chart') paintKrw();
    root.dataset.direction = directionOf(record?.changePct);
    draw(id, root);
  }

  function parseTicker(row, messageTimestamp) {
    // Use the live ticker only for the current price. Daily change uses the
    // symbol-specific baseline candle (baselineTimeFor) for this Bitget USDT perpetual, not its rolling 24h field.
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
    const sessionOpen = item.dailyOpenAt === baselineTimeFor(id) ? item.dailyOpen : null;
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
    const sessionStart = baselineTimeFor(id);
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
      if (!baseline || baselineTimeFor(id) !== sessionStart) return;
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

  // The chartless broadcast card reads the same Nasdaq state as the existing
  // chart and KR board. No second socket, quote symbol, or server endpoint.
  let summaryCard=null, summaryTimer=0;
  function paintNasdaqSummary(){
    const card=document.querySelector('[data-central-widget-id="nasdaq-futures"][data-nasdaq-futures-widget]');
    if(!card)return;
    const q=state['nasdaq-cfd-chart'].record;
    const fresh=Boolean(q&&Date.now()-q.ts<90000&&q.ts<=Date.now()+5000);
    const rate=fresh&&Number.isFinite(q.changePct)?q.changePct:null;
    card.querySelector('[data-nasdaq-futures-price]').textContent=fresh?formatPrice(q.price,1):'—';
    const change=card.querySelector('[data-nasdaq-futures-change]');
    change.textContent=rate===null?'—':(rate>0?'+':'')+rate.toFixed(2)+'%';
    change.classList.toggle('central-widget-card__kospi-change--up',rate!==null&&rate>0);
    change.classList.toggle('central-widget-card__kospi-change--down',rate!==null&&rate<0);
    card.classList.toggle('central-widget-card--qqq-muted',!fresh);
    card.title=fresh?'Bitget NDX100USDT · USDT 무기한 선물':'나스닥 선물 시세 연결 대기';
  }
  function syncNasdaqSummary(){
    const card=document.querySelector('[data-central-widget-id="nasdaq-futures"][data-nasdaq-futures-widget]');
    if(!card){summaryCard=null;if(summaryTimer)window.clearInterval(summaryTimer);summaryTimer=0;return;}
    if(card===summaryCard)return;
    summaryCard=card;
    const refresh=async()=>{
      if(document.hidden||!summaryCard?.isConnected)return;
      await broadcastNasdaqQuote(15000);
      paintNasdaqSummary();
    };
    paintNasdaqSummary();void refresh();
    if(!summaryTimer)summaryTimer=window.setInterval(refresh,15000);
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
      if (id === 'skhynix-chart') {
        window.GaemiGTPMarketQuoteWidgets?.mount?.();
        paintKrw();
      }
      void refreshDailyOpen(id);
      void refreshTicker(id);
      void refreshHistory(id);
    }
    start();
  }

  function sync() {
    syncNasdaqSummary();
    const ids = activeIds();
    if (!ids.length) { stop(); return; }
    for (const id of ids) {
      const card = document.querySelector('[data-central-widget-id="' + id + '"]');
      if (card) mount(card);
    }
    start();
  }

  window.addEventListener('gaemi:usdkrw-quote', paintKrw);
  window.addEventListener('gaemi:widget-change', sync);
  window.addEventListener('pagehide',()=>{stop();if(summaryTimer)window.clearInterval(summaryTimer);summaryTimer=0;summaryCard=null;});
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

  async function broadcastNasdaqQuote(maxAge=45000){
    const id='nasdaq-cfd-chart', item=state[id];
    await refreshDailyOpen(id);
    if(!item.record || Date.now()-item.record.ts>maxAge)await refreshTicker(id);
    if(item.record && Date.now()-item.record.ts<90000 && item.dailyOpenAt===baselineTimeFor(id))return {...item.record};
    return null;
  }
  window.GaemiGTPPerpetualWidgets = { mount, sync, stop, broadcastNasdaqQuote };
}());
