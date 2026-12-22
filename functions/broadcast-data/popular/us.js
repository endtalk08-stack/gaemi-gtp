import { authorizeEditor } from '../../_lib/editorial-auth.js';

const key = 'private/broadcast-popular/us.json';
const reply = (body, status) => Response.json(body, {
  status, headers: { 'Cache-Control': 'private, no-store', 'Vary': 'Cookie' },
});
const numeric = x => x === null || Number.isFinite(x);
export async function serveUnitedStatesPopularity({ request, env }, authorize = authorizeEditor, now = Date.now()) {
  if (request.method !== 'GET') return reply({ok:false},405);
  if (new URL(request.url).search) return reply({ok:false},404);
  if (!await authorize(request,env)) return reply({ok:false},403);
  try {
    const object = await env.DATA_R2.get(key);
    if (!object || object.size > 8192) return reply({ok:false},503);
    const d=await object.json(), at=Date.parse(d.rank_as_of);
    if (d.ok!==true || d.market!=='us' || d.window!=='1m' ||
        !Number.isFinite(at) || at>now+60000 || now-at>7*86400000 ||
        !Array.isArray(d.items) || d.items.length!==20) return reply({ok:false},503);
    const items=d.items.map((r,i)=>{
      if (!r || r.rank!==i+1 || typeof r.name!=='string' || !r.name.trim() || r.name.length>80 ||
          typeof r.symbol!=='string' || !/^[A-Za-z0-9.\-]{1,20}$/.test(r.symbol) ||
          !numeric(r.price) || (r.price!==null && r.price<=0) || !numeric(r.change_pct) ||
          Date.parse(r.quote_at)!==at) throw Error('invalid_row');
      return {rank:r.rank,name:r.name,symbol:r.symbol,price:r.price,change_pct:r.change_pct,quote_at:r.quote_at};
    });
    return reply({ok:true,market:'us',window:'1m',rank_as_of:d.rank_as_of,stale:now-at>180000,items},200);
  } catch { return reply({ok:false},503); }
}
export const onRequest = context => serveUnitedStatesPopularity(context);
