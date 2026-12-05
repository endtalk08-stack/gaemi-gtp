// Cloudflare Pages: market AI analysis (나스닥, 금, 유가 ...) written to R2 by the
// DigitalOcean job (backend/us_market_ai.py --publish). Read-only.
const OBJECT_KEY = 'news/ai/us/MARKET.json';
const ASSETS = new Set(['nasdaq', 'sp500', 'dow', 'sox', 'btc', 'us10y', 'dxy', 'gold', 'wti', 'usdkrw']);
const text = (value, max) => (typeof value === 'string' ? value.trim().slice(0, max) : '');
const number = value => (typeof value === 'number' && Number.isFinite(value) ? value : null);
const CACHE = { 'Cache-Control': 'public, max-age=60, s-maxage=60' };

function cleanItem(raw) {
  if (!raw || raw.status !== 'ok' || !ASSETS.has(raw.asset)) return null;
  const keywords = (Array.isArray(raw.keywords) ? raw.keywords : [])
    .map(k => text(k, 42).replace(/^#+/, '').trim()).filter(Boolean);
  const lines = (Array.isArray(raw.lines) ? raw.lines : []).map(line => text(line, 220)).filter(Boolean);
  if (!keywords.length || lines.length !== 2) return null;
  const sources = (Array.isArray(raw.sources) ? raw.sources : []).map(s => ({
    title: text(s?.title, 200), url: /^https?:\/\//.test(text(s?.url, 600)) ? text(s.url, 600) : '',
    published_at: text(s?.published_at, 40)
  })).filter(s => s.title);
  return {
    asset: raw.asset, name: text(raw.name, 40) || raw.asset, status: 'ok',
    change_pct: number(raw.change_pct), change: number(raw.change), unit: raw.unit === '%p' ? '%p' : '%',
    keywords, lines, sources, generated_at: text(raw.generated_at, 40)
  };
}

export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'market_ai_unavailable', items: [] }, { status: 503 });
  }
  let object;
  try {
    object = await env.DATA_R2.get(OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'market_ai_unavailable', items: [] }, { status: 503 });
  }
  if (!object) return Response.json({ ok: true, generated_at: null, items: [] }, { headers: CACHE });
  try {
    const data = await object.json();
    if (data?.ok !== true || !Array.isArray(data.items)) throw new Error('invalid');
    return Response.json({ ok: true, generated_at: text(data.generated_at, 40) || null,
      items: data.items.map(cleanItem).filter(Boolean) }, { headers: CACHE });
  } catch (_) {
    return Response.json({ ok: false, error: 'invalid_market_ai', items: [] }, { status: 502 });
  }
}
