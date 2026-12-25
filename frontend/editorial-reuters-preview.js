(() => {
'use strict';
const $=id=>document.getElementById(id);
const dialog=$('reuters-preview-dialog'),open=$('open-reuters-preview');
if(!dialog||!open)return;
let data=null,busy=false;
const status=$('reuters-preview-status'),rows=$('reuters-preview-rows'),button=$('reuters-preview-fetch');
const el=(tag,text)=>{const n=document.createElement(tag);n.textContent=text||'';return n;};
const errors={editor_access_required:'관리자 로그인 필요',ranking_incomplete:'시총 상위 30종목 조회 불완전',news_list_invalid:'뉴스 목록 응답 오류',body_unavailable:'API에서 본문을 제공하지 않는 기사입니다.',preview_service_unavailable:'테스트 서버 연결 실패',provider_key_missing:'API 인증키 미설정',busy:'다른 테스트 진행 중',article_mismatch:'기사 원문 ID 불일치',article_not_in_list:'목록에서 선택한 기사만 테스트할 수 있습니다.'};
async function call(action,payload){
 const r=await fetch('/admin/reuters-preview?action='+action,payload?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),cache:'no-store'}:{cache:'no-store'});
 const result=await r.json();
 if(!r.ok||!result.ok)throw Error(errors[result.error]||(result.provider_status?'API 오류 '+result.provider_status:result.error||'조회 실패'));
 return result;
}
function state(on){busy=on;button.disabled=on;for(const b of rows.querySelectorAll('button'))b.disabled=on;}
function render(){
 if(!data)return;
 rows.replaceChildren();
 button.textContent=data.fetched_at?'목록 다시 조회':'목록 조회';
 const stats=data.fetched_at?data.symbols.length+'종목 · '+data.items.length+'건 · 최근 24시간 '+data.items.filter(x=>Date.parse(x.published_at)>Date.now()-86400000).length+'건':'목록 조회 버튼을 누르면 로이터 뉴스 목록을 한 번 가져옵니다.';
 status.textContent=stats+(data.fetched_at?' · '+new Date(data.fetched_at).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'}):'');
 $('reuters-preview-symbols').textContent=data.symbols?.map(s=>s.split(':').pop()).join(' · ')||'';
 for(const item of data.items||[]){
   const card=el('article','');card.className='reuters-preview-row';
   card.append(el('div',new Date(item.published_at).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'})+' · '+item.symbols.map(s=>s.split(':').pop()).join(', ')),el('strong',item.title));
   const tools=el('div','');tools.className='reuters-preview-actions';
   const action=el('button','AI 요약 테스트');action.type='button';tools.append(action);
   if(item.url){const a=el('a','로이터 원문');a.href=item.url;a.target='_blank';a.rel='noopener noreferrer';tools.append(a);}
   const result=el('div','');result.className='reuters-preview-result';
   function show(ans){result.replaceChildren(el('p',ans.summary),el('small',ans.model+' · 입력 '+ans.source_chars+'자 · '+(ans.usage?.total_tokens??'–')+' 토큰'+(ans.finish_reason==='length'?' · 출력이 잘렸습니다.':'')+(ans.permission==='headline'?' · API 제공 본문 범위 요약':'')));action.textContent='요약 완료';}
   if(data.summaries?.[item.id])show(data.summaries[item.id]);
   action.onclick=async()=>{if(busy||data.summaries?.[item.id])return;state(true);result.textContent='선택한 기사만 요약 중…';try{const ans=await call('summary',{id:item.id});data.summaries ||= {};data.summaries[item.id]=ans;show(ans);}catch(e){result.textContent=e.message;}finally{state(false);}};
   card.append(tools,result);rows.append(card);
 }
}
open.onclick=async()=>{if(!dialog.open)dialog.showModal();if(data||busy)return;state(true);try{data=await call('snapshot');render();}catch(e){status.textContent=e.message;}finally{state(false);}};
$('close-reuters-preview').onclick=()=>dialog.close();
button.onclick=async()=>{if(busy)return;state(true);status.textContent='시총 순위와 로이터 목록 조회 중…';try{data=await call('list',{refresh:!!data?.fetched_at});render();}catch(e){status.textContent=e.message;}finally{state(false);}};
})();
