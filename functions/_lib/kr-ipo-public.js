// Independent verified KRX listing registry; never change the economic calendar worker or its AI quotas.
const KEY = 'news/stocks/kr/IPO_CALENDAR.json';
const DAY = 86400000;
const TICKER = /^[0-9][A-Z0-9]{5}$/;
const DATE = /^\d{4}-\d{2}-\d{2}$/;
const clean = (s,n) => typeof s === 'string' && s.trim() && s.trim().length <= n && !/[<>\r\n]/.test(s) ? s.trim() : '';
function approvedSource(value) {
  try {
    const u = new URL(value);
    return u.protocol === 'https:' && (
      u.hostname === 'kind.krx.co.kr' || u.hostname === 'www.krx.co.kr' || u.hostname === 'global.krx.co.kr' ||
      u.hostname === 'www.kif.re.kr' && u.pathname === '/KIF/Publication/OthersDetail.aspx'
    ) && value.length <= 700 ? value : '';
  } catch { return ''; }
}
function asDay(ms) { return new Date(ms + 9*3600000).toISOString().slice(0,10); }
function validate(row, now) {
  if (!row || row.status !== 'confirmed' || typeof row.ticker !== 'string' || !TICKER.test(row.ticker) || typeof row.listing_date !== 'string' || !DATE.test(row.listing_date) ||
      !['코스피','코스닥'].includes(row.market)) return null;
  const name=clean(row.name,60),intro=clean(row.intro,180),source=approvedSource(row.source_url);
  const at=Date.parse(row.listing_date+'T09:00:00+09:00'), verified=Date.parse(row.verified_at);
  if (!name || !intro || !source || !Number.isFinite(at) || asDay(at)!==row.listing_date ||
      !Number.isFinite(verified) || verified>now || Math.abs(at-now)>45*DAY) return null;
  // The 07:10 daily schedule bulletin; a same-day late addition uses its real registration time.
  const opens=Date.parse(row.listing_date+'T07:10:00+09:00');
  const publish=Math.max(opens,verified);
  const price=Number.isSafeInteger(row.offer_price) && row.offer_price>0 && row.offer_price<=100000000 ? row.offer_price : null;
  return {ticker:row.ticker,name,intro,source,market:row.market,date:row.listing_date,at,publish,price,
    tradeStarted:row.trade_started===true, id:'kr-ipo-'+row.ticker+'-'+row.listing_date};
}
async function read(env, now) {
  try {
    const object=await env.DATA_R2.get(KEY);
    if (!object || object.size>200000) return [];
    const data=await object.json();
    if (data?.ok!==true || data.version!==1 || !Array.isArray(data.items)) return [];
    const unique=new Map();
    for(const row of data.items.slice(-150)) {
      const item=validate(row,now);
      if(item && !unique.has(item.id)) unique.set(item.id,item);
    }
    return [...unique.values()].sort((a,b)=>a.at-b.at||a.ticker.localeCompare(b.ticker));
  } catch { return []; }
}
export async function readKrIpoSchedule(env, now=Date.now()) {
  return (await read(env,now)).map(r=>({id:r.id,kind:'kr_ipo',time:new Date(r.at).toISOString(),
    title:r.name+' 신규 상장',detail:r.market+(r.price?' · 공모가 '+r.price.toLocaleString('ko-KR')+'원':''),
    source:'한국거래소'}));
}
const topic = name => {
  const c=name.charCodeAt(name.length-1);
  return c>=0xac00&&c<=0xd7a3&&(c-0xac00)%28!==0?'은':'는';
};
export async function readKrIpoNews(env, now=Date.now()) {
  return (await read(env,now)).filter(r=>asDay(r.at)===asDay(r.publish) && asDay(r.at)===asDay(now) && r.publish<=now && now-r.publish<DAY)
    .map(r=>{
      let first=r.name+topic(r.name)+' 오늘 '+(r.publish<r.at?'오전 9시 '+r.market+'에 신규 상장할 예정이다.':
        r.tradeStarted?r.market+'에 신규 상장했다.':r.market+' 신규 상장일을 맞았다.');
      if(r.price) first=r.name+topic(r.name)+' 오늘 '+(r.publish<r.at?'오전 9시 '+r.market+'에 신규 상장할 예정이며':
        r.tradeStarted?r.market+'에 신규 상장했으며':r.market+' 신규 상장 예정으로,')+' 공모가는 '+r.price.toLocaleString('ko-KR')+'원이다.';
      const second=r.name+topic(r.name)+' '+r.intro.replace(/[.!?]+$/,'')+'.';
      const body=first+'\n\n'+second;
      const keyword=r.publish<r.at?'신규 상장 예정':'신규 상장';
      return {id:'macro:'+r.id,source:'개미지티피',provider:'한국거래소',category:'일정',article_format:'kr_ipo',
        title:body,body,summary:body,body_only:true,stock_name:r.name,tickers:[r.ticker],company_profiles:{[r.ticker]:r.intro},
        issues:[keyword],keyword,headline_keyword:keyword,markets:[],url:r.source,published_at:new Date(r.publish).toISOString()};
    }).sort((a,b)=>Date.parse(b.published_at)-Date.parse(a.published_at));
}
