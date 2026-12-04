// Cloudflare Pages: TradingView logo ids for US stocks (backend/us_stock_logos.py),
// drawn in the industry map as https://s3-symbol-logo.tradingview.com/{logoid}.svg. Read-only.
const OBJECT_KEY = 'news/ai/us/LOGOS.json';
const SYMBOL = /^[A-Z][A-Z0-9.-]{0,14}$/;
const LOGOID = /^[a-z0-9][a-z0-9/-]{0,80}$/;
const CACHE = { 'Cache-Control': 'public, max-age=3600, s-maxage=3600' };

export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'logos_unavailable', items: {} }, { status: 503 });
  }
  let object;
  try {
    object = await env.DATA_R2.get(OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'logos_unavailable', items: {} }, { status: 503 });
  }
  if (!object) return Response.json({ ok: true, items: {} }, { headers: { 'Cache-Control': 'no-store' } });
  try {
    const data = await object.json();
    if (data?.ok !== true || !data.items || typeof data.items !== 'object') throw new Error('invalid');
    const items = {};
    for (const [symbol, logoid] of Object.entries(data.items)) {
      if (SYMBOL.test(symbol) && typeof logoid === 'string' && LOGOID.test(logoid)) items[symbol] = logoid;
    }
    // An empty list (job not run yet) must not stick in caches for an hour.
    return Response.json({ ok: true, items }, { headers: Object.keys(items).length ? CACHE : { 'Cache-Control': 'no-store' } });
  } catch (_) {
    return Response.json({ ok: false, error: 'invalid_logos', items: {} }, { status: 502 });
  }
}
