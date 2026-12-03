// Cloudflare Pages: US trading-value TOP100 ranking (no prices) from R2.
export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'ranking_source_unavailable', items: [] }, { status: 503 });
  }
  try {
    const object = await env.DATA_R2.get('news/stocks/us/TOP100.json');
    if (!object) return Response.json({ ok: false, error: 'ranking_not_collected', items: [] }, { status: 404 });
    const data = await object.json();
    if (!Array.isArray(data.items) || !data.items.length) throw new Error('invalid_ranking');
    const items = data.items.slice(0, 100).map(row => ({
      rank: row.rank, symbol: row.symbol, name: row.name, exchange: row.exchange || ''
    }));
    return Response.json({ ok: true, captured_at: data.captured_at || null, items },
      { headers: { 'Cache-Control': 'public, max-age=60, s-maxage=60' } });
  } catch (_) {
    return Response.json({ ok: false, error: 'invalid_ranking', items: [] }, { status: 502 });
  }
}
