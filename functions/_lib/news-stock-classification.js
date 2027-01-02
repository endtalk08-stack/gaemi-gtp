import { articleSectorLabels, stockSectorLabels } from './canonical-sector-labels.js';
/* Display-only projection of the versioned 11-sector/industry registry.
   Article topics are never overwritten; only already-registered tickers are resolved. */
export const STOCK_CLASSIFICATIONS_KEY='private/industry/stock-classifications-v2.json';
const cache=new WeakMap();
const symbolOf=value=>{
  const s=String(value||'').trim().replace(/^\$/,'').replace(/\.(?:O|N|K)$/i,'').toUpperCase();
  return s==='GOOG'?'GOOGL':s==='BRK.B'||s==='BRK-B'?'BRKB':s;
};
const valid=s=>/^(?:[A-Z][A-Z0-9.\-]{0,14}|[0-9][A-Z0-9]{5})$/.test(s);
export function indexStockClassifications(data){
  if(data?.schema_version!==1||typeof data.taxonomy_version!=='string'||!Array.isArray(data.groups))throw Error('invalid_stock_registry');
  const indices={KR:new Map(),US:new Map()};
  const sectors=new Set(),industries=new Map();
  for(const group of data.groups){
    if(typeof group.sector!=='string'||!group.sector||typeof group.industry!=='string'||!group.industry)throw Error('invalid_stock_classification');
    sectors.add(group.sector);
    if(!industries.has(group.industry))industries.set(group.industry,new Set());
    industries.get(group.industry).add(group.sector);
    for(const market of ['KR','US']){
      if(!Array.isArray(group[market]))throw Error('invalid_stock_group');
      for(const raw of group[market]){
        const symbol=symbolOf(raw);
        if(!valid(symbol))continue;
        const previous=indices[market].get(symbol);
        // Share-class aliases are merged only if both resolve to the same labels.
        const item={symbol,sector:group.sector,industry:group.industry};
        if(indices[market].has(symbol)&&(!previous||previous.sector!==item.sector||previous.industry!==item.industry))indices[market].set(symbol,null);
        else indices[market].set(symbol,item);
      }
    }
  }
  return {version:data.taxonomy_version,related(values){
    const sector=new Set(values.filter(label=>sectors.has(label))),industry=new Set();
    for(const label of values){
      const parents=industries.get(label);
      if(!parents)continue;
      const matched=Array.from(parents).filter(parent=>sector.has(parent));
      const parent=parents.size===1?Array.from(parents)[0]:matched.length===1?matched[0]:null;
      if(parent){industry.add(label);sector.add(parent);}
    }
    return {sectors:[...sector],industries:[...industry],...articleSectorLabels(values.filter(label=>!sectors.has(label)||industry.has(label)),[...industry])};
  },lookup(value){
    const symbol=symbolOf(value);
    const market=/^[0-9][A-Z0-9]{5}$/.test(symbol)?'KR':'US';
    const item=indices[market].get(symbol)||null;
    return item?{...item,...stockSectorLabels(symbol,item)}:null;
  },sectorLabels(value){
    const symbol=symbolOf(value),market=/^[0-9][A-Z0-9]{5}$/.test(symbol)?'KR':'US';
    return stockSectorLabels(value,indices[market].get(symbol)||null);
  }};
}
export async function readStockClassifications(env){
  const binding=env?.DATA_R2;
  if(!binding||typeof binding.get!=='function')return null;
  const existing=cache.get(binding),now=Date.now();
  if(existing?.until>now)return existing.value;
  const value=(async()=>{
    try{
      const object=await binding.get(STOCK_CLASSIFICATIONS_KEY);
      if(!object||object.size>600000)return null;
      return indexStockClassifications(await object.json());
    }catch{return null;}
  })();
  cache.set(binding,{until:now+300000,value});
  return value;
}
export async function attachStockClassifications(env,rows){
  if(!rows.length)return rows;
  const registry=await readStockClassifications(env);
  if(!registry)return rows;
  return rows.map(row=>{
    const stocks=[...new Map((Array.isArray(row.tickers)?row.tickers:[]).map(t=>{
      const registration=registry.lookup(t);
      if(registration)return registration;
      const projection=registry.sectorLabels(t);
      return projection.sector_labels.length?{symbol:symbolOf(t),...projection}:null;
    }).filter(Boolean).map(s=>[s.symbol,s])).values()];
    // Separate explicit article-analysis labels from a company profile's attached taxonomy.
    const staticOnly=['us_popular_close','kr_popular_published_summary','kr_popular_surge','us_popular_surge','kr_ipo'].includes(row.article_format);
    const labels=(Array.isArray(row.article_related_labels)?[row.article_related_labels]:staticOnly?[]:[row.related_sectors,row.related_themes,row.industries,[row.sector_name,row.theme_name,row.theme_label]]).flatMap(x=>Array.isArray(x)?x:[]).filter(x=>typeof x==='string').map(x=>x.trim());
    const related=registry.related(labels);
    return {...row,related_classifications:related,...(stocks.length?{stock_classifications:stocks}:{})};
  });
}
