(() => {
'use strict';
const SIZES = {'1080':1920,'1920':1080};
let mounted=null, selected=null, play=null;
const FORMATS=['video/mp4;codecs=avc1.420034,mp4a.40.2','video/mp4;codecs=avc1,mp4a.40.2','video/mp4','video/webm;codecs=vp8,opus','video/webm'];
function createRecording(canvas){
 const mime=typeof MediaRecorder==='function'&&FORMATS.find(f=>MediaRecorder.isTypeSupported(f)), AudioCtor=window.AudioContext||window.webkitAudioContext;
 if(!mime||!AudioCtor||typeof canvas.captureStream!=='function')throw Error('record_unsupported');
 const context=new AudioCtor(),resumed=context.resume();resumed.catch(()=>{});
 let recorder=null,stream=null,closed=false,started=false,chunks=[],resolveResult,rejectResult;
 const result=new Promise((resolve,reject)=>{resolveResult=resolve;rejectResult=reject;});result.catch(()=>{});
 function cleanup(){if(closed)return;closed=true;stream?.getTracks().forEach(t=>t.stop());context.close().catch(()=>{});}
 async function prepare(audio){
  await resumed;if(closed)throw Error('record_cancelled');
  const dest=context.createMediaStreamDestination(),source=context.createMediaElementSource(audio);
  source.connect(dest);source.connect(context.destination);
  stream=new MediaStream([...canvas.captureStream(30).getVideoTracks(),...dest.stream.getAudioTracks()]);
  recorder=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:3500000,audioBitsPerSecond:128000});
  recorder.ondataavailable=e=>{if(e.data?.size)chunks.push(e.data);};
  recorder.onstop=()=>{const type=recorder.mimeType||mime,blob=new Blob(chunks,{type});cleanup();resolveResult(blob.size?{blob,type}:null);};
  recorder.onerror=e=>{cleanup();rejectResult(e.error||Error('record_failed'));};
  await new Promise((resolve,reject)=>{
   const timeout=setTimeout(()=>reject(Error('record_start_timeout')),3000);
   recorder.addEventListener('start',()=>{started=true;clearTimeout(timeout);resolve();},{once:true});
   recorder.addEventListener('error',e=>{clearTimeout(timeout);reject(e.error||Error('record_failed'));},{once:true});
   recorder.start(250);
  });
  if(closed)throw Error('record_cancelled');
 }
 function finish(save){
  if(!recorder||recorder.state==='inactive'){cleanup();if(!recorder||!started)resolveResult(null);}
  else try{recorder.stop();}catch(e){cleanup();rejectResult(e);}
  return result.then(file=>save?file:null);
 }
 return {prepare,finish,mime};
}
// Recording-only snapshots. Read existing widget endpoints once per selection;
// the original broadcast widgets and their polling are untouched.
function backgroundPath(kind,market) {
 if(kind==='popular')return market==='kr'?'/broadcast-data/popular/kr':'';
 if(kind==='sector')return '/market/us-industries?view='+market+'-etf-ranks';
 if(kind==='schedule')return '/news/calendar/us';
 if(kind==='market')return '/news/ai/us/market?include=kr';
 return '';
}
function normalizeBackground(kind,market,data,now=Date.now(),schedulePeriod='week'){
 if(data?.ok!==true||!Array.isArray(data.items))return null;
 if(kind==='popular'){
  if(market==='us'){
   if(data.market!=='us'||!['latest_news','company_news'].includes(data.mode))return null;
   const rows=data.items.filter(r=>typeof r.id==='string'&&typeof r.name==='string'&&typeof r.keyword==='string');
   return {kind,market,asOf:data.as_of,stale:false,rows};
  }
  const rows=data.items.filter(r=>Number.isInteger(r.rank)&&r.rank>=1&&r.rank<=20&&typeof r.name==='string'&&(r.change_pct===null||Number.isFinite(r.change_pct))).sort((a,b)=>a.rank-b.rank);
  if(rows.length!==20||rows.some((r,i)=>r.rank!==i+1)||!Number.isFinite(Date.parse(data.rank_as_of)))return null;
  return {kind,market,asOf:data.rank_as_of,stale:data.stale===true,rows};
 }
 if(kind==='sector'){
  const valid=r=>Number.isInteger(r.rank)&&typeof r.name==='string'&&Number.isFinite(r.change_pct)&&Array.isArray(r.stocks)&&r.stocks.every(s=>typeof s.name==='string'&&Number.isFinite(s.change_pct));
  const rows=[...data.items.slice(0,3).filter(r=>valid(r)&&r.change_pct>0),...(Array.isArray(data.weak_items)?data.weak_items.slice(0,3).filter(r=>valid(r)&&r.change_pct<0):[])];
  if(data.market!==market||!Number.isFinite(Date.parse(data.as_of)))return null;
  return {kind,market,asOf:data.as_of,stale:data.stale===true,rows};
 }
 if(kind==='schedule'){
  const hour=3600000,day=24*hour,kst=new Date(now+9*hour),today=Date.UTC(kst.getUTCFullYear(),kst.getUTCMonth(),kst.getUTCDate())-9*hour,monday=today-((kst.getUTCDay()+6)%7)*day+7*day;
  const [from,to]=schedulePeriod==='today'?[today,today+day]:schedulePeriod==='month'?[Date.UTC(kst.getUTCFullYear(),kst.getUTCMonth(),1)-9*hour,Date.UTC(kst.getUTCFullYear(),kst.getUTCMonth()+1,1)-9*hour]:schedulePeriod==='all'?[today,Infinity]:[monday,monday+7*day];
  const rows=data.items.filter(r=>typeof r.title==='string'&&Number.isFinite(Date.parse(r.time))&&Date.parse(r.time)>=from&&Date.parse(r.time)<to).sort((a,b)=>Date.parse(a.time)-Date.parse(b.time));
  return {kind,market,asOf:new Date(now).toISOString(),schedulePeriod,rows};
 }
 if(kind==='market'){
  const kr=new Set(['kospi','kosdaq','kospi200']),unique=new Set(),rows=data.items.filter(r=>r.status==='ok'&&typeof r.name==='string'&&Number.isFinite(r.change_pct)&&Number.isFinite(Date.parse(r.generated_at))&&(market==='kr'?kr.has(r.asset):!kr.has(r.asset))).sort((a,b)=>Date.parse(b.generated_at)-Date.parse(a.generated_at)).filter(r=>!unique.has(r.asset)&&unique.add(r.asset));
  return {kind,market,asOf:rows[0]?.generated_at,rows};
 }
 return null;
}
const portraitCaptionLayout=new WeakMap();
function bgFrameState(bg,elapsed){
 const frames=bg?.frames||[],topics=bg?.kind==='topics',rolling=bg?.kind==='popular'||bg?.kind==='sector'||topics;
 const motion=frames[0]?.geometry?.taxonomy?.motion||frames[0]?.geometry?.motion;
 const period=bg?.kind==='schedule'?24000:motion?.periodMs||(topics?7600:10000),swap=motion?.switchOffsetMs||(topics?500:780);
 const cycle=Math.floor(Math.max(0,elapsed)/period),offset=Math.max(0,elapsed)%period;
 const out=rolling&&frames.length>1&&cycle>0&&offset<swap;
 const incoming=rolling&&(topics||frames.length>1&&cycle>0)&&!out;
 const index=(Math.max(0,cycle-(out?1:0)))%Math.max(1,frames.length);
 const page=frames[index],age=out?period:Math.max(0,offset-(cycle&&rolling&&frames.length>1?swap:0));
 const detail=bg?.kind==='popular'&&age>=4000?'news':'taxonomy';
 return {page,image:page?.[detail],detail,out,incoming,offset,age,cycle,period,swap,rolling,topics,motion};
}
function bgEase(t,x1,y1,x2,y2){
 t=Math.max(0,Math.min(1,t));let lo=0,hi=1;
 for(let i=0;i<14;i++){const u=(lo+hi)/2,v=1-u;if(3*v*v*u*x1+3*v*u*u*x2+u*u*u<t)lo=u;else hi=u;}
 const u=(lo+hi)/2,v=1-u;return 3*v*v*u*y1+3*v*u*u*y2+u*u*u;
}
function bgMotionEase(t,name){
 const m=String(name||'').match(/^cubic-bezier\(([^)]+)\)$/);const values=m?m[1].split(',').map(Number):name==='ease-in'?[.42,0,1,1]:[.42,0,.58,1];
 return bgEase(t,...values);
}
function widgetLeft(W,offset=0){return W*Math.max(-20,Math.min(20,Number(offset)||0))/100;}
function widgetTop(H,offset=0){return H*(.03+Math.max(-20,Math.min(20,Number(offset)||0))/100);}
function drawWidgetBackground(ctx,bg,W,H,elapsed,hideChrome=false){
 const state=bgFrameState(bg,elapsed),{page,image}=state;if(!image?.width||!image?.height)return false;
 const g=page.geometry?.[state.detail]||page.geometry,ratio=W/image.width,top=widgetTop(H,bg.positionY);
 // Keep the original interactive header in the editor, but not in playback
 // or captured video. Preserve the original rows, placement and animation.
 if(hideChrome&&g){
  if(bg.folded)return true;
  const chrome=[g.header,g.controls?.scheduleTabsBar,...(g.controls?.scheduleTabs||[]).map(t=>t.rect)].filter(r=>r?.height>0);
  if(chrome.length){
   const bottom=Math.max(...chrome.map(r=>r.y+r.height));
   const y=Math.min(H,Math.max(0,top+bottom*ratio));
   ctx.save();
   try{ctx.beginPath();ctx.rect(0,y,W,H-y);ctx.clip();return drawWidgetBackground(ctx,bg,W,H,elapsed,false);}
   finally{ctx.restore();}
  }
 }
 if(bg.folded&&g?.header){
  const folded=page.foldedHeader||page.folded;
  if(folded?.width)ctx.drawImage(folded,0,top,W,folded.height*W/folded.width);
  else{const bottom=Math.min(image.height,g.header.y+g.header.height);ctx.drawImage(image,0,0,image.width,bottom,0,top,W,bottom*ratio);const icon=g.controls?.foldIcon;if(icon?.width&&icon.height){ctx.save();ctx.translate(icon.x*ratio,top+(icon.y+icon.height)*ratio);ctx.scale(1,-1);ctx.drawImage(image,icon.x,icon.y,icon.width,icon.height,0,0,icon.width*ratio,icon.height*ratio);ctx.restore();}}
  return true;
 }
 // Calendar keeps the genuine header and tabs anchored. Scroll just the list
 // if its expanded original height exceeds the portrait canvas.
 if(bg.kind==='schedule'&&g?.controls?.scheduleTabs?.length){
  const cut=Math.min(image.height,Math.max(...g.controls.scheduleTabs.map(t=>t.rect.y+t.rect.height))+8*(g.captureScale||2));
  const bodyHeight=Math.max(0,(H-top)/ratio-cut),overflow=Math.max(0,image.height-cut-bodyHeight);
  if(overflow>0&&bodyHeight>0){const t=Math.max(0,Math.min(1,(state.offset-1200)/(state.period-2400))),shift=overflow*t*t*(3-2*t);
   ctx.drawImage(image,0,0,image.width,cut,0,top,W,cut*ratio);
   ctx.drawImage(image,0,cut+shift,image.width,bodyHeight,0,top+cut*ratio,W,bodyHeight*ratio);return true;}
 }
 const nodes=g?.nodes||[],body=g?.body,base=page.base?.[state.detail]||page.base;
 if(!state.rolling||!nodes.length||!body||!base?.width){ctx.drawImage(image,0,top,W,image.height*ratio);return true;}
 const isTopics=state.topics,m=g.motion||state.motion||{},animating=state.out||state.incoming&&state.age<(isTopics?(m.nounIn?.durationMs||650):(m.in?.durationMs||850)+Math.max(0,nodes.length-1)*(m.in?.delayStepMs||115));
 if(!animating&&!isTopics){ctx.drawImage(image,0,top,W,image.height*ratio);return true;}
 ctx.drawImage(base,0,top,W,base.height*ratio);
 const piece=(rect,dx,dy,alpha,clip)=>{if(!rect?.width||!rect.height||alpha<=.001)return;ctx.save();ctx.beginPath();ctx.rect(clip.x*ratio,top+clip.y*ratio,clip.width*ratio,clip.height*ratio);ctx.clip();ctx.globalAlpha*=alpha;ctx.drawImage(image,rect.x,rect.y,rect.width,rect.height,(rect.x+dx)*ratio,top+(rect.y+dy)*ratio,rect.width*ratio,rect.height*ratio);ctx.restore();};
 for(let i=0;i<nodes.length;i++){
  const n=nodes[i];if(!n?.width||!n.height)continue;
  let dx=0,dy=0,alpha=1;
  if(isTopics){
   if(n.role==='noun'){
    if(state.out){const a=m.nounOut||{};dy=(a.translateYPercent??-110)/100*n.height*bgMotionEase(state.offset/(a.durationMs||450),a.easing||'ease-in');}
    else if(state.incoming){const a=m.nounIn||{};dy=(a.translateYPercent??110)/100*n.height*(1-bgMotionEase(state.age/(a.durationMs||650),a.easing||'cubic-bezier(.2,.8,.2,1)'));}
   }else{
    const idx=Number.isInteger(n.index)?n.index:i;
    const f=m.float||{},period=f.periodMs||6400,delay=f.delayStepMs??-1300;
    const floatAge=state.out?state.period+state.offset-(state.cycle>1?state.swap:0):state.age;
    const t=((floatAge-delay*idx)%period+period)%period/(period/2),p=bgMotionEase(t<=1?t:2-t,f.easing||'ease-in-out'),rowScale=g.captureScale||2;
    dx=((f.fromX??-4)+((f.toX??4)-(f.fromX??-4))*p)*rowScale;
    dy=((f.fromY??3)+((f.toY??-5)-(f.fromY??3))*p)*rowScale;
    if(n.rank?.width&&n.word?.width){
     piece(n.rank,dx,dy,1,n.clip||body);
     let wordDy=dy;
     if(state.out){const a=m.wordOut||{},p=bgMotionEase(state.offset/(a.durationMs||450),a.easing||'ease-in');alpha=1-p;wordDy+=(a.translateYPx??-24)*rowScale*p;}
     else if(state.incoming){const a=m.wordIn||{},p=bgMotionEase(state.age/(a.durationMs||650),a.easing||'cubic-bezier(.2,.8,.2,1)');alpha=p;wordDy+=(a.translateYPx??24)*rowScale*(1-p);}
     piece(n.word,dx,wordDy,alpha,n.clip||body);continue;
    }
   }
  }else if(state.out){const a=m.out||{},p=bgMotionEase((state.offset-i*(a.delayStepMs||35))/(a.durationMs||550),a.easing||'cubic-bezier(.4,0,.7,.3)');dy=(a.translateYPercent??-115)/100*n.height*p;alpha=1-p;}
  else if(state.incoming){const a=m.in||{},p=bgMotionEase((state.age-i*(a.delayStepMs||115))/(a.durationMs||850),a.easing||'cubic-bezier(.2,.8,.2,1)');dy=(a.translateYPercent??115)/100*n.height*(1-p);alpha=p;}
  piece(n,dx,dy,alpha,n.clip||body);
 }
 return true;
}

function renderCanvas(canvas,model,mouth,animationTime=null){
 const ctx=canvas.getContext('2d');if(!ctx)return;
 const W=canvas.width,H=canvas.height,portrait=H>W,scale=W/(portrait?1080:1920);
 const light=model.tone==='light',gray=model.tone==='gray';
 const colors=light?{subject:'#b94250',sector:'#226c51',theme:'#285aa9',text:'#25262a',keyword:'#35373a',muted:'#62656a',up:'#805900',down:'#245ca5'}:{subject:'#f0818a',sector:'#6cc5a0',theme:'#80a9ef',text:'#dedede',keyword:'#909090',muted:'#a4a4a4',up:'#c5a65c',down:'#7f9cd6'};
 const family=getComputedStyle(document.documentElement).getPropertyValue('--gtp-font-family').trim()||'"Pretendard", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif';
 const font=(px,weight)=>{ctx.font=weight+' '+px+'px '+family;};
 // Landscape keeps the original static subject/classification; portrait uses independent gentle motion.
 function wrap(value,maxWidth){
  const words=String(value||'').trim().split(/\s+/).filter(Boolean),lines=[];let line='';
  for(const word of words){
   const candidate=line?line+' '+word:word;
   if(ctx.measureText(candidate).width<=maxWidth){line=candidate;continue;}
   if(line){lines.push(line);line='';}
   if(ctx.measureText(word).width<=maxWidth){line=word;continue;}
   for(const ch of Array.from(word)){if(line&&ctx.measureText(line+ch).width>maxWidth){lines.push(line);line='';}line+=ch;}
  }
  if(line)lines.push(line);return lines;
 }
 function fitBlock(value,w,h,size,weight=800){
  let px=size*scale,lines=[];
  while(px>12*scale){font(px,weight);lines=wrap(value,w);if(lines.length*px*1.24<=h)break;px-=2*scale;}
  font(px,weight);lines=wrap(value,w);
  return {px,lines,height:lines.length*px*1.24};
 }
 function block(value,x,y,w,h,size,fill,weight=800){
  if(!value)return;
  const {px,lines}=fitBlock(value,w,h,size,weight);ctx.fillStyle=fill;ctx.textAlign='center';ctx.textBaseline='middle';
  const step=px*1.24,start=y+(h-(lines.length-1)*step)/2;lines.forEach((line,i)=>ctx.fillText(line,x,start+i*step,w));
 }
 // Match the live on-air hierarchy: the category label is neutral, movement has
 // its own accent. Only portrait headline/category and taxonomy float.
 function classification(x,y,w,h,size,sideGap=0){
  const main=String(model.main||''),sub=String(model.sub||'');
  const question=model.direction==='up'||model.direction==='down';
  const mainCategoryColor=light?'#66686D':'#A9A9A9',subCategoryColor=light?'#936800':'#d4bd78';
  let px=size*scale,subPx=portrait?(question?136:100)*scale:question?px*1.25:px;
  let gap=main&&sub?24*scale:0;
  const widths=()=>{font(px,800);const m=ctx.measureText(main).width;font(subPx,800);return [m,ctx.measureText(sub).width];};
  let [mw,sw]=widths();
  let left,subLeft;
  if(portrait&&question&&sub.startsWith('왜')){
   // Center the first question glyph above the character, as in the PC view.
   font(subPx,800);let first=ctx.measureText('왜').width;
   if(sw-first/2>w/2){subPx*=w/2/(sw-first/2);[mw,sw]=widths();font(subPx,800);first=ctx.measureText('왜').width;}
   subLeft=x-first/2;
   if(main&&mw+gap>subLeft-(x-w/2)){px*=Math.max(1,subLeft-(x-w/2)-gap)/mw;[mw,sw]=widths();}
   left=subLeft-gap-mw;
  }else{
   if(mw+sw+gap>w){const ratio=(w-gap)/(mw+sw);px*=ratio;subPx*=ratio;[mw,sw]=widths();}
   left=x-(mw+sw+gap)/2;subLeft=left+mw+gap;
  }
  const cy=y+h/2;
  ctx.textAlign='left';ctx.textBaseline='middle';font(px,800);ctx.fillStyle=mainCategoryColor;if(main)ctx.fillText(main,left,cy);
  font(subPx,800);ctx.fillStyle=subCategoryColor;if(sub){const detailY=portrait&&animationTime!==null?-8*scale*Math.sin((animationTime%7600)*Math.PI*2/7600):0;ctx.fillText(sub,subLeft,cy+detailY);}
  return {mainEnd:left+mw,subEnd:subLeft+sw,main,sub,mainPx:px,subPx,cy};
 }
 function tags(values,heading,x,y,w,h,fill,align='center',size=86,headingSize=43){
  if(!values?.length)return;
  const headingPx=headingSize*scale,gap=(portrait?32:5)*scale;
  // Match gnwOnAirTagFloat in the existing PC broadcast: 6.4 seconds,
  // ease-in-out, from (-4, 3) to (4, -5) and back. No larger/faster bobbing.
  function tagShift(delay){
   if(animationTime===null)return {x:0,y:0};
   const progress=((animationTime+delay)%6400)/3200;
   const time=progress<=1?progress:2-progress;
   // CSS ease-in-out = cubic-bezier(.42,0,.58,1).
   let low=0,high=1;
   for(let i=0;i<14;i++){
    const u=(low+high)/2,v=1-u;
    const bx=3*v*v*u*.42+3*v*u*u*.58+u*u*u;
    if(bx<time)low=u;else high=u;
   }
   const u=(low+high)/2,eased=3*(1-u)*u*u+u*u*u;
   // A 1080 portrait preview is displayed at about half source size; preserve
   // the visible PC motion without speeding up its 6.4-second cycle.
   const amplitude=portrait?2:1;
   return {x:(-4+8*eased)*scale*amplitude,y:(3-8*eased)*scale*amplitude};
  }
  const sideDelay=align==='left'?1600:0;
  ctx.textAlign=align;ctx.textBaseline='middle';ctx.fillStyle=fill;
  if(portrait){
   // Measure each name independently. Split compound names at a semantic break
   // before shrinking them; both lines of a name share the same float phase.
   const motionInset=8*scale,available=Math.max(1,w-motionInset*2),rowGap=16*scale;
   const anchor=x+(align==='right'?-motionInset:motionInset);
   function splitName(value){
    const label=String(value).trim(),chars=Array.from(label);
    if(chars.length<4||!/[가-힣]/.test(label))return [label];
    const semantic={'양자컴퓨팅':['양자','컴퓨팅'],'방위산업':['방위','산업'],'데이터센터':['데이터','센터'],'바이오시밀러':['바이오','시밀러'],'비만치료제':['비만','치료제'],'신재생에너지':['신재생','에너지'],'전력설비':['전력','설비'],'사이버보안':['사이버','보안'],'우주항공':['우주','항공'],'소프트웨어':['소프트','웨어']};
    if(semantic[label])return semantic[label];
    const breaks=Array.from(label.matchAll(/[·ㆍ/\s]+/g)).map(m=>[label.slice(0,m.index).trim(),label.slice(m.index+m[0].length).trim()]).filter(a=>a.every(Boolean));
    if(breaks.length){font(size*scale,800);return breaks.sort((a,b)=>Math.max(...a.map(t=>ctx.measureText(t).width))-Math.max(...b.map(t=>ctx.measureText(t).width)))[0];}
    if(/^[가-힣]+$/.test(label)){const mid=Math.floor(chars.length/2);return [chars.slice(0,mid).join(''),chars.slice(mid).join('')];}
    return [label];
   }
   const measureGroup=lines=>lines.map(line=>{
    font(size*scale,800);const width=ctx.measureText(line).width;
    return {line,px:Math.min(size*scale,size*scale*available/Math.max(1,width))};
   });
   let groups=values.map(value=>measureGroup(splitName(value)));
   const visibleHeading=Math.min(headingPx,headingPx*available/Math.max(1,(()=>{font(headingPx,800);return ctx.measureText(heading).width;})()));
   font(visibleHeading,800);ctx.fillText(heading,x,y+visibleHeading/2,w);
   const nameTop=y+visibleHeading*1.15+gap;
   const heightOf=rows=>rows.flat().reduce((sum,entry)=>sum+entry.px*1.12,0);
   const room=Math.max(1,y+h-nameTop-rowGap*(groups.length-1)-12*scale);
   // Dense lists retain every name. Use compact one-line names if splitting
   // makes all names too small; reintroduce splits only when room permits.
   if(groups.length>=3&&heightOf(groups)>room/.65){
    const expanded=groups;groups=values.map(value=>measureGroup([String(value).trim()]));
    for(let i=0;i<groups.length;i++){
     if(expanded[i].length<2)continue;
     const proposal=groups.map((group,j)=>j===i?expanded[j]:group);
     if(heightOf(proposal)<=room)groups=proposal;
    }
   }
   const ratio=Math.min(1,room/Math.max(1,heightOf(groups)));
   const clipSide=typeof ctx.clip==='function';
   if(clipSide){ctx.save();ctx.beginPath();ctx.rect(align==='right'?x-w:x,y,w,h);ctx.clip();}
   let cursor=nameTop;
   groups.forEach((group,index)=>{
    const shift=tagShift(index%2===0?3200:sideDelay);
    group.forEach(({line,px})=>{
     const fitted=px*ratio,lineHeight=fitted*1.12;
     font(fitted,800);ctx.fillText(line,anchor+shift.x,cursor+lineHeight/2+shift.y,available);
     cursor+=lineHeight;
    });
    cursor+=rowGap;
   });
   if(clipSide)ctx.restore();
   return;
  }
  let px=size*scale,lines=[];
  const fit=()=>values.flatMap((value,index)=>wrap(value,w).map(line=>({line,index})));
  while(px>14*scale){font(px,800);lines=fit();if(headingPx*1.15+gap+lines.length*px*1.12<=h)break;px-=2*scale;}
  font(px,800);lines=fit();
  const lineHeight=px*1.12,rowStep=lineHeight,total=headingPx*1.15+gap+lines.length*lineHeight;
  const top=align==='center'?y+Math.max(0,(h-total)/2):y;
  font(headingPx,800);ctx.fillText(heading,x,top+headingPx/2,w);
  font(px,800);
  lines.forEach(({line,index},i)=>{
   const shift=tagShift(index%2===0?3200:sideDelay);
   ctx.fillText(line,x+shift.x,top+headingPx*1.15+gap+i*rowStep+.5*lineHeight+shift.y,w);
  });
 }
 function mascot(x,y,w,h){
  const img=model.images?.[mouth]||model.images?.closed;
  if(!img?.complete||!img.naturalWidth)return;
  const ratio=Math.min(w/img.naturalWidth,h/img.naturalHeight),iw=img.naturalWidth*ratio,ih=img.naturalHeight*ratio;
  ctx.drawImage(img,x+(w-iw)/2,y+(h-ih)/2,iw,ih);
 }
 ctx.fillStyle=light?'#B4B0AD':gray?'#292b30':'#0f1013';ctx.fillRect(0,0,W,H);
 const movement=colors[model.direction]||colors.muted;
 const subjectColor=['업종','섹터'].includes(model.main)?colors.sector:model.main==='테마'?colors.theme:['종목','시장'].includes(model.main)?colors.subject:colors.text;
 if(portrait){
  // Reuse the PC's centered headline/taxonomy and largest lower caption.
  // A single full-width widget is a separate rear layer, never a side column.
  const bg=model.background;
  const hasBackground=bg&&bg.kind!=='none';
  if(hasBackground&&bg.kind==='photo'&&bg.image?.naturalWidth){
   const img=bg.image,ratio=Math.max(W/img.naturalWidth,H/img.naturalHeight);
   ctx.save();ctx.globalAlpha=.55;ctx.drawImage(img,(W-img.naturalWidth*ratio)/2,(H-img.naturalHeight*ratio)/2,img.naturalWidth*ratio,img.naturalHeight*ratio);ctx.restore();
  }else if(hasBackground&&bg.kind==='video'&&bg.video?.readyState>=2&&bg.video.videoWidth){
   const v=bg.video,ratio=Math.max(W/v.videoWidth,H/v.videoHeight);
   ctx.save();ctx.globalAlpha=.55;ctx.drawImage(v,(W-v.videoWidth*ratio)/2,(H-v.videoHeight*ratio)/2,v.videoWidth*ratio,v.videoHeight*ratio);ctx.restore();
  }else if(hasBackground&&bg.kind==='industry-map'&&bg.groups?.length){
   ctx.save();try{ctx.translate(widgetLeft(W,bg.positionX),widgetTop(H,bg.positionY));ctx.globalAlpha=1-Math.max(0,Math.min(100,Number(bg.transparency)||0))/100;const blur=Math.max(0,Math.min(20,Number(bg.blur)||0))*scale;if(blur>0)ctx.filter='blur('+blur+'px)';window.GaemiGTPEditorialIndustryMap.draw(ctx,bg.groups,W,H,bg.asOf);}finally{ctx.restore();}
  }else if(hasBackground&&bg.kind==='market-chart'&&bg.charts?.length){
   ctx.save();try{ctx.translate(widgetLeft(W,bg.positionX),widgetTop(H,bg.positionY));ctx.globalAlpha=1-Math.max(0,Math.min(100,Number(bg.transparency)||0))/100;const blur=Math.max(0,Math.min(20,Number(bg.blur)||0))*scale;if(blur>0)ctx.filter='blur('+blur+'px)';window.GaemiGTPEditorialMarketChart.draw(ctx,bg.charts,W,H,model.tone);}finally{ctx.restore();}
  }else if(hasBackground&&bg.frames?.length){
   ctx.save();try{ctx.translate(widgetLeft(W,bg.positionX),0);ctx.globalAlpha=1-Math.max(0,Math.min(100,Number(bg.transparency)||0))/100;const blur=Math.max(0,Math.min(20,Number(bg.blur)||0))*scale;if(blur>0)ctx.filter='blur('+blur+'px)';drawWidgetBackground(ctx,bg,W,H,animationTime??0,model.hideWidgetChrome===true);}finally{ctx.restore();}
  }else if(hasBackground){
   const marketLabel=bg.market==='kr'?'국내':'해외';
   const label={popular:'인기 종목',sector:'강세 섹터',schedule:'다음 주 주요일정',market:'시장 분석'}[bg.kind];
   const featureColor=bg.kind==='popular'?colors.subject:bg.kind==='sector'?colors.sector:colors.text;
   const percentage=v=>(v>0?'+':'')+v.toFixed(2)+'%';
   const phase=animationTime===null?0:Math.floor(animationTime/10000);
   function row(name,pct,at,rank=''){
    let px=70*scale;const max=W*.89;
    const p=Number.isFinite(pct)?percentage(pct):'';
    while(px>36*scale){font(px,900);if(ctx.measureText(name).width+ctx.measureText(p).width+(p?40*scale:0)<=max)break;px-=2*scale;}
    font(px,900);ctx.textBaseline='middle';ctx.textAlign='left';ctx.fillStyle=colors.text;ctx.fillText(name,W*.055,at,W*.89-(p?ctx.measureText(p).width+20*scale:0));
    if(p){ctx.textAlign='right';ctx.fillStyle=pct>0?colors.up:pct<0?colors.down:colors.muted;ctx.fillText(p,W*.945,at);}
    if(rank){font(27*scale,800);ctx.textAlign='left';ctx.fillStyle=colors.muted;ctx.fillText(rank,W*.055,at-55*scale);}
   }
   ctx.save();ctx.globalAlpha=.88;
   block(label+(bg.kind==='schedule'?'':' · '+marketLabel),W/2,H*.03,W*.92,H*.065,60,featureColor,800);
   const rows=bg.rows||[];
   if(bg.kind==='market'&&rows.length){
    const page=(phase%Math.ceil(rows.length/4))*4;
    rows.slice(page,page+4).forEach((r,i)=>{
     row(r.name,r.change_pct,H*(.19+i*.10));
     const keyword=String(r.keywords?.[0]||r.headline||'').replace(/^#+\s*/,'');
     block(keyword,W/2,H*(.213+i*.10),W*.87,H*.043,36,colors.muted,700);
    });
   }else block('확인된 데이터가 없어요',W/2,H*.20,W*.9,H*.10,50,colors.muted,700);
   ctx.restore();
   const shade=ctx.createLinearGradient(0,H*.39,0,H*.66);
   shade.addColorStop(0,light?'rgba(180,176,173,0)':gray?'rgba(41,43,48,0)':'rgba(15,16,19,0)');shade.addColorStop(1,light?'rgba(180,176,173,.26)':gray?'rgba(41,43,48,.26)':'rgba(15,16,19,.26)');
   ctx.fillStyle=shade;ctx.fillRect(0,H*.39,W,H*.61);
  }
  // Headline, category and the character remain one compact group like PC.
  // Reserve three lines at the fixed typography size before drawing anything.
  // One, two and three-line articles keep exactly the same foreground positions.
  const captionWidth=W,captionText=String(model.keyword||'').trim();
  const captionY=H*.705,captionPx=170*scale,captionStep=captionPx*1.10;
  font(captionPx,900);
  function captionLines(text){
   if(!text)return [];
   const words=text.split(/\s+/).filter(Boolean),groups=[[words.join(' ')]];
   for(let i=1;i<words.length;i++)groups.push([words.slice(0,i).join(' '),words.slice(i).join(' ')]);
   for(let i=1;i<words.length-1;i++)for(let j=i+1;j<words.length;j++)groups.push([words.slice(0,i).join(' '),words.slice(i,j).join(' '),words.slice(j).join(' ')]);
   const maxWidth=lines=>Math.max(...lines.map(line=>ctx.measureText(line).width));
   const fits=groups.filter(lines=>maxWidth(lines)<=captionWidth);
   // Choose the fewest lines that fit, then balance the words. Exceptionally
   // long text fits horizontally on at most three lines, never shrinking height.
   const selected=fits.length?fits.sort((a,b)=>a.length-b.length||maxWidth(a)-maxWidth(b))[0]:groups.sort((a,b)=>maxWidth(a)-maxWidth(b)||a.length-b.length)[0];
   return selected;
  }
  const layoutKey=captionText+'|'+captionWidth+'|'+captionPx+'|'+family;
  let cached=portraitCaptionLayout.get(canvas);
  if(cached?.key!==layoutKey){cached={key:layoutKey,lines:captionLines(captionText)};portraitCaptionLayout.set(canvas,cached);}
  const cap={px:captionPx,lines:cached.lines};
  const mascotHeight=H*.30,mascotY=H*.44-140*scale;
  const origin=mascotY/H-.145;
  // Match PC text heights as closely as the portrait width permits.
  // Keep the approved 200px title and use the same ceiling for side names.
  const subjectSize=200,categorySize=100,titleMaxPx=200*scale;
  const mascotWidth=Math.min(W*.42,mascotHeight*470/1080);
  const mascotClearance=28*scale;
  const gap=mascotWidth/2+mascotClearance;
  // Subject floats horizontally on its own slow cycle. The category label
  // stays anchored and the detail floats vertically on a different cycle.
  const headlinePhase=animationTime===null?0:Math.sin((animationTime%9600)*Math.PI*2/9600);
  const headlineX=16*scale*headlinePhase;
  const category=classification(W/2,H*(origin+.088),W*.94,H*.05,categorySize,gap);
  // Anchor the final subject line above classification so the gap is stable
  // for any title length and any reading frame.
  if(model.subject&&model.direct===true){
   // Direct educational titles may be full questions. Use the lower caption's
   // full-width, up-to-three-line typography in the top-only reserved area.
   const categoryHeight=Math.max(category.main?category.mainPx:0,category.sub?category.subPx:0)*1.15;
   const top=H*.025,bottom=category.cy-categoryHeight/2-28*scale;
   font(captionPx,900);const lines=captionLines(String(model.subject).trim());
   const fitted=Math.min(captionPx,Math.max(1,bottom-top)/Math.max(1,lines.length)/1.10),step=fitted*1.10;
   font(fitted,900);ctx.fillStyle=light?colors.text:'#E0E0E0';ctx.textAlign='left';ctx.textBaseline='middle';
   lines.forEach((line,i)=>{
    const y=top+(i+.5)*step,words=line.split(/\s+/).filter(Boolean);
    if('wordSpacing' in ctx)ctx.wordSpacing='0px';
    if(ctx.measureText(line).width>W){ctx.fillText(line,0,y,W);return;}
    if(words.length>1&&'wordSpacing' in ctx){ctx.wordSpacing=Math.max(0,(W-ctx.measureText(line).width)/(words.length-1))+'px';ctx.fillText(line,0,y,W);ctx.wordSpacing='0px';}
    else{const units=words.length>1?words:Array.from(line);if(units.length<2){ctx.fillText(line,0,y,W);return;}const widths=units.map(unit=>ctx.measureText(unit).width),gap=Math.max(0,(W-widths.reduce((sum,width)=>sum+width,0))/(units.length-1));let left=0;units.forEach((unit,j)=>{ctx.fillText(unit,left,y);left+=widths[j]+gap;});}
   });
  }else if(model.subject){
   font(titleMaxPx,900);const titleWidth=ctx.measureText(model.subject).width;
   const subjectPx=titleWidth>W*.94?titleMaxPx*(W*.94/titleWidth):titleMaxPx;
   const titleStep=subjectPx*1.1;
   const categoryHeight=Math.max(category.main?category.mainPx:0,category.sub?category.subPx:0)*1.15;
   const titleMargin=28*scale;
   const lastY=category.cy-categoryHeight/2-titleMargin-titleStep/2;
   font(subjectPx,900);ctx.fillStyle=subjectColor;ctx.textAlign='center';ctx.textBaseline='middle';
   ctx.fillText(model.subject,W/2+headlineX,lastY,W*.94);
  }
  if(model.rate)block(model.rate,W/2,H*(origin+.135),W*.9,H*.043,72,movement);
  
  mascot(W*.29,mascotY,W*.42,mascotHeight);
  // PC reference: the sector heading ends underneath the main category,
  // and the theme heading ends underneath the last question character.
  // Keep a clear mascot gap for short or absent categories.
  const headingSize=96;
  // A wider classification must not squeeze either taxonomy column.
  const sectorX=W/2-gap,themeX=W/2+gap;
  const tagY=mascotY-4*scale;
  const tagHeight=captionY-tagY; // all five spaced lines fit above the fixed caption
  tags(model.sectors,model.sectorHeading??'섹터',sectorX,tagY,sectorX,tagHeight,colors.sector,'right',subjectSize,headingSize);
  tags(model.themes,model.themeHeading??'테마',themeX,tagY,W-themeX,tagHeight,colors.theme,'left',subjectSize,headingSize);
  // Fixed 170px caption, with three reserved lines and no horizontal padding.
  if(captionText){
   font(cap.px,900);ctx.fillStyle=colors.keyword;ctx.textAlign='left';ctx.textBaseline='middle';
   cap.lines.forEach((line,i)=>{
    const y=captionY+(i+.5)*captionStep,x=0,words=line.split(/\s+/).filter(Boolean);
    if(ctx.measureText(line).width>captionWidth){if('wordSpacing' in ctx)ctx.wordSpacing='0px';ctx.fillText(line,x,y,captionWidth);return;}
    if(words.length>1&&'wordSpacing' in ctx){
     ctx.wordSpacing='0px';const extra=Math.max(0,(captionWidth-ctx.measureText(line).width)/(words.length-1));
     ctx.wordSpacing=extra+'px';ctx.fillText(line,x,y,captionWidth);ctx.wordSpacing='0px';
    }else{
     const units=words.length>1?words:Array.from(line);
     if(units.length<2){ctx.fillText(line,x,y,captionWidth);return;}
     const widths=units.map(unit=>ctx.measureText(unit).width),gap=Math.max(0,(captionWidth-widths.reduce((a,b)=>a+b,0))/(units.length-1));
     let left=x;units.forEach((unit,j)=>{ctx.fillText(unit,left,y);left+=widths[j]+gap;});
    }
   });
  }
 }else{
  if(model.direct===true)block(model.subject,W/2,H*.025,W*.94,H*.19,130,light?colors.text:'#E0E0E0',900);
  else block(model.subject,W/2,H*.13,W*.54,H*.105,86,subjectColor,900);
  classification(W/2,H*.235,W*.54,H*.065,43);
  if(model.rate)block(model.rate,W/2,H*.315,W*.58,H*.06,61,movement);
  mascot(W*.345,H*.34,W*.31,H*.39);
  // Actual broadcast aligns text toward the mascot, beginning near its antenna.
  const columnGap=H*.18/2+12*scale,sideWidth=Math.min(W*.82,1200*scale)/2-columnGap;
  tags(model.sectors,model.sectorHeading??'섹터',W/2-columnGap,H*.345,sideWidth,H*.37,colors.sector,'right');
  tags(model.themes,model.themeHeading??'테마',W/2+columnGap,H*.345,sideWidth,H*.37,colors.theme,'left');
  // Same lower caption centre as the current recording; larger type, using the
  // available width rather than moving the caption or resizing the mascot.
  block(model.keyword,W/2,H*.755,W*.94,H*.17,130,colors.keyword,900);
 }
}
function mount(host){
 if (!host || mounted) return;
 const card=host.closest('[data-central-widget-id]');
 const head=document.createElement('div');
 head.className='gsc-head gnw-head esh-head';
 head.innerHTML='<span class="gsc-head__title" data-widget-drag-handle="editorial-shorts" title="끌어서 이동">영상 녹화</span><button type="button" class="esh-action esh-play" data-esh-play disabled>▶ 재생</button><button type="button" class="esh-action esh-record" data-esh-record disabled>● 녹화</button><button type="button" class="esh-action" data-esh-download hidden>다운로드</button><div class="esh-option-control" data-esh-option-control><button type="button" class="esh-action" data-esh-edit-toggle aria-expanded="false" aria-controls="editorialVideoDirect">편집</button><div class="esh-option-panel esh-direct-panel" id="editorialVideoDirect" hidden><label>바탕색<select data-esh-tone><option value="dark">블랙</option><option value="gray">차콜 그레이</option><option value="light">웜그레이</option></select></label><label>세로 영상 배경<select data-esh-background><option value="none">배경 위젯 없음</option><option value="topics">뉴스순위 · 섹터·테마·종목</option><option value="popular">국내 인기순위 · 미국 종목뉴스</option><option value="sector">강세섹터</option><option value="schedule">다음 주 주요일정</option><option value="market">시장 분석</option><option value="market-chart">해외 시장 차트</option><option value="industry-map">해외 업종맵 · 두 업종</option><option value="photo">사진</option><option value="video">영상</option></select></label><label data-esh-photo-wrap hidden>배경 사진<input data-esh-background-photo type="file" accept="image/png,image/jpeg,image/webp"></label><label data-esh-video-wrap hidden>배경 영상 (무음 반복)<input data-esh-background-video type="file" accept="video/mp4,video/webm,video/quicktime,video/*"></label><label data-esh-background-market-wrap>배경 시장<select data-esh-background-market><option value="kr">국내</option><option value="us">해외</option></select></label><label data-esh-chart-select-wrap hidden>시장 차트<select data-esh-chart-select><option value="all">전체</option><option value="nasdaq">나스닥선물 100</option><option value="wti">WTI 유가</option><option value="gold">국제 금</option><option value="dxy">달러인덱스</option></select></label><label data-esh-industry-first-wrap hidden>첫번째 업종<select data-esh-industry-first></select></label><label data-esh-industry-second-wrap hidden>두번째 업종<select data-esh-industry-second></select></label><label data-esh-widget-position-wrap hidden>배경 위젯 세로 위치 (위 ↔ 아래)<input type="range" data-esh-widget-position min="-20" max="20" step="1" value="0"><output data-esh-position-value>0%</output></label><label data-esh-widget-position-x-wrap hidden>배경 위젯 가로 위치 (좌 ↔ 우)<input type="range" data-esh-widget-position-x min="-20" max="20" step="1" value="0"><output data-esh-position-x-value>0%</output></label><label data-esh-widget-blur-wrap hidden>배경 위젯 흐림 (선명 ↔ 흐림)<input type="range" data-esh-widget-blur min="0" max="20" step="1" value="0"><output data-esh-blur-value>0</output></label><label data-esh-widget-transparency-wrap hidden>배경 위젯 투명도 (0% 선명 ↔ 100% 투명)<input type="range" data-esh-widget-transparency min="0" max="100" step="5" value="0"><output data-esh-transparency-value>0%</output></label><p data-esh-background-status role="status"></p><label>낭독 방식<select data-esh-mode><option value="article">기사 그대로</option><option value="gaemirong">개미롱 반말</option><option value="custom" selected>직접 멘트</option></select></label><label>등락률·문구<input data-esh-rate type="text" placeholder="예: 12% 급등"></label><div data-esh-custom-fields><label class="esh-custom-wide">제목<input data-esh-custom-subject maxlength="80" placeholder="예: 미국 국채금리"></label><label>대분류<input data-esh-custom-main maxlength="24" placeholder="경제상식"></label><label>중분류<input data-esh-custom-sub maxlength="40" placeholder="나스닥"></label><label>왼쪽 제목<input data-esh-custom-left-heading maxlength="24" placeholder="원인"></label><label>오른쪽 제목<input data-esh-custom-right-heading maxlength="24" placeholder="영향"></label><label>왼쪽 글씨<textarea data-esh-custom-left maxlength="180" rows="3" placeholder="한 줄에 하나"></textarea></label><label>오른쪽 글씨<textarea data-esh-custom-right maxlength="180" rows="3" placeholder="한 줄에 하나"></textarea></label><label class="esh-custom-wide">하단 핵심 문구<input data-esh-custom-keyword maxlength="100" placeholder="국채금리 상승과 기술주 약세"></label></div><label data-esh-custom-wrap>직접 쓴 멘트<textarea data-esh-script maxlength="1200" rows="5"></textarea></label><div data-esh-ai-wrap hidden><button type="button" class="esh-action" data-esh-generate>반말 대본 만들기</button><button type="button" class="esh-action" data-esh-check>연결 · 무료 한도 확인</button><label>영상용 대본<textarea data-esh-ai-script maxlength="1200" rows="7" placeholder="대본을 만든 뒤 수정할 수 있어요."></textarea></label><p class="esh-ai-status" data-esh-ai-status role="status"></p></div></div></div><div class="esh-option-control" data-esh-option-control><button type="button" class="esh-action esh-menu-toggle" data-esh-size-toggle aria-label="영상 크기 선택" title="영상 크기 선택" aria-expanded="false" aria-controls="editorialVideoMenu"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="5" cy="12" r="1.8"/><circle cx="12" cy="12" r="1.8"/><circle cx="19" cy="12" r="1.8"/></svg></button><div class="esh-option-panel esh-size-menu" id="editorialVideoMenu" role="group" aria-label="영상 크기" hidden><button type="button" data-esh-size-choice="1920" aria-pressed="false">가로 · 16:9</button><button type="button" data-esh-size-choice="1080" aria-pressed="true">세로 · 9:16</button></div></div><button type="button" class="gsc-head__button" aria-expanded="true" aria-controls="editorialShortsBody" aria-label="쇼츠 접기" title="쇼츠 접기"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6"></path></svg></button>';
 card.querySelector(':scope > .central-widget-card__top')?.remove();
 host.before(head);
 host.id='editorialShortsBody';
 host.className='esh-body';
 host.innerHTML=`
   <select data-esh-size hidden aria-hidden="true" tabindex="-1"><option value="1080">세로 · 1080 × 1920</option><option value="1920">가로 · 1920 × 1080</option></select>
   <div class="esh-preview">
     <p class="esh-status" role="status" data-esh-status></p>
     <div class="esh-capture" data-esh-capture>
       <div class="esh-frame" data-esh-frame>
         <canvas class="esh-video-canvas" data-esh-canvas aria-label="녹화 영상 미리보기"></canvas><div data-esh-widget-controls aria-label="배경 위젯 조작"></div>
         <div class="esh-art" data-esh-art data-direction="flat" aria-label="쇼츠 세로 영상 프레임">
           <div class="esh-brand"><i></i> 개미 FM <span>·</span> 시장이 움직이는 순간</div>
           <div class="esh-info">
             <div class="esh-market" data-esh-market hidden></div>
             <h2 data-esh-subject hidden></h2>
             <div class="esh-rate" data-esh-value hidden></div>
             <p class="esh-keyword" data-esh-keyword hidden></p>
             <div class="esh-tags" data-esh-tags></div>
           </div>
           <div class="esh-character" data-esh-character hidden aria-hidden="true">
             <img alt="" data-mouth="closed" src="/character/talk/mouth_closed.webp">
             <img alt="" data-mouth="half" src="/character/talk/mouth_half.webp">
             <img alt="" data-mouth="open" src="/character/talk/mouth_open.webp">
           </div>
           <div class="esh-footer">GAEMI FM <span></span> MARKET NEWS</div>
         </div>
       </div>
     </div>
   </div>`;
 const get=id=>host.querySelector('[data-esh-'+id+']')||head.querySelector('[data-esh-'+id+']');
 const button=head.querySelector('[data-esh-play]'), status=get('status'), art=get('art'), frame=get('frame'), capture=get('capture');
 const character=get('character'),size=get('size'),rate=get('rate'),script=get('script'),canvas=get('canvas');
 const recordButton=head.querySelector('[data-esh-record]'),downloadButton=head.querySelector('[data-esh-download]');
 const mode=get('mode'),aiScript=get('ai-script'),generate=get('generate'),check=get('check'),aiStatus=get('ai-status'),customWrap=get('custom-wrap'),aiWrap=get('ai-wrap');
 const customFields=get('custom-fields'),customInputs=Array.from(customFields.querySelectorAll('input,textarea'));
 const customValue=name=>get('custom-'+name).value.trim();
 const customList=name=>[...new Set(customValue(name).split(/\r?\n/).map(t=>t.trim()).filter(Boolean))].slice(0,5);
 function customMeta(){const sectors=customList('left'),themes=customList('right');return {subject:customValue('subject'),main:customValue('main'),sub:customValue('sub'),sectorHeading:customValue('left-heading'),themeHeading:customValue('right-heading'),keyword:customValue('keyword'),sectors,themes,tags:[...sectors,...themes]};}
 const drafts=new Map();let generating=false,checking=false;
 const chartSelect=get('chart-select'),chartSelectWrap=get('chart-select-wrap'),backgroundMarketWrap=get('background-market-wrap');
 const industryFirst=get('industry-first'),industrySecond=get('industry-second'),industryFirstWrap=get('industry-first-wrap'),industrySecondWrap=get('industry-second-wrap');
 for(const select of [industryFirst,industrySecond])for(const [key,group] of Object.entries(window.GaemiGTPEditorialIndustryMap?.groups||{})){const option=document.createElement('option');option.value=key;option.textContent=group.name;select.append(option);}
 industryFirst.value='information_technology';industrySecond.value='theme_semiconductors';let industryRaw=null,industryAsOf=0;
 const background=get('background'),backgroundMarket=get('background-market'),backgroundStatus=get('background-status'),backgroundPhoto=get('background-photo'),photoWrap=get('photo-wrap'),backgroundVideo=get('background-video'),videoWrap=get('video-wrap'),tone=get('tone'),widgetControls=get('widget-controls'),widgetPosition=get('widget-position'),widgetPositionWrap=get('widget-position-wrap'),positionValue=get('position-value'),widgetPositionX=get('widget-position-x'),widgetPositionXWrap=get('widget-position-x-wrap'),positionXValue=get('position-x-value'),widgetBlur=get('widget-blur'),widgetBlurWrap=get('widget-blur-wrap'),blurValue=get('blur-value'),widgetTransparency=get('widget-transparency'),widgetTransparencyWrap=get('widget-transparency-wrap'),transparencyValue=get('transparency-value');const widgetOffsets=new Map([['topics',-8]]),widgetXOffsets=new Map(),widgetBlurs=new Map(),widgetTransparencies=new Map();let backgroundData=null,backgroundPending=false,backgroundSerial=0,photoUrl='',videoUrl='',videoElement=null,widgetMenuOpen=false,schedulePeriod='week',scheduleRaw=null;
 function releaseVideo(){if(videoElement){videoElement.onloadeddata=videoElement.onerror=null;videoElement.pause();videoElement.removeAttribute('src');videoElement.load();videoElement=null;}if(videoUrl){URL.revokeObjectURL(videoUrl);videoUrl='';}}
 function playVideo(){if(videoElement&&backgroundData?.kind==='video'&&size.value==='1080'&&!host.hidden&&!document.hidden&&videoElement.paused)void videoElement.play().catch(()=>{});}
 function pauseVideo(){if(videoElement&&!videoElement.paused)videoElement.pause();}
 async function loadBackground(reuseSchedule=false){
  const id=++backgroundSerial,kind=background.value,market=backgroundMarket.value; releaseVideo();widgetMenuOpen=false;backgroundData=null;backgroundPending=kind!=='none'&&kind!=='photo'&&kind!=='video';backgroundStatus.textContent=backgroundPending?'기존 위젯 데이터 불러오는 중…':'';paint();
  if(kind==='industry-map'){
   try{if(reuseSchedule!==true||!industryRaw){const raw=await window.GaemiGTPEditorialIndustryMap.load();if(id!==backgroundSerial)return;industryRaw=raw;industryAsOf=Date.now();}const groups=window.GaemiGTPEditorialIndustryMap.select(industryRaw,[industryFirst.value,industrySecond.value],industryAsOf,s=>window.GaemiGTPTradingValueNames?.nameFor(s));if(!groups.some(g=>g.stocks.length))throw Error('industry_map_empty');backgroundData={kind,market:'us',groups,asOf:industryAsOf};backgroundStatus.textContent='업종맵 준비 완료 · 고정 스냅샷';}
   catch(_){if(id===backgroundSerial)backgroundStatus.textContent='업종맵 데이터를 불러오지 못했어요. 다시 선택해 주세요.';}
   finally{if(id===backgroundSerial){backgroundPending=false;paint();}}return;
  }
  if(kind==='market-chart'){
   try{const charts=await window.GaemiGTPEditorialMarketChart.load(chartSelect.value);if(id!==backgroundSerial)return;if(!charts.some(c=>c.rows.length>=2))throw Error('market_chart_unavailable');backgroundData={kind,market:'us',charts};backgroundStatus.textContent=charts.every(c=>c.rows.length>=2)?'시장 차트 준비 완료 · 고정 스냅샷':'일부 시장 차트만 확인됨 · 고정 스냅샷';}
   catch(_){if(id===backgroundSerial)backgroundStatus.textContent='시장 차트를 불러오지 못했어요. 다시 선택해 주세요.';}
   finally{if(id===backgroundSerial){backgroundPending=false;paint();}}return;
  }
  if(kind==='video'){
   const file=backgroundVideo.files[0];videoWrap.hidden=false;
   if(!file){backgroundStatus.textContent='배경 영상을 선택해 주세요.';return;}
   if(file.size>200000000){backgroundStatus.textContent='200MB 이하 영상을 선택해 주세요.';return;}
   backgroundPending=true;backgroundStatus.textContent='영상 배경 준비 중…';paint();
   const v=document.createElement('video');videoElement=v;v.muted=true;v.defaultMuted=true;v.volume=0;v.loop=true;v.playsInline=true;v.preload='auto';videoUrl=URL.createObjectURL(file);
   try{await new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('video_timeout')),15000);v.onloadeddata=()=>{clearTimeout(timer);resolve();};v.onerror=()=>{clearTimeout(timer);reject(Error('video_invalid'));};v.src=videoUrl;v.load();});if(id!==backgroundSerial)return;if(!v.videoWidth||!v.videoHeight)throw Error('video_invalid');await v.play();if(id!==backgroundSerial)return;backgroundData={kind:'video',market,video:v};backgroundStatus.textContent='영상 배경 준비 완료 · 무음 반복';}
   catch(_){if(id===backgroundSerial){releaseVideo();backgroundStatus.textContent='영상을 불러오지 못했어요. MP4 또는 WebM을 선택해 주세요.';}}
   finally{if(id===backgroundSerial){backgroundPending=false;paint();}}
   return;
  }
  if(kind==='photo'){
   const file=backgroundPhoto.files[0];photoWrap.hidden=false;
   if(!file){backgroundStatus.textContent='배경 사진을 선택해 주세요.';return;}
   if(file.size>15000000){backgroundStatus.textContent='15MB 이하 사진을 선택해 주세요.';return;}
   if(photoUrl)URL.revokeObjectURL(photoUrl);
   photoUrl=URL.createObjectURL(file);const img=new Image();img.src=photoUrl;
   try{await img.decode();if(id!==backgroundSerial)return;if(!img.naturalWidth)throw Error('photo_invalid');backgroundData={kind:'photo',market,image:img};backgroundStatus.textContent='사진 배경 준비 완료';}
   catch(_){if(id===backgroundSerial)backgroundStatus.textContent='사진을 불러오지 못했어요.';}
   finally{if(id===backgroundSerial)paint();}
   return;
  }
  if(!backgroundPending)return;
  try{let raw=null,data;if(kind==='topics'){const articles=window.GaemiGTPNewsData?.getItems?.()||[];data={kind,market,rows:articles};}else{if(kind==='popular'&&market==='us')raw=window.GaemiGTPNewsData?.getLatestBroadcastNews?.();else if(kind==='schedule'&&reuseSchedule===true&&scheduleRaw)raw=scheduleRaw;else{const response=await fetch(backgroundPath(kind,market),{cache:'no-store',signal:AbortSignal.timeout(20000)});if(!response.ok)throw Error('background_unavailable');raw=await response.json();if(kind==='schedule')scheduleRaw=raw;}data=normalizeBackground(kind,market,raw,Date.now(),schedulePeriod);}if(id!==backgroundSerial)return;if(!data)throw Error('background_invalid');if(kind==='topics'||kind==='schedule'||((kind==='popular'||kind==='sector')&&data.rows.length)){backgroundStatus.textContent='PC 원본 위젯 영상 준비 중…';data.frames=await window.GaemiGTPEditorialWidgetSnapshot.capture(kind,market,raw,data.rows,()=>id===backgroundSerial,tone.value,schedulePeriod);if(!data.frames.length)throw Error('snapshot_empty');}if(id!==backgroundSerial)return;backgroundData=data;backgroundStatus.textContent=data.rows.length?'기존 위젯 데이터 준비 완료':'확정 데이터 없음';}
  catch(error){if(id===backgroundSerial)backgroundStatus.textContent=String(error?.message||'').startsWith('snapshot_')?'PC 원본 위젯 영상을 만들지 못했어요. 다시 선택해 주세요.':'위젯 데이터를 불러오지 못했어요. 다시 선택해 주세요.';}
  finally{if(id===backgroundSerial){backgroundPending=false;paint();}}
 }
 background.onchange=backgroundMarket.onchange=backgroundPhoto.onchange=backgroundVideo.onchange=chartSelect.onchange=loadBackground;
 industryFirst.onchange=industrySecond.onchange=()=>void loadBackground(true);
 widgetPosition.oninput=()=>{if(widgetPosition.disabled||!(backgroundData?.frames?.length||backgroundData?.charts?.length||backgroundData?.groups?.length))return;widgetOffsets.set(backgroundData.kind,Math.max(-20,Math.min(20,Number(widgetPosition.value)||0)));paint();};
 widgetPositionX.oninput=()=>{if(widgetPositionX.disabled||!(backgroundData?.frames?.length||backgroundData?.charts?.length||backgroundData?.groups?.length))return;widgetXOffsets.set(backgroundData.kind,Math.max(-20,Math.min(20,Number(widgetPositionX.value)||0)));paint();};
 widgetBlur.oninput=()=>{if(widgetBlur.disabled||!(backgroundData?.frames?.length||backgroundData?.charts?.length||backgroundData?.groups?.length))return;widgetBlurs.set(backgroundData.kind,Math.max(0,Math.min(20,Number(widgetBlur.value)||0)));paint();};
 widgetTransparency.oninput=()=>{if(widgetTransparency.disabled||!(backgroundData?.frames?.length||backgroundData?.charts?.length||backgroundData?.groups?.length))return;widgetTransparencies.set(backgroundData.kind,Math.max(0,Math.min(100,Number(widgetTransparency.value)||0)));paint();};
 tone.onchange=()=>{if(['topics','popular','sector','schedule'].includes(background.value))void loadBackground();else paint();};
 const sizeToggle=get('size-toggle'),editToggle=get('edit-toggle'),sizeMenu=head.querySelector('#editorialVideoMenu'),editPanel=head.querySelector('#editorialVideoDirect');
 const choices=[...head.querySelectorAll('[data-esh-size-choice]')];
 function closeOptions(){sizeMenu.hidden=editPanel.hidden=true;sizeToggle.setAttribute('aria-expanded','false');editToggle.setAttribute('aria-expanded','false');}
 function toggleOption(panel,button){const open=panel.hidden;closeOptions();panel.hidden=!open;button.setAttribute('aria-expanded',String(open));}
 sizeToggle.onclick=()=>{if(!size.disabled)toggleOption(sizeMenu,sizeToggle);};
 editToggle.onclick=()=>{if(!script.disabled)toggleOption(editPanel,editToggle);};
 choices.forEach(choice=>{choice.onclick=()=>{if(size.disabled)return;size.value=choice.dataset.eshSizeChoice;scale();closeOptions();sizeToggle.focus();};});
 document.addEventListener('click',event=>{if(!event.target.closest?.('[data-esh-option-control]'))closeOptions();if(widgetMenuOpen&&!event.target.closest?.('[data-esh-widget-controls]')){widgetMenuOpen=false;syncWidgetControls();}});
 document.addEventListener('keydown',event=>{if(event.key==='Escape'&&widgetMenuOpen){widgetMenuOpen=false;syncWidgetControls();}if(event.key==='Escape'&&(!sizeMenu.hidden||!editPanel.hidden)){closeOptions();sizeToggle.focus();}});
 let recording=null,finalizing=false,downloadUrl='',downloadName='',phase='idle',mouth='closed',frameRequest=0,speakingStartedAt=0,previewStartedAt=null,model={};
 const images=Object.fromEntries([...character.querySelectorAll('img')].map(img=>[img.dataset.mouth,img]));
 const contextAvailable=(()=>{try{return Boolean(canvas.getContext('2d'));}catch(_){return false;}})();
 if(contextAvailable)frame.classList.add('esh-canvas-active');
 function draw(previewTime=null){if(contextAvailable)renderCanvas(canvas,{...model,images,tone:tone.value,background:size.value==='1080'&&backgroundData?{...backgroundData,positionY:widgetOffsets.get(backgroundData.kind)||0,positionX:widgetXOffsets.get(backgroundData.kind)||0,blur:widgetBlurs.get(backgroundData.kind)||0,transparency:widgetTransparencies.get(backgroundData.kind)||0}:null,hideWidgetChrome:phase==='loading'||phase==='speaking'||Boolean(recording)||finalizing},mouth,phase==='speaking'?Math.max(0,Date.now()-speakingStartedAt):Number.isFinite(previewTime)?previewTime:null);}
 function motionVisible(){return !host.hidden&&!document.hidden&&(phase==='speaking'||Boolean(model.sectors?.length||model.themes?.length||(size.value==='1080'&&(backgroundData?.frames?.length||backgroundData?.kind==='video'))));}
 function animate(){
   if(frameRequest||!motionVisible())return;
   frameRequest=requestAnimationFrame(function tick(ts){
     frameRequest=0;
     if(!motionVisible()){previewStartedAt=null;return;}
     if(phase==='speaking')draw();
     else{if(previewStartedAt===null)previewStartedAt=ts;draw(Math.max(0,ts-previewStartedAt));}
     animate();
   });
 }
 for(const img of Object.values(images))img.addEventListener('load',draw);
 document.fonts?.ready?.then(draw).catch(()=>{});
 const articleKey=()=>selected?String(selected.article.id||'')+'|'+String(selected.article.published_at||'')+'|'+String(selected.article.title||''):'';
 const directText=()=>mode.value==='custom'?script.value.trim():mode.value==='gaemirong'?aiScript.value.trim():'';
 const canPlay=()=>!generating&&(size.value!=='1080'||background.value==='none'||Boolean(backgroundData&&!backgroundPending))&&(mode.value==='article'?Boolean(selected):mode.value==='gaemirong'?Boolean(selected&&directText()):Boolean(directText()));
 function selectMode(){
   aiScript.value=drafts.get(articleKey())||'';
   aiStatus.textContent='';
   paint();
 }
 mode.onchange=selectMode;
 aiScript.oninput=()=>{if(selected)drafts.set(articleKey(),aiScript.value);status.textContent='';paint();};
 const aiErrors={short_key_required:'OpenRouter 연결 키 등록이 필요해요.',short_daily_limit:'오늘 무료 50회 한도에 도달했어요. 내일 오전 9시 이후 이용해 주세요.',short_provider_limit:'무료 제공처 요청 한도에 도달했어요. 잠시 후 이용해 주세요.',short_provider_access:'OpenRouter 무료 모델 연결을 확인해 주세요.',short_provider_unavailable:'무료 모델에 일시적으로 연결할 수 없어요.',short_model_unavailable:'무료 모델 제공처를 찾을 수 없어요.',short_provider_timeout:'무료 모델 응답 시간이 초과됐어요.',short_quota_unavailable:'무료 사용량 확인이 안 되어 요청하지 않았어요.',short_output_invalid:'대본 결과가 올바르지 않아요.',short_output_truncated:'모델이 대본을 끝내기 전에 응답이 잘렸어요.',short_output_empty:'모델이 읽을 수 있는 최종 대본을 보내지 않았어요.',short_output_too_long:'대본이 너무 길어서 다시 작성해야 해요.',short_article_required:'뉴스를 먼저 선택해 주세요.'};
 generate.onclick=async()=>{
   if(!selected||generating||size.disabled||play||recording||finalizing)return;
   const key=articleKey(),article=selected.article;
   const title=String(article.title||selected.meta.subject||'').trim();
   const raw=article.body||article.summary||(Array.isArray(article.lines)?article.lines.join(' '):'')||title;
   const content=String(raw).trim().slice(0,6000);
   if(!title||!content){aiStatus.textContent=aiErrors.short_article_required;return;}
   generating=true;aiStatus.textContent='영상용 반말 대본 만드는 중…';paint();
   try{
     const response=await fetch('/admin/news?view=short-script',{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},body:JSON.stringify({title,text:content})});
     const data=await response.json();
     if(!response.ok||!data.ok){const e=Error(data.error||'short_provider_unavailable');if(Number.isInteger(data.provider_status))e.providerStatus=data.provider_status;if(data.limit_source)e.limitSource=data.limit_source;if(data.provider_code)e.providerCode=data.provider_code;if(Number.isInteger(data.retry_after_seconds))e.retryAfter=data.retry_after_seconds;if(typeof data.resolved_model==='string')e.model=data.resolved_model;throw e;}
     if(typeof data.script!=='string'||!data.script.trim()||data.script.length>1200)throw Error('short_output_invalid');
     drafts.set(key,data.script);
     if(articleKey()===key){aiScript.value=data.script;aiStatus.textContent='대본 준비 완료 · 오늘 '+data.used+'/'+data.limit+'회 · 원하는 표현으로 수정 가능';}
   }catch(error){if(articleKey()===key)aiStatus.textContent=(aiErrors[error.message]||'대본 제작 연결 실패. 다시 확인해 주세요.')+(error.providerStatus?' (HTTP '+error.providerStatus+')':'')+(error.limitSource?' · '+error.limitSource:error.providerCode?' · 제공처 '+error.providerCode:'')+(error.retryAfter?' · '+error.retryAfter+'초 후 다시 시도':'')+(error.model?' · '+error.model:'');}
   finally{generating=false;paint();}
 };
 check.onclick=async()=>{
   if(checking||generating||size.disabled)return;
   checking=true;aiStatus.textContent='키와 무료 한도 확인 중…';paint();
   try{
     const response=await fetch('/admin/news?view=short-script',{cache:'no-store'});
     const data=await response.json();
     if(!response.ok||!data.ok){aiStatus.textContent=(aiErrors[data.error]||'키 연결을 확인하지 못했어요.')+(data.provider_status?' (HTTP '+data.provider_status+')':'');return;}
     const usage=typeof data.usage==='number'?' · 사용 $'+data.usage:'';
     const quota=Number.isInteger(data.daily_remaining)&&Number.isInteger(data.daily_limit)?' · 무료 '+data.daily_remaining+'/'+data.daily_limit+'회 남음':' · 무료 횟수 정보 없음';
     aiStatus.textContent='키 정상 · '+(data.free_tier?'무료 계정':'기존 크레딧 계정')+usage+quota;
   }catch{aiStatus.textContent='연결 확인 실패';}
   finally{checking=false;paint();}
 };
 const fold=head.querySelector('[aria-controls="editorialShortsBody"]');
 function open(value){
   host.hidden=!value;
   head.querySelectorAll('.esh-action').forEach(control=>{control.hidden=!value||(control===downloadButton&&!downloadUrl);});
   fold.setAttribute('aria-expanded',String(value));
   fold.setAttribute('aria-label','쇼츠 '+(value?'접기':'펼치기'));
   fold.title=fold.getAttribute('aria-label');
   if(value){requestAnimationFrame(scale);playVideo();}
   else {closeOptions();stop();pauseVideo();}
 }
 fold.onclick=()=>open(host.hidden);
 function scale(){
   const w=Number(size.value)||1080,h=SIZES[w]||1920;
   art.style.setProperty('--esh-w',w+'px');art.style.setProperty('--esh-h',h+'px');
   if(frame.clientWidth)art.style.setProperty('--esh-scale',String(frame.clientWidth/w));
   art.dataset.captureWidth=String(w);art.dataset.captureHeight=String(h);
   frame.dataset.orientation=h>w?'portrait':'landscape';
   choices.forEach(choice=>choice.setAttribute('aria-pressed',String(choice.dataset.eshSizeChoice===String(w))));
   if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
   if(w===1080)playVideo();else pauseVideo();paint();
 }
 new ResizeObserver(scale).observe(frame);
 size.onchange=scale;rate.oninput=paint;
 for(const input of customInputs)input.oninput=()=>{status.textContent='';paint();};
 script.oninput=()=>{ if(script.value.trim())mode.value='custom';else if(selected)mode.value='article';status.textContent='';paint(); };
 function text(id,value){const node=get(id);node.textContent=value||'';node.hidden=!value;node.classList.toggle('esh-long',String(value||'').length>(id==='subject'?13:43));}
 function syncWidgetControls(){
   // These keyboard/pointer targets sit over the actual original captured
   // controls, not a second widget design; they are excluded from captureStream.
   widgetControls.replaceChildren();
   const first=backgroundData?.frames?.[0],image=first?.taxonomy,g=first?.geometry?.taxonomy||first?.geometry;
   if(size.value!=='1080'||size.disabled||Boolean(recording)||finalizing||!image?.width||!g?.controls){widgetControls.hidden=true;return;}
   widgetControls.hidden=false;
   Object.assign(widgetControls.style,{position:'absolute',inset:'0',pointerEvents:'none',zIndex:'2',overflow:'hidden'});
   const W=canvas.width,H=canvas.height,ratio=W/image.width,top=widgetTop(H,widgetOffsets.get(backgroundData.kind)),left=widgetLeft(W,widgetXOffsets.get(backgroundData.kind));
   const place=(el,rect)=>{
    Object.assign(el.style,{position:'absolute',left:((left+rect.x*ratio)/W*100)+'%',top:((top+rect.y*ratio)/H*100)+'%',width:(rect.width*ratio/W*100)+'%',height:(rect.height*ratio/H*100)+'%',pointerEvents:'auto'});
   };
   const control=(key,label,fn)=>{
    const rect=g.controls[key];if(!rect?.width||!rect.height)return;
    const el=document.createElement('button');el.type='button';el.dataset.eshWidgetAction=key;el.title=label;el.setAttribute('aria-label',label);
    Object.assign(el.style,{background:'transparent',border:'0',padding:'0',cursor:'pointer'});
    place(el,rect);el.addEventListener('pointerdown',e=>e.stopPropagation());el.addEventListener('click',e=>{e.stopPropagation();fn();});
    widgetControls.append(el);return el;
   };
   const markets=backgroundData.kind==='popular'||backgroundData.kind==='sector';
   if(markets){
    const button=control('market','국내·해외 선택',()=>{widgetMenuOpen=!widgetMenuOpen;syncWidgetControls();});
    button?.setAttribute('aria-expanded',String(widgetMenuOpen));
   }
   if(backgroundData.kind==='schedule'&&!backgroundData.folded){for(const tab of g.controls.scheduleTabs||[]){const el=document.createElement('button');el.type='button';el.dataset.eshSchedulePeriod=tab.value;el.title=tab.label;el.setAttribute('aria-label',tab.label+' 일정');el.setAttribute('aria-pressed',String(schedulePeriod===tab.value));Object.assign(el.style,{background:'transparent',border:'0',padding:'0',cursor:'pointer'});place(el,tab.rect);el.addEventListener('click',e=>{e.stopPropagation();if(schedulePeriod!==tab.value){schedulePeriod=tab.value;void loadBackground(true);}});widgetControls.append(el);}}
   const fold=control('fold',backgroundData.folded?'위젯 펼치기':'위젯 접기',()=>{widgetMenuOpen=false;backgroundData.folded=!backgroundData.folded;paint();});
   fold?.setAttribute('aria-expanded',String(!backgroundData.folded));
   control('close','배경 위젯 닫기',()=>{background.value='none';void loadBackground();});
   if(widgetMenuOpen&&markets&&g.controls.market){
    const rect=g.controls.market,m=document.createElement('div');m.className=backgroundData.kind==='sector'?'gswr-market-menu':'gnw-broadcast-menu kr-popular__market-menu';m.dataset.eshWidgetMarketMenu='true';m.setAttribute('role','group');m.setAttribute('aria-label','시장 선택');
    Object.assign(m.style,{position:'absolute',left:'auto',right:(100-(left+(rect.x+rect.width)*ratio)/W*100)+'%',top:((top+(rect.y+rect.height)*ratio)/H*100)+'%',width:'112px',maxWidth:'45%',pointerEvents:'auto',zIndex:'3',background:tone.value==='light'?'#B4B0AD':tone.value==='gray'?'#32343a':'#1b1c20',color:tone.value==='light'?'#262626':'#ddd',border:'1px solid '+(tone.value==='light'?'#ddd':'#444')});
    if(g.controls.menu){const p=g.controls.menu;place(m,p);m.style.right='auto';m.style.maxWidth='none';m.style.width=(p.width*ratio/W*100)+'%';m.style.height='auto';}
    const options=g.controls.options?.filter(o=>['kr','us'].includes(o.value))||[];
    for(const [market,name] of options.length?options.map(o=>[o.value,o.label]):[['kr','국내'],['us','해외']]){const b=document.createElement('button');b.type='button';b.textContent=name;b.dataset.eshWidgetMarket=market;b.setAttribute('aria-pressed',String(backgroundMarket.value===market));b.onclick=e=>{e.stopPropagation();widgetMenuOpen=false;if(backgroundMarket.value!==market){backgroundMarket.value=market;void loadBackground();}else syncWidgetControls();};m.append(b);}
    m.addEventListener('pointerdown',e=>e.stopPropagation());widgetControls.append(m);
   }
 }
 function paint(){
   const current=mode.value==='custom'?customMeta():selected?.meta;
   text('subject',current?.subject||'');
   text('market',current?.market);
   text('keyword',current?.keyword);
   const wording=rate.value.trim();
   // Text is always literal. Recognizable moves only affect background color.
   const stated=(wording.match(/급등|상승|상한가|급락|하락|하한가|보합/g)||[]).pop();
   const number=/^[+−-]?\s*\d+(?:[.,]\d+)?\s*%?$/.test(wording)
     ?Number(wording.replace(/[,%\s]/g,'').replace('−','-')):0;
   art.dataset.direction=stated
     ?(['급등','상승','상한가'].includes(stated)?'up':['급락','하락','하한가'].includes(stated)?'down':'flat')
     :number>0?'up':number<0?'down':'flat';
   text('value',wording);
   const tags=get('tags'), seen=new Set();
   tags.replaceChildren();
   for(const tag of current?.tags||[]){
     if(!tag || seen.has(tag)) continue;
     const chip=document.createElement('span');chip.textContent=tag;tags.append(chip);seen.add(tag);
     if(seen.size>=5)break;
   }
   model={direct:mode.value==='custom',subject:current?.subject||'',main:current?.main||'',sub:current?.sub||'',direction:current?.direction||art.dataset.direction,keyword:current?.keyword||'',sectors:current?.sectors||[],themes:current?.themes||[],sectorHeading:current?.sectorHeading,themeHeading:current?.themeHeading,rate:wording};
   customWrap.hidden=customFields.hidden=mode.value!=='custom';aiWrap.hidden=mode.value!=='gaemirong';
   const locked=size.disabled||generating;
   for(const input of customInputs)input.disabled=locked;
   mode.disabled=aiScript.disabled=tone.disabled=locked;background.disabled=backgroundMarket.disabled=backgroundPhoto.disabled=backgroundVideo.disabled=locked||size.value!=='1080';photoWrap.hidden=background.value!=='photo';videoWrap.hidden=background.value!=='video';
   chartSelectWrap.hidden=background.value!=='market-chart';chartSelect.disabled=locked||size.value!=='1080';backgroundMarketWrap.hidden=['market-chart','industry-map'].includes(background.value);industryFirstWrap.hidden=industrySecondWrap.hidden=background.value!=='industry-map';industryFirst.disabled=industrySecond.disabled=locked||size.value!=='1080';
   for(const option of industryFirst.options)option.disabled=option.value===industrySecond.value;
   for(const option of industrySecond.options)option.disabled=option.value===industryFirst.value;
   widgetPositionWrap.hidden=size.value!=='1080'||!(backgroundData?.frames?.length||backgroundData?.charts?.length||backgroundData?.groups?.length);widgetPosition.disabled=locked||widgetPositionWrap.hidden;widgetPosition.value=String(widgetOffsets.get(backgroundData?.kind)||0);positionValue.textContent=(Number(widgetPosition.value)>0?'+':'')+widgetPosition.value+'%';
   widgetPositionXWrap.hidden=widgetPositionWrap.hidden;widgetPositionX.disabled=widgetPosition.disabled;widgetPositionX.value=String(widgetXOffsets.get(backgroundData?.kind)||0);positionXValue.textContent=(Number(widgetPositionX.value)>0?'+':'')+widgetPositionX.value+'%';
   widgetBlurWrap.hidden=widgetPositionWrap.hidden;widgetBlur.disabled=widgetPosition.disabled;widgetBlur.value=String(widgetBlurs.get(backgroundData?.kind)||0);blurValue.textContent=widgetBlur.value;
   widgetTransparencyWrap.hidden=widgetPositionWrap.hidden;widgetTransparency.disabled=widgetPosition.disabled;widgetTransparency.value=String(widgetTransparencies.get(backgroundData?.kind)||0);transparencyValue.textContent=widgetTransparency.value+'%';
   generate.disabled=locked||!selected||checking;check.disabled=locked||checking;
   button.disabled=Boolean(recording)||finalizing||(!play&&!canPlay());
   recordButton.disabled=!contextAvailable||finalizing||(!recording&&!canPlay())||Boolean(play&&!recording);
   sizeToggle.disabled=editToggle.disabled=size.disabled;choices.forEach(choice=>choice.disabled=size.disabled);
   draw();syncWidgetControls();animate();
 }
 function setPhase(state,nextMouth){
   if(state==='mouth') { mouth=nextMouth;character.dataset.mouth=mouth;draw();return; }
   if(state==='speaking'&&phase!=='speaking'){speakingStartedAt=Date.now();if(videoElement&&!recording)videoElement.currentTime=0;playVideo();}
   phase=state;
   const active=state==='loading'||state==='speaking';
   character.hidden=state!=='speaking';
   script.disabled=size.disabled=rate.disabled=active;
   if(active)closeOptions();
   if(!active){play=null;mouth='closed';character.dataset.mouth=mouth;if(frameRequest)cancelAnimationFrame(frameRequest);frameRequest=0;previewStartedAt=null;}
   button.textContent=active?'■ 정지':'▶ 재생';
   button.setAttribute('aria-pressed',String(active));
   status.textContent={loading:recording?'음성 준비 중 · 준비되면 자동 녹화 시작':'음성 준비 중',speaking:recording?'녹화 중 · 이 탭 유지 · 끝나면 자동 저장':'',failed:'음성 또는 녹화 연결 실패. PC 음성 프로그램과 브라우저를 확인해 주세요.',busy:'뉴스 낭독을 먼저 멈춰 주세요.'}[state]||'';
   if(recording&&!active){
     const session=recording;recording=null;finalizing=true;script.disabled=size.disabled=rate.disabled=true;recordButton.textContent='● 녹화';
     const save=state==='finished'||state==='stopped';
     if(save)status.textContent='영상 저장 중…';
     session.finish(save).then(file=>{
      if(!file){if(save)status.textContent='녹화를 시작하기 전에 취소되었어요.';return;}
      if(downloadUrl)URL.revokeObjectURL(downloadUrl);
      downloadUrl=URL.createObjectURL(file.blob);
      downloadName=session.filename+(file.type.includes('mp4')?'.mp4':'.webm');
      downloadButton.hidden=host.hidden;status.textContent='영상 준비 완료 · '+downloadName;
      downloadButton.click();
     }).catch(()=>{status.textContent='녹화 파일 저장 실패. 다시 시도해 주세요.';}).finally(()=>{finalizing=false;script.disabled=size.disabled=rate.disabled=false;paint();});
   }
   recordButton.textContent=recording?'■ 녹화 중지':'● 녹화';
   paint();
   if(state==='speaking')animate();
 }
 function stop(){play?.stop();}
 button.onclick=()=>{
   if(play){stop();return;}
   if(recording||finalizing)return;
   const text=directText();
   if(!canPlay())return;
   const next=window.GaemiGTPNewsWidget?.playEditorialShort?.(selected?.article,setPhase,{directText:text});
   if(next){play=next;paint();}else if(!window.GaemiGTPNewsWidget?.playEditorialShort)setPhase('failed');
 };
 downloadButton.onclick=()=>{
   if(!downloadUrl)return;
   const link=document.createElement('a');link.href=downloadUrl;link.download=downloadName;document.body.append(link);link.click();link.remove();
 };
 recordButton.onclick=()=>{
   if(recording){stop();return;}
   if(play||finalizing||!canPlay())return;
   try{
    const session=createRecording(canvas);
    session.filename=(model.subject||'개미FM').replace(/[\\/:*?"<>|]/g,'_')+'_'+canvas.width+'x'+canvas.height+'_'+new Date().toISOString().slice(0,10);
    recording=session;
    recordButton.textContent='■ 녹화 중지';paint();
    const next=window.GaemiGTPNewsWidget?.playEditorialShort?.(selected?.article,setPhase,{directText:directText(),prepareAudio:async audio=>{
      await Promise.all(Object.values(images).map(img=>img.decode?img.decode():Promise.resolve()));
      if(recording!==session)throw Error('record_cancelled');
      if(videoElement&&backgroundData?.kind==='video'&&size.value==='1080'){videoElement.currentTime=0;playVideo();}
      draw();await session.prepare(audio);
    }});
    if(next)play=next;else if(recording===session)setPhase('failed');
   }catch(error){if(recording){recording.finish(false).catch(()=>{});recording=null;}recordButton.textContent='● 녹화';status.textContent='이 브라우저에서 녹화를 지원하지 않아요. Chrome에서 다시 시도해 주세요.';paint();}
 };
 capture.addEventListener('fullscreenchange',()=>requestAnimationFrame(scale));
 capture.addEventListener('click',event=>{if(event.target.closest?.('[data-esh-widget-controls]'))return;if(document.fullscreenElement===capture&&!button.disabled)button.click();});
 document.addEventListener('visibilitychange',()=>{if(document.hidden){if(frameRequest)cancelAnimationFrame(frameRequest);frameRequest=0;previewStartedAt=null;pauseVideo();}else{playVideo();animate();}});
 window.addEventListener('pagehide',()=>{if(frameRequest)cancelAnimationFrame(frameRequest);frameRequest=0;recording?.finish(false).catch(()=>{});if(downloadUrl)URL.revokeObjectURL(downloadUrl);if(photoUrl)URL.revokeObjectURL(photoUrl);releaseVideo();},{once:true});
 mounted={open,stop,paint,card,status,scale,onSelection(){mode.value='article';selectMode();}};
 paint();scale();
}
function select(article,meta,{focus=false}={}){
 if(!article||!meta)return;
 const same=selected?.article.id===article.id&&selected?.article.published_at===article.published_at;
 if(!same)mounted?.stop();
 // Only the recording title is reduced to the first registered related market.
 // Keep original market links, article text, caption and named AI summaries intact.
 const primaryMarket=meta.main==='시장'&&!(article.ai?.market===true&&String(article.ai?.name||'').trim())&&Array.isArray(article.markets)?article.markets.map(x=>String(x||'').trim()).find(Boolean):'';
 selected={article,meta:primaryMarket?{...meta,subject:primaryMarket}:meta};
 if(!mounted)return;
 if(!same){mounted.status.textContent='';mounted.onSelection();}
 else mounted.paint();
 if(focus){
   const dock=window.GaemiGTPWidgetDock;
   if(dock?.getPlacement('editorial-shorts')==='left' && !document.body.classList.contains('left-market-open'))document.getElementById('toggle-left')?.click();
   if(dock?.getPlacement('editorial-shorts')==='right' && !document.body.classList.contains('right-panel-open'))document.getElementById('toggle-right')?.click();
   mounted.open(true);
   mounted.card.scrollIntoView({block:'start',behavior:'smooth'});
 }
}
window.GaemiGTPEditorialShorts={mount,select};
})();
