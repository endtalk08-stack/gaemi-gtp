import { authorizeEditor } from '../../_lib/editorial-auth.js';

const key = 'private/broadcast-popular/kr.json';
const reply = (body, status) => Response.json(body, {
  status, headers: { 'Cache-Control': 'private, no-store', 'Vary': 'Cookie' },
});

export async function serveKoreanPopularity({ request, env }, authorize = authorizeEditor, now = Date.now()) {
  if (request.method !== 'GET') return reply({ ok: false }, 405);
  if (new URL(request.url).search) return reply({ ok: false }, 404);
  // Reuse the existing owner-only Access application, not a new public endpoint.
  if (!await authorize(request, env)) return reply({ ok: false }, 403);
  try {
    const object = await env.DATA_R2.get(key);
    if (!object || object.size > 8192) return reply({ ok: false }, 503);
    const data = await object.json();
    const asOf = Date.parse(data.rank_as_of);
    if (data.ok !== true || data.market !== 'kr' || data.window !== '1m' ||
        !Number.isFinite(asOf) || asOf > now + 60000 || now - asOf > 7 * 86400000 ||
        !Array.isArray(data.items) || data.items.length < 10 || data.items.length > 20) return reply({ ok: false }, 503);
    const items = data.items.map((x, i) => {
      if (!x || x.rank !== i + 1 || typeof x.name !== 'string' || !x.name.trim() ||
          x.name.length > 80 || !Number.isFinite(x.change_pct)) throw Error('invalid_row');
      return { rank: x.rank, name: x.name, change_pct: x.change_pct };
    });
    return reply({ ok: true, market: 'kr', window: '1m', rank_as_of: data.rank_as_of,
      stale: now - asOf > 180000, items }, 200);
  } catch {
    return reply({ ok: false }, 503);
  }
}

export const onRequest = context => serveKoreanPopularity(context);
