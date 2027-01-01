// Canonical registry used by the private research desk. No AI classification,
// guessed ticker aliases, legacy theme fallback, or price lookup per request.
export const INDUSTRY_REGISTRY_KEY = 'private/industry/registry-v1.json';
const MAX_BYTES = 12_000_000;
const markets = new Set(['US','KR']);
export function indexIndustryRegistry(data) {
  if(data?.schema_version!==1 || !data.snapshot?.snapshot_id ||
    !data.industries || !data.instruments) throw Error('invalid_registry');
  const byTicker=new Map(), byIndustry=new Map(), counts={US:0,KR:0};
  const broad=data.broad_sectors||{}, broadMap=data.industry_broad_map||{};
  if(Object.keys(broad).length){
    if(Object.keys(broad).length!==11||Object.keys(broadMap).length!==129)throw Error('invalid_broad_sectors');
    for(const [id,entry] of Object.entries(broadMap)){
      if(!Object.hasOwn(data.industries,id)||!Object.hasOwn(broad,entry.sector_id))throw Error('invalid_broad_membership');
    }
  }
  const broadFor=id=>broadMap[id]?{sector_id:broadMap[id].sector_id,sector:broad[broadMap[id].sector_id].label}:{};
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
      taxonomy_version:data.snapshot.snapshot_id,...broadFor(row.industry_id)};
  }
  function groups(market) {
    if(!markets.has(market))return [];
    return Object.entries(data.industries).flatMap(([industry_id,r])=>{
      const members=byIndustry.get(market+':'+industry_id);
      return members?.length?[{industry_id,industry:r.source_label_ko,source_industry:r.source_industry,source_parent:r.source_parent_ko,count:members.length,...broadFor(industry_id)}]:[];
    });
  }
  function constituents(market,id) {return byIndustry.get(market+':'+id)||[];}
  function broadGroups(market) {
    const sub=groups(market);
    return Object.entries(broad).map(([sector_id,row])=>{
      const members=sub.filter(x=>x.sector_id===sector_id);
      return {sector_id,sector:row.label,industry_count:members.length,count:members.reduce((a,x)=>a+x.count,0),industries:members};
    });
  }
  function broadIndustries(market,id){return groups(market).filter(x=>x.sector_id===id);}
  function tags(market,tickers) {
    const entries=[...new Map(tickers.map(t=>lookup(market,t)).filter(Boolean).map(r=>[r.industry_id,r])).values()];
    const sectors=[...new Map(entries.filter(r=>r.sector_id).map(r=>[r.sector_id,r])).values()];
    return {related_sectors:sectors.map(r=>r.sector),related_sector_ids:sectors.map(r=>r.sector_id),
      related_industries:entries.map(r=>r.industry),related_industry_ids:entries.map(r=>r.industry_id),
      related_themes:[],related_theme_ids:[],taxonomy_version:data.snapshot.snapshot_id};
  }
  return {snapshot:data.snapshot,counts,lookup,groups,constituents,tags,broadGroups,broadIndustries};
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

// Explicit cutover switch. In new mode failed registry reads never fall back to
// legacy classifications. Article text, prices, source links and keywords stay intact.
export async function canonicalIndustry(env) {
  if(env?.INDUSTRY_REGISTRY_ENABLED!=='true')return undefined;
  try{return await readIndustryRegistry(env);}catch{return null;}
}
export function canonicalArticle(row,registry) {
  if(registry===undefined)return row;
  const {related_sectors,related_sector_ids,related_themes,related_theme_ids,related_industries,related_industry_ids,taxonomy_version,...rest}=row;
  const tickers=Array.isArray(row.tickers)?row.tickers:[];
  // Korean and US identities are resolved separately by exchange-format; never infer a
  // company from words in article content. Non-stock market tickers remain unassigned.
  if(!registry)return rest;
  const matches=tickers.flatMap(t=>{
    if(typeof t!=='string')return [];
    const market=/^[0-9][A-Z0-9]{5}$/.test(t)?'KR':'US';
    const metadata=registry.lookup(market,t);
    return metadata?[metadata]:[];
  });
  const unique=[...new Map(matches.map(r=>[r.industry_id,r])).values()];
  const broad=[...new Map(matches.filter(r=>r.sector_id).map(r=>[r.sector_id,r])).values()];
  return {...rest,related_sectors:broad.map(r=>r.sector),related_sector_ids:broad.map(r=>r.sector_id),
    related_industries:unique.map(r=>r.industry),related_industry_ids:unique.map(r=>r.industry_id),
    related_themes:[],related_theme_ids:[],taxonomy_version:registry.snapshot.snapshot_id};
}
export function canonicalStock(row,market,ticker,registry) {
  if(registry===undefined)return row;
  const {sector,themes,own_sector,own_themes,industry,industry_id,sector_id,...rest}=row;
  const metadata=registry?.lookup(market,ticker);
  return metadata?{...rest,industry:metadata.industry,industry_id:metadata.industry_id,...(metadata.sector_id?{sector:metadata.sector,sector_id:metadata.sector_id,own_sector:metadata.sector}:{})}:rest;
}
