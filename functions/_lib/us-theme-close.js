// One attributed original bulletin per confirmed US closing session.
// No new quote subscriptions, no daily history copying, no frontend scraping.
const KEY = 'news/stocks/us/GOLONG_THEME_CLOSE.json';
const DAY = 86400000;
const dateFormat = new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',hourCycle:'h23'});
const parts = ms => Object.fromEntries(dateFormat.formatToParts(ms).map(p=>[p.type,p.value]));
const clean = (v,n) => typeof v==='string' && v.trim() && v.trim().length<=n && !/[<>\r\n]/.test(v) ? v.trim() : '';
function url(v) {
  try { const u=new URL(v);return u.protocol==='https:' && !u.username && !u.password && v.length<=700?v:''; } catch { return ''; }
}
function validate(raw,now) {
  if(!raw || raw.status!=='confirmed' || !/^\d{4}-\d{2}-\d{2}$/.test(raw.session_date||''))return null;
  const at=Date.parse(raw.published_at);
  if(!Number.isFinite(at)||at>now||now-at>=DAY)return null;
  const ny=parts(at),day=[ny.year,ny.month,ny.day].join('-');
  // US session must be the actual same US calendar day and already past the earliest market close.
  if(day!==raw.session_date||Number(ny.hour)<13)return null;
  const source='https://golong.si/market/'+day+'/';
  if(raw.source_url!==source||!Array.isArray(raw.themes)||raw.themes.length!==3)return null;
  const themes=[],seen=new Set();
  for(const row of raw.themes) {
    const name=clean(row.name,35),pct=row.change_pct;
    if(!name||seen.has(name)||!Number.isFinite(pct)||Math.abs(pct)>1000||(themes.length&&pct>themes.at(-1).pct))return null;
    seen.add(name);
    const evidence=(Array.isArray(row.evidence)?row.evidence:[]).slice(0,3).map(e=>({title:clean(e?.title,180),url:url(e?.url)})).filter(e=>e.title&&e.url&&new URL(e.url).hostname!=='golong.si');
    const reason=evidence.length?clean(row.reason,250):'';
    themes.push({name,pct,reason,evidence:reason?evidence:[]});
  }
  const fmt=v=>(v>0?'+':'')+v.toFixed(2)+'%';
  const rank=themes.map((t,i)=>(i+1)+'위 '+t.name+'('+fmt(t.pct)+')').join(', ');
  const body=['미국 정규장 마감 기준 상승률 상위 테마는 '+rank+' 순이다. 골롱의 테마 구성종목 하루 수익률 중앙값 기준이다.',
    ...themes.filter(t=>t.reason).map(t=>t.reason)].join('\n\n');
  const keyword='테마 '+themes.map(t=>t.name).join('·')+(themes.every(t=>t.pct>0)?' 강세':' 등락률 상위');
  const articles=[{title:'골롱 미국장 마감 테마 순위',url:source}];
  for(const t of themes)for(const e of t.evidence)if(!articles.some(a=>a.url===e.url))articles.push(e);
  return {id:'macro:us-theme-close-'+day,source:'개미지티피',provider:'GoLong',category:'테마',article_format:'us_theme_close',
    title:body,body,summary:body,body_only:true,issues:[keyword],keyword,headline_keyword:keyword,
    related_themes:themes.map(t=>t.name),tickers:[],markets:[],url:source,source_articles:articles,published_at:new Date(at).toISOString()};
}
export async function readUsThemeClose(env,now=Date.now()) {
  try{
    const object=await env.DATA_R2.get(KEY);
    if(!object||object.size>200000)return [];
    const data=await object.json();
    if(data?.ok!==true||data.version!==1||!Array.isArray(data.items))return [];
    const rows=new Map();
    for(const raw of data.items.slice(-30)){const row=validate(raw,now);if(row&&!rows.has(row.id))rows.set(row.id,row);}
    return [...rows.values()].sort((a,b)=>Date.parse(b.published_at)-Date.parse(a.published_at));
  }catch{return [];}
}
