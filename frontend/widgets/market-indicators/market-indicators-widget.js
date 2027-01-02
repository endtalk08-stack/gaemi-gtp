/* Live Dollar Index and WTI widgets using the same BiQuote quote feed as gold/USD-KRW,
   and US 2-year / 10-year Treasury yields (official daily close, /market/us-treasury). */
(function () {
  'use strict';
  const API = 'https://biquote.io/api/';
  const POLL_MS = 5000;
  const CRYPTO = { 'btc-usd': 'USD', 'btc-krw': 'KRW' };
  const KR_INDICES = { 'kospi-index': 'kospi', 'kosdaq-index': 'kosdaq' };
  let krIndicesAt = 0, krIndicesBusy = false;
  // BTC/USD comes straight from Bitget's public ticker, the same feed as the Nasdaq-100 futures card.
  const BITGET_BTC = 'https://api.bitget.com/api/v2/mix/market/ticker?productType=USDT-FUTURES&symbol=BTCUSDT';
  // The semiconductor display tracks the Bitget SOXX ETF perpetual. It is not
  // the official SOX index; keep the existing SOX news/analysis feed separate.
  const BITGET_SOXX = 'https://api.bitget.com/api/v2/mix/market/ticker?productType=USDT-FUTURES&symbol=SOXXUSDT';
  const BITGET_SOXX_BASELINE = 'https://api.bitget.com/api/v2/mix/market/history-candles?productType=USDT-FUTURES&symbol=SOXXUSDT&granularity=1m&limit=3';
  const BITGET_SOXX_CANDLES = 'https://api.bitget.com/api/v2/mix/market/candles?productType=USDT-FUTURES&symbol=SOXXUSDT&granularity=5m&limit=60';
  const IDS = ['dollar-index', 'wti'];
  const SYMBOLS = { 'dollar-index': 'DXY', wti: 'CLUSDT' };
  const state = {
    'dollar-index': { points: [], record: null, historyLoaded: false },
    wti: { points: [], record: null, historyLoaded: false },
    sox: { points: [], record: null, historyLoaded: false, historyAt: 0, baseline: null, baselineAttempt: null },
    'btc-usd': { points: [], record: null },
    'btc-krw': { points: [], record: null },
    'kospi-index': { points: [], record: null },
    'kosdaq-index': { points: [], record: null }
  };
  // 국채: one official value per trading day (U.S. Treasury), refreshed every 10 minutes.
  const TREASURY = { 'us-2y': 'y2', 'us-10y': 'y10' };
  const TREASURY_MS = 600000;
  let treasuryRows = [], treasuryAt = 0;
  let kisTenYear = null;
  const kisAt = {}, kisBusy = new Set();
  let timer = null, busy = null;
  const num = value => { const n = Number(value); return Number.isFinite(n) ? n : null; };
  function timeMs(value) {
    if (typeof value === 'number' && Number.isFinite(value)) return value < 1e12 ? value * 1000 : value;
    if (typeof value !== 'string') return 0;
    const n = Number(value);
    if (Number.isFinite(n) && n > 0) return n < 1e12 ? n * 1000 : n;
    const parsed = Date.parse(value);
    return Number.isFinite(parsed) ? parsed : 0;
  }
  function fresh(tick) {
    const age = num(tick?.quoteAgeSeconds);
    const timestamp = timeMs(tick?.timestamp);
    const elapsed = timestamp ? (Date.now() - timestamp) / 1000 : null;
    return tick?.stale !== true && tick?.marketState !== 'closed'
      && (age === null ? elapsed !== null && elapsed >= -5 && elapsed <= 90 : age >= 0 && age <= 90);
  }
  function addPoint(id, price, at) {
    const points = state[id].points, time = timeMs(at) || Date.now();
    if (points.length && time <= points[points.length - 1].time) return;
    points.push({ value: price, time });
    if (points.length > 120) points.shift();
  }
  function draw(card, points) {
    const line = card.querySelector('[data-market-indicator-line]');
    const fill = card.querySelector('[data-market-indicator-fill]');
    if (!line || !fill) return;
    if (points.length < 2) { line.setAttribute('points', ''); fill.setAttribute('points', ''); return; }
    const values = points.map(p => p.value), low = Math.min(...values), high = Math.max(...values);
    const span = high - low;
    const coords = values.map((v, i) => {
      const x = 1 + i / (values.length - 1) * 70;
      const y = span === 0 ? 14 : 25 - (v - low) / span * 22;
      return x.toFixed(1) + ',' + y.toFixed(1);
    }).join(' ');
    line.setAttribute('points', coords); fill.setAttribute('points', '1,27 ' + coords + ' 71,27');
  }
  function paint(id) {
    const card = document.querySelector('[data-market-indicator-widget="' + id + '"]');
    const record = state[id].record;
    if (!card) return;
    const price = card.querySelector('[data-market-indicator-value]');
    const change = card.querySelector('[data-market-indicator-change]');
    const source = card.querySelector('[data-market-indicator-source]');
    const chart = card.querySelector('.central-widget-card__sparkline');
    card.classList.toggle('central-widget-card--qqq-muted', !record?.fresh);
    if (price) price.textContent = record
      ? (id === 'btc-usd' ? '$' : id === 'btc-krw' ? '₩' : '') + record.price.toLocaleString('en-US', { minimumFractionDigits: id === 'btc-krw' ? 0 : 2, maximumFractionDigits: id === 'btc-krw' ? 0 : 2 })
      : '—';
    if (change) {
      const pct = id === 'sox' && record?.baselineTime !== soxxSessionStart(Date.now()) ? null : record?.changePct;
      change.textContent = Number.isFinite(pct) ? (pct > 0 ? '+' : '') + pct.toFixed(2) + '%' : '—';
      change.classList.toggle('central-widget-card__kospi-change--up', Number.isFinite(pct) && pct > 0);
      change.classList.toggle('central-widget-card__kospi-change--down', Number.isFinite(pct) && pct < 0);
    }
    if (source) source.textContent = '';
    if(id==='wti')card.title='CLUSDT · USDT 연동 시세'+(record?.asOf?' · '+record.asOf:'')+(record?.closed?' · 마감':!record?.fresh?' · 갱신 대기':'');
    if (KR_INDICES[id]) card.title = record
      ? '국내 지수 · ' + (record.asOf || '') + (record.fresh ? '' : ' · 마지막 확인 시세') : '국내 지수 시세 확인 중';
    if (id === 'sox') card.title = record
      ? '비트겟 · SOXXUSDT 반도체 ETF 무기한 선물 · 한국시간 매일 오전 8시 대비' + (record.baselineTime === soxxSessionStart(Date.now()) && Number.isFinite(record.changePct) ? '' : ' · 기준가 확인 중') + (record.fresh ? '' : ' · 재조회 중') : 'SOXXUSDT 시세 확인 중';
    if (CRYPTO[id]) card.title = (id === 'btc-usd'
      ? '비트겟 · BTCUSDT 무기한 선물 · 24시간 대비' : '업비트 · BTC/KRW · UTC 전일 종가 대비')
      + (record?.fresh ? '' : ' · 시세 확인 중');
    chart?.classList.toggle('central-widget-card__sparkline--up', record?.fresh && record.changePct > 0);
    chart?.classList.toggle('central-widget-card__sparkline--down', record?.fresh && record.changePct < 0);
    draw(card, state[id].points);
  }
  async function json(url) {
    const response = await fetch(url, { cache: 'no-store', signal: AbortSignal.timeout(7000) });
    if (!response.ok) throw new Error('Quote HTTP ' + response.status);
    return response.json();
  }
  async function history(id) {
    if (state[id].historyLoaded) return;
    state[id].historyLoaded = true;
    try {
      const data = await json(API + SYMBOLS[id] + '/ohlc?interval=1m&limit=60');
      const bars = Array.isArray(data?.bars) ? data.bars.slice().reverse() : [];
      const points = bars.map(bar => {
        const close = num(bar?.close), time = timeMs(bar?.openTime);
        return close !== null && close > 0 && time ? { value: close, time } : null;
      }).filter(Boolean);
      const latest = state[id].points.at(-1);
      state[id].points = points;
      if (latest && latest.time > (points.at(-1)?.time || 0)) state[id].points.push(latest);
      state[id].points = state[id].points.slice(-120);
    } catch (_) { state[id].historyLoaded = false; }
  }
  function refresh(forBroadcast=false) {
    if (busy) return busy;
    if (document.hidden) return;
    const active = IDS.filter(id => window.GaemiGTPWidgetDock?.isActive?.(id) || (id==='wti' && forBroadcast));
    if (!active.length) return;
    busy = (async()=>{
    try {
      const query = active.map(id => 'symbols=' + encodeURIComponent(SYMBOLS[id])).join('&');
      const ticks = await json(API + 'latest?' + query);
      for (const id of active) {
        const tick = ticks?.[SYMBOLS[id]], price = num(tick?.mid);
        if (!tick || price === null || price <= 0) {
          if (state[id].record) state[id].record.fresh = false;
          paint(id);
          continue;
        }
        const record = {
          price, changePct: tick.dayDiffPercent==null || tick.dayDiffPercent==='' ? null : num(tick.dayDiffPercent),
          fresh: fresh(tick), marketState: tick.marketState || null, asOf: tick.timestamp, closed: tick.marketState==='closed', checkedAt: Date.now()
        };
        state[id].record = record;
        addPoint(id, price, tick.timestamp);
        paint(id);
      }
      // The text-only broadcast cards do not need historical candles. Keep
      // the normal chart path intact when returning to standalone widgets.
      await Promise.all(active.filter(id=>{const card=document.querySelector('[data-market-indicator-widget="'+id+'"]');return card&&!card.closest('[data-us-industry-market-strip], [data-market-group], [data-market-group-source]');}).map(history));
      active.forEach(paint);
    } catch (_) {
      active.forEach(id => {
        if (state[id].record) state[id].record.fresh = false;
        paint(id);
      });
    } finally { busy = null; }
    })();return busy;
  }
  function wtiSnapshot(){const q=state.wti.record,at=timeMs(q?.asOf);return q&&q.price>0&&Number.isFinite(q.changePct)&&at>0&&at<=Date.now()+5000&&Date.now()-at<=7*86400000?{...q}:null;}
  async function readBroadcastWti(){if(busy)await busy;const q=wtiSnapshot();if(!q || Date.now()-q.checkedAt>=15000 || !(q.fresh||q.closed))await refresh(true);return wtiSnapshot();}
  async function readCrypto(id) {
    if (id !== 'btc-usd') return json('/market/bitcoin?currency=' + CRYPTO[id]);
    const payload = await json(BITGET_BTC);
    const row = payload?.code === '00000' && Array.isArray(payload.data) ? payload.data[0] : null;
    const price = num(row?.lastPr), open = num(row?.open24h), traded = num(row?.ts);
    if (price === null || price <= 0 || open === null || open <= 0 || !traded) throw new Error('invalid_bitget_btc');
    return { ok: true, currency: 'USD', price, change_pct: (price / open - 1) * 100,
      quote_at: new Date(traded).toISOString(), retrieved_at: new Date().toISOString() };
  }
  let cryptoBusy = false;
  async function refreshCrypto() {
    if (cryptoBusy || document.hidden) return;
    const active = Object.keys(CRYPTO).filter(id => window.GaemiGTPWidgetDock?.isActive?.(id));
    if (!active.length) return;
    cryptoBusy = true;
    try {
      await Promise.all(active.map(async id => {
        try {
          const quote = await readCrypto(id);
          const price = num(quote?.price), changePct = num(quote?.change_pct);
          const retrieved = timeMs(quote?.retrieved_at), traded = timeMs(quote?.quote_at);
          const age = Date.now() - retrieved;
          if (quote?.ok !== true || quote.currency !== CRYPTO[id] || price === null || price <= 0
              || changePct === null || !retrieved || age < -5000 || age > 90000
              || (id === 'btc-krw' && (!traded || Date.now() - traded > 90000 || traded > Date.now() + 5000))) throw new Error('invalid_crypto_quote');
          state[id].record = { price, changePct, fresh: true };
          addPoint(id, price, traded || retrieved);
        } catch (_) {
          if (state[id].record) state[id].record.fresh = false;
        }
        paint(id);
      }));
    } finally { cryptoBusy = false; }
  }
  // One existing cached KR benchmark feed serves both cards. When an industry
  // or rising-sector widget is already loading it, reuse that snapshot instead.
  function adoptKrIndices(data, active) {
    if (data?.ok !== true || data.market !== 'kr' || !Array.isArray(data.benchmarks)) return false;
    let complete = true;
    for (const id of active) {
      const row = data.benchmarks.find(r => r.id === KR_INDICES[id]);
      if (!(typeof row?.price === 'number' && Number.isFinite(row.price) && row.price > 0 &&
            typeof row.change_pct === 'number' && Number.isFinite(row.change_pct))) {
        complete=false;if(state[id].record)state[id].record.fresh=false;paint(id);continue;
      }
      const previous=state[id].record;
      const asOf=String(data.session_date || data.as_of || '');
      const stamp=timeMs(data.fixed_quotes_as_of || data.fetched_at || data.as_of);
      if (previous?.stamp && stamp && stamp < previous.stamp) continue;
      const fresh=data.stale!==true && data.dashboard_stale!==true;
      state[id].record={price:row.price,changePct:row.change_pct,asOf,stamp,fresh};
      if ((!previous || previous.price!==row.price) && fresh) addPoint(id,row.price,Date.now());
      paint(id);
    }
    return complete;
  }
  async function refreshKrIndices() {
    const active=Object.keys(KR_INDICES).filter(id=>window.GaemiGTPWidgetDock?.isActive?.(id));
    if (!active.length) return;
    active.forEach(paint);
    if (document.hidden || krIndicesBusy) return;
    if (krIndicesAt && Date.now()-krIndicesAt<60000) return;
    krIndicesAt=Date.now();krIndicesBusy=true;
    try { adoptKrIndices(await json('/market/us-industries?view=kr-etf-ranks&part=indices'),active); }
    catch (_) { for (const id of active) { if(state[id].record)state[id].record.fresh=false;paint(id); } }
    finally {krIndicesBusy=false;}
  }
  // Korean extended-market clock: 08:00 KST = 23:00 UTC on the prior day.
  // This benchmark resets every calendar day including weekends and holidays.
  function soxxSessionStart(at) {
    const hour = 3600000, day = 24 * hour, shift = (9 - 8) * hour;
    return Math.floor((at + shift) / day) * day - shift;
  }
  async function soxxBaseline(item, at) {
    if (item.baseline?.at === at) return item.baseline.price;
    if (item.baselineAttempt?.at === at && Date.now() - item.baselineAttempt.requested < 60000) return null;
    item.baselineAttempt = { at, requested: Date.now() };
    try {
      // The final completed one-minute candle before 08:00 is the price at the
      // boundary. Never substitute a rolling 24h price, a late bar, or zero.
      const result = await json(BITGET_SOXX_BASELINE + '&startTime=' + (at - 120000) + '&endTime=' + at);
      const minute = result?.code === '00000' && Array.isArray(result.data)
        ? result.data.find(r => Array.isArray(r) && timeMs(r[0]) === at - 60000) : null;
      const base = num(minute?.[4]);
      if (base === null || base <= 0) return null;
      item.baseline = { at, price: base };
      return base;
    } catch (_) { return null; }
  }
  let soxBusy = false;
  async function refreshSox() {
    if (!window.GaemiGTPWidgetDock?.isActive?.('sox')) return;
    paint('sox');
    if (soxBusy || document.hidden) return;
    soxBusy = true;
    const item = state.sox;
    try {
      const data = await json(BITGET_SOXX);
      const row = data?.code === '00000' && Array.isArray(data.data)
        ? data.data.find(r => r.symbol === 'SOXXUSDT') : null;
      const price = num(row?.lastPr), stamp = timeMs(row?.ts);
      const age = Date.now() - stamp;
      if (!row || price === null || price <= 0 || !stamp || age < -5000 || age > 90000
          || (item.record?.stamp && stamp < item.record.stamp)) throw new Error('invalid_bitget_soxx');
      const baselineTime = soxxSessionStart(stamp);
      const cached = item.baseline?.at === baselineTime ? item.baseline.price : null;
      item.record = { price, changePct: cached === null ? null : (price / cached - 1) * 100, fresh: true, stamp, baselineTime };
      addPoint('sox', price, stamp);
      paint('sox');
      if (cached === null) {
        const base = await soxxBaseline(item, baselineTime);
        if (base !== null) item.record.changePct = (price / base - 1) * 100;
        paint('sox');
      }
      const card = document.querySelector('[data-market-indicator-widget="sox"]');
      if (card && !card.closest('[data-us-industry-market-strip]') && !item.historyLoaded
          && (!item.historyAt || Date.now() - item.historyAt >= 60000)) {
        item.historyAt = Date.now();
        try {
          const candles = await json(BITGET_SOXX_CANDLES);
          const bars = candles?.code === '00000' && Array.isArray(candles.data) ? candles.data : [];
          const points = bars.map(r => ({ value: num(r?.[4]), time: timeMs(r?.[0]) }))
            .filter(r => r.value !== null && r.value > 0 && r.time > 0).sort((a,b) => a.time - b.time);
          if (points.length) {
            const latest = item.points.at(-1);
            item.points = points.slice(-60);
            if (latest && latest.time > item.points.at(-1).time) item.points.push(latest);
            item.historyLoaded = true;
          }
        } catch (_) { /* Keep valid live prices; retry history later. */ }
      }
    } catch (_) {
      if (item.record) item.record.fresh = false;
    } finally { soxBusy = false; paint('sox'); }
  }
  async function refreshKis() {
    if (document.hidden) return;
    const id = 'us-10y';
    if (!window.GaemiGTPWidgetDock?.isActive?.(id) || kisBusy.has(id)) return;
    if (Date.now() - (kisAt[id] || 0) < 60000) return;
    kisBusy.add(id);
    try {
      const data = await json('/market/us-etf-quotes?indicator=' + id);
      if (data?.ok !== true || data.indicator !== id || !Array.isArray(data.rows)
          || !/^\d{4}-\d{2}-\d{2}$/.test(data.as_of) || !Number.isFinite(data.price) || data.price <= 0) throw new Error('invalid_kis_quote');
      kisAt[id] = Date.now();
      kisTenYear = data;
      paintTreasury(id);
    } catch (_) {
      kisAt[id] = Date.now() - 45000;
      if (kisTenYear) { kisTenYear.stale = true; paintTreasury(id); }
    } finally { kisBusy.delete(id); }
  }
  function paintTreasury(id) {
    const card = document.querySelector('[data-market-indicator-widget="' + id + '"]');
    if (!card) return;
    const key = TREASURY[id];
    const official = treasuryRows.filter(r => Number.isFinite(r?.[key]));
    const useKis = id === 'us-10y' && kisTenYear?.rows?.length && kisTenYear.as_of >= (official.at(-1)?.date || '');
    const rows = useKis ? kisTenYear.rows.filter(r => Number.isFinite(r.value)).map(r => ({date:r.date, y10:r.value})) : official;
    const last = rows.at(-1), prev = rows.at(-2);
    const diff = last && prev ? Math.round((last[key] - prev[key]) * 100) / 100 : null;
    card.classList.toggle('central-widget-card--qqq-muted', !last || Boolean(useKis && kisTenYear.stale));
    const price = card.querySelector('[data-market-indicator-value]');
    const change = card.querySelector('[data-market-indicator-change]');
    const source = card.querySelector('[data-market-indicator-source]');
    const chart = card.querySelector('.central-widget-card__sparkline');
    if (price) price.textContent = last ? last[key].toFixed(2) + '%' : '—';
    if (change) {
      change.textContent = diff === null ? '—' : (diff > 0 ? '+' : '') + diff.toFixed(2) + '%p';
      change.classList.toggle('central-widget-card__kospi-change--up', diff > 0);
      change.classList.toggle('central-widget-card__kospi-change--down', diff < 0);
    }
    if (source) source.textContent = '';
    // Daily observations are closing values, not live ticks. A same-day KIS
    // row is only confirmed once the official daily curve agrees with it.
    const nyDate = new Intl.DateTimeFormat('sv-SE', {
      timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit'
    }).format(new Date(Date.now()));
    const confirmedClose = Boolean(last && (!useKis || last.date < nyDate
      || official.some(row => row.date === last.date && row[key] === last[key])));
    const title = card.querySelector('.central-widget-card__kospi-title');
    let status = card.querySelector('[data-treasury-close-status]');
    if (title && !status) {
      status = document.createElement('span');
      status.setAttribute('data-treasury-close-status', '');
      title.appendChild(status);
    }
    if (status) {
      status.textContent = confirmedClose ? '마감' : '';
      status.hidden = !confirmedClose;
    }
    card.title = last ? (useKis ? '한국투자증권' : '미국 재무부') + ' · ' + last.date + ' 기준' : '국채 수익률 확인 중';
    chart?.classList.toggle('central-widget-card__sparkline--up', diff > 0);
    chart?.classList.toggle('central-widget-card__sparkline--down', diff < 0);
    draw(card, rows.map(r => ({ value: r[key] })));
  }
  async function refreshTreasury() {
    const active = Object.keys(TREASURY).filter(id => window.GaemiGTPWidgetDock?.isActive?.(id));
    if (!active.length) return;
    if (Date.now() - treasuryAt >= TREASURY_MS) {
      try {
        const data = await json('/market/us-treasury');
        if (data?.ok === true && Array.isArray(data.rows)) { treasuryRows = data.rows; treasuryAt = Date.now(); }
      } catch (_) {}
    }
    active.forEach(paintTreasury);
  }
  function mount() {
    void refreshTreasury();
    void refreshCrypto();
    void refreshKis();
    void refreshSox();
    void refreshKrIndices();
    if (!timer) timer = window.setInterval(() => { void refresh(); void refreshCrypto(); void refreshKis(); void refreshSox(); void refreshKrIndices(); }, POLL_MS);
    if (!IDS.some(id => window.GaemiGTPWidgetDock?.isActive?.(id))) return;
    void refresh();
  }
  window.setInterval(() => { if (!document.hidden) void refreshTreasury(); }, 60000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) { void refresh(); void refreshCrypto(); void refreshKis(); void refreshSox(); void refreshTreasury(); void refreshKrIndices(); } });
  window.addEventListener('gaemi:widget-change', mount);
  window.GaemiGTPMarketIndicators = { mount, refresh, refreshCrypto, refreshKis, refreshSox, refreshTreasury, refreshKrIndices, readBroadcastWti, wtiSnapshot };
}());
