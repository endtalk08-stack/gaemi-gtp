// Cloudflare Pages: each sector's latest own-news keyword (업종 1위, 순위 급상승 ...) for the
// sector map's one-line note. Written hourly to R2 by backend/us_sector_news.py (no AI).
// Read-only. A missing, broken or stale object returns no keywords, so the map shows nothing.
const OBJECT_KEY = 'news/stocks/us/SECTOROWN.json';
const MAX_AGE_MS = 2 * 3600000;   // hourly slots; older keywords no longer describe the market
const CACHE = { 'Cache-Control': 'public, max-age=60, s-maxage=60' };
const text = (value, max) => (typeof value === 'string' ? value.trim().slice(0, max) : '');

export function sectorKeywords(data, now = Date.now()) {
  const sectors = data?.ok === true ? data.sectors : null;
  const at = Date.parse(text(sectors?.at, 40));
  if (!sectors || !Array.isArray(sectors.items) || !Number.isFinite(at)
    || at < now - MAX_AGE_MS || at > now + 300000) return { at: null, items: [] };
  const items = [];
  for (const raw of sectors.items.slice(0, 20)) {
    const key = text(raw?.key, 40);
    const keyword = text(raw?.keyword, 40);
    if (!/^[a-z_]+$/.test(key) || !keyword) continue;
    items.push({ key, name: text(raw.name, 20), keyword });
  }
  return { at: new Date(at).toISOString(), items };
}

export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'sectors_unavailable', items: [] }, { status: 503 });
  }
  try {
    const object = await env.DATA_R2.get(OBJECT_KEY);
    if (!object) return Response.json({ ok: true, at: null, items: [] }, { headers: CACHE });
    return Response.json({ ok: true, ...sectorKeywords(await object.json()) }, { headers: CACHE });
  } catch (_) {
    return Response.json({ ok: true, at: null, items: [] }, { headers: CACHE });
  }
}
