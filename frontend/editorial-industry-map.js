/* Recording-only crop of the current approved US industry roster, using
 * the existing heatmap endpoint. The live sidebar stays untouched. */
(function(){
 'use strict';
 const fontFamily='"Pretendard", "Noto Sans CJK KR", sans-serif';
 const endpoint='/market/us-industries?include_stocks=1&view=heatmap';
 // Mirror the existing broadcast map's approved roster (including its four
 // hidden broadcast-only tiles). Do not synthesize missing quote/cap values.
 const groups=Object.freeze({
  information_technology:{name:'정보기술',sources:['software','it_hardware','semiconductors'],symbols:['ANT','AAPL','MSFT','PANW','ORCL','CSCO','PLTR']},
  theme_semiconductors:{name:'반도체',sources:['semiconductors'],symbols:['NVDA','MU','SNDK','AMD','AVGO','INTC','TSM','MRVL','ASML','LRCX','AMAT','SKHY']},
  communication_services:{name:'커뮤니케이션',sources:['communication','internet_platforms'],symbols:['SPCX','META','GOOGL']},
  consumer_discretionary:{name:'경기소비',sources:['consumer_discretionary'],symbols:['TSLA','AMZN','HD','BKNG']},
  finance:{name:'금융',sources:['finance'],symbols:['JPM','V','BRKB','MA']},
  consumer_staples:{name:'필수소비',sources:['consumer_staples'],symbols:['WMT','COST','KO','PEP']},
  energy:{name:'에너지',sources:['energy'],symbols:['GEV','XOM','CVX']},
  healthcare:{name:'헬스케어',sources:['healthcare','biotech'],symbols:['LLY','GILD','MRNA','UNH']},
  industrials:{name:'산업재',sources:['industrials'],symbols:['BE','UBER','CAT','VRT']},
  theme_bitcoin:{name:'비트코인',sources:['bitcoin_related'],symbols:['MSTR','COIN','HOOD']}
 });
 const etfs={information_technology:'XLK',theme_semiconductors:'SOXX',communication_services:'XLC',consumer_discretionary:'XLY',theme_bitcoin:'IBIT',industrials:'XLI',energy:'XLE',finance:'XLF',healthcare:'XLV',consumer_staples:'XLP'};
 const ticker=v=>String(v||'').trim().toUpperCase().replace(/\.(?:O|N|K)$/,'').replace(/^US:/,'').replace(/^GOOG$/,'GOOGL');
 function select(data,ids,now=Date.now(),shortName=()=>null){
  if(data?.ok!==true||!Array.isArray(data.items))return [];
  const rates=new Map();
  for(const q of [...(Array.isArray(data.etf_quotes)?data.etf_quotes:[]),...(Array.isArray(data.proxy_etf_quotes)?data.proxy_etf_quotes:[])]){
   const symbol=ticker(q?.symbol),at=q?.received_at_ms;
   const expired=q?.market_session==='after_hours_close'&&!(Number.isFinite(q.close_display_until_ms)&&now<q.close_display_until_ms);
   if(!Number.isFinite(q?.change_pct)||!Number.isFinite(at)||at>now+5000||now-at>72*3600000||q.stale===true||expired)continue;
   if(!rates.has(symbol)||rates.get(symbol).at<=at)rates.set(symbol,{rate:q.change_pct,at});
  }
  const header=data.sector_etf_header,headerRows=header?.mode==='close'?header.items:[];
  for(const q of Array.isArray(headerRows)?headerRows:[]){
   // Only the exact completed session may supply closed-session header rates.
   if(q?.session_date===header.session_date&&Number.isFinite(q.change_pct))rates.set(ticker(q.symbol),{rate:q.change_pct,at:now});
  }
  const byKey=new Map(data.items.filter(r=>r&&typeof r.key==='string').map(r=>[r.key,r]));
  return [...new Set(ids)].slice(0,2).filter(id=>groups[id]).map(id=>{
   const g=groups[id],bySymbol=new Map();
   for(const key of g.sources){
    const row=byKey.get(key);
    for(const s of [...(Array.isArray(row?.stocks)?row.stocks:[]),...(Array.isArray(row?.featured_stocks)?row.featured_stocks:[])]){
     const symbol=ticker(s?.symbol),value=s?.market_cap_usd;
     if(!g.symbols.includes(symbol)||!(Number.isFinite(value)&&value>0)||!String(s.name||'').trim())continue;
     if(bySymbol.has(symbol)&&bySymbol.get(symbol).value>=value)continue;
     const expired=s.market_session==='after_hours_close'&&!(Number.isFinite(s.close_display_until_ms)&&now<s.close_display_until_ms);
     const rate=Number.isFinite(s.change_pct)&&s.stale!==true&&!expired&&!s.hideChange?s.change_pct:null;
     bySymbol.set(symbol,{symbol,name:shortName(symbol)||String(s.name),value,rate});
    }
   }
   const stocks=[...bySymbol.values()].sort((a,b)=>b.value-a.value);
   return {id,name:g.name,rate:rates.get(etfs[id])?.rate??null,stocks,missing:g.symbols.length-stocks.length};
  });
 }
 async function load(fetcher=fetch){
  const response=await fetcher(endpoint,{cache:'default',signal:AbortSignal.timeout(20000)});
  if(!response.ok)throw Error('industry_snapshot_unavailable');
  return response.json();
 }
 function boxes(items,x,y,w,h){
  // Same squarified, market-cap weighted pack used by the existing industry map.
  const total=items.reduce((n,s)=>n+s.value,0);
  if(!(total>0&&w>0&&h>0))return [];
  let rest=items.map(item=>({item,area:item.value*w*h/total})),out=[];
  while(rest.length){
   const side=Math.min(w,h);
   const worst=row=>{const sum=row.reduce((a,n)=>a+n.area,0);return Math.max(side*side*Math.max(...row.map(n=>n.area))/(sum*sum),sum*sum/(side*side*Math.min(...row.map(n=>n.area))));};
   const row=[rest[0]];let next=1;
   while(next<rest.length&&worst([...row,rest[next]])<=worst(row))row.push(rest[next++]);
   const sum=row.reduce((a,n)=>a+n.area,0);
   if(w>=h){const cw=sum/h;let cy=y;row.forEach(n=>{const nh=n.area/cw;out.push({item:n.item,x,y:cy,w:cw,h:nh});cy+=nh;});x+=cw;w-=cw;}
   else{const rh=sum/w;let cx=x;row.forEach(n=>{const nw=n.area/rh;out.push({item:n.item,x:cx,y,w:nw,h:rh});cx+=nw;});y+=rh;h-=rh;}
   rest=rest.slice(next);
  }
  return out;
 }
 function color(rate){
  if(!Number.isFinite(rate)||Math.abs(rate)<.005)return '#202228';
  if(rate>0)return rate>=3?'#6e8e65':rate>=1?'#567556':'#35473d';
  return rate<=-3?'#9a555c':rate<=-1?'#814951':'#4c383e';
 }
 function draw(ctx,rows,W,H,asOf){
  if(!rows?.length)return false;
  const x=W*.025,w=W*.95,top=H*.05,height=H*.72,block=height/rows.length,gap=Math.max(3,W*.007),head=W*.072;
  ctx.save();ctx.globalAlpha*=.72;ctx.textBaseline='middle';
  rows.forEach((row,i)=>{
   const y=top+block*i;
   ctx.fillStyle=Number.isFinite(row.rate)?color(row.rate):'#292b30';ctx.fillRect(x,y,w,head);
   ctx.fillStyle='#bcbab8';ctx.font='700 '+W*.043+'px '+fontFamily;ctx.textAlign='left';ctx.fillText(row.name+(Number.isFinite(row.rate)?' '+(row.rate>0?'+':'')+row.rate.toFixed(2)+'%':''),x+gap*2,y+head/2,w*.76);
   if(row.missing){ctx.textAlign='right';ctx.font='500 '+W*.025+'px '+fontFamily;ctx.fillText('미확인 '+row.missing+'종목',x+w-gap,y+head/2);}
   const cells=boxes(row.stocks,x,y+head+gap,w,block-head-gap*3);
   if(!cells.length){ctx.textAlign='center';ctx.fillText('확정 데이터 없음',W/2,y+block/2);return;}
   for(const cell of cells){
    const s=cell.item,bw=cell.w-gap,bh=cell.h-gap;
    if(bw<=0||bh<=0)continue;
    ctx.fillStyle=color(s.rate);ctx.fillRect(cell.x,cell.y,bw,bh);
    const change=Number.isFinite(s.rate)?(s.rate>0?'+':'')+s.rate.toFixed(2)+'%':'—';
    let px=Math.min(W*.058,bh*.40);
    ctx.font='700 '+px+'px '+fontFamily;
    while(px>W*.016&&Math.max(ctx.measureText(s.name).width,ctx.measureText(change).width)>bw-gap*2){px-=1;ctx.font='700 '+px+'px '+fontFamily;}
    if(px<W*.024||bh<px*2.4||ctx.measureText(s.name).width>bw-gap*2)continue;
    ctx.fillStyle='#c8c5c0';ctx.textAlign='center';ctx.fillText(s.name,cell.x+bw/2,cell.y+bh*.39,bw-gap*2);
    ctx.font='600 '+px*.8+'px '+fontFamily;ctx.fillText(change,cell.x+bw/2,cell.y+bh*.69,bw-gap*2);
   }
  });
  if(Number.isFinite(asOf)){const stamp=new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date(asOf));ctx.font='500 '+W*.022+'px '+fontFamily;ctx.fillStyle='#aaa7a4';ctx.textAlign='right';ctx.fillText('업종맵 조회 '+stamp+' KST',x+w,top+height);}
  ctx.restore();return true;
 }
 window.GaemiGTPEditorialIndustryMap={groups,select,load,boxes,color,draw};
})();