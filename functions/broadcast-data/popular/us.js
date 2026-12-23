import { authorizeEditor } from '../../_lib/editorial-auth.js';
import { STOCK_TAXONOMY } from '../../_lib/stock-taxonomy.js';
import { US_ETF_REGISTRY } from '../../_lib/us-etf-profiles.js';

const key = 'private/broadcast-popular/us.json';
const reply = (body, status) => Response.json(body, {
  status, headers: { 'Cache-Control': 'private, no-store', 'Vary': 'Cookie' },
});
const numeric = x => x === null || Number.isFinite(x);
const ETF_BY_SYMBOL = new Map(US_ETF_REGISTRY.items.map(x=>[x.ticker,x]));
// Display-only additions for the currently unregistered symbols, verified against primary sources.
// They never alter the shared taxonomy, news prompts or API subscriptions.
const VERIFIED_DISPLAY = Object.freeze({
  // https://www.direxion.com/product/daily-msci-south-korea-bull-3x-etf
  KORU: { display_name:'KORU', sector:'한국주식' },
  // https://www.sec.gov/Archives/edgar/data/1892322/000149315226052049/ex99-1.htm
  HTCR: { display_name:'허트코어', sector:'기업·교육 서비스' },
  // https://www.sec.gov/Archives/edgar/data/1889123/000119312526455493/fld-20260930.htm
  FLD: { display_name:'폴드 홀딩스', sector:'디지털자산·블록체인' },
});
function displayMetadata(symbol) {
  const ticker=symbol.toUpperCase();
  const etf=ETF_BY_SYMBOL.get(ticker);
  if(etf) {
    const underlying = etf.underlying_ticker && STOCK_TAXONOMY[etf.underlying_ticker]?.s?.[1];
    const label=underlying || etf.name_ko.trim().replace(/\s+ETF$/,'').replace(/\s+섹터$/,'').replace(/\s+-?\d+배$/,'').replace(/\s+현물$/,'');
    return {display_name:ticker,sector:label};
  }
  const extra=Object.hasOwn(VERIFIED_DISPLAY,ticker)?VERIFIED_DISPLAY[ticker]:null;
  const registered=Object.hasOwn(STOCK_TAXONOMY,ticker)?STOCK_TAXONOMY[ticker]:null;
  const label=registered?.s?.[1]||extra?.sector;
  return {...(extra?.display_name?{display_name:extra.display_name}:{}),...(label?{sector:label}:{})};
}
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
      return {rank:r.rank,name:r.name,symbol:r.symbol,price:r.price,change_pct:r.change_pct,quote_at:r.quote_at,...displayMetadata(r.symbol)};
    });
    return reply({ok:true,market:'us',window:'1m',rank_as_of:d.rank_as_of,stale:now-at>180000,items},200);
  } catch { return reply({ok:false},503); }
}
export const onRequest = context => serveUnitedStatesPopularity(context);
