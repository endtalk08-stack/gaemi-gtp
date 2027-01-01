// Canonical registry used by the private research desk. No AI classification,
// guessed ticker aliases, legacy theme fallback, or price lookup per request.
export const INDUSTRY_REGISTRY_KEY = 'private/industry/registry-v1.json';
const MAX_BYTES = 12_000_000;
const markets = new Set(['US','KR']);
export function indexIndustryRegistry(data) {
  if(data?.schema_version!==1 || !data.snapshot?.snapshot_id ||
    !data.industries || !data.instruments) throw Error('invalid_registry');
  const byTicker=new Map(), byIndustry=new Map(), counts={US:0,KR:0};
  for(const [symbol,r] of Object.entries(data.instruments)) {
    if(!markets.has(r.market) || !r.ticker || symbol!==r.exchange+':'+r.ticker ||
       (r.industry_id && (!Object.hasOwn(data.industries,r.industry_id) || r.instrument_type!=='stock')))
      throw Error('invalid_instrument');
    counts[r.market]++;
    const key=r.market+':'+r.ticker;
    const row={symbol,...r};
    if(byTicker.has(key)) byTicker.set(key,null); else byTicker.set(key,row);
    if(r.industry_id) {
      const group=r.market+':'+r.industry_id;
      if(!byIndustry.has(group)) byIndustry.set(group,[]);
      byIndustry.get(group).push(row);
    }
  }
  const added = data.supplement?.symbols || [];
  if(!Array.isArray(added)||new Set(added).size!==added.length||added.some(symbol=>data.instruments[symbol]?.market!=='US'))throw Error('invalid_supplement');
  if(counts.US!==data.snapshot.america_total+added.length || counts.KR!==data.snapshot.korea_total)
    throw Error('incomplete_registry');
  function lookup(market,ticker,exchange) {
    if(!markets.has(market)||typeof ticker!=='string')return null;
    const row=exchange?data.instruments[exchange+':'+ticker]:byTicker.get(market+':'+ticker);
    if(!row||row.market!==market||!row.industry_id)return null;
    return {symbol:row.symbol || exchange+':'+ticker,industry_id:row.industry_id,
      industry:data.industries[row.industry_id].source_label_ko,
      source_industry:data.industries[row.industry_id].source_industry,
      source_parent:data.industries[row.industry_id].source_parent_ko,
      taxonomy_version:data.snapshot.snapshot_id};
  }
  function groups(market) {
    if(!markets.has(market))return [];
    return Object.entries(data.industries).flatMap(([industry_id,r])=>{
      const members=byIndustry.get(market+':'+industry_id);
      return members?.length?[{industry_id,industry:r.source_label_ko,source_industry:r.source_industry,source_parent:r.source_parent_ko,count:members.length}]:[];
    });
  }
  function constituents(market,id) {return byIndustry.get(market+':'+id)||[];}
  function tags(market,tickers) {
    const entries=[...new Map(tickers.map(t=>lookup(market,t)).filter(Boolean).map(r=>[r.industry_id,r])).values()];
    return {related_sectors:entries.map(r=>r.industry),related_sector_ids:entries.map(r=>r.industry_id),
      related_themes:[],related_theme_ids:[],taxonomy_version:data.snapshot.snapshot_id};
  }
  return {snapshot:data.snapshot,counts,lookup,groups,constituents,tags};
}
let cache=new WeakMap();
export async function readIndustryRegistry(env) {
  if(!env?.DATA_R2?.get)throw Error('registry_unavailable');
  const previous=cache.get(env.DATA_R2),now=Date.now();
  if(previous&&previous.until>now)return previous.value;
  const object=await env.DATA_R2.get(INDUSTRY_REGISTRY_KEY);
  if(!object||object.size>MAX_BYTES)throw Error('registry_unavailable');
  const value=indexIndustryRegistry(await object.json());
  cache.set(env.DATA_R2,{until:now+60000,value});return value;
}
