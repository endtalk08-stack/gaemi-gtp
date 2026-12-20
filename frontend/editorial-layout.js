(() => {
'use strict';
// Use the broadcast dock's three drop zones, explicit handles and drag threshold.
// Do not load the broadcast dock catalog, quote clients, or workspace storage.
const KEY = 'gaemiGTP_editorial_layout_v2';
const SIDES = ['left','right'], COLUMNS = ['left','center','right'];
const LABELS = {left:'왼쪽',center:'가운데',right:'오른쪽'};
const DRAG_THRESHOLD = 8;
window.mountEditorialLayout = desk => {
 const zones = Object.fromEntries(COLUMNS.map(side => [side,desk.querySelector('[data-widget-drop-zone="'+side+'"]')]));
 const controls = Object.fromEntries(SIDES.map(side => [side,document.getElementById('toggle-'+side)]));
 const toggle = document.getElementById('edit-layout');
 const message = document.getElementById('layout-status');
 const cards = new Map([...desk.querySelectorAll('[data-editorial-card]')].map(node => [node.dataset.editorialCard,node]));
 let saved = {}, previous = {};
 try {
   saved = JSON.parse(localStorage.getItem(KEY)||'{}')||{};
   if (!saved.open) previous = JSON.parse(localStorage.getItem('gaemiGTP_editorial_layout_v1')||'{}')||{};
 } catch (_) {}
 const open = Object.fromEntries(SIDES.map(side => [side,(saved.open||previous)[side]===true]));
 const order = {left:[],center:[],right:[]};
 const seen = new Set();
 for (const side of COLUMNS) {
   const list = saved.order?.[side];
   for (const id of Array.isArray(list)?list:[]) if(cards.has(id)&&!seen.has(id)) {
     order[side].push(id);seen.add(id);
   }
 }
 for (const [id,card] of cards) {
   const side = card.closest('[data-widget-drop-zone]')?.dataset.widgetDropZone || 'center';
   if (!seen.has(id)) order[side].push(id);
 }
 let editing = false, drag = null;
 function save() {
   try { localStorage.setItem(KEY,JSON.stringify({open,order})); return true; }
   catch (_) { message.textContent='이 브라우저가 배치 저장을 막고 있어요.';return false; }
 }
 function render() {
   desk.classList.toggle('is-layout-editing',editing);
   for (const side of COLUMNS) {
     const zone = zones[side], visible = editing || side==='center' || open[side];
     zone.hidden = !visible;
     desk.classList.toggle('is-'+side+'-open',visible);
     const stack = zone.querySelector('[data-editorial-stack]');
     let next = stack.firstElementChild;
     for (const id of order[side]) {
       const card = cards.get(id);
       if (card !== next) stack.insertBefore(card,next);
       next = card.nextElementSibling;
       for (const b of card.querySelectorAll('[data-editorial-move]')) {
         const current = b.dataset.editorialMove===side;
         b.disabled=current;
         b.setAttribute('aria-pressed',String(current));
       }
     }
     if (side!=='center') {
       const button=controls[side];
       button.disabled=editing;
       button.setAttribute('aria-expanded',String(visible));
       button.textContent=LABELS[side]+(visible?' 접기':' 열기');
     }
   }
   toggle.setAttribute('aria-pressed',String(editing));
   toggle.textContent=editing?'배치 완료':'배치 편집';
 }
 function move(id,side,before) {
   if (!cards.has(id)||!COLUMNS.includes(side)||before===id) return false;
   const from = COLUMNS.find(key => order[key].includes(id));
   const at = order[from].indexOf(id);
   if (from===side && (order[side][at+1]===before || (!before&&at===order[side].length-1))) return false;
   order[from].splice(at,1);
   const index = order[side].indexOf(before);
   order[side].splice(index<0?order[side].length:index,0,id);
   if (side!=='center') open[side]=true;
   render();
   if(save()) message.textContent=LABELS[side]+'에 배치했어요.';
   return true;
 }
 function targetAt(x,y,id) {
   const hit = document.elementFromPoint(x,y);
   const zone = hit?.closest('[data-widget-drop-zone]');
   if (!zone||!desk.contains(zone)) return null;
   const local = zone.querySelector('[data-editorial-stack]');
   const hovered = hit.closest('[data-editorial-card]');
   if (hovered?.dataset.editorialCard===id) return null;
   const before = [...local.children].find(card => {
     if (card.dataset.editorialCard===id) return false;
     const rect=card.getBoundingClientRect();
     return y < rect.top + rect.height/2;
   });
   return {side:zone.dataset.widgetDropZone,before:before?.dataset.editorialCard};
 }
 function highlight(side) {
   for (const key of COLUMNS) zones[key].classList.toggle('is-widget-drop-target',key===side);
 }
 function clear() {
   drag=null;
   desk.classList.remove('is-editorial-dragging');
   highlight();
 }
 toggle.disabled=false;
 toggle.onclick=()=>{
   editing=!editing;clear();
   message.textContent=editing?'뉴스 제목을 끌거나 이동할 칸을 선택하세요.':'';
   render();
 };
 for (const side of SIDES) controls[side].onclick=()=>{
   if (editing) return;
   open[side]=!open[side];render();save();
 };
 desk.addEventListener('click',event=>{
   const button=event.target.closest('[data-editorial-move]');
   if (!editing||!button) return;
   if (move(button.closest('[data-editorial-card]').dataset.editorialCard,button.dataset.editorialMove))
     toggle.focus();
 });
 desk.addEventListener('pointerdown',event=>{
   const handle=event.target.closest('[data-widget-drag-handle][data-editorial-handle]');
   if (!editing||drag||!handle||!event.isPrimary||event.button!==0) return;
   const id=handle.dataset.widgetDragHandle;
   if (!cards.get(id)?.contains(handle)) return;
   drag={id,pointerId:event.pointerId,x:event.clientX,y:event.clientY,active:false};
   handle.setPointerCapture?.(event.pointerId);
 });
 document.addEventListener('pointermove',event=>{
   if (drag?.pointerId!==event.pointerId) return;
   if (!drag.active && Math.hypot(event.clientX-drag.x,event.clientY-drag.y)<DRAG_THRESHOLD) return;
   drag.active=true;
   desk.classList.add('is-editorial-dragging');
   highlight(targetAt(event.clientX,event.clientY,drag.id)?.side);
 });
 document.addEventListener('pointerup',event=>{
   if(drag?.pointerId!==event.pointerId) return;
   const {id,active}=drag;
   const destination=active?targetAt(event.clientX,event.clientY,id):null;
   clear();
   if(destination)move(id,destination.side,destination.before);
 });
 document.addEventListener('pointercancel',event=>{if(drag?.pointerId===event.pointerId)clear();});
 document.addEventListener('lostpointercapture',event=>{if(drag?.pointerId===event.pointerId)clear();});
 window.addEventListener('blur',clear);
 render();
};
})();
