// Verified, evidence-backed US directional sector analysis; never restore the old hourly rank feed.
import { REGISTERED_INDUSTRY_ETFS } from './registered-industry-etfs.js';
const KEY='news/stocks/us/SECTOR_WHY_UP.json';
const DAY=86400000;
const LEGACY_ETFS={XLK:'정보기술',XLV:'헬스케어',XLF:'금융',XLY:'경기소비재',XLC:'커뮤니케이션',XLI:'산업재',XLP:'필수소비재',XLE:'에너지',XLU:'유틸리티',XLRE:'부동산',XLB:'소재',SOXX:'반도체',XBI:'바이오',IGV:'AI·소프트웨어',CIBR:'사이버보안',IYZ:'통신·네트워크',FDN:'인터넷',UFO:'우주',XRT:'유통',DRIV:'자동차·모빌리티',AWAY:'여행',VOLT:'전력설비'};
const clock=new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
const EARLY_CLOSE=new Set(['2026-11-27','2026-12-24','2027-11-26','2028-07-03','2028-11-24']);
function local(at){
  const p=Object.fromEntries(clock.formatToParts(at).map(x=>[x.type,x.value]));
  return {date:[p.year,p.month,p.day].join('-'),minute:Number(p.hour)*60+Number(p.minute)};
}
function validTiming(raw,at){
  const published=local(at),day=raw.session_date,close=(EARLY_CLOSE.has(day)?13:16)*60;
  if(published.date!==day)return false;
  // Retain verified historical close-only rows, without trusting intraday
  // rows that predate the new ranked observation metadata.
  if(raw.slot===undefined)return published.minute>=close;
  if(!['10','12','14','close'].includes(raw.slot))return false;
  const start=raw.slot==='close'?close+15:Number(raw.slot)*60;
  if(raw.slot!=='close'&&start>=close)return false;
  const ref=Date.parse(raw.rank_as_of);
  if(!Number.isFinite(ref)||ref>at||(raw.slot!=='close'&&at-ref>25*60000))return false;
  const ranked=local(ref);
  if(ranked.date!==day||published.minute<start||published.minute>start+(raw.slot==='close'?35:25))return false;
  if(raw.slot==='close')return raw.rank_mode==='close'&&ranked.minute>=close&&ranked.minute<=start+20;
  return raw.rank_mode==='live'&&ranked.minute>=start-5&&ranked.minute<=start+10&&ranked.minute<close;
}
const text=(v,max)=>typeof v==='string'&&v.trim()&&v.trim().length<=max&&!/[<>\r\n]/.test(v)?v.trim():'';
function articleLink(ref){
  try{
    const title=text(ref?.title,180),url=new URL(ref?.url);
    return title&&url.protocol==='https:'&&!url.username&&!url.password&&url.href.length<=1000?{title,url:url.href}:null;
  }catch{return null;}
}
function project(raw,now){
  const current=REGISTERED_INDUSTRY_ETFS.us;
  const expected=raw?.session_date<'2027-01-02'?(current[raw?.sector_code]===raw?.sector_name?current:LEGACY_ETFS):current;
  if(raw?.status!=='confirmed'||raw.market!=='us'||!Object.hasOwn(expected,raw.sector_code)||expected[raw.sector_code]!==raw.sector_name||
    !Number.isInteger(raw.rank)||raw.rank<1||raw.rank>3||!Number.isFinite(raw.change_pct)||raw.change_pct===0||!/^\d{4}-\d{2}-\d{2}$/.test(raw.session_date||''))return null;
  const down=raw.change_pct<0;
  const at=Date.parse(raw.published_at);
  if(!Number.isFinite(at)||at>now||now-at>=DAY)return null;
  if(!validTiming(raw,at))return null;
  const title=text(raw.title,180),keyword=text(raw.keyword,80),words=keyword.split(/\s+/).length;
  if(!title||!keyword||title===keyword||words<3||words>6||!(down?/(?:하락|약세)$/:/(?:상승|강세)$/).test(keyword)||!Array.isArray(raw.lines)||!raw.lines.length)return null;
  const lines=raw.lines.map(x=>text(x,450));
  if(lines.some(x=>!x))return null;
  const sources=[...new Map((Array.isArray(raw.sources)?raw.sources:[]).slice(0,6).map(articleLink).filter(Boolean).map(x=>[x.url,x])).values()];
  if(sources.length<2)return null;
  const body=lines.join('\n\n');
  return {id:'macro:us-sector-why-'+(down?'down':'up')+'-'+raw.session_date+'-'+(raw.slot?raw.slot+'-':'')+raw.sector_code,source:'개미지티피',provider:'개미 FM',
    main_category:'업종',category:down?'왜 하락했어?':'왜 올랐어?',article_format:down?'us_sector_why_down':'us_sector_why_up',market:'us',session_date:raw.session_date,...(raw.slot?{slot:raw.slot,rank_as_of:raw.rank_as_of}:{}),
    sector_code:raw.sector_code,sector_name:raw.sector_name,sector_rank:raw.rank,sector_change_pct:raw.change_pct,
    industries:[raw.sector_name],related_sectors:Array.isArray(raw.related_sectors)?raw.related_sectors:[],related_themes:Array.isArray(raw.related_themes)?raw.related_themes:[],...(raw.taxonomy_version?{taxonomy_version:raw.taxonomy_version}:{}),...(Array.isArray(raw.article_related_labels)?{article_related_labels:raw.article_related_labels}:{}),markets:['미국'],tickers:[],
    title,keyword,headline_keyword:keyword,issues:[keyword],body,summary:body,body_only:true,
    published_at:new Date(at).toISOString(),ai_analyzed_at:raw.ai_analyzed_at||'',url:sources[0].url,source_articles:sources};
}
export async function readUsSectorWhyUp(env,now=Date.now()){
  try{
    const obj=await env.DATA_R2.get(KEY);
    if(!obj||obj.size>262144)return [];
    const data=await obj.json();
    if(data?.ok!==true||data.version!==1||data.publication_enabled!==true||!Array.isArray(data.items))return [];
    const seen=new Map();
    const reasons=new Set();
    for(const raw of data.items.slice(-60)){
      const row=project(raw,now);if(!row)continue;
      const reason=row.session_date+'|'+row.sector_code+'|'+row.keyword.replace(/[^0-9A-Za-z가-힣]/g,'');
      if(!seen.has(row.id)&&!reasons.has(reason)){seen.set(row.id,row);reasons.add(reason);}
    }
    return [...seen.values()].sort((a,b)=>Date.parse(b.published_at)-Date.parse(a.published_at));
  }catch{return [];}
}
