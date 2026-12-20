import { macroKey, readPublicDesk } from '../_lib/editorial-store.js';
import { financialJuiceDisplayKeyword } from '../_lib/financialjuice-keyword.js';
import { isExcludedFinancialJuiceNews } from '../_lib/financialjuice-filter.js';
// Cloudflare Pages: the broadcast headline ticker uses FinancialJuice breaking news.
// The worker writes translated titles and optional AI headline keywords to MACROFEED.json.
const OBJECT_KEY = 'news/stocks/us/MACROFEED.json';
const EDGE = 30;
const text = (v, max) => (typeof v === 'string' ? v.trim().slice(0, max) : '');

export function cleanItems(items, now = Date.now(), desk = null) {
  return (Array.isArray(items) ? items : []).map(raw => {
    if (raw?.source !== 'FinancialJuice' || raw?.category !== '속보' || isExcludedFinancialJuiceNews(raw)) return null;
    const published = text(raw.published_at, 40);
    const publishedMs = Date.parse(published);
    if (!published || !Number.isFinite(publishedMs)
        || publishedMs > now + 300000 || publishedMs < now - 86400000) return null;
    const change = desk?.changes[macroKey({id:'macro:' + raw.id, published_at:published})];
    if (change?.hidden) return null;
    const title = change?.edits ? (change.edits.keyword || change.edits.title) : financialJuiceDisplayKeyword(raw, text(raw.headline_keyword, 60));
    const translated = text(raw.translated_at, 40);
    const translatedAt = Number.isFinite(Date.parse(translated)) ? translated : '';
    const url = text(raw.url, 600);
    if (!title || !/^https:\/\//.test(url)) return null;
    // The collector's fixed-rule label (backend/news_rules.py, no AI): the headline widget puts
    // stock-labelled rows in 종목 헤드라인 and everything else in 시장 헤드라인.
    const ruleCategory = text(raw.rule_category, 20);
    return { title, source: '속보', url, published_at: published,
      ...(ruleCategory ? { rule_category: ruleCategory } : {}),
      ...(translatedAt ? { translated_at: translatedAt } : {}) };
  }).filter(Boolean)
    .sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at))
    .slice(0, 30);
}

const json = (body, maxAge, status = 200) => new Response(JSON.stringify(body), { status, headers: {
  'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'public, max-age=' + maxAge } });

export async function onRequestGet({ request, env, waitUntil }) {
  const cache = typeof caches !== 'undefined' ? caches.default : null;
  const key = new Request(new URL(request.url).origin + '/__cache/headlines-v6');
  const hit = cache && await cache.match(key);
  if (hit) return hit;
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return json({ ok: false, error: 'headlines_unavailable', items: [] }, 30, 503);
  }
  try {
    const object = await env.DATA_R2.get(OBJECT_KEY);
    if (!object) return json({ ok: true, generated_at: null, items: [] }, 30);
    const data = await object.json();
    const body = {
      ok: true,
      generated_at: text(data?.generated_at, 40) || null,
      items: cleanItems(data?.items, Date.now(), await readPublicDesk(env)),
    };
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
