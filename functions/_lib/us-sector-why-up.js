// Verified, evidence-backed US strong-sector analysis; never restore the old hourly rank feed.
const KEY='news/stocks/us/SECTOR_WHY_UP.json';
const DAY=86400000;
const ETFS={XLK:'정보기술',XLV:'헬스케어',XLF:'금융',XLY:'경기소비재',XLC:'커뮤니케이션',XLI:'산업재',XLP:'필수소비재',XLE:'에너지',XLU:'유틸리티',XLRE:'부동산',XLB:'소재',SOXX:'반도체',XBI:'바이오',IGV:'AI·소프트웨어',CIBR:'사이버보안',IYZ:'통신·네트워크',FDN:'인터넷',UFO:'우주',XRT:'유통',DRIV:'자동차·모빌리티',AWAY:'여행',VOLT:'전력설비'};
const clock=new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',hourCycle:'h23'});
const text=(v,max)=>typeof v==='string'&&v.trim()&&v.trim().length<=max&&!/[<>\r\n]/.test(v)?v.trim():'';
function articleLink(ref){
  try{
    const title=text(ref?.title,180),url=new URL(ref?.url);
    return title&&url.protocol==='https:'&&!url.username&&!url.password&&url.href.length<=1000?{title,url:url.href}:null;
  }catch{return null;}
}
function project(raw,now){
  if(raw?.status!=='confirmed'||raw.market!=='us'||!Object.hasOwn(ETFS,raw.sector_code)||ETFS[raw.sector_code]!==raw.sector_name||
    !Number.isInteger(raw.rank)||raw.rank<1||raw.rank>3||!Number.isFinite(raw.change_pct)||raw.change_pct<=0||!/^\d{4}-\d{2}-\d{2}$/.test(raw.session_date||''))return null;
  const at=Date.parse(raw.published_at);
  if(!Number.isFinite(at)||at>now||now-at>=DAY)return null;
  const p=Object.fromEntries(clock.formatToParts(at).map(x=>[x.type,x.value]));
  if([p.year,p.month,p.day].join('-')!==raw.session_date||Number(p.hour)<16)return null;
  const title=text(raw.title,180),keyword=text(raw.keyword,80),words=keyword.split(/\s+/).length;
  if(!title||!keyword||title===keyword||words<3||words>6||!/(?:상승|강세)$/.test(keyword)||!Array.isArray(raw.lines)||raw.lines.length!==2)return null;
  const lines=raw.lines.map(x=>text(x,450));
  if(lines.some(x=>!x))return null;
  const sources=[...new Map((Array.isArray(raw.sources)?raw.sources:[]).slice(0,6).map(articleLink).filter(Boolean).map(x=>[x.url,x])).values()];
  if(sources.length<2)return null;
  const body=lines.join('\n\n');
  return {id:'macro:us-sector-why-up-'+raw.session_date+'-'+raw.sector_code,source:'개미지티피',provider:'개미 FM',
    main_category:'업종',category:'왜 올랐어?',article_format:'us_sector_why_up',market:'us',session_date:raw.session_date,
    sector_code:raw.sector_code,sector_name:raw.sector_name,sector_rank:raw.rank,sector_change_pct:raw.change_pct,
    industries:[raw.sector_name],related_sectors:[raw.sector_name],related_themes:[],markets:['미국'],tickers:[],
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
    for(const raw of data.items.slice(-60)){const row=project(raw,now);if(row&&!seen.has(row.id))seen.set(row.id,row);}
    return [...seen.values()].sort((a,b)=>Date.parse(b.published_at)-Date.parse(a.published_at));
  }catch{return [];}
}
