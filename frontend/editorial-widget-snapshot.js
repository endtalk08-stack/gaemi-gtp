(function(){
 'use strict';
 // Isolated, unmounted broadcast DOM. Existing widgets supply markup and CSS;
 // only the cached images go to the administrator's recording canvas.
 const SIDEBAR_WIDTH=440, VIEWPORT_WIDTH=1920, VIEWPORT_HEIGHT=1080;
 const indexCSS=[
  'https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css',
  '/theme/theme.css?v=20261215-quote-text-size-v1',
  '/css/app.css?v=20261216-chat-play-v1',
  '/shell/center-chat/widget-dock/widget-dock.css?v=20261220-center-drag-v1-before-today-layout-market-columns-nasdaq-two-rows-shell-lines-dark-surfaces-narrow-column-broadcast-latest-market-keyword-rising-sector-v9-side-spacing-nasdaq-news-v5-five-lines',
  '/widgets/trading-value/trading-value.css?v=20261220-shared-rank-card-v1-right-uses-turnover-height-market-keyword-16px-trading-age-broadcast-only-v3',
  '/widgets/kr-popular/kr-popular.css?v=18-side-spacing'
 ];
 const scripts={
  popular:'/widgets/kr-popular/kr-popular.js?v=recording-snapshot-v1',
  sector:'/widgets/industry/rising-sector-widget.js?v=recording-snapshot-v1'
 };
 const captureScript='https://cdnjs.cloudflare.com/ajax/libs/html2canvas/1.4.1/html2canvas.min.js';
 function contents(kind){
  return '<!doctype html><html lang="ko" class="dark" data-theme="dark" data-broadcast-market-layout><head><meta charset="UTF-8">'+
   indexCSS.map(src=>'<link rel="stylesheet" href="'+src+'">').join('')+
   '<style>html,body{margin:0!important;padding:0!important;background:#0f1013!important;height:auto!important}body{overflow:visible!important}#widget{width:'+SIDEBAR_WIDTH+'px!important;max-width:none!important;height:auto!important;min-height:0!important;overflow:visible!important;margin:0!important}#widget.gswr-content,#widget .gswr-content{flex:0 0 auto!important;overflow:visible!important}#widget #krPopularRows{max-height:none!important;overflow:visible!important}</style>'+
   '<script src="'+scripts[kind]+'"></script><script src="'+captureScript+'"></script></head><body><div id="widget"></div></body></html>';
 }
 function timed(p,ms){let timer;return Promise.race([p,new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('snapshot_timeout')),ms);})]).finally(()=>clearTimeout(timer));}
 async function capture(kind,market,raw,rows,stillCurrent=()=>true){
  if(!scripts[kind]||!rows.length)return [];
  const frame=document.createElement('iframe');
  frame.setAttribute('aria-hidden','true');frame.tabIndex=-1;frame.title='녹화용 원본 위젯';
  Object.assign(frame.style,{position:'fixed',left:'-10000px',top:'0',width:VIEWPORT_WIDTH+'px',height:VIEWPORT_HEIGHT+'px',border:'0',pointerEvents:'none'});
  frame.srcdoc=contents(kind);
  try{
   await timed(new Promise((resolve,reject)=>{frame.onload=resolve;frame.onerror=reject;document.body.append(frame);}),20000);
   const w=frame.contentWindow,doc=frame.contentDocument,host=doc.getElementById('widget');
   if(!host||typeof w.html2canvas!=='function')throw Error('snapshot_unavailable');
   // The editorial page already owns these news stores. Read the very same
   // lookup functions; do not initialize or refresh any data in the iframe.
   w.GaemiGTPUsNewsAi=window.GaemiGTPUsNewsAi;
   w.GaemiGTPUsMacroNews=window.GaemiGTPUsMacroNews;
   w.GaemiGTPTradingValueNames=window.GaemiGTPTradingValueNames;
   const articles=window.GaemiGTPNewsData?.getItems?.()||[];
   if(doc.fonts?.ready)await timed(doc.fonts.ready,10000);
   const pages=kind==='popular'?Math.ceil(rows.length/4):rows.length,frames=[];
   for(let page=0;page<pages;page++){
    if(!stillCurrent())throw Error('snapshot_cancelled');
    const render=async(detailPhase)=>{
     const ok=kind==='popular'?w.GaemiGTPPopularWidgetSnapshot?.render(host,raw,market,page,detailPhase):w.GaemiGTPRisingSectorWidget?.renderSnapshot(host,raw,market,page,articles);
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
