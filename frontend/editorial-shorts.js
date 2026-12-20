(() => {
'use strict';
const SIZES = {'1080':1920,'720':1280};
let mounted=null, selected=null, play=null;
function mount(host){
 if (!host || mounted) return;
 const card=host.closest('[data-central-widget-id]');
 const head=document.createElement('div');
 head.className='gsc-head gnw-head esh-head';
 head.innerHTML='<span class="gsc-head__title" data-widget-drag-handle="editorial-shorts" title="끌어서 이동">쇼츠</span><button type="button" class="esh-action esh-play" data-esh-play disabled>▶ 재생</button><button type="button" class="esh-action" data-esh-full>캡처 화면</button><button type="button" class="gsc-head__button" aria-expanded="true" aria-controls="editorialShortsBody" aria-label="쇼츠 접기" title="쇼츠 접기"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6"></path></svg></button>';
 card.querySelector(':scope > .central-widget-card__top')?.remove();
 host.before(head);
 host.id='editorialShortsBody';
 host.className='esh-body';
 host.innerHTML=`
   <div class="esh-controls">
     <label>영상 사이즈<select data-esh-size><option value="1080">1080 × 1920 · 9:16</option><option value="720">720 × 1280 · 9:16</option></select></label>
     <label>등락률·문구<input data-esh-rate type="text" placeholder="예: 12% 급등"></label>
     <label>직접 쓴 멘트<textarea data-esh-script maxlength="1200" rows="5"></textarea></label>
   </div>
   <div class="esh-preview">
     <p class="esh-status" role="status" data-esh-status></p>
     <div class="esh-capture" data-esh-capture>
       <div class="esh-frame" data-esh-frame>
         <div class="esh-art" data-esh-art data-direction="flat" aria-label="쇼츠 세로 영상 프레임">
           <div class="esh-brand"><i></i> 개미 FM <span>·</span> 시장이 움직이는 순간</div>
           <div class="esh-info">
             <div class="esh-market" data-esh-market hidden></div>
             <h2 data-esh-subject>개미 FM</h2>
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
 const get=id=>host.querySelector('[data-esh-'+id+']');
 const button=head.querySelector('[data-esh-play]'), status=get('status'), art=get('art'), frame=get('frame'), capture=get('capture');
 const character=get('character'),size=get('size'),rate=get('rate'),script=get('script');
 const directText=()=>script.value.trim();
 const fold=head.querySelector('[aria-controls="editorialShortsBody"]');
 function open(value){
   host.hidden=!value;
   head.querySelectorAll('.esh-action').forEach(control=>{control.hidden=!value;});
   fold.setAttribute('aria-expanded',String(value));
   fold.setAttribute('aria-label','쇼츠 '+(value?'접기':'펼치기'));
   fold.title=fold.getAttribute('aria-label');
   if(value)requestAnimationFrame(scale);
   else stop();
 }
 fold.onclick=()=>open(host.hidden);
 function scale(){
   const w=Number(size.value)||1080,h=SIZES[w]||1920;
   art.style.setProperty('--esh-w',w+'px');art.style.setProperty('--esh-h',h+'px');
   if(frame.clientWidth)art.style.setProperty('--esh-scale',String(frame.clientWidth/w));
   art.dataset.captureWidth=String(w);art.dataset.captureHeight=String(h);
 }
 new ResizeObserver(scale).observe(frame);
 size.onchange=scale;rate.oninput=paint;
 script.oninput=()=>{ status.textContent=''; paint(); };
 function text(id,value){const node=get(id);node.textContent=value||'';node.hidden=!value;node.classList.toggle('esh-long',String(value||'').length>(id==='subject'?13:43));}
 function paint(){
   const current=directText()?null:selected?.meta;
   text('subject',current?.subject||'개미 FM');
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
   button.disabled=!selected&&!directText();
 }
 function setPhase(state,mouth){
   if(state==='mouth') { character.dataset.mouth=mouth;return; }
   const active=state==='loading'||state==='speaking';
   character.hidden=state!=='speaking';
   script.disabled=active;
   if(!active){play=null;character.dataset.mouth='closed';}
   button.textContent=active?'■ 정지':'▶ 재생';
   button.setAttribute('aria-pressed',String(active));
   status.textContent={failed:'음성 연결 실패. PC 음성 프로그램을 확인해 주세요.',busy:'뉴스 낭독을 먼저 멈춰 주세요.'}[state]||'';
 }
 function stop(){play?.stop();}
 button.onclick=()=>{
   if(play){stop();return;}
   const text=directText();
   if(!selected&&!text)return;
   const next=window.GaemiGTPNewsWidget?.playEditorialShort?.(selected?.article,setPhase,{directText:text});
   if(next){play=next;}else if(!window.GaemiGTPNewsWidget?.playEditorialShort)setPhase('failed');
 };
 head.querySelector('[data-esh-full]').onclick=async()=>{
   if(document.fullscreenElement===capture){await document.exitFullscreen();return;}
   try{if(!capture.requestFullscreen)throw Error();await capture.requestFullscreen();}
   catch(_){status.textContent='전체화면을 열 수 없어요. 세로판만 캡처해 주세요.';}
 };
 capture.addEventListener('fullscreenchange',()=>requestAnimationFrame(scale));
 capture.addEventListener('click',()=>{if(document.fullscreenElement===capture&&!button.disabled)button.click();});
 mounted={open,stop,paint,card,status,scale,hasScript:()=>Boolean(directText())};
 paint();scale();
}
function select(article,meta,{focus=false}={}){
 if(!article||!meta)return;
 const same=selected?.article.id===article.id&&selected?.article.published_at===article.published_at;
 if(!same&&!mounted?.hasScript())mounted?.stop();
 selected={article,meta};
 if(!mounted)return;
 if(!same)mounted.status.textContent='';
 mounted.paint();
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
