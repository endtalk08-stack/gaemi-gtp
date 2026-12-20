(() => {
  'use strict';
  const $=id=>document.getElementById(id), state=$('obs-status');
  let ws=null, ready=false, active=null, pending=false, ids=new Map(), next=0;
  const allowed=new Set(['GetRecordStatus','StartRecord','StopRecord']);
  const sha=async input=>btoa(String.fromCharCode(...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(input)))));
  function update(){
    $('obs-start').disabled=!(ready&&!pending&&active===false);
    $('obs-stop').disabled=!(ready&&!pending&&active===true);
    $('obs-connect').textContent=ready?'연결 해제':'이 PC의 OBS 연결';
    if(ready)state.textContent=active===true?'OBS · 녹화 중':active===false?'OBS · 녹화 대기':'OBS · 상태 확인 중';
  }
  function command(name){
    if(!ready||ws?.readyState!==WebSocket.OPEN||!allowed.has(name))return Promise.reject(new Error('not_connected'));
    const id=String(++next);
    return new Promise((resolve,reject)=>{
      const timeout=setTimeout(()=>{ids.delete(id);reject(new Error('timeout'));},5000);
      ids.set(id,{resolve,reject,timeout});
      ws.send(JSON.stringify({op:6,d:{requestType:name,requestId:id}}));
    });
  }
  async function status(){const s=await command('GetRecordStatus');active=typeof s.outputActive==='boolean'?s.outputActive:null;update();}
  $('obs-connect').onclick=()=>{
    if(ws){ws.close();return}
    let password=$('obs-pass').value;$('obs-pass').value='';
    const fail='이 PC의 OBS에 연결하지 못했어요. WebSocket 설정, 비밀번호, 브라우저의 로컬 연결 허용을 확인해 주세요.';
    try{
      const client=new WebSocket('ws://127.0.0.1:4455','obswebsocket.json');ws=client;
      state.textContent='OBS 연결 중…';$('obs-connect').disabled=true;
      const deadline=setTimeout(()=>{if(!ready)client.close()},6000);
      client.onmessage=async event=>{
        try {
          if(client!==ws)return;
          const {op,d}=JSON.parse(event.data);
          if(op===0){
            const hello={rpcVersion:1,eventSubscriptions:64};
            if(d.authentication){
              if(!password){client.close();return;}
              hello.authentication=await sha((await sha(password+d.authentication.salt))+d.authentication.challenge);
            }else{password='';client.close();state.textContent='OBS WebSocket 인증을 켜고 다시 연결해 주세요.';return;}
            password='';client.send(JSON.stringify({op:1,d:hello}));
          }else if(op===2){clearTimeout(deadline);ready=true;$('obs-connect').disabled=false;update();await status();}
          else if(op===7){
            const p=ids.get(d.requestId);if(!p)return;ids.delete(d.requestId);clearTimeout(p.timeout);
            if(d.requestStatus.result)p.resolve(d.responseData||{});else p.reject(new Error('obs_command_failed'));
          }else if(op===5&&d.eventType==='RecordStateChanged'){active=typeof d.eventData.outputActive==='boolean'?d.eventData.outputActive:null;update();}
        }catch(_){state.textContent=fail;client.close();}
      };
      client.onclose=()=>{clearTimeout(deadline);password='';if(client!==ws)return;const was=ready;ws=null;ready=false;active=null;pending=false;for(const p of ids.values()){clearTimeout(p.timeout);p.reject(new Error('disconnected'))}ids.clear();$('obs-connect').disabled=false;update();state.textContent=was?'OBS 연결 해제 · 실제 녹화 상태는 OBS에서 확인하세요.':fail;};
      client.onerror=()=>{state.textContent=fail;};
    }catch(_){password='';state.textContent=fail;}
  };
  async function change(want){
    if(!ready||pending||active===want||active===null)return;
    pending=true;update();let failure=false;
    try{await command(want?'StartRecord':'StopRecord');}
    catch(_){failure=true;}
    try{await status();}catch(_){active=null;failure=true;}
    pending=false;update();
    if(failure||active!==want)state.textContent='녹화 상태를 확정하지 못했어요. OBS에서 확인해 주세요.';
  }
  $('obs-start').onclick=()=>void change(true);
  $('obs-stop').onclick=()=>void change(false);
})();
