/* Administrator-only one-shot snapshots of the same market chart sources used
 * by the existing broadcast widgets. Never mount live widgets or subscriptions. */
(function(){
 'use strict';
 const fontFamily='"Pretendard", "Noto Sans CJK KR", sans-serif';
 const specs=Object.freeze({
  nasdaq:{name:'나스닥선물 100',symbol:'NDX100USDT',interval:'5분봉',unit:'USDT',precision:1,candles:true,url:'https://api.bitget.com/api/v2/mix/market/candles?productType=USDT-FUTURES&symbol=NDX100USDT&granularity=5m&limit=60'},
  wti:{name:'WTI 유가',symbol:'USOIL',interval:'1분봉',unit:'USD',precision:2,url:'https://biquote.io/api/USOIL/ohlc?interval=1m&limit=60'},
  gold:{name:'국제 금',symbol:'XAUUSD',interval:'1분봉',unit:'USD/oz',precision:2,url:'https://biquote.io/api/XAUUSD/ohlc?interval=1m&limit=60'},
  dxy:{name:'달러인덱스',symbol:'DXY',interval:'1분봉',unit:'',precision:2,url:'https://biquote.io/api/DXY/ohlc?interval=1m&limit=60'}
 });
 const number=v=>v==null||v===''||typeof v==='boolean'?NaN:Number(v);
 function timeMs(v){let n=number(v);if(Number.isFinite(n))return n>0?(n<1e12?n*1000:n):NaN;return typeof v==='string'?Date.parse(v):NaN;}
 function points(id,payload,now=Date.now()){
  const spec=specs[id];
  if(!spec)return [];
  const rows=spec.candles?(payload?.code==='00000'&&Array.isArray(payload.data)?payload.data:[]):(Array.isArray(payload?.bars)?payload.bars:[]);
  const map=new Map();
  for(const raw of rows){
   const at=timeMs(spec.candles?(raw?.start??raw?.[0]):raw?.openTime);
   const close=number(spec.candles?(raw?.close??raw?.[4]):raw?.close);
   if(!Number.isFinite(at)||at>now||now-at>7*86400000||!(close>0&&Number.isFinite(close)))continue;
   let point={at,close};
   if(spec.candles){
    const open=number(raw?.open??raw?.[1]),high=number(raw?.high??raw?.[2]),low=number(raw?.low??raw?.[3]);
    if(![open,high,low].every(v=>Number.isFinite(v)&&v>0)||high<Math.max(open,close)||low>Math.min(open,close))continue;
    point={at,open,high,low,close};
   }
   map.set(at,point);
  }
  return [...map.values()].sort((a,b)=>a.at-b.at).slice(-60);
 }
 async function load(selection,fetcher=fetch,now=Date.now()){
  const ids=selection==='all'?Object.keys(specs):specs[selection]?[selection]:[];
  return Promise.all(ids.map(async id=>{
   const spec=specs[id];let rows=[];
   try{const response=await fetcher(spec.url,{cache:'no-store',signal:AbortSignal.timeout(9000)});if(response.ok)rows=points(id,await response.json(),now);}catch(_){}
   return {id,...spec,rows};
  }));
 }
 const kst=new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
 function draw(ctx,charts,W,H,tone='dark'){
  if(!Array.isArray(charts)||!charts.length)return false;
  const light=tone==='light',muted=light?'#424448':'#a9a9a8',grid=light?'#77716e':'#52545b',
   up=light?'#386b58':'#5fb89c',down=light?'#91444d':'#d8757b',line=light?'#535c68':'#8c9cab';
  const single=charts.length===1,top=H*(single?.13:.05),height=H*(single?.48:.65),h=height/charts.length,
   left=W*.055,right=W*.945,fontSize=W*(single?.04:.035);
  ctx.save();ctx.globalAlpha*=.72;
  charts.forEach((chart,i)=>{
   const rows=chart.rows||[],y=top+i*h,last=rows.at(-1);
   ctx.font='700 '+fontSize+'px '+fontFamily;
   ctx.textBaseline='middle';ctx.fillStyle=muted;ctx.textAlign='left';
   ctx.fillText(chart.name,left,y+h*.065,right-left);
   if(rows.length<2||!last){
    ctx.font='500 '+fontSize*.65+'px '+fontFamily;ctx.fillText('차트 데이터 없음',left,y+h*.22);return;
   }
   ctx.textAlign='right';ctx.fillText(last.close.toLocaleString('ko-KR',{minimumFractionDigits:chart.precision,maximumFractionDigits:chart.precision})+(chart.unit?' '+chart.unit:''),right,y+h*.065);
   ctx.font='500 '+fontSize*.62+'px '+fontFamily;ctx.fillText(chart.symbol+' · '+chart.interval+' · '+kst.format(new Date(last.at))+' KST 기준',right,y+h*.16,right-left);
   const a=y+h*.23,b=y+h*.91,low=Math.min(...rows.map(r=>chart.candles?r.low:r.close)),high=Math.max(...rows.map(r=>chart.candles?r.high:r.close)),span=high-low;
   const point=v=>span===0?(a+b)/2:b-(v-low)/span*(b-a);
   ctx.strokeStyle=grid;ctx.lineWidth=Math.max(1,W*.0012);
   for(let j=0;j<=2;j++){const yy=a+(b-a)*j/2;ctx.beginPath();ctx.moveTo(left,yy);ctx.lineTo(right,yy);ctx.stroke();}
   const dx=(right-left)/rows.length;
   if(chart.candles){
    rows.forEach((r,j)=>{const x=left+(j+.5)*dx,c=r.close>r.open?up:r.close<r.open?down:line;
     ctx.strokeStyle=ctx.fillStyle=c;ctx.lineWidth=Math.max(1,W*.0015);ctx.beginPath();ctx.moveTo(x,point(r.high));ctx.lineTo(x,point(r.low));ctx.stroke();
     const p=point(r.open),q=point(r.close);ctx.fillRect(x-dx*.26,Math.min(p,q),Math.max(1,dx*.52),Math.max(2,Math.abs(p-q)));
    });
   }else{
    ctx.strokeStyle=line;ctx.lineWidth=Math.max(2,W*.003);ctx.beginPath();
    rows.forEach((r,j)=>{const x=left+j*(right-left)/(rows.length-1),yy=point(r.close);if(j===0)ctx.moveTo(x,yy);else ctx.lineTo(x,yy);});ctx.stroke();
   }
  });
  ctx.restore();return true;
 }
 window.GaemiGTPEditorialMarketChart={specs,points,load,draw};
})();