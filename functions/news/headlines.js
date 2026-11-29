// Cloudflare Pages: Korean top stories (Google News RSS, all sections) for the 헤드라인 caption widget.
// No DigitalOcean server and no R2: the feed is fetched at most once every 10 minutes per data
// centre (edge cache) and the last good list is kept for a day in case Google is slow or down.
const FEED = 'https://news.google.com/rss?hl=ko&gl=KR&ceid=KR:ko';
const FRESH = 600;            // seconds
const STALE = 86400;
const MAX = 30;

const decode = s => String(s || '')
  .replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, '$1')
  .replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;|&#039;|&apos;/g, "'")
  .replace(/&amp;/g, '&').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
const tag = (xml, name) => { const m = xml.match(new RegExp('<' + name + '[^>]*>([\\s\\S]*?)</' + name + '>')); return m ? decode(m[1]) : ''; };

export function parseFeed(xml) {
  const items = [];
  for (const block of String(xml).match(/<item>[\s\S]*?<\/item>/g) || []) {
    const source = tag(block, 'source').slice(0, 40);
    let title = tag(block, 'title');
    // Google puts " - 언론사" at the end of the title; the source is shown separately.
    if (source && title.endsWith(' - ' + source)) title = title.slice(0, -(source.length + 3)).trim();
    const url = tag(block, 'link');
    const published = Date.parse(tag(block, 'pubDate'));
    if (!title || !/^https:\/\//.test(url)) continue;
    items.push({ title: title.slice(0, 160), source, url: url.slice(0, 600),
      published_at: Number.isFinite(published) ? new Date(published).toISOString() : null });
    if (items.length >= MAX) break;
  }
  return items;
}

const json = (body, maxAge) => new Response(JSON.stringify(body), { headers: {
  'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'public, max-age=' + maxAge } });

export async function onRequestGet({ request, waitUntil }) {
  const cache = typeof caches !== 'undefined' ? caches.default : null;
  const origin = new URL(request.url).origin;
  const freshKey = new Request(origin + '/__cache/headlines/fresh');
  const staleKey = new Request(origin + '/__cache/headlines/stale');
  const hit = cache && await cache.match(freshKey);
  if (hit) return hit;
  try {
    const response = await fetch(FEED, { headers: { 'User-Agent': 'gaemiGTP-headlines/1.0' }, cf: { cacheTtl: FRESH } });
    if (!response.ok) throw new Error('feed_' + response.status);
    const items = parseFeed(await response.text());
    if (!items.length) throw new Error('feed_empty');
    const body = { ok: true, generated_at: new Date().toISOString(), items };
    if (cache) {
      const put = Promise.all([cache.put(freshKey, json(body, FRESH)), cache.put(staleKey, json(body, STALE))]);
      if (waitUntil) waitUntil(put); else await put;
    }
    return json(body, 120);
  } catch (_) {
    const stale = cache && await cache.match(staleKey);
    if (stale) return stale;
    return json({ ok: false, error: 'headlines_unavailable', items: [] }, 60);
  }
}
