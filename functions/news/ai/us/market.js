// Cloudflare Pages: serve the market AI move analysis (나스닥, 금, 유가 ...) written to R2 by
// the DigitalOcean job (backend/us_market_ai.py --publish). Read-only, like top20.js.
const OBJECT_KEY = 'news/ai/us/MARKET.json';
const ASSET = /^[a-z0-9]{2,12}$/;
const INDEX_ASSETS = new Set(['nasdaq', 'sp500', 'dow', 'sox']);
const text = (value, max) => (typeof value === 'string' ? value.trim().slice(0, max) : '');
const number = value => (typeof value === 'number' && Number.isFinite(value) ? value : null);

function cleanItem(raw) {
  if (!raw || typeof raw !== 'object' || raw.status !== 'ok' || !ASSET.test(String(raw.asset || ''))) return null;
  const keywords = Array.isArray(raw.keywords)
    ? raw.keywords.filter(k => typeof k === 'string').map(k => k.trim().replace(/^#+/, '').trim()).filter(Boolean).slice(0, 3) : [];
  const lines = Array.isArray(raw.lines) ? raw.lines.map(line => text(line, 220)).filter(Boolean) : [];
  if (!keywords.length || lines.length < 1 || lines.length > 3) return null;
  const headline = text(raw.headline, 150);
  if (INDEX_ASSETS.has(raw.asset) && !headline) return null;
  return {
    ...(headline ? { headline } : {}),
    asset: raw.asset, name: text(raw.name, 40) || raw.asset, status: 'ok',
    change_pct: number(raw.change_pct), change: number(raw.change),
    unit: raw.unit === '%p' ? '%p' : '%',
    keywords, lines, generated_at: text(raw.generated_at, 40)
  };
}

export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'analysis_source_unavailable', items: [] }, { status: 503 });
  }
  let object;
  try {
    object = await env.DATA_R2.get(OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'analysis_source_unavailable', items: [] }, { status: 503 });
  }
  if (!object) {
    return Response.json({ ok: true, generated_at: null, items: [] },
      { headers: { 'Cache-Control': 'public, max-age=60, s-maxage=60' } });
  }
  try {
    const data = await object.json();
    if (data?.ok !== true || !Array.isArray(data.items)) throw new Error('invalid_snapshot');
    return Response.json({
      ok: true, generated_at: text(data.generated_at, 40) || null,
      items: data.items.map(cleanItem).filter(Boolean)
    }, { headers: { 'Cache-Control': 'public, max-age=60, s-maxage=60' } });
  } catch (_) {
    return Response.json({ ok: false, error: 'invalid_analysis_snapshot', items: [] }, { status: 502 });
  }
}
