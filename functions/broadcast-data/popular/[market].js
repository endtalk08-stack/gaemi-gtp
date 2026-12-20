import { authorizeEditor as checkOwnerAccess } from '../../_lib/editorial-auth.js';

const KEYS = Object.freeze({ kr: 'v1/kr.json', us: 'v1/us.json' });
const reply = (body, status) => Response.json(body, {
  status, headers: { 'Cache-Control': 'private, no-store' },
});

export async function servePopularity({ request, env, params }, authorizer = checkOwnerAccess, now = Date.now()) {
  const market = params.market;
  if (market !== 'kr' && market !== 'us') return reply({ ok: false }, 404);
  const url = new URL(request.url);
  // Deliberately off until a distinct private bucket and Access application
  // are provisioned. Do not use editorial defaults or a news bucket.
  if (env.BROADCAST_POPULAR_READ !== '1' || url.search ||
      !env.BROADCAST_POPULAR_R2 || !env.BROADCAST_POPULAR_ACCESS_HOST ||
      !env.BROADCAST_POPULAR_ACCESS_ISSUER || !env.BROADCAST_POPULAR_ACCESS_AUD ||
      !env.BROADCAST_POPULAR_OWNER_EMAIL) return reply({ ok: false }, 404);
  if (request.method !== 'GET') return reply({ ok: false }, 405);
  const ok = await authorizer(request, {
    EDITORIAL_HOST: env.BROADCAST_POPULAR_ACCESS_HOST,
    EDITORIAL_ACCESS_ISSUER: env.BROADCAST_POPULAR_ACCESS_ISSUER,
    EDITORIAL_ACCESS_AUD: env.BROADCAST_POPULAR_ACCESS_AUD,
    EDITORIAL_OWNER_EMAIL: env.BROADCAST_POPULAR_OWNER_EMAIL,
  });
  if (!ok) return reply({ ok: false }, 403);
  try {
    const object = await env.BROADCAST_POPULAR_R2.get(KEYS[market]);
    if (!object || object.size > 16_384) return reply({ ok: false }, 503);
    const data = await object.json();
    const ts = Date.parse(data?.captured_at);
    if (data?.schema_version !== 1 || data.ok !== true || data.market !== market ||
        data.currency !== (market === 'us' ? 'USD' : 'KRW') || data.window !== '1m' ||
        !Array.isArray(data.items) || !data.items.length || data.items.length > 10 ||
        !Number.isFinite(ts) || ts > now + 60_000 || now - ts > 7 * 86400_000) {
      return reply({ ok: false }, 503);
    }
    return reply({ ...data, stale: now - ts > 180_000 }, 200);
  } catch {
    return reply({ ok: false }, 503);
  }
}
export const onRequest = context => servePopularity(context);
