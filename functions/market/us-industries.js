import { forwardNewsQuotes } from '../_lib/news-quotes.js';
import { stockSectorLabels, etfSectorLabel } from '../_lib/canonical-sector-labels.js';
import { readStockClassifications } from '../_lib/news-stock-classification.js';
import { STOCK_TAXONOMY } from '../_lib/stock-taxonomy.js';
import { readKrCompanyRegistry } from '../_lib/kr-company-registry.js';
import { readRegisteredProfiles, displayMetadata } from '../broadcast-data/popular/us.js';

// Display labels only: reuse the very same registry as popularity/news.
// No additional market-data requests. Missing registrations stay missing.
const registryCaches = new WeakMap();
async function registered(env, market) {
  const binding=env.DATA_R2;
  if (!binding || typeof binding!=='object') return new Map();
  let caches=registryCaches.get(binding);
  if (!caches) { caches={}; registryCaches.set(binding,caches); }
  const now=Date.now();
  if (caches[market]?.until>now) return caches[market].promise;
  const promise=market==='kr'?readKrCompanyRegistry(env).then(rows=>{
    const byCode=new Map();
    for (const row of rows.values()) {
      const code=row.tickers?.[0];
      if(code) byCode.set(code,{sector:row.related_sectors?.[0],themes:row.related_themes});
    }
    return byCode;
  }):readRegisteredProfiles(env);
  caches[market]={until:now+60000,promise};
  return promise;
}
const symbolOf=stock=>typeof stock?.symbol==='string'?stock.symbol.trim().toUpperCase():'';
function ownLabels(stock,market,profiles) {
  const symbol=symbolOf(stock);
  if(!symbol)return {};
  if(market==='us') {
    if(!/^[A-Z][A-Z0-9.\-]{0,19}$/.test(symbol))return {};
    const {sector,themes}=displayMetadata(symbol,profiles);
    return {...(sector?{sector}:{}),...(themes?.length?{themes}:{})};
  }
  if(!/^[0-9][A-Z0-9]{5}$/.test(symbol))return {};
  const row=Object.hasOwn(STOCK_TAXONOMY,symbol)?STOCK_TAXONOMY[symbol]:null;
  const profile=row?{sector:row.s[1],themes:row.t.map(t=>t[1])}:profiles.get(symbol);
  return {...(profile?.sector?{sector:profile.sector}:{}),...(profile?.themes?.length?{themes:profile.themes}:{})};
}
const NEW_SOURCE='kis:industry-etf-registered-v1';
async function industryRank(context,market){
  const unavailable=()=>Response.json({ok:false,error:'industry_rank_unavailable',items:[]},{status:503,headers:{'Cache-Control':'no-store'}});
  try{
    const object=await context.env.DATA_R2?.get('private/broadcast-industry-ranks/'+market+'.json');
    if(!object)return unavailable();
    const data=await object.json(),count=market==='us'?36:33;
    if(data?.ok!==true||data.market!==market||data.source!==NEW_SOURCE||data.sector_count!==count||data.valid_count!==count||!Number.isFinite(Date.parse(data.fetched_at))||!Number.isFinite(data.valid_until_ms)||!Array.isArray(data.items)||!Array.isArray(data.weak_items))return unavailable();
    const registry=await readStockClassifications(context.env);
    const project=rows=>rows.map(row=>({...row,sector_labels:[etfSectorLabel(row.name)].filter(Boolean),stocks:Array.isArray(row.stocks)?row.stocks.map(stock=>({...stock,...(registry?.sectorLabels(symbolOf(stock))||stockSectorLabels(symbolOf(stock)))})):row.stocks}));
    return Response.json({...data,items:project(data.items),weak_items:project(data.weak_items),stale:data.stale===true||Date.now()>=data.valid_until_ms},{headers:{'Cache-Control':'no-store'}});
  }catch{return unavailable();}
}
export async function onRequestGet(context) {
  const url=new URL(context.request.url),view=url.searchParams.get('view'),part=url.searchParams.get('part');
  if(view==='us-industry-etf-ranks'||view==='kr-industry-etf-ranks')return industryRank(context,view.slice(0,2));
  const response=await forwardNewsQuotes(context);
  const market=view==='us-etf-ranks'?'us':view==='kr-etf-ranks'&&(!part||part==='rank'||part==='combined')?'kr':null;
  if(!market||!response.ok)return response;
  try {
    const data=await response.clone().json();
    if(data?.ok!==true||data.market!==market||!Array.isArray(data.items))return response;
    const targets=[...data.items.slice(0,3).filter(row=>row?.change_pct>0),...(Array.isArray(data.weak_items)?data.weak_items.slice(0,3).filter(row=>row?.change_pct<0):[])].filter(row=>Array.isArray(row.stocks));
    const needsRegistry=targets.some(row=>row.stocks.some(stock=>{
      const symbol=symbolOf(stock);
      return symbol&&!Object.hasOwn(STOCK_TAXONOMY,symbol);
    }));
    const fixed=await readStockClassifications(context.env);
    const profiles=!fixed&&needsRegistry?await registered(context.env,market):new Map();
    let changed=false;
    for(const row of targets)row.stocks=row.stocks.map(stock=>{
      const registration=fixed?.lookup(symbolOf(stock));
      const labels=registration?{sector:registration.sector,themes:[registration.industry]}:fixed?{}:ownLabels(stock,market,profiles);
      const projection=fixed?.sectorLabels(symbolOf(stock))||stockSectorLabels(symbolOf(stock));
      if(!labels.sector&&!labels.themes?.length&&!projection.sector_labels.length)return stock;
      changed=true;return {...stock,...projection,...(labels.sector?{own_sector:labels.sector}:{}),...(labels.themes?.length?{own_themes:labels.themes}:{})};
    });
    if(!changed)return response;
    const headers=new Headers(response.headers);
    for(const name of ['content-length','content-encoding','etag','content-md5'])headers.delete(name);
    return Response.json(data,{status:response.status,headers});
  }catch{return response;}
}
