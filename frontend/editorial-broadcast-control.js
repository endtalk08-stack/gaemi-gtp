/* Same-origin broadcast-tab control; nothing is sent to a server or to OBS. */
(() => {
  'use strict';
  const query = new URLSearchParams(location.search);
  const admin = /^\/editorial(?:\.html)?\/?$/.test(location.pathname);
  const target = /^\/broadcast(?:\.html)?\/?$/.test(location.pathname) && query.get('editorial-control') === '1';
  if ((!admin && !target) || typeof BroadcastChannel !== 'function') return;
  const demo = query.get('editorial-demo') === '1' && (
    ['localhost', '127.0.0.1'].includes(location.hostname) || /^pr-\d+\.gaemigtp-main\.pages\.dev$/.test(location.hostname));
  const channel = new BroadcastChannel('gaemifm-editorial-control-v1');
  const client = crypto.randomUUID();
  const seen = new Set();
  const pending = new Map();
  let allowed = false, adminReady = false, onTargetState = null, lastTarget = null, controller = null;
  const listeners = new Set();
  const send = value => channel.postMessage({ ...value, v: 1, sender: client });
  const idOk = id => typeof id === 'string' && /^[a-z0-9-]{36}$/i.test(id);

  channel.addEventListener('message', event => {
    const msg = event.data;
    if (!msg || msg.v !== 1 || !idOk(msg.sender) || msg.sender === client || !idOk(msg.request)) return;
    if (admin && adminReady && msg.to === client) {
      if (msg.type === 'state' && msg.sender === lastTarget?.id && msg.request === lastTarget?.request) {
        listeners.forEach(fn => fn(msg.payload || {}));
        return;
      }
      const active = pending.get(msg.request);
      if (!active) return;
      if (msg.type === 'offer' && active.type === 'discover') {
        active.targets.set(msg.sender, msg.payload || {});
      } else if (msg.type === 'answer' && active.type === 'command' && msg.sender === active.target) {
        active.resolve(msg.payload || { ok: false, code: 'unavailable' });
      }
      return;
    }
    if (!target || !allowed || !window.GaemiGTPNewsWidget) return;
    if (msg.type === 'discover') {
      send({type:'offer',request:msg.request,to:msg.sender,payload:window.GaemiGTPNewsWidget.controlState()});
      return;
    }
    if (msg.type !== 'command' || msg.to !== client || seen.has(msg.request)) return;
    seen.add(msg.request);
    if (seen.size > 80) seen.delete(seen.values().next().value);
    void Promise.resolve().then(() => window.GaemiGTPNewsWidget.remoteControl(msg.payload))
      .catch(() => ({ok:false,code:'unavailable'}))
      .then(payload => {
        if (payload.ok && payload.running) controller = {id:msg.sender,request:msg.request};
        if (payload.ok && !payload.running) controller = null;
        send({type:'answer',request:msg.request,to:msg.sender,payload});
        onTargetState?.(payload);
      });
  });
  function discover() {
    const request = crypto.randomUUID();
    const targets = new Map();
    pending.set(request,{type:'discover',targets});
    send({type:'discover',request});
    return new Promise(resolve => setTimeout(() => {
      pending.delete(request);
      resolve(targets);
    }, 360));
  }
  async function command(value) {
    if (!admin || !adminReady) return {ok:false,code:'unavailable'};
    const offers = await discover();
    if (!offers.size) return {ok:false,code:'no_receiver'};
    if (offers.size !== 1) return {ok:false,code:'multiple_receivers'};
    const [id,state] = offers.entries().next().value;
    const payload = value.action === 'toggle'
      ? { ...value, action: state.running ? 'stop' : 'start' } : value;
    const request = crypto.randomUUID();
    return new Promise(resolve => {
      const finish = result => {
        clearTimeout(timeout);
        pending.delete(request);
        resolve(result);
      };
      const timeout = setTimeout(() => finish({ok:false,code:'no_answer'}), 12000);
      pending.set(request,{type:'command',target:id,resolve:finish});
      lastTarget = {id,request};
      send({type:'command',request,to:id,payload});
    });
  }
  function demoArticle() {
    const at = new Date(Math.floor(Date.now()/3600000)*3600000).toISOString();
    return {id:'editorial-demo-sample',title:'방송 낭독 확인용 예시 기사',summary:'이 문장은 연결을 확인하기 위한 예시입니다.',
      body:'이 문장은 연결을 확인하기 위한 예시입니다.',keyword:'편집국과 방송 화면 연결 테스트',
      category:'시장',source:'개미지티피',published_at:at,tickers:[]};
  }
  function attachTarget() {
    const workspace = document.querySelector('#mainContent');
    if (!workspace || document.getElementById('editorial-receiver')) return;
    const bar = document.createElement('aside');
    bar.id = 'editorial-receiver';
    bar.innerHTML = '<button type="button" aria-pressed="false">편집국 재생 허용</button><span role="status">이 방송 탭이 아직 연결되지 않았어요.</span>';
    const button = bar.querySelector('button');
    const status = bar.querySelector('span');
    button.addEventListener('click', () => {
      if (allowed) {
        allowed = false;
        controller = null;
        bar.classList.remove('is-ready');
        button.setAttribute('aria-pressed','false');
        button.textContent='편집국 재생 허용';
        status.textContent='편집국 제어를 끊었어요.';
        return;
      }
      if (!window.GaemiGTPNewsWidget) return;
      window.GaemiGTPWidgetDock?.add?.('news-feed');
      if (demo) window.GaemiGTPNewsWidget.setItems([demoArticle()]);
      allowed = true;
      bar.classList.add('is-ready');
      button.setAttribute('aria-pressed','true');
      button.textContent='편집국 연결 해제';
      status.textContent='같은 브라우저의 편집국이 이 탭을 제어할 수 있어요.';
    });
    onTargetState = result => { status.textContent = describe(result); };
    window.addEventListener('gaemi:editorial-audio', event => {
      if (!allowed) return;
      const result = event.detail;
      if (result?.code === 'speaking') status.textContent='방송 캐릭터가 읽고 있어요.';
      if (result?.code === 'finished') status.textContent='선택한 기사 낭독이 끝났어요.';
      if (result?.code === 'playback_failed') status.textContent='음성을 재생하지 못했어요. 방송 탭의 음성 설정을 확인해 주세요.';
      if (controller) send({type:'state',to:controller.id,request:controller.request,
        payload:{code:result?.code,running:window.GaemiGTPNewsWidget.controlState().running}});
    });
    workspace.prepend(bar);
  }
  function describe(result) {
    return ({
      ready:'방송 탭에서 읽을 준비가 됐어요.',
      queued:'현재 기사 뒤에 이어 읽도록 넣었어요.',
      stopped:'방송 탭의 뉴스 낭독을 멈췄어요.',
      no_receiver:'같은 브라우저의 방송 탭에서 ‘편집국 재생 허용’을 눌러 주세요.',
      multiple_receivers:'방송 탭이 두 개 이상 연결됐어요. 재생할 탭 하나만 허용해 주세요.',
      no_answer:'방송 탭에서 응답이 없어요. 그 탭을 확인해 주세요.',
      unavailable:'방송 탭을 제어할 수 없어요.',
      no_story:'방송 탭의 공개 뉴스에 이 기사가 없어요.',
      voice_unavailable:'방송 PC의 음성 서버가 아직 준비되지 않았어요.',
    })[result?.code] || '방송 탭 상태를 확인해 주세요.';
  }
  window.GaemiGTPEditorialRelay = {
    demo, demoArticle, command, describe,
    subscribe(fn){listeners.add(fn);return ()=>listeners.delete(fn);},
    enableAdmin: () => { if (admin) adminReady = true; },
    broadcastUrl: () => '/broadcast?editorial-control=1' + (demo ? '&editorial-demo=1' : ''),
  };
  if (target) {
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', attachTarget,{once:true});
    else attachTarget();
  }
})();
