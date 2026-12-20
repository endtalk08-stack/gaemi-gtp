(() => {
'use strict';
const $=id=>document.getElementById(id), endpoint='/admin/news';
const demo=new URLSearchParams(location.search).get('editorial-demo')==='1'&&(
 ['localhost','127.0.0.1'].includes(location.hostname)||/^pr-\d+\.gaemigtp-main\.pages\.dev$/.test(location.hostname));
let widgetReady=false;
function demoArticle(){
 const at=new Date(Math.floor(Date.now()/3600000)*3600000).toISOString();
 return {id:'editorial-demo-sample',title:'엔비디아 쇼츠 예시 기사',summary:'이 문장은 쇼츠 화면에서 읽는 예시 기사입니다.',
  body:'이 문장은 쇼츠 화면에서 읽는 예시 기사입니다. 실제 시세나 발표 자료가 아닙니다.',keyword:'AI 반도체 소식',issues:['AI 반도체 소식'],
  category:'종목',source:'개미지티피',published_at:at,tickers:['NVDA'],markets:['미국 증시'],related_sectors:['반도체'],related_themes:['AI 인프라']};
}
const errors={editor_access_required:'권한이 없어요. 기존 Cloudflare 로그인에서 관리자 계정으로 접속해 주세요.',editor_storage_unavailable:'기사 저장소에 연결할 수 없어요.',stale_story:'다른 창에서 기사가 바뀌었어요. 목록을 새로고침하세요.',not_found:'기사를 찾을 수 없어요. 자동 기사 목록에서 만료됐을 수 있어요.',title_required:'제목을 입력해 주세요.',invalid_source:'출처 링크는 https://로 입력해 주세요.',invalid_photo:'사진을 다시 선택해 주세요.',invalid_request:'요청이 너무 크거나 올바르지 않아요.'};
const states={draft:'초안',published:'공개',hidden:'숨김'};
let rows=[],current=null,filter='draft',photo64='',changed=false,busy=false,photoSession=0;
function note(s,error=false){
 $('notice').textContent=s;$('notice').dataset.error=String(error);
 if($('edit-dialog').open)$('edit-status').textContent=s;
}
async function api(body){
 if(demo){
  if(body)throw Error('preview_only');
  const item=demoArticle();
  return {ok:true,sources:{news:true,market:true},categories:['종목','시장','속보'],items:[{...item,id:adminKey(item),type:'auto',status:'published'}]};
 }
 const response=await fetch(endpoint,body?{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{cache:'no-store'});
 let data;try{data=await response.json()}catch(_){throw Error(response.status===403?'editor_access_required':'editor_storage_unavailable')}if(!response.ok||!data.ok)throw Error(data.error||'editor_storage_unavailable');return data}
function sayError(e){note(e.message==='preview_only'?'미리보기라 실제 기사에는 저장하거나 발행하지 않아요.':errors[e.message]||'작업을 끝내지 못했어요. 다시 확인해 주세요.',true)}
function dateText(s){return s?new Date(s).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'}):''}
function drawRows(){
 const query=$('search').value.trim().toLowerCase();const view=rows.filter(r=>{
   if(r.status !== filter)return false;
   return !query||[r.title,r.source,r.keyword].some(v=>String(v||'').toLowerCase().includes(query));});
 const frag=document.createDocumentFragment();
 for(const r of view.slice(0,150)){const e=document.createElement('button');e.type='button';e.className='row';e.setAttribute('aria-current',String(r.id===current?.id));
  const b=document.createElement('strong'), m=document.createElement('small');b.textContent=r.title;m.textContent=[r.source||'내 기사',states[r.status],dateText(r.published_at||r.updated_at)].filter(Boolean).join(' · ');
  e.append(b,m);e.onclick=()=>{if(allowLeave()) {$("drafts-dialog").close();openEditor(r)}};frag.appendChild(e);}
 if(!view.length){const t=document.createElement('p');t.className='hint';t.textContent='표시할 기사가 없어요.';frag.append(t)}
 $('rows').replaceChildren(frag);
}
function allowLeave(){return !changed||confirm('저장하지 않은 편집 내용이 있어요. 이 화면을 나갈까요?')}
function setPreview(src){const img=$('photo-preview');img.hidden=!src;if(src)img.src=src;else img.removeAttribute('src')}
function select(r){
 ++photoSession;current=r;changed=false;photo64='';
 const manual=r.type==='manual';$('form-title').textContent=r.id?'기사 편집':'내 기사 쓰기';$('source').textContent=manual?'개미 FM 직접 작성':r.source;
 $('article-state').textContent=states[r.status]||'';$('manual').hidden=!manual;$('publish').hidden=!manual;$('save').textContent=manual?'초안 저장':'수정 적용';
 $('hide').hidden=!r.id||r.status==='hidden'||r.status==='draft';$('restore').hidden=r.status!=='hidden';
 for(const name of ['title','body','keyword','tickers','url']) $(name).value=r[name]||'';
 $('category').value=Array.from($('category').options).some(x=>x.value===r.category)?r.category:'종목';
 $('photo').value='';$('remove').checked=false;$('remove-wrap').hidden=!r.photo;setPreview(r.photo?endpoint+'?photo='+encodeURIComponent(r.photo):'');drawRows();
}
function openEditor(row){
 select(row);$('edit-status').textContent='';
 if(!$('edit-dialog').open)$('edit-dialog').showModal();
 $('title').focus();
}
function makeNew(){openEditor({id:'',type:'manual',status:'draft',category:'종목',rev:''});}
function adminKey(item){
 const id=String(item.id||''), ts=String(item.published_at||'');
 if(id.startsWith('editor:'))return id;
 if(item.ai?.market && item.ai.asset)return 'market|'+item.ai.asset+'|'+ts;
 return 'macro|'+id+'|'+ts;
}
const fromWidget=item=>rows.find(row=>row.id===adminKey(item));
function installWorkspace(){
 const docBody=document.body,state=window.GaemiGTPWorkspaceState,shell=window.GaemiGTPWorkspaceShellState;
 const right=window.GaemiGTPRightPanelShell,left=window.GaemiGTPLeftPanelShell,dock=window.GaemiGTPWidgetDock;
 const saved=state.read();
 if(saved) {
   docBody.classList.toggle('left-market-open',saved.leftMarketOpen===true);
   docBody.classList.toggle('right-panel-open',saved.rightPanelOpen===true);
 }
 if(window.innerWidth<1024&&docBody.classList.contains('right-panel-open'))docBody.classList.remove('left-market-open');
 function refresh(){
   shell.apply();
   const l=docBody.classList.contains('left-market-open'),r=docBody.classList.contains('right-panel-open');
   for(const [id,expanded,label] of [['toggle-left',l,'왼쪽'],['toggle-right',r,'오른쪽']]){
     const el=$(id);el.setAttribute('aria-expanded',String(expanded));
     el.title=label+' 패널 '+(expanded?'닫기':'열기');el.setAttribute('aria-label',el.title);
   }
   $('widget-location').value=dock.getPlacement('news-feed');
 }
 function toggleLeft(){
   const willOpen=!docBody.classList.contains('left-market-open');
   if(willOpen&&window.innerWidth<1024) docBody.classList.remove('right-panel-open','right-panel-maximized');
   docBody.classList.toggle('left-market-open',willOpen);
   refresh();left.restoreLeftWidth();right.restorePanelWidth();
 }
 $('toggle-left').onclick=$('close-left').onclick=toggleLeft;
 $('toggle-right').onclick=$('close-right').onclick=()=>{right.toggle();refresh();};
 $('sidebarBackdrop').onclick=()=>{if(docBody.classList.contains('left-market-open'))toggleLeft();};
 $('widget-location').onchange=()=>{dock.move('news-feed',$('widget-location').value);refresh();};
 for(const id of ['toggle-left','toggle-right','widget-location'])$(id).disabled=false;
 window.addEventListener('gaemi:widget-placement',refresh);
 window.addEventListener('resize',refresh);
 window.workspaceUIReady=true;
 refresh();
 left.initializeLeftPanelResizer();right.initializeWorkspaceInteractions();
}
function startWidget(){
 if(widgetReady)return;
 widgetReady=true;
 window.GaemiGTPEditorialWidgets=Object.freeze({'news-feed':{title:'뉴스',required:true},'editorial-shorts':{title:'쇼츠',required:true,mount:window.GaemiGTPEditorialShorts.mount}});
 installWorkspace();
 $('open-drafts').disabled=false;
 const w=window.GaemiGTPNewsWidget;
 w.configureEditorial({
   selectForShorts:window.GaemiGTPEditorialShorts.select,
   canEdit:item=>Boolean(fromWidget(item)),
   edit:item=>{const row=fromWidget(item);if(row&&allowLeave())openEditor(row);},
   newArticle:()=>{if(allowLeave())makeNew();},
   onPlayback:code=>{
    const lines={speaking:'편집국에서 낭독 중이에요. 방송 탭과는 별개예요.',finished:'편집국 낭독을 마쳤어요.',stopped:'편집국 낭독을 멈췄어요.',no_story:'먼저 읽을 기사를 선택해 주세요.',playback_failed:'편집국에서 음성을 재생하지 못했어요.'};
    if(lines[code])note(lines[code],code==='playback_failed'||code==='no_story');
   }
 });
 window.GaemiGTPWidgetDock.initialize();
 if(demo)w.setItems([demoArticle()]);
 else w.mount();
}
async function load(keep=true){
 const data=await api();rows=data.items;
 $('category').replaceChildren(...data.categories.map(c=>new Option(c,c)));
 $('reload').disabled=false;
 const old=keep&&current?.id?rows.find(r=>r.id===current.id):null;
 if($('edit-dialog').open&&old)select(old);else drawRows();
 startWidget();
 if(demo){note('미리보기 · 예시 기사만 표시돼요. 실제 기사에는 저장하거나 발행하지 않아요.');return;}
 note(!data.sources.news||!data.sources.market?'일부 자동 기사 목록을 불러오지 못했어요. 내 기사는 관리할 수 있어요.':'준비됐어요. 저장한 초안은 자동으로 발행되지 않아요.');
}
function payload(action){return {action,id:current.id,rev:current.rev||'',title:$('title').value,body:$('body').value,keyword:$('keyword').value,
 category:$('category').value,tickers:$('tickers').value,url:$('url').value,remove_photo:$('remove').checked,...(photo64?{photo_b64:photo64}:{})}}
async function mutate(action){
 if(busy||!current)return;
 if(['save','publish','correct'].includes(action)&&!$('article').reportValidity())return;
 if(action==='publish'&&!confirm('이 기사를 뉴스사이트에 발행할까요?'))return;
 if(action==='hide'&&!confirm('이 기사만 뉴스사이트와 새 방송 목록에서 숨길까요?'))return;
 if(action==='restore'&&!confirm('이 기사를 목록에 다시 표시할까요?'))return;
 busy=true;for(const x of ['save','publish','hide','restore'])$(x).disabled=true;
 try{const result=await api(payload(action)), v=result.item, n=rows.findIndex(x=>x.id===v.id);
  if(n<0)rows.unshift(v);else rows[n]=v;select(v);
  const messages={save:'초안을 저장했어요. 공개 기사는 그대로예요.',publish:'사이트에 발행했어요. 잠시 뒤 공개 목록에 반영돼요.',correct:'수정을 적용했어요. 원래 기사 순서는 그대로예요.',hide:'숨겼어요. 필요하면 숨김 탭에서 복구할 수 있어요.',restore:'복구했어요.'};note(messages[action]);}
 catch(e){sayError(e)}finally{busy=false;for(const x of ['save','publish','hide','restore'])$(x).disabled=false}
}
async function choosePhoto(){
 const file=$('photo').files[0];if(!file)return;
 const stamp=++photoSession;if(file.size>15000000){$('photo').value='';note('15MB 이하의 사진을 선택해 주세요.',true);return;}
 const u=URL.createObjectURL(file),im=new Image();
 try{im.src=u;await im.decode();if(stamp!==photoSession)return;if(!im.naturalWidth||!im.naturalHeight)throw Error();
 const n=Math.min(1,1400/Math.max(im.naturalWidth,im.naturalHeight)), c=document.createElement('canvas');
 c.width=Math.max(1,Math.round(im.naturalWidth*n));c.height=Math.max(1,Math.round(im.naturalHeight*n));
 const dc=c.getContext('2d');dc.fillStyle='#fff';dc.fillRect(0,0,c.width,c.height);dc.drawImage(im,0,0,c.width,c.height);
 const src=c.toDataURL('image/jpeg',.76);const data=src.split(',')[1]||'';if(!data||data.length>730000)throw Error();
 photo64=data;changed=true;$('remove').checked=false;$('remove-wrap').hidden=false;setPreview(src);
 }catch(_){if(stamp===photoSession)note('이 사진을 읽지 못했어요. JPG·PNG 또는 WebP를 사용해 주세요.',true)}
 finally{URL.revokeObjectURL(u)}
}
$('article').onsubmit=e=>e.preventDefault();$('article').addEventListener('input',()=>{changed=true});
$('edit-close').onclick=()=>{if(allowLeave())$('edit-dialog').close()};
$('edit-dialog').addEventListener('cancel',e=>{if(!allowLeave())e.preventDefault();});
$('edit-dialog').addEventListener('close',()=>{changed=false;current=null;photo64='';++photoSession;drawRows();});
$('photo').onchange=()=>void choosePhoto();$('remove').onchange=()=>{if($('remove').checked){photo64='';$('photo').value='';setPreview('')}else if(current?.photo)setPreview(endpoint+'?photo='+encodeURIComponent(current.photo))};
$('open-drafts').onclick=()=>{if(!$('drafts-dialog').open){$('drafts-dialog').showModal();$('search').focus();}};
$('close-drafts').onclick=()=>$('drafts-dialog').close();
$('search').oninput=drawRows;document.querySelectorAll('[data-filter]').forEach(b=>b.onclick=()=>{filter=b.dataset.filter;document.querySelectorAll('[data-filter]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));drawRows()});
$('reload').onclick=()=>{if(allowLeave())void load().catch(sayError)};
$('save').onclick=()=>void mutate(current?.type==='manual'?'save':'correct');$('publish').onclick=()=>void mutate('publish');$('hide').onclick=()=>void mutate('hide');$('restore').onclick=()=>void mutate('restore');
void load(false).catch(sayError);
})();
