import { STOCK_TAXONOMY } from './stock-taxonomy.js';
import { US_ETF_REGISTRY } from './us-etf-profiles.js';
import { popularSurgeClassification } from './popular-surge-classification.js';

const SECTORS = new Map(Object.values(STOCK_TAXONOMY).map(x=>x.s));
const THEMES = new Map(Object.values(STOCK_TAXONOMY).flatMap(x=>x.t));
const ETFS = new Map(US_ETF_REGISTRY.items.map(x=>[x.ticker,x]));
function registeredClassification(ticker, kind) {
  if (kind === 'stock') {
    const entry = STOCK_TAXONOMY[ticker];
    return entry ? popularSurgeClassification(entry.s[1],entry.t.map(x=>x[1])) : '';
  }
  const etf = ETFS.get(ticker);
  if (!etf) return '';
  return popularSurgeClassification(SECTORS.get(etf.primary_sector_id),etf.theme_ids.map(x=>THEMES.get(x)), 'etf');
}
// Verified US popular-stock/ETF 10% alerts; no separate rank text or AI rewriting.
const KEY = 'news/stocks/us/POPULARSURGE.json';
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
  if (env?.US_POPULAR_SURGE_PUBLIC_ENABLED === 'false') return [];
  try {
    const obj=await env.DATA_R2.get(KEY);
    if (!obj || obj.size>500000) return [];
    const data=await obj.json();
    if (data?.ok!==true || !Array.isArray(data.items)) return [];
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
      const classification=registeredClassification(r.ticker,r.kind);
      const body=(classification ? [...r.lines,classification] : r.lines).join('\n\n');
      const namedKeyword=name+' '+keyword;
      return [{ id:'macro:'+r.id, category:'종목',source:'개미지티피',provider:'개미 FM',
        stock_name:name,title:name+' '+keyword,body,summary:body,body_only:true,
        article_format:'us_popular_surge',keyword:namedKeyword,headline_keyword:namedKeyword,issues:[namedKeyword],
        tickers:[r.ticker],markets:[],url:'',published_at:r.published_at,
        company_profiles:{[r.ticker]:r.lines[1]} }];
    });
  } catch { return []; }
}
