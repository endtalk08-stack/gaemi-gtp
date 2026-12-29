// Verified US popular-stock/ETF 10% alerts; no separate rank text or AI rewriting.
import { STOCK_TAXONOMY, STOCK_TAXONOMY_VERSION, STOCK_SECTOR_LABELS } from './stock-taxonomy.js';
const KEY = 'news/stocks/us/POPULARSURGE.json';
const PROFILE_KEY = 'private/broadcast-popular/us-stock-profiles.json';
async function registeredTaxonomy(env) {
  try {
    const obj=await env.DATA_R2.get(PROFILE_KEY);
    if (!obj || obj.size>2000000) return {};
    const data=await obj.json();
    return data?.version===1 && data.items && typeof data.items==='object' && !Array.isArray(data.items) ? data.items : {};
  } catch { return {}; }
}
function registeredMeta(profiles,ticker) {
  const r=Object.hasOwn(profiles,ticker) ? profiles[ticker] : null;
  if (!r || r.taxonomy_version!==STOCK_TAXONOMY_VERSION ||
      !Object.hasOwn(STOCK_SECTOR_LABELS,r.sector_id) || STOCK_SECTOR_LABELS[r.sector_id]!==r.sector_label ||
      typeof r.source_url!=='string' || !r.source_url.startsWith('https://') ||
      typeof r.name_ko!=='string' || !r.name_ko.trim()) return null;
  const ids=r.theme_ids, labels=r.theme_labels;
  const t=Array.isArray(ids)&&Array.isArray(labels)&&ids.length===labels.length&&ids.length<=40&&
    new Set(ids).size===ids.length&&ids.every(id=>typeof id==='string'&&/^[a-z0-9_]{1,60}$/.test(id))&&
    labels.every(label=>typeof label==='string'&&label.trim()&&label.length<=80)
    ? ids.map((id,i)=>[id,labels[i].trim()]) : [];
  return {s:[r.sector_id,r.sector_label],t};
}
const SYMBOL = /^[A-Z][A-Z0-9.\-]{0,14}$/;
const KST = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?\+09:00$/;
function sessionDay(stamp) {
  if (!KST.test(stamp || '')) return '';
  const hour = Number(stamp.slice(11,13));
  if (hour >= 20) return stamp.slice(0,10);
  if (hour >= 8) return '';
  const at = new Date(stamp.slice(0,10) + 'T00:00:00Z');
  return Number.isFinite(at.getTime()) ? new Date(at.getTime()-86400000).toISOString().slice(0,10) : '';
}
function finalSound(name) {
  const c=name.slice(-1);
  return (/^[가-힣]$/.test(c) && ((c.charCodeAt(0)-44032)%28!==0)) || /[LMNR]/i.test(c);
}
export async function readUsPopularSurges(env,now=Date.now()) {
  if (env?.US_POPULAR_SURGE_PUBLIC_ENABLED !== 'true') return [];
  try {
    const obj=await env.DATA_R2.get(KEY);
    if (!obj || obj.size>500000) return [];
    const data=await obj.json();
    if (data?.ok!==true || !Array.isArray(data.items)) return [];
    const needsProfiles=data.items.slice(0,400).some(r=>r?.kind==='stock' && SYMBOL.test(r.ticker||'') &&
      !Object.hasOwn(STOCK_TAXONOMY,r.ticker) && Date.parse(r.published_at)<=now && now-Date.parse(r.published_at)<86400000);
    const profiles=needsProfiles ? await registeredTaxonomy(env) : {};
    const seen=new Set();
    return data.items.slice(0,400).flatMap(r=>{
      if (!r || r.format_version!==1 || !SYMBOL.test(r.ticker||'') || !['etf','stock'].includes(r.kind)
        || !['10','down10'].includes(r.stage) || !Number.isFinite(r.change_pct)
        || (r.stage==='10'?r.change_pct<10:r.change_pct>-10)
        || typeof r.stock_name!=='string' || !r.stock_name.trim() || r.stock_name.length>80
        || (r.kind==='etf' && r.stock_name!==r.ticker)
        || !Array.isArray(r.lines) || r.lines.length!==2 || r.lines.some(x=>typeof x!=='string'||!x.trim()||x.length>250||/[<>\r\n]/.test(x))) return [];
      const s=sessionDay(r.rank_as_of);
      if (!s || s!==r.session_date || s!==sessionDay(r.published_at) || r.id!==`us-popular-surge-${s}-${r.ticker}-${r.stage}`) return [];
      const captured=Date.parse(r.rank_as_of),published=Date.parse(r.published_at);
      if (!Number.isFinite(captured)||!Number.isFinite(published)||published-captured>180000||captured>published+30000||published>now||now-published>=86400000) return [];
      const keyword=Math.floor(Math.abs(r.change_pct))+(r.stage==='10'?'% 이상 급등':'% 이상 급락');
      const name=r.stock_name;
      if (r.keyword!==keyword || r.lines[0]!==name+(finalSound(name)?'이':'가')+' '+keyword+'했다.') return [];
      const dedupe=s+':'+r.ticker;
      if(seen.has(dedupe)) return [];
      seen.add(dedupe);
      const body=r.lines.join('\n\n');
      const namedKeyword=name+' '+keyword;
      const meta=Object.hasOwn(STOCK_TAXONOMY,r.ticker) ? STOCK_TAXONOMY[r.ticker] : r.kind==='stock' ? registeredMeta(profiles,r.ticker) : null;
      const taxonomy=meta?.s ? {related_sectors:[meta.s[1]],related_sector_ids:[meta.s[0]],
        related_themes:meta.t.map(t=>t[1]),related_theme_ids:meta.t.map(t=>t[0]),taxonomy_version:STOCK_TAXONOMY_VERSION} : {};
      return [{ id:'macro:'+r.id, category:'종목',source:'개미지티피',provider:'개미 FM',
        stock_name:name,title:name+' '+keyword,body,summary:body,body_only:true,
        article_format:'us_popular_surge',keyword:namedKeyword,headline_keyword:namedKeyword,issues:[namedKeyword],
        tickers:[r.ticker],markets:[],url:'',published_at:r.published_at,
        company_profiles:{[r.ticker]:r.lines[1]}, ...taxonomy }];
    });
  } catch { return []; }
}
