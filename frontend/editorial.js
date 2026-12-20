(() => {
'use strict';
const $=id=>document.getElementById(id), endpoint='/admin/news';
const errors={editor_access_required:'권한이 없어요. 기존 Cloudflare 로그인에서 관리자 계정으로 접속해 주세요.',editor_storage_unavailable:'기사 저장소에 연결할 수 없어요.',stale_story:'다른 창에서 기사가 바뀌었어요. 목록을 새로고침하세요.',not_found:'기사를 찾을 수 없어요. 자동 기사 목록에서 만료됐을 수 있어요.',title_required:'제목을 입력해 주세요.',invalid_tickers:'관련 종목은 종목 코드로 입력해 주세요. 예: NVDA, AMD',invalid_source:'출처 링크는 https://로 입력해 주세요.',invalid_photo:'사진을 다시 선택해 주세요.',invalid_request:'요청이 너무 크거나 올바르지 않아요.'};
const states={draft:'초안',published:'공개',hidden:'숨김'};
const relationFields=['related_sectors','related_themes','tickers','markets'];
const relationText=value=>Array.isArray(value)?value.join(', '):String(value||'');
let rows=[],current=null,filter='all',photo64='',changed=false,busy=false,selectedPhotoUrl='',audio=null,audioUrl='',abort=null,meter=null,ctx=null,frame=0,session=0,photoSession=0;
function note(s,error=false){$('notice').textContent=s;$('notice').dataset.error=String(error)}
async function api(body){const response=await fetch(endpoint,body?{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{cache:'no-store'});
 let data;try{data=await response.json()}catch(_){throw Error(response.status===403?'editor_access_required':'editor_storage_unavailable')}if(!response.ok||!data.ok)throw Error(data.error||'editor_storage_unavailable');return data}
function sayError(e){note(errors[e.message]||'작업을 끝내지 못했어요. 다시 확인해 주세요.',true)}
function dateText(s){return s?new Date(s).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'}):''}
function drawRows(){
 const query=$('search').value.trim().toLowerCase();const view=rows.filter(r=>{
   if(filter==='hidden' ? r.status!=='hidden' : r.status==='hidden')return false;
   if(['manual','auto'].includes(filter)&&r.type!==filter)return false;
   return !query||[r.title,r.source,r.keyword].some(v=>String(v||'').toLowerCase().includes(query));});
 const frag=document.createDocumentFragment();
 for(const r of view.slice(0,150)){const e=document.createElement('button');e.type='button';e.className='row';e.setAttribute('aria-current',String(r.id===current?.id));
  const b=document.createElement('strong'), m=document.createElement('small');b.textContent=r.title;m.textContent=[r.source||'내 기사',states[r.status],dateText(r.published_at||r.updated_at)].filter(Boolean).join(' · ');
  e.append(b,m);e.onclick=()=>{if(allowLeave()) select(r)};frag.appendChild(e);}
 if(!view.length){const t=document.createElement('p');t.className='hint';t.textContent='표시할 기사가 없어요.';frag.append(t)}
 $('rows').replaceChildren(frag);
}
function allowLeave(){return !changed||confirm('저장하지 않은 편집 내용이 있어요. 이 화면을 나갈까요?')}
function setPreview(src){const u=src||'';for(const id of ['photo-preview','stage-photo']){const img=$(id);img.hidden=!u;if(u)img.src=u;else img.removeAttribute('src')}}
function select(r){
 stopAudio(); ++photoSession; if(selectedPhotoUrl){URL.revokeObjectURL(selectedPhotoUrl);selectedPhotoUrl=''}current=r;changed=false;photo64='';
 const manual=r.type==='manual';$('form-title').textContent=r.id?'기사 편집':'내 기사 쓰기';$('source').textContent=manual?'개미 FM 직접 작성':r.source;
 $('article-state').textContent=states[r.status]||'';$('manual').hidden=!manual;$('publish').hidden=!manual;$('save').textContent=manual?'초안 저장':'수정 적용';
 $('hide').hidden=!r.id||r.status==='hidden'||r.status==='draft';$('restore').hidden=r.status!=='hidden';
 for(const name of ['title','body','keyword','url']) $(name).value=r[name]||'';
 for(const name of relationFields) $(name).value=relationText(r[name]);
 $('category').value=Array.from($('category').options).some(x=>x.value===r.category)?r.category:'종목';
 $('photo').value='';$('remove').checked=false;$('remove-wrap').hidden=!r.photo;setPreview(r.photo?endpoint+'?photo='+encodeURIComponent(r.photo):'');paintCaption();drawRows();
}
function makeNew(){select({id:'',type:'manual',status:'draft',category:'종목',rev:''});$('title').focus()}
async function load(keep=true){
 const data=await api();rows=data.items;
 $('category').replaceChildren(...data.categories.map(c=>new Option(c,c)));
 $('desk').hidden=false;$('reload').disabled=false;
 const old=keep&&current?.id?rows.find(r=>r.id===current.id):null;
 select(old||rows.find(r=>r.status!=='hidden')||{type:'manual',status:'draft',category:'종목',id:''});
 note(!data.sources.news||!data.sources.market?'일부 자동 기사 목록을 불러오지 못했어요. 내 기사는 관리할 수 있어요.':'준비됐어요. 저장한 초안은 자동으로 발행되지 않아요.');
}
function paintCaption(){$('caption').textContent=$('keyword').value.trim()||$('title').value.trim()||'기사 키워드'}
function payload(action){return {action,id:current.id,rev:current.rev||'',title:$('title').value,body:$('body').value,keyword:$('keyword').value,
 category:$('category').value,url:$('url').value,remove_photo:$('remove').checked,
 ...Object.fromEntries(relationFields.filter(name=>$(name).value!==relationText(current[name])).map(name=>[name,$(name).value])),
 ...(photo64?{photo_b64:photo64}:{})}}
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
function stopAudio(){
 session++;abort?.abort();abort=null;if(audio){audio.pause();audio.src='';audio=null}if(audioUrl){URL.revokeObjectURL(audioUrl);audioUrl=''}if(meter){meter.disconnect();meter=null}
 cancelAnimationFrame(frame);$('character').src='/character/talk/mouth_closed.webp';$('play').disabled=false;$('stop').disabled=true;
}
const voices={속보:'M1',시장:'F1',업종:'F1',종목:'F1'};
function voice(){
 const group=current?.source==='FinancialJuice'||current?.category==='속보'?'속보':['시장','지수','금리','정책','원자재','국제'].includes(current?.category)?'시장':['업종','테마','ETF'].includes(current?.category)?'업종':'종목';
 try {const v=JSON.parse(localStorage.getItem('gaemiGTP_news_anchor_voices_v1')||'{}')[group];if(/^[MF][1-5]$/.test(v))return v;}catch(_){}
 return voices[group];
}
async function play(){
 const title=$('title').value.trim(),body=$('body').value.trim();
 const text=(body===title||body.startsWith(title)?body:[title,body].filter(Boolean).join('. ')).trim();
 if(!text){note('먼저 제목이나 원고를 입력해 주세요.',true);return}
 stopAudio();paintCaption();const token=session;abort=new AbortController();$('play').disabled=true;$('stop').disabled=false;
 $('audio-note').textContent='음성을 준비 중이에요.';
 try {
   if(window.AudioContext){ctx ||= new AudioContext();await ctx.resume();}
   const res=await fetch('http://127.0.0.1:7788/v1/tts',{method:'POST',mode:'cors',targetAddressSpace:'loopback',
     headers:{'Content-Type':'application/json'}, body:JSON.stringify({text:text.slice(0,1200),voice:voice(),lang:'ko',response_format:'wav'}),signal:abort.signal});
   if(!res.ok)throw Error('tts');const blob=await res.blob();if(token!==session)return;
   audioUrl=URL.createObjectURL(blob);audio=new Audio(audioUrl);const playing=audio;
   const end=()=>{if(token!==session)return;stopAudio();$('audio-note').textContent='선택한 기사 낭독이 끝났어요.'};
   playing.addEventListener('ended',end,{once:true});playing.addEventListener('error',end,{once:true});
   if(ctx){meter=ctx.createAnalyser();meter.fftSize=256;const node=ctx.createMediaElementSource(playing);node.connect(meter);meter.connect(ctx.destination);}
   await playing.play();if(token!==session)return;
   const wave=new Uint8Array(256);let mouth='closed';
   const draw=()=>{if(token!==session||playing.paused)return;if(meter)meter.getByteTimeDomainData(wave);let v=0;
     if(meter){for(const x of wave)v+=(x-128)**2;v=Math.sqrt(v/wave.length)}
     const next=v>9?'open':v>2?'half':'closed';if(next!==mouth){mouth=next;$('character').src='/character/talk/mouth_'+mouth+'.webp'}frame=requestAnimationFrame(draw);};draw();
   $('audio-note').textContent=text.length>1200?'처음 1,200자를 낭독 중이에요.':'선택한 기사 한 건만 낭독 중이에요.';
 }catch(_){if(token===session){stopAudio();$('audio-note').textContent='방송 PC의 음성 서버에 연결하지 못했어요. 해당 PC에서 음성 서버를 켠 뒤 다시 시도해 주세요.';note($('audio-note').textContent,true)}}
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
$('article').onsubmit=e=>e.preventDefault();$('article').addEventListener('input',()=>{changed=true;paintCaption()});
$('photo').onchange=()=>void choosePhoto();$('remove').onchange=()=>{if($('remove').checked){photo64='';$('photo').value='';setPreview('')}else if(current?.photo)setPreview(endpoint+'?photo='+encodeURIComponent(current.photo))};
$('search').oninput=drawRows;document.querySelectorAll('[data-filter]').forEach(b=>b.onclick=()=>{filter=b.dataset.filter;document.querySelectorAll('[data-filter]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));drawRows()});
$('new').onclick=()=>{if(allowLeave())makeNew()};$('reload').onclick=()=>{if(allowLeave())void load().catch(sayError)};
$('save').onclick=()=>void mutate(current?.type==='manual'?'save':'correct');$('publish').onclick=()=>void mutate('publish');$('hide').onclick=()=>void mutate('hide');$('restore').onclick=()=>void mutate('restore');
$('play').onclick=()=>void play();$('stop').onclick=()=>{stopAudio();$('audio-note').textContent='이 창의 낭독만 멈췄어요.'};
function shoot(on){document.body.classList.toggle('shooting',on);$('unshoot').hidden=!on;}
$('shoot').onclick=()=>shoot(true);$('unshoot').onclick=()=>shoot(false);document.addEventListener('keydown',e=>{
  if(e.key==='Escape')shoot(false);
  if(e.code==='Space' && document.body.classList.contains('shooting') && !e.repeat && e.target.tagName!=='BUTTON'){
    e.preventDefault();
    if($('stop').disabled) void play(); else {$('stop').click();}
  }
});
['half','open'].forEach(x=>{const im=new Image();im.src='/character/talk/mouth_'+x+'.webp';});
void load(false).catch(sayError);
})();
