(function(){
 'use strict';
 // Isolated, unmounted broadcast DOM. Existing widgets supply markup and CSS;
 // only the cached images go to the administrator's recording canvas.
 const VIEWPORT_WIDTH=1920, VIEWPORT_HEIGHT=1080, PC_PANEL_DEFAULT=360;
 const indexCSS=[
  'https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css',
  '/theme/theme.css?v=20261215-quote-text-size-v1',
  '/css/app.css?v=20261216-chat-play-v1',
  '/shell/center-chat/widget-dock/widget-dock.css?v=20261220-center-drag-v1-before-today-layout-market-columns-nasdaq-two-rows-shell-lines-dark-surfaces-narrow-column-broadcast-latest-market-keyword-rising-sector-v9-side-spacing-nasdaq-news-v5-five-lines',
  '/widgets/trading-value/trading-value.css?v=20261220-shared-rank-card-v1-right-uses-turnover-height-market-keyword-16px-trading-age-broadcast-only-v3',
  '/widgets/kr-popular/kr-popular.css?v=18-side-spacing',
  '/shell/left-market-sidebar/market-sidebar.css?v=20261217-industry-navy-down-v1',
  '/shell/right-panel/right-panel.css?v=20261202-equal-sidebar-width-v1',
  '/widgets/schedule/schedule.css?v=20261219-head-theme-v1-indicator-pair-v1',
  '/widgets/news/news-widget.css?v=20261220-classify-reverted-v1-live-caption-pace-popular-paragraphs-compact-onair-taxonomy-v1-float-all-tags-v1-onair-white-rank-size-v1-caption-gray-v1-move-badge-v1-topic-colors-v1'
 ];
 const scripts={
  popular:'/widgets/kr-popular/kr-popular.js?v=recording-full-card-v1',
  sector:'/widgets/industry/rising-sector-widget.js?v=recording-full-card-v1',
  schedule:'/widgets/schedule/schedule.js?v=recording-full-card-v1'
 };
 const captureScript='https://cdnjs.cloudflare.com/ajax/libs/html2canvas/1.4.1/html2canvas.min.js';
 function cardLayout(kind){
  const right=kind==='popular',key=right?'gaemiGTP_right_panel_width_v2':'gaemiGTP_left_sidebar_width_v2';
  let saved;try{saved=Number(localStorage.getItem(key));}catch(_){}
  // Same default/min/max width rule as the desktop panel resizers.
  const width=Math.min(VIEWPORT_WIDTH/4,Math.max(PC_PANEL_DEFAULT,Number.isFinite(saved)&&saved>0?saved:PC_PANEL_DEFAULT));
  return {id:right?'kr-popular':kind==='sector'?'rising-sector':'schedule',where:right?'right':'left',width};
 }
 function contents(kind,layout,markup){
  const right=layout.where==='right',panelId=right?'rightPanelContent':'leftMarketSidebar';
  // The real sidebar slot padding/placement context contains the original card;
  // no card header, border, padding, height, typography or overflow overrides.
  const slotStyle=right?'display:flex;flex-direction:column;gap:8px;padding:8px;min-width:0;flex-shrink:0;max-height:none;overflow:visible':'display:flex;flex-direction:column;gap:8px;padding:8px 16px;min-width:0;flex-shrink:0';
  return '<!doctype html><html lang="ko" class="dark" data-theme="dark" data-broadcast-market-layout data-recording-snapshot><head><meta charset="UTF-8">'+
   indexCSS.map(src=>'<link rel="stylesheet" href="'+src+'">').join('')+
   '<style>html,body{margin:0;padding:0;background:#0f1013}#'+panelId+'{width:'+layout.width+'px;box-sizing:border-box}</style>'+
   '<script src="'+scripts[kind]+'"></script><script src="'+captureScript+'"></script></head><body><div id="'+panelId+'"><div data-portable-widget-slot="'+layout.where+'" style="'+slotStyle+'">'+markup+'</div></div></body></html>';
 }
 function timed(p,ms){let timer;return Promise.race([p,new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('snapshot_timeout')),ms);})]).finally(()=>clearTimeout(timer));}
 async function capture(kind,market,raw,rows,stillCurrent=()=>true){
  if(!scripts[kind]||(!rows.length&&kind!=='schedule'))return [];
  const layout=cardLayout(kind),markup=window.GaemiGTPWidgetDock?.recordingWidgetCardMarkup?.(layout.id);
  if(!markup)throw Error('snapshot_original_card_unavailable');
  const frame=document.createElement('iframe');
  frame.setAttribute('aria-hidden','true');frame.tabIndex=-1;frame.title='녹화용 원본 위젯';
  Object.assign(frame.style,{position:'fixed',left:'-10000px',top:'0',width:VIEWPORT_WIDTH+'px',height:VIEWPORT_HEIGHT+'px',border:'0',pointerEvents:'none'});
  frame.srcdoc=contents(kind,layout,markup);
  try{
   await timed(new Promise((resolve,reject)=>{frame.onload=resolve;frame.onerror=reject;document.body.append(frame);}),20000);
   const w=frame.contentWindow,doc=frame.contentDocument,host=doc.querySelector('[data-central-widget-id]');
   if(!host||typeof w.html2canvas!=='function')throw Error('snapshot_unavailable');
   // The editorial page already owns these news stores. Read the very same
   // lookup functions; do not initialize or refresh any data in the iframe.
   w.GaemiGTPUsNewsAi=window.GaemiGTPUsNewsAi;
   w.GaemiGTPUsMacroNews=window.GaemiGTPUsMacroNews;
   w.GaemiGTPTradingValueNames=window.GaemiGTPTradingValueNames;
   const articles=window.GaemiGTPNewsData?.getItems?.()||[];
   if(doc.fonts?.ready)await timed(doc.fonts.ready,10000);
   const pages=kind==='popular'||kind==='schedule'?Math.max(1,Math.ceil(rows.length/4)):rows.length,frames=[];
   for(let page=0;page<pages;page++){
    if(!stillCurrent())throw Error('snapshot_cancelled');
    const render=async(detailPhase)=>{
     const scheduleRows=kind==='schedule'?rows.slice(page*4,page*4+4):[];
     const ok=kind==='popular'?w.GaemiGTPPopularWidgetSnapshot?.render(host.querySelector('[data-kr-popular-target]'),raw,market,page,detailPhase):kind==='sector'?w.GaemiGTPRisingSectorWidget?.renderSnapshot(host,raw,market,page,articles):w.GaemiGTPSchedule?.renderSnapshot(host.querySelector('[data-schedule-root]'),scheduleRows,Date.parse(scheduleRows[0]?.time)||Date.now()+7*86400000);
     if(!ok)throw Error('snapshot_invalid');
     if(doc.fonts?.ready)await timed(doc.fonts.ready,10000);
     const image=await timed(w.html2canvas(host,{backgroundColor:'#0f1013',scale:2,logging:false,useCORS:true}),10000);
     if(!image?.width||!image?.height)throw Error('snapshot_empty');
     // The iframe's browsing context is discarded after capture. Copy its
     // bitmap to a canvas owned by this document before removing the frame.
     const retained=document.createElement('canvas');
     retained.width=image.width;retained.height=image.height;
     const ctx=retained.getContext('2d');ctx.drawImage(image,0,0);
     // Verify the retained layer can safely enter captureStream.
     const pixels=ctx.getImageData(0,0,retained.width,retained.height).data;
     let dark=0,ink=0;
     for(let p=0;p<pixels.length;p+=64){
      if(pixels[p]<35&&pixels[p+1]<35&&pixels[p+2]<35)dark++;
      if(pixels[p]>90||pixels[p+1]>90||pixels[p+2]>90)ink++;
     }
     if(dark<100||ink<100)throw Error('snapshot_blank: dark='+dark+' ink='+ink);
     return retained;
    };
    const taxonomy=await render('taxonomy');
    const news=kind==='popular'?await render('news'):taxonomy;
    frames.push({taxonomy,news});
   }
   return frames;
  }finally{frame.remove();}
 }
 window.GaemiGTPEditorialWidgetSnapshot={capture};
})();
