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
  if(raw.source_url!==source||!Array.isArray(raw.themes)||raw.themes.length!==1)return null;
  const row=raw.themes[0],name=clean(row?.name,35),pct=row?.change_pct;
  if(!name||!Number.isFinite(pct)||Math.abs(pct)>1000)return null;
  const evidence=(Array.isArray(row.evidence)?row.evidence:[]).slice(0,4).map(e=>({title:clean(e?.title,180),url:url(e?.url)})).filter(e=>e.title&&e.url&&new URL(e.url).hostname!=='golong.si');
  const reason=evidence.length?clean(row.reason,1800):'';
  // The cause phrase is separately researched; use it only with supported reason and evidence.
  // Store the Korean phrase ending in 에/으로/로/따라, but never a duplicated theme or direction.
  let cause=reason?clean(row.cause_keyword,48):'';
  if(cause&&(!/(?:에|으로|로|따라)$/u.test(cause)||/테마|강세|약세|[%,;·]/u.test(cause)))cause='';
  const number=v=>Math.abs(v).toFixed(2).replace(/0+$/,'').replace(/\.$/,'')+'%';
  const move=pct>0?number(pct)+' 상승하며 테마 상승률 1위를 기록했다.':pct<0?number(pct)+' 하락했으나 테마 등락률 1위를 기록했다.':'보합으로 테마 등락률 1위를 기록했다.';
  const memberRows=[],seen=new Set();
  for(const m of (Array.isArray(row.members)?row.members:[]).slice(0,3)) {
    const n=clean(m?.name,50),p=m?.change_pct,u=url(m?.source_url);
    if(!n||seen.has(n)||!Number.isFinite(p)||Math.abs(p)>1000||!u)continue;
    seen.add(n);memberRows.push({name:n,pct:p,url:u});
  }
  const endsWithBatchim=n=>/[가-힣]$/.test(n)&&(n.charCodeAt(n.length-1)-44032)%28!==0;
  const topic=n=>n+(endsWithBatchim(n)?'은':'는');
  const joinNames=ns=>ns.length<2?ns[0]:ns.slice(0,-1).join(', ')+(endsWithBatchim(ns.at(-2))?'과 ':'와 ')+ns.at(-1);
  const memberText=!memberRows.length?'':memberRows.every(m=>m.pct>0)||memberRows.every(m=>m.pct<0)
    ? '대표 종목인 '+topic(joinNames(memberRows.map(m=>m.name)))+(memberRows.length>1?' 각각 ':' ')+memberRows.map(m=>number(m.pct)).join(', ')+(memberRows[0].pct>0?' 상승했다.':' 하락했다.')
    : memberRows.map(m=>topic(m.name)+' '+(m.pct===0?'보합으로 마감했다.':number(m.pct)+(m.pct>0?' 상승했다.':' 하락했다.'))).join(' ');
  const body=['미국 증시에서 '+name+' 테마가 '+move,reason,memberText].filter(Boolean).join('\n\n');
  const keyword=name+' 테마 '+(pct>0?(cause?cause+' ':'')+'강세':'등락률 1위');
  const articles=[{title:'골롱 미국장 마감 테마 순위',url:source}];
  for(const e of reason?evidence:[])if(!articles.some(a=>a.url===e.url))articles.push(e);
  for(const m of memberRows)if(!articles.some(a=>a.url===m.url))articles.push({title:m.name+' 마감 등락률',url:m.url});
  return {id:'macro:us-theme-close-'+day,source:'개미지티피',provider:'GoLong',category:'테마',article_format:'us_theme_close',
    title:body,body,summary:body,body_only:true,issues:[keyword],keyword,headline_keyword:keyword,
    related_themes:[name],tickers:[],markets:[],url:source,source_articles:articles,published_at:new Date(at).toISOString(),
    ...(reason&&pct!==0?{theme_movement:pct>0?'up':'down'}:{})};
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
