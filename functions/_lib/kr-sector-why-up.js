// Verified domestic directional sector cause analysis, per current session and approved slot.
import { REGISTERED_INDUSTRY_ETFS } from './registered-industry-etfs.js';
const KEY='news/stocks/kr/SECTOR_WHY_UP.json';
const DAY=86400000;
const LEGACY_ETFS={'091160':'반도체','0105D0':'AI소프트웨어','445290':'로봇','487240':'AI전력설비','0098F0':'원자력','305720':'2차전지','091180':'자동차','0115D0':'조선','463250':'방산·우주','266420':'헬스케어','102970':'증권','091170':'은행','0008T0':'화장품','117460':'에너지화학','139220':'건설','138530':'LG그룹','266360':'콘텐츠'};
const clock=new Intl.DateTimeFormat('en-US',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',hourCycle:'h23'});
const text=(v,max)=>typeof v==='string'&&v.trim()&&v.trim().length<=max&&!/[<>\r\n]/.test(v)?v.trim():'';
function articleLink(ref){
  try{
    const title=text(ref?.title,180),url=new URL(ref?.url);
    return title&&url.protocol==='https:'&&!url.username&&!url.password&&url.href.length<=1000?{title,url:url.href}:null;
  }catch{return null;}
}
function project(raw,now){
  const current=REGISTERED_INDUSTRY_ETFS.kr;
  const expected=raw?.session_date<'2027-01-02'?(current[raw?.sector_code]===raw?.sector_name?current:LEGACY_ETFS):current;
  if(raw?.status!=='confirmed'||raw.market!=='kr'||!Object.hasOwn(expected,raw.sector_code)||expected[raw.sector_code]!==raw.sector_name||
    !Number.isInteger(raw.rank)||raw.rank<1||raw.rank>3||!Number.isFinite(raw.change_pct)||raw.change_pct===0||!/^\d{4}-\d{2}-\d{2}$/.test(raw.session_date||''))return null;
  const down=raw.change_pct<0;
  const at=Date.parse(raw.published_at);
  if(!Number.isFinite(at)||at>now||now-at>=DAY)return null;
  const p=Object.fromEntries(clock.formatToParts(at).map(x=>[x.type,x.value]));
  if([p.year,p.month,p.day].join('-')!==raw.session_date||!['10','12','14','16','18','20','close'].includes(raw.slot))return null;
  const slotHour=raw.slot==='close'?15:Number(raw.slot);
  if(Number(p.hour)!==slotHour && Number(p.hour)!==slotHour+1)return null;
  const title=text(raw.title,180),keyword=text(raw.keyword,80),words=keyword.split(/\s+/).length;
  if(!title||!keyword||title===keyword||words<3||words>6||!(down?/(?:하락|약세)$/:/(?:상승|강세)$/).test(keyword)||!Array.isArray(raw.lines)||!raw.lines.length)return null;
  const lines=raw.lines.map(x=>text(x,450));
  if(lines.some(x=>!x))return null;
  const sources=[...new Map((Array.isArray(raw.sources)?raw.sources:[]).slice(0,6).map(articleLink).filter(Boolean).map(x=>[x.url,x])).values()];
  if(sources.length<2)return null;
  const body=lines.join('\n\n');
  return {id:'macro:kr-sector-why-'+(down?'down':'up')+'-'+raw.session_date+'-'+raw.slot+'-'+raw.sector_code,source:'개미지티피',provider:'개미 FM',
    main_category:'업종',category:down?'왜 하락했어?':'왜 올랐어?',article_format:down?'kr_sector_why_down':'kr_sector_why_up',market:'kr',session_date:raw.session_date,
    sector_code:raw.sector_code,sector_name:raw.sector_name,sector_rank:raw.rank,sector_change_pct:raw.change_pct,
    industries:[raw.sector_name],related_sectors:Array.isArray(raw.related_sectors)?raw.related_sectors:[],related_themes:Array.isArray(raw.related_themes)?raw.related_themes:[],...(raw.taxonomy_version?{taxonomy_version:raw.taxonomy_version}:{}),...(Array.isArray(raw.article_related_labels)?{article_related_labels:raw.article_related_labels}:{}),markets:['한국'],tickers:[],
    title,keyword,headline_keyword:keyword,issues:[keyword],body,summary:body,body_only:true,
    published_at:new Date(at).toISOString(),ai_analyzed_at:raw.ai_analyzed_at||'',url:sources[0].url,source_articles:sources};
}
export async function readKrSectorWhyUp(env,now=Date.now()){
  try{
    const obj=await env.DATA_R2.get(KEY);
    if(!obj||obj.size>262144)return [];
    const data=await obj.json();
    if(data?.ok!==true||data.version!==1||data.publication_enabled!==true||!Array.isArray(data.items))return [];
    const seen=new Map();
    for(const raw of data.items.slice(-60)){const row=project(raw,now);if(row&&!seen.has(row.id))seen.set(row.id,row);}
    return [...seen.values()].sort((a,b)=>Date.parse(b.published_at)-Date.parse(a.published_at));
  }catch{return [];}
}
