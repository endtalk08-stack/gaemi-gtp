import { authorizeEditor } from '../../_lib/editorial-auth.js';
import { STOCK_TAXONOMY, STOCK_TAXONOMY_VERSION, STOCK_SECTOR_LABELS } from '../../_lib/stock-taxonomy.js';
import { US_ETF_REGISTRY } from '../../_lib/us-etf-profiles.js';
import { stockSectorLabels } from '../../_lib/canonical-sector-labels.js';
import { readStockClassifications } from '../../_lib/news-stock-classification.js';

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
const profileKey = 'private/broadcast-popular/us-stock-profiles.json';
export async function readRegisteredProfiles(env) {
  try {
    const object=await env.DATA_R2.get(profileKey);
    if(!object || object.size>2000000) return new Map();
    const data=await object.json();
    if(data?.version!==1 || !data.items || typeof data.items!=='object' || Array.isArray(data.items)) return new Map();
    const profiles=new Map();
    for(const [symbol,r] of Object.entries(data.items)){
      if(!/^[A-Z][A-Z0-9.\-]{0,19}$/.test(symbol) || !r || r.taxonomy_version!==STOCK_TAXONOMY_VERSION ||
        !Object.hasOwn(STOCK_SECTOR_LABELS,r.sector_id) || STOCK_SECTOR_LABELS[r.sector_id]!==r.sector_label ||
        typeof r.name_ko!=='string' || !r.name_ko.trim() || r.name_ko.length>80 ||
        typeof r.intro!=='string' || !r.intro.trim() || r.intro.length>250 ||
        typeof r.source_url!=='string' || !r.source_url.startsWith('https://')) continue;
      const themes=Array.isArray(r.theme_ids)&&Array.isArray(r.theme_labels)&&r.theme_ids.length===r.theme_labels.length&&r.theme_ids.length<=40&&new Set(r.theme_ids).size===r.theme_ids.length&&r.theme_ids.every(t=>typeof t==='string'&&/^[a-z0-9_]{1,60}$/.test(t))&&r.theme_labels.every(t=>typeof t==='string'&&t.trim()&&t.length<=80)?r.theme_labels.map(t=>t.trim()):[];
      profiles.set(symbol,{display_name:r.name_ko.trim(),sector:r.sector_label,...(themes.length?{themes}:{})});
    }
    return profiles;
  } catch { return new Map(); }
}
export function displayMetadata(symbol, profiles = new Map()) {
  const ticker=symbol.toUpperCase();
  const etf=ETF_BY_SYMBOL.get(ticker);
  if(etf) {
    const underlying = etf.underlying_ticker && STOCK_TAXONOMY[etf.underlying_ticker]?.s?.[1];
    const label=underlying || etf.name_ko.trim().replace(/\s+ETF$/,'').replace(/\s+섹터$/,'').replace(/\s+-?\d+배$/,'').replace(/\s+현물$/,'');
    const themeRows=etf.underlying_ticker?STOCK_TAXONOMY[etf.underlying_ticker]?.t:STOCK_TAXONOMY[ticker]?.t;
    const themes=Array.isArray(themeRows)?themeRows.map(t=>t[1]).filter(Boolean):[];
    return {display_name:ticker,sector:label,...(themes.length?{themes}:{})};
  }
  const extra=Object.hasOwn(VERIFIED_DISPLAY,ticker)?VERIFIED_DISPLAY[ticker]:null;
  const registered=Object.hasOwn(STOCK_TAXONOMY,ticker)?STOCK_TAXONOMY[ticker]:null;
  if(!registered && !extra) return profiles.get(ticker)||{};
  const profile=profiles.get(ticker);
  const label=registered?.s?.[1]||extra?.sector;
  const themes=registered?.t?.map(t=>t[1]).filter(Boolean)||profile?.themes||[];
  return {...(extra?.display_name?{display_name:extra.display_name}:{}),...(label?{sector:label}:{}),...(themes.length?{themes}:{})};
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
    const profiles=d.items.some(r=>typeof r?.symbol==='string' && !ETF_BY_SYMBOL.has(r.symbol.toUpperCase()) && !Object.hasOwn(STOCK_TAXONOMY,r.symbol.toUpperCase()))
      ? await readRegisteredProfiles(env) : new Map();
    const registry=await readStockClassifications(env);
    const items=d.items.map((r,i)=>{
      if (!r || r.rank!==i+1 || typeof r.name!=='string' || !r.name.trim() || r.name.length>80 ||
          typeof r.symbol!=='string' || !/^[A-Za-z0-9.\-]{1,20}$/.test(r.symbol) ||
          !numeric(r.price) || (r.price!==null && r.price<=0) || !numeric(r.change_pct) ||
          Date.parse(r.quote_at)!==at) throw Error('invalid_row');
      const meta=displayMetadata(r.symbol,profiles);
      if(registry&&!ETF_BY_SYMBOL.has(r.symbol.toUpperCase())){
        const fixed=registry.lookup(r.symbol);
        delete meta.sector;delete meta.themes;
        if(fixed){meta.sector=fixed.sector;meta.themes=[fixed.industry];}
      }
      return {rank:r.rank,name:r.name,symbol:r.symbol,price:r.price,change_pct:r.change_pct,quote_at:r.quote_at,...meta,...(registry?.sectorLabels(r.symbol)||stockSectorLabels(r.symbol))};
    });
    return reply({ok:true,market:'us',window:'1m',rank_as_of:d.rank_as_of,stale:now-at>180000,items},200);
  } catch { return reply({ok:false},503); }
}
export const onRequest = context => serveUnitedStatesPopularity(context);
