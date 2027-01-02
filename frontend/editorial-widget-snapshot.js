(function(){
 'use strict';
 // Isolated, original PC card DOM. Parent-owned bitmaps are retained before
 // frame teardown; no widget mounts, quote polls or AI calls are added.
 const VIEWPORT_WIDTH=1920,VIEWPORT_HEIGHT=1080,PC_PANEL_DEFAULT=360,CAPTURE_SCALE=2;
 const indexCSS=[
  "https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css",
  "/theme/theme.css?v=20261215-quote-text-size-v1",
  "/css/app.css?v=20261216-chat-play-v1",
  "/shell/center-chat/widget-dock/widget-dock.css?v=20261220-center-drag-v1-before-today-layout-market-columns-nasdaq-two-rows-shell-lines-dark-surfaces-narrow-column-broadcast-latest-market-keyword-rising-sector-v9-side-spacing-nasdaq-news-v6-bottom-stack-own-stock-taxonomy-v1-sector-group-spacing-v1-weak-roll-v1",
  "/widgets/trading-value/trading-value.css?v=20261220-shared-rank-card-v1-right-uses-turnover-height-market-keyword-16px-trading-age-broadcast-only-v3",
  "/widgets/kr-popular/kr-popular.css?v=18-side-spacing-us-company-news-v9-top-padding-article-second-row-v2",
  "/shell/left-market-sidebar/market-sidebar.css?v=20261217-industry-navy-down-v1",
  "/shell/right-panel/right-panel.css?v=20261202-equal-sidebar-width-v1",
  "/widgets/schedule/schedule.css?v=20261219-head-theme-v1-indicator-pair-v1",
  "/widgets/news/news-widget.css?v=20261220-classify-reverted-v1-live-caption-pace-popular-paragraphs-compact-onair-taxonomy-v1-float-all-tags-v1-onair-white-rank-size-v1-caption-gray-v1-move-badge-v1-topic-colors-v1",
  "/widgets/industry/industry-widget.css?v=20261220-broadcast-fill-v2-us-mobile-palette-20261225-before-today-layout-map-height-grip-original-sectors-v1-kr-sector-tab-v3-heading-height-grip-v2-signed-stocks-v1-ranked-layout-20261224-no-title-fold-close-visible-v2-fixed-kr-dashboard-market-type-us-market-strip-v9-kr-news-strips-nine-market-text-market-fit-news-text-only-relative-age-qqq-title-space-us-green-muted-red-us-market-layout-futures-v1-reuse-qqq-v1-narrow-board-v1-compact-all-v1-restore-qqq-v1-full-sector-head-v1-20261228-us-fixed-box-side-roll-v1-20261228-kr-layout-v2-news-topic-mode-v1-independent-placement-v1-fullboard-mirror-v1",
  "/shell/center-chat/news-feed.css?v=20261221-latest-gap-v1-fm-article-v1-taxonomy-left-voice-picker-no-home-latest-bottom-composer-broadcast-header-32px-v1-align-controls-v1-home-vertical-center-v1-gaemi-decor-pages-v2-bent-blink-broadcast-gaemi-v1-sides40-v1-site-gaemi-fm-tabs-v2-transparent-clean-controls-v2-chat-peek-v1-keyword-head-v1-home-center-v2-no-top-play-v1-bottom-play-v1-left-play-v1-home-bottom-caption-v1-article-title-chips-v1-same-tag-text-v1-header-lines-clean-v1-floating-topics-preview-v1-20261228-center-typography-lower-v4-home-play-taxonomy-v1-home-taxonomy-removed-v1-mobile-centered-v1-clip-old-topic-v1-home-gaemi-all-news-v1"
];
 const scripts={
  popular:['/js/industry-display-labels.js?v=20270102-unified-sector-v1-unified-sector-v1','/shell/left-market-sidebar/stock-marks.js?v=20261022-visible-logos-v2','/js/ticker-marks.js?v=20261220-ta-premarket-caption-v1-foreign-label-v2-market-aliases','/widgets/kr-popular/kr-popular.js?v=recording-full-card-v1-latest-mixed-v1-neutral-status-v1-unified-sector-v1-article-second-row-v2'],
  sector:['/js/industry-display-labels.js?v=20270102-common-display-v1-unified-sector-v1','/widgets/industry/rising-sector-widget.js?v=20270102-industry-rank-v1-common-display-v1-unified-sector-v1'],
  schedule:['/widgets/schedule/schedule.js?v=recording-schedule-full-v2'],
  topics:['/js/industry-display-labels.js?v=20270102-unified-sector-v1-unified-sector-v1','/shell/center-chat/home-topics.js?v=recording-topic-rank-v1-unified-sector-v1','/widgets/industry/industry-widget.js?v=recording-topic-rank-v1-unified-sector-v1']
 };
 const captureScript='https://cdnjs.cloudflare.com/ajax/libs/html2canvas/1.4.1/html2canvas.min.js';
 function pcWidth(right){
  const key=right?'gaemiGTP_right_panel_width_v2':'gaemiGTP_left_sidebar_width_v2';
  let saved;try{saved=Number(localStorage.getItem(key));}catch(_){}
  return Math.min(VIEWPORT_WIDTH/4,Math.max(PC_PANEL_DEFAULT,Number.isFinite(saved)&&saved>0?saved:PC_PANEL_DEFAULT));
 }
 function cardLayout(kind){
  // Recorder cards fill the same output width. Use the popular card's actual
  // inner width (8px right-slot padding per side, 12px center-body padding per side), not
  // the full PC center column; otherwise the 32px header and its type halve.
  if(kind==='topics')return {id:'industry',where:'center',width:pcWidth(true)-16+24};
  const right=kind==='popular';
  return {id:right?'kr-popular':kind==='sector'?'rising-sector':'schedule',where:right?'right':'left',width:pcWidth(right)};
 }
 function contents(kind,layout,markup,tone){
  const light=tone==='light'||tone==='white',gray=tone==='gray',right=layout.where==='right',center=layout.where==='center';
  const panelId=center?'centralWidgetDock':right?'rightPanelContent':'leftMarketSidebar';
  const slotStyle=right?'display:flex;flex-direction:column;gap:8px;padding:8px;min-width:0;flex-shrink:0;max-height:none;overflow:visible':'display:flex;flex-direction:column;gap:8px;padding:8px 16px;min-width:0;flex-shrink:0';
  const shell=center?'<div id="centralWidgetDock" class="central-widget-dock"><div id="centralWidgetDockBody" class="central-widget-dock__body">'+markup+'</div></div>':
   '<div id="'+panelId+'"><div data-portable-widget-slot="'+layout.where+'" style="'+slotStyle+'">'+markup+'</div></div>';
  return '<!doctype html><html lang="ko"'+(light?'':' class="dark"')+' data-theme="'+(light?'light':'dark')+'" data-broadcast-market-layout data-recording-snapshot><head><meta charset="UTF-8">'+
   indexCSS.map(src=>'<link rel="stylesheet" href="'+src+'">').join('')+
   '<style>'+ (gray?'html.dark[data-recording-snapshot]{--gtp-bg:#292b30;--gtp-panel-bg:#292b30;--gtp-surface:#32343a;--gtp-surface-2:#35373d;--gtp-surface-3:#393b41}':light?'html[data-recording-snapshot][data-theme="light"]{--gtp-bg:#B4B0AD;--gtp-panel-bg:#B4B0AD;--gtp-surface:#B4B0AD;--gtp-surface-2:#BCB8B5;--gtp-surface-3:#C4C0BD}':'') +'html,body{margin:0;padding:0;background:var(--gtp-bg)}#'+panelId+'{width:'+layout.width+'px;box-sizing:border-box}'+(kind==='schedule'?'#leftMarketSidebar,.central-widget-card--schedule,[data-schedule-root],.gsc-list{height:auto!important;max-height:none!important;overflow:visible!important}':'')+'</style>'+
   scripts[kind].map(src=>'<script src="'+src+'"></script>').join('')+'<script src="'+captureScript+'"></script></head><body>'+shell+'</body></html>';
 }
 function timed(p,ms){let timer;return Promise.race([p,new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('snapshot_timeout')),ms);})]).finally(()=>clearTimeout(timer));}
 const sideMotion={periodMs:10000,switchOffsetMs:780,out:{durationMs:550,delayStepMs:35,translateYPercent:-115,easing:'cubic-bezier(.4,0,.7,.3)'},in:{durationMs:850,delayStepMs:115,translateYPercent:115,easing:'cubic-bezier(.2,.8,.2,1)'}};
 const topicMotion={periodMs:7600,switchOffsetMs:500,nounOut:{durationMs:450,translateYPercent:-110,easing:'ease-in'},nounIn:{durationMs:650,translateYPercent:110,easing:'cubic-bezier(.2,.8,.2,1)'},wordOut:{durationMs:450,translateYPx:-24,easing:'ease-in'},float:{periodMs:6400,delayStepMs:-1300,fromX:-4,fromY:3,toX:4,toY:-5,easing:'ease-in-out'}};
 function measure(host,kind,image){
  const card=host.getBoundingClientRect();
  const rect=element=>{if(!element)return null;const r=element.getBoundingClientRect();return {x:(r.left-card.left)*CAPTURE_SCALE,y:(r.top-card.top)*CAPTURE_SCALE,width:r.width*CAPTURE_SCALE,height:r.height*CAPTURE_SCALE};};
  const header=host.querySelector('.gtv-head,.gswr-head,.gsc-head,.industry-sector-control');
  const body=kind==='topics'?host.querySelector('.industry-news-topics'):kind==='sector'?host.querySelector('.gswr-content'):kind==='schedule'?host.querySelector('[data-schedule-root]'):null;
  const hrect=rect(header),brect=rect(body)||{x:0,y:hrect?hrect.y+hrect.height:0,width:image.width,height:Math.max(0,image.height-(hrect?hrect.y+hrect.height:0))};
  const market=host.querySelector('[data-kr-popular-market-toggle],[data-gswr-menu-toggle],.industry-sector-toggle');
  const fold=host.querySelector('[data-kr-popular-toggle],[data-gswr-fold],[data-schedule-toggle],[data-sector-fold]');
  const close=host.querySelector('[data-kr-popular-close],[data-central-widget-remove="rising-sector"],[data-schedule-close],[data-sector-close]');
  const controls={market:rect(market),fold:rect(fold),close:rect(close),foldIcon:rect(fold?.querySelector('svg')||fold)};
  if(kind==='schedule'){
   controls.scheduleTabsBar=rect(host.querySelector('.gsc-tabs'));
   controls.scheduleTabs=[...host.querySelectorAll('[data-gsc-period]')].map(b=>({value:b.dataset.gscPeriod,label:b.textContent.trim(),rect:rect(b)}));
  }
  // Measure the actual original popup and its options in the open state, then
  // restore it before the recording bitmap is drawn. No synthetic controls.
  const menu=host.querySelector('[data-kr-popular-market-menu],[data-gswr-menu],.industry-sector-menu');
  if(menu){const hidden=menu.hidden;menu.hidden=false;controls.menu=rect(menu);controls.options=[...menu.querySelectorAll('button:not([hidden])')].map(b=>({value:b.dataset.krPopularMarket||b.dataset.gswrMarket||b.dataset.sectorMarket||'',label:b.textContent.trim(),rect:rect(b)}));menu.hidden=hidden;}
  const selector=kind==='popular'?'.kr-popular__group-start,.kr-popular__group-end,#krPopularRows > .market-stock-row':kind==='sector'?'.gswr-rank,.gswr-label,.gswr-sector-line,.gswr-stock':kind==='topics'?'.industry-news-topic-noun,.industry-news-topic-line':null;
  const elements=selector?[...host.querySelectorAll(selector)]:[];
  const nodes=elements.map((n,i)=>{
   const noun=n.classList.contains('industry-news-topic-noun'),row=n.matches('.industry-news-topic-line,.market-stock-row,.gswr-stock');
   const role=noun?'noun':row?'row':'label';
   return {...rect(n),role,index:noun?0:kind==='topics'?i-1:i,clip:noun?rect(n.closest('.industry-news-topic-slot')):brect,word:rect(n.querySelector('.industry-news-topic-word')),rank:rect(n.querySelector('.industry-news-topic-rank'))};
  });
  return {geometry:{width:image.width,height:image.height,captureScale:CAPTURE_SCALE,header:hrect,body:brect,controls,nodes,motion:kind==='topics'?topicMotion:kind==='popular'||kind==='sector'?sideMotion:null},elements};
 }
 async function capture(kind,market,raw,rows,stillCurrent=()=>true,tone='dark',schedulePeriod='week'){
  if(!scripts[kind]||(!rows.length&&kind!=='schedule'))return [];
  const layout=cardLayout(kind),markup=window.GaemiGTPWidgetDock?.recordingWidgetCardMarkup?.(layout.id);
  if(!markup)throw Error('snapshot_original_card_unavailable');
  const frame=document.createElement('iframe');
  frame.setAttribute('aria-hidden','true');frame.tabIndex=-1;frame.title='녹화용 원본 위젯';
  Object.assign(frame.style,{position:'fixed',left:'-10000px',top:'0',width:VIEWPORT_WIDTH+'px',height:VIEWPORT_HEIGHT+'px',border:'0',pointerEvents:'none'});
  frame.srcdoc=contents(kind,layout,markup,tone);
  try{
   await timed(new Promise((resolve,reject)=>{frame.onload=resolve;frame.onerror=reject;document.body.append(frame);}),20000);
   const w=frame.contentWindow,doc=frame.contentDocument,host=doc.querySelector('[data-central-widget-id]');
   if(!host||typeof w.html2canvas!=='function')throw Error('snapshot_unavailable');
   w.GaemiGTPUsNewsAi=window.GaemiGTPUsNewsAi;w.GaemiGTPUsMacroNews=window.GaemiGTPUsMacroNews;
   w.GaemiGTPTradingValueNames=window.GaemiGTPTradingValueNames;w.GaemiGTPNewsWidget=window.GaemiGTPNewsWidget;
   const articles=window.GaemiGTPNewsData?.getItems?.()||[],light=tone==='light'||tone==='white',gray=tone==='gray';
   const bg=w.getComputedStyle(doc.documentElement).getPropertyValue('--gtp-bg').trim()||(light?'#B4B0AD':gray?'#292b30':'#0f1013');
   const ranked=kind==='topics'?w.GaemiGTPNewsTopicRanking?.rank(rows,Date.now()):null;
   const kinds=ranked?['sector','theme','stock'].filter(k=>ranked[k]?.length):[];
   if(kind==='topics'&&!kinds.length)return [];
   if(doc.fonts?.ready)await timed(doc.fonts.ready,10000);
   // Match the verified live right-panel capacity, never force five in an unmeasured layout.
   const popularPageSize=kind==='popular'&&market==='us'?10:4;
   const pages=kind==='topics'?kinds.length:kind==='schedule'?Math.max(1,Math.ceil(rows.length/18)):kind==='popular'?(market==='us'?1:Math.max(1,Math.ceil(rows.length/popularPageSize))):rows.length,frames=[];
   async function bitmap(validate=true){
    const image=await timed(w.html2canvas(host,{backgroundColor:bg,scale:CAPTURE_SCALE,logging:false,useCORS:true,...(kind==='schedule'?{windowHeight:Math.max(VIEWPORT_HEIGHT,Math.ceil(host.scrollHeight+32))}:{})}),10000);
    if(!image?.width||!image?.height)throw Error('snapshot_empty');
    const retained=document.createElement('canvas');retained.width=image.width;retained.height=image.height;
    const ctx=retained.getContext('2d');ctx.drawImage(image,0,0);
    const pixels=ctx.getImageData(0,0,retained.width,retained.height).data;
    if(validate){let background=0,ink=0;for(let p=0;p<pixels.length;p+=64){
      if(light){if(pixels[p]>155&&pixels[p+1]>155&&pixels[p+2]>155)background++;if(pixels[p]<150||pixels[p+1]<150||pixels[p+2]<150)ink++;}
      else{const limit=gray?64:35;if(pixels[p]<limit&&pixels[p+1]<limit&&pixels[p+2]<limit)background++;if(pixels[p]>90||pixels[p+1]>90||pixels[p+2]>90)ink++;}
    }if(background<100||ink<100)throw Error('snapshot_blank: background='+background+' ink='+ink);}
    return retained;
   }
   for(let page=0;page<pages;page++){
    if(!stillCurrent())throw Error('snapshot_cancelled');
    const render=async(detailPhase,cachedBase=null)=>{
     const scheduleRows=kind==='schedule'?rows.slice(page*18,page*18+18):[];
     const ok=kind==='popular'?w.GaemiGTPPopularWidgetSnapshot?.render(host.querySelector('[data-kr-popular-target]'),raw,market,page,detailPhase,popularPageSize):kind==='sector'?w.GaemiGTPRisingSectorWidget?.renderSnapshot(host,raw,market,page,articles):kind==='topics'?w.GaemiGTPIndustryWidget?.renderNewsTopicSnapshot(host.querySelector('[data-industry-widget-target]'),ranked,kinds[page]):w.GaemiGTPSchedule?.renderSnapshot(host.querySelector('[data-schedule-root]'),scheduleRows,Date.parse(scheduleRows[0]?.time)||Date.now()+7*86400000,schedulePeriod);
     if(!ok)throw Error('snapshot_invalid');
     // Capture the original resting positions. The recorder replays the exact
     // original animation using measured node geometry and the clean base.
     if(kind==='topics')host.querySelectorAll('.industry-news-topic-noun,.industry-news-topic-line,.industry-news-topic-word').forEach(n=>n.style.setProperty('animation','none','important'));
     if(doc.fonts?.ready)await timed(doc.fonts.ready,10000);
     const image=await bitmap(),{geometry,elements}=measure(host,kind,image);
     let base=cachedBase&&cachedBase.width===image.width&&cachedBase.height===image.height?cachedBase:null;
     if(!base&&elements.length){
      const previous=elements.map(n=>[n,n.style.getPropertyValue('opacity'),n.style.getPropertyPriority('opacity')]);
      try{elements.forEach(n=>n.style.setProperty('opacity','0','important'));base=await bitmap(false);}
      finally{previous.forEach(([n,value,priority])=>value?n.style.setProperty('opacity',value,priority):n.style.removeProperty('opacity'));}
     }
     return {image,geometry,base:base||image};
    };
    const taxonomy=await render('taxonomy');
    const news=kind==='popular'&&market!=='us'?await render('news',taxonomy.base):taxonomy;
    frames.push({taxonomy:taxonomy.image,news:news.image,geometry:{taxonomy:taxonomy.geometry,news:news.geometry},base:{taxonomy:taxonomy.base,news:news.base},category:kind==='topics'?kinds[page]:undefined});
   }
   return frames;
  }finally{frame.remove();}
 }
 window.GaemiGTPEditorialWidgetSnapshot={capture};
})();
