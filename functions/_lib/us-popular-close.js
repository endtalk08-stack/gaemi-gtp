import { STOCK_TAXONOMY, STOCK_SECTOR_LABELS } from './stock-taxonomy.js';
import { US_ETF_REGISTRY } from './us-etf-profiles.js';
// ETF rows intentionally live outside the common-stock map. Use only the registered primary sector.
const ETF_SECTORS=Object.freeze(Object.fromEntries(US_ETF_REGISTRY.items.filter(row=>row.primary_sector_id&&STOCK_SECTOR_LABELS[row.primary_sector_id]).map(row=>[row.ticker,STOCK_SECTOR_LABELS[row.primary_sector_id]])));
const KEY='news/stocks/us/POPULAROWN.json';
const symbol=/^[A-Z][A-Z0-9.\-]{0,14}$/;
const valid=(x,n)=>typeof x==='string'&&x.trim()&&x.length<=n;
function link(ref){try{const url=new URL(ref.url);return ['http:','https:'].includes(url.protocol)&&!url.username&&!url.password&&url.href.length<=2048?{title:valid(ref.title,300)?ref.title:'기사 원문',url:url.href}:null;}catch{return null;}}
export async function readUsPopularClose(env,now=Date.now()){
  if(env?.US_POPULAR_CLOSE_PUBLIC_ENABLED==='false') return [];
  try{
    const obj=await env.DATA_R2.get(KEY);
    if(!obj||obj.size>262144)return [];
    const data=await obj.json();
    if(data?.ok!==true||data.publication_enabled!==true||!Array.isArray(data.items))return [];
    const seen=new Set();
    return data.items.slice(0,40).flatMap(r=>{
      const feature=r?.feature_only===true;
      if(feature && (!Number.isFinite(r.change_pct)||Math.abs(r.change_pct)<5))return [];
      if(!r||!symbol.test(r.ticker)||!new RegExp('^us-popular-close-\\d{4}-\\d{2}-\\d{2}-'+r.ticker.replace(/[.\-]/g,x=>'\\'+x)+'$').test(r.id)||seen.has(r.id)||!valid(r.stock_name,80)||!valid(r.keyword,100)||!Array.isArray(r.lines)||(feature?r.lines.length<1:r.lines.length!==2)||!r.lines.every(x=>valid(x,feature?1200:450))||(feature&&r.lines.reduce((n,x)=>n+x.length,0)>3000))return [];
      const at=Date.parse(r.published_at);
      if(!Number.isFinite(at)||at>now||now-at>=86400000)return [];
      const source_articles=Array.isArray(r.sources)?r.sources.slice(0,6).map(link).filter(Boolean):[];
      if(!source_articles.length)return [];
      seen.add(r.id);
      const body=r.lines.join('\n\n'),name=r.stock_name,keyword=r.keyword,meta=STOCK_TAXONOMY[r.ticker];
      const title=feature&&valid(r.title,180)?r.title.trim():name+' · '+keyword;
      const related_members=Array.isArray(r.related_members)?r.related_members.filter(m=>symbol.test(m?.ticker)&&valid(m.name_ko,80)).slice(0,5).map(m=>({ticker:m.ticker,name:m.name_ko})):[];
      return [{...(Array.isArray(r.article_related_labels)?{article_related_labels:r.article_related_labels}:{}),id:'macro:'+r.id,category:feature?(r.change_pct>0?'왜 올랐어?':'왜 하락했어?'):'종목',source:'개미지티피',provider:'개미 FM',stock_name:name,title,body,summary:body,body_only:true,article_format:'us_popular_close',keyword,headline_keyword:keyword,issues:[keyword],tickers:[r.ticker],markets:[],url:source_articles[0].url,source_articles,related_members,published_at:r.published_at,ai_analyzed_at:r.ai_analyzed_at,company_profiles:valid(r.company_intro,450)?{[r.ticker]:r.company_intro}:{},related_sectors:meta?.s?[meta.s[1]]:ETF_SECTORS[r.ticker]?[ETF_SECTORS[r.ticker]]:[],related_themes:meta?.t?.map(x=>x[1])||[]}];
    });
  }catch{return [];}
}
