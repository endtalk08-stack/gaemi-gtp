// Cloudflare Pages: Korean top stories for the 헤드라인 caption widget. Google refuses the feed
// when fetched from Cloudflare, so the DigitalOcean job backend/kr_headlines.py reads Google News
// every 10 minutes and writes R2; this only reads that object. Each data centre keeps the answer
// for a minute (edge cache), so R2 reads do not grow with the number of viewers.
const OBJECT_KEY = 'news/stocks/us/HEADLINES.json';
const EDGE = 60;
const text = (v, max) => (typeof v === 'string' ? v.trim().slice(0, max) : '');

export function cleanItems(items) {
  return (Array.isArray(items) ? items : []).map(raw => {
    const title = text(raw?.title, 160);
    const url = text(raw?.url, 600);
    if (!title || !/^https:\/\//.test(url)) return null;
    return { title, source: text(raw.source, 40), url, published_at: text(raw.published_at, 40) || null };
  }).filter(Boolean).slice(0, 30);
}

const json = (body, maxAge, status = 200) => new Response(JSON.stringify(body), { status, headers: {
  'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'public, max-age=' + maxAge } });

export async function onRequestGet({ request, env, waitUntil }) {
  const cache = typeof caches !== 'undefined' ? caches.default : null;
  const key = new Request(new URL(request.url).origin + '/__cache/headlines');
  const hit = cache && await cache.match(key);
  if (hit) return hit;
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return json({ ok: false, error: 'headlines_unavailable', items: [] }, 30, 503);
  }
  try {
    const object = await env.DATA_R2.get(OBJECT_KEY);
    if (!object) return json({ ok: true, generated_at: null, items: [] }, 30);
    const data = await object.json();
    const body = { ok: true, generated_at: text(data?.generated_at, 40) || null, items: cleanItems(data?.items) };
    const response = json(body, EDGE);
    if (cache) {
      const put = cache.put(key, response.clone());
      if (waitUntil) waitUntil(put); else await put;
    }
    return response;
  } catch (_) {
    return json({ ok: false, error: 'headlines_unavailable', items: [] }, 30, 502);
  }
}
