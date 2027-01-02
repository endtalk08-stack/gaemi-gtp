import { authorizeEditor } from '../../_lib/editorial-auth.js';
import { krPopularCompanyMetadata } from '../../_lib/kr-popular-company-profiles.js';
import { readKrCompanyRegistry, readKrLegacyCompanyRegistry } from '../../_lib/kr-company-registry.js';
import { stockSectorLabels } from '../../_lib/canonical-sector-labels.js';
import { readStockClassifications } from '../../_lib/news-stock-classification.js';

const key = 'private/broadcast-popular/kr.json';
const afterHoursKey = 'private/broadcast-popular/kr-after-hours.json';
const kst = at => new Date(at + 9 * 3600000).toISOString();
// Same current KRX/NXT closure dates as the collector's shared ETF calendar.
// Reject retained snapshots falsely stamped during closed sessions.
const closedDays = new Set(['2026-12-25','2026-12-31','2027-01-01']);
function validTradeTime(at) {
  const local = kst(at);
  const day = local.slice(0,10), time = local.slice(11,16);
  const weekday = new Date(at + 9 * 3600000).getUTCDay();
  return weekday !== 0 && weekday !== 6 && !closedDays.has(day)
    && (day !== '2027-01-04' || time >= '10:00');
}
const reply = (body, status) => Response.json(body, {
  status, headers: { 'Cache-Control': 'private, no-store', 'Vary': 'Cookie' },
});

async function readSnapshot(env, objectKey, now) {
  try {
    const object = await env.DATA_R2.get(objectKey);
    if (!object || object.size > 8192) return null;
    const data = await object.json();
    const asOf = Date.parse(data.rank_as_of);
    if (data.ok !== true || data.market !== 'kr' || data.window !== '1m' ||
        !Number.isFinite(asOf) || !validTradeTime(asOf) || asOf > now + 60000 || now - asOf > 7 * 86400000 ||
        !Array.isArray(data.items) || data.items.length < 10 || data.items.length > 20) return null;
    if (objectKey === afterHoursKey && (kst(asOf).slice(11,16) < '15:31' || kst(asOf).slice(11,16) > '20:00')) return null;
    const items = data.items.map((x, i) => {
      if (!x || x.rank !== i + 1 || typeof x.name !== 'string' || !x.name.trim() ||
          x.name.length > 80 || !Number.isFinite(x.change_pct)) throw Error('invalid_row');
      return { rank: x.rank, name: x.name, change_pct: x.change_pct };
    });
    return { asOf, data:{ ok:true, market:'kr', window:'1m', rank_as_of:data.rank_as_of, stale:now-asOf>180000, items } };
  } catch { return null; }
}

export async function serveKoreanPopularity({ request, env }, authorize = authorizeEditor, now = Date.now()) {
  if (request.method !== 'GET') return reply({ ok: false }, 405);
  if (new URL(request.url).search) return reply({ ok: false }, 404);
  // The existing owner-only endpoint serves live rankings; closing analysis keeps its original snapshot.
  if (!await authorize(request, env)) return reply({ ok: false }, 403);
  let latest = await readSnapshot(env, key, now);
  const local = kst(now);
  if (!latest || kst(latest.asOf).slice(0,10) !== local.slice(0,10) || local.slice(11,16) >= '15:31') {
    const late = await readSnapshot(env, afterHoursKey, now);
    if (late && (!latest || late.asOf > latest.asOf)) latest = late;
  }
  if (!latest) return reply({ok:false},503);
  // Reuse existing company classifications for the owner-authorized rank response. No new feed.
  const registry = await readKrCompanyRegistry(env);
  const fixed=await readStockClassifications(env);
  let legacy;
  for (const item of latest.data.items) {
    const name = item.name.trim();
    const saved = krPopularCompanyMetadata(name);
    let profile = saved.related_sectors?.length ? saved : registry.get(name);
    if(!saved.tickers?.length&&!profile?.tickers?.length){
      legacy ||= await readKrLegacyCompanyRegistry(env);
      profile=legacy.get(name);
    }
    const symbol=saved.tickers?.[0]||profile?.tickers?.[0];
    // Existing exact issuer registry supplies the mark/news identity; unknown
    // names stay visible without inventing a ticker.
    if(typeof symbol==='string'&&/^[0-9][A-Z0-9]{5}$/.test(symbol)) item.symbol=symbol;
    const registration=fixed?.lookup(symbol);
    Object.assign(item,fixed?.sectorLabels(symbol)||stockSectorLabels(symbol));
    const sector = fixed?registration?.sector:profile?.related_sectors?.[0];
    if (sector) item.sector = sector;
    const themes = fixed?(registration?[registration.industry]:[]):profile?.related_themes;
    if (Array.isArray(themes) && themes.length) item.themes = themes;
  }
  return reply(latest.data,200);
}

export const onRequest = context => serveKoreanPopularity(context);
