// Cloudflare Pages: serve the market AI move analysis (나스닥, 금, 유가 ...) written to R2 by
// the DigitalOcean job (backend/us_market_ai.py --publish). Read-only, like top20.js.
const OBJECT_KEY = 'news/ai/us/MARKET.json';
const ASSET = /^[a-z0-9]{2,12}$/;
const INDEX_ASSETS = new Set(['nasdaq', 'sp500', 'dow', 'sox']);
const text = (value, max) => (typeof value === 'string' ? value.trim().slice(0, max) : '');
const number = value => (typeof value === 'number' && Number.isFinite(value) ? value : null);

// Use the first analysis sentence for the same single issue on every index surface.
const INDEX_SUBJECT = {
  nasdaq: /^(?:나스닥(?:\s*(?:100|종합))?(?:\s*지수)?)\s*(?:은|는|이|가|[,，])\s*/i,
  sp500: /^(?:S\s*&\s*P\s*500|스탠더드앤드푸어스\s*500)(?:\s*지수)?\s*(?:은|는|이|가|[,，])\s*/i,
  dow: /^다우(?:\s*존스)?(?:\s*산업평균)?(?:\s*지수)?\s*(?:은|는|이|가|[,，])\s*/i,
  sox: /^(?:필라델피아\s*반도체(?:\s*지수)?|SOX)\s*(?:은|는|이|가|[,，])\s*/i,
};
function indexLabel(asset, lines) {
  const label = (lines[0] || '').replace(INDEX_SUBJECT[asset], '')
    .replace(/(상승|하락|반등|급등|급락|강세|약세|보합)(?:했(?:다|어요)|하였다|였다|이다|세를 보였다)[.!?。]?\s*$/, '$1')
    .replace(/[.!?。\s]+$/, '');
  return /^(?:상승|하락|반등|급등|급락|강세|약세|보합)$/.test(label) ? '' : label;
}

function cleanItem(raw) {
  if (!raw || typeof raw !== 'object' || raw.status !== 'ok' || !ASSET.test(String(raw.asset || ''))) return null;
  const keywords = Array.isArray(raw.keywords)
    ? raw.keywords.filter(k => typeof k === 'string').map(k => k.trim().replace(/^#+/, '').trim()).filter(Boolean).slice(0, 3) : [];
  const lines = Array.isArray(raw.lines) ? raw.lines.map(line => text(line, 220)).filter(Boolean) : [];
  const index = INDEX_ASSETS.has(raw.asset);
  if ((!index && !keywords.length) || lines.length < 1 || lines.length > 3) return null;
  const headline = index ? indexLabel(raw.asset, lines) : text(raw.headline, 150);
  return {
    ...(headline ? { headline } : {}),
    asset: raw.asset, name: text(raw.name, 40) || raw.asset, status: 'ok',
    change_pct: number(raw.change_pct), change: number(raw.change),
    unit: raw.unit === '%p' ? '%p' : '%',
    keywords: index ? (headline ? [headline] : []) : keywords, lines, generated_at: text(raw.generated_at, 40)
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
