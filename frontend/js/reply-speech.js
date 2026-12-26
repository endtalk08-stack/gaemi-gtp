/* Reliable, browser-only Korean read-aloud; no TTS service or paid API. */
(function () {
  'use strict';
  if (window.GaemiGTPReplySpeech) return;

  const MAX_CHARS = 90; // Short enough to avoid Chrome's long-utterance cutoffs.
  const NEXT_DELAY_MS = 80;
  const HEALTH_CHECK_MS = 3000;
  const START_TIMEOUT_MS = 9000;
  let current = null;
  let sequence = 0;

  // Preserve every word and punctuation mark. Break at sentences/words where
  // possible; exceptionally long unspaced tokens are the only hard splits.
  function splitIntoChunks(input) {
    const text = String(input || '').replace(/\s+/g, ' ').trim();
    const result = [];
    let start = 0;
    while (start < text.length) {
      let end = Math.min(start + MAX_CHARS, text.length);
      if (end < text.length) {
        const part = text.slice(start, end);
        let best = -1;
        for (const marker of ['. ', '! ', '? ', '。 ', '！ ', '？ ', '… ', '; ']) {
          const found = part.lastIndexOf(marker);
          if (found >= Math.floor(MAX_CHARS * .35)) best = Math.max(best, found + marker.length);
        }
        if (best > 0) end = start + best;
        else {
          const lastSpace = part.lastIndexOf(' ');
          if (lastSpace >= Math.floor(MAX_CHARS * .35)) end = start + lastSpace + 1;
        }
      }
      const chunk = text.slice(start, end).trim();
      if (chunk) result.push(chunk);
      start = end;
      while (text[start] === ' ') start += 1;
    }
    return result;
  }

  function synth() { return window.speechSynthesis; }

  // Device/browser voices only. Do not change Supertonic or send news to a new service.
  const VOICE_PREF_KEY = 'gaemiGTP_news_reader_voice_v1';
  const voiceKey = voice => String(voice.voiceURI || voice.name || '');
  let selectedVoiceKey = '';
  try { selectedVoiceKey=window.localStorage?.getItem(VOICE_PREF_KEY)||''; } catch (_) {}
  function koreanVoices() {
    try {
      return [...(synth()?.getVoices?.()||[])].filter(v=>voiceKey(v)&&/^ko(?:[-_]|$)/i.test(v.lang||''));
    } catch (_) { return []; }
  }
  function chosenVoice() {
    if(window.GaemiGTPPageMode!=='news'||!selectedVoiceKey)return null;
    return koreanVoices().find(v=>voiceKey(v)===selectedVoiceKey)||null;
  }
  function saveVoice(key) {
    selectedVoiceKey=key;
    try { window.localStorage?.setItem(VOICE_PREF_KEY,key); } catch (_) {}
  }

  function isActive(job, utterance) {
    return current === job && (!utterance || job.utterance === utterance);
  }
  function clearTimers(job) {
    if (job.nextTimer != null) clearTimeout(job.nextTimer);
    if (job.healthTimer != null) clearInterval(job.healthTimer);
    job.nextTimer = null;
    job.healthTimer = null;
  }
  // onEnd tells the caller (Chat Play) how a reading ended: 'done', 'error' or 'stopped'.
  function notifyEnd(job, reason) {
    if (typeof job.onEnd !== 'function') return;
    try { job.onEnd(reason); } catch (_) { /* a caller error must not break the reader */ }
  }
  function finish(job, error) {
    if (!isActive(job)) return;
    current = null;
    clearTimers(job);
    job.utterance = null;
    if (job.button) {
      job.button.title = error ? '읽기 중단 · 다시 눌러 시작' : '소리 내어 읽기';
      job.button.setAttribute('aria-pressed', 'false');
    }
    notifyEnd(job, error ? 'error' : 'done');
  }
  function stop() {
    const previous = current;
    current = null; // Invalidate callbacks before cancel() emits 'interrupted'.
    sequence += 1;
    if (previous) {
      clearTimers(previous);
      previous.utterance = null;
      if (previous.button) {
        previous.button.title = '소리 내어 읽기';
        previous.button.setAttribute('aria-pressed', 'false');
      }
    }
    try { if ('speechSynthesis' in window) synth().cancel(); } catch (_) { /* unsupported */ }
    if (previous) notifyEnd(previous, 'stopped');
  }

  function schedule(job, wait, fn) {
    if (!isActive(job)) return;
    if (job.nextTimer != null) clearTimeout(job.nextTimer);
    job.nextTimer = setTimeout(() => {
      job.nextTimer = null;
      if (isActive(job)) fn();
    }, wait);
  }

  function recover(job, reason) {
    if (!isActive(job)) return;
    clearTimers(job);
    job.utterance = null; // Ignore cancel-generated callbacks.
    if (job.retries >= 1 || reason === 'not-allowed' || reason === 'language-unavailable' ||
        reason === 'voice-unavailable') {
      finish(job, true);
      return;
    }
    job.retries += 1; // Retry at most once; never skip unread text.
    try { synth().cancel(); } catch (_) { /* no-op */ }
    schedule(job, 180, () => speakChunk(job));
  }

  function speakChunk(job) {
    if (!isActive(job)) return;
    if (job.index >= job.chunks.length) {
      finish(job, false);
      return;
    }
    const utterance = new SpeechSynthesisUtterance(job.chunks[job.index]);
    utterance.lang = job.voice?.lang || 'ko-KR';
    if(job.voice)utterance.voice=job.voice;
    utterance.rate = 1;
    job.utterance = utterance;
    job.issuedAt = Date.now();
    utterance.onend = () => {
      if (!isActive(job, utterance)) return;
      clearTimers(job);
      job.utterance = null;
      job.index += 1;
      job.retries = 0;
      schedule(job, NEXT_DELAY_MS, () => speakChunk(job));
    };
    utterance.onerror = event => {
      if (!isActive(job, utterance)) return;
      recover(job, event?.error || 'speech-error');
    };
    try {
      synth().speak(utterance);
    } catch (_) {
      recover(job, 'speech-error');
      return;
    }
    // Some Chrome voices stop without onend/onerror. Only retry a stalled
    // chunk when the synthesis engine itself is no longer speaking.
    job.healthTimer = setInterval(() => {
      if (!isActive(job, utterance)) return;
      if (document.visibilityState === 'hidden') return;
      try {
        if (synth().paused) {
          synth().resume();
        } else if (!synth().speaking && Date.now() - job.issuedAt > START_TIMEOUT_MS) {
          recover(job, 'stalled');
        }
      } catch (_) { recover(job, 'speech-error'); }
    }, HEALTH_CHECK_MS);
  }

  // options.onEnd: same as speak(). Returns true when a reading started, false when it stopped one.
  function toggle(text, button, options = {}) {
    if (current && current.button === button) { stop(); return false; }
    return speak(text, {onEnd: options.onEnd, button});
  }

  // Always starts a new reading (stopping any other one). Returns false when nothing can be read.
  function speak(text, options = {}) {
    const button = options.button || null;
    stop(); // Only one reader may speak at a time, even across reply buttons and Chat Play.
    if (!('speechSynthesis' in window) || typeof SpeechSynthesisUtterance === 'undefined') {
      if (button) button.title = '이 브라우저는 음성 읽기를 지원하지 않습니다';
      return false;
    }
    const chunks = splitIntoChunks(text);
    if (!chunks.length) return false;
    const job = {id: ++sequence, chunks, voice:chosenVoice(), index: 0, retries: 0, utterance: null,
      button, nextTimer: null, healthTimer: null, issuedAt: 0,
      onEnd: typeof options.onEnd === 'function' ? options.onEnd : null};
    current = job;
    if (button) {
      button.title = '읽는 중 · 다시 누르면 멈춤';
      button.setAttribute('aria-pressed', 'true');
    }
    speakChunk(job);
    return true;
  }


  function mountVoicePicker() {
    if(window.GaemiGTPPageMode!=='news'||!('speechSynthesis' in window))return;
    // Always anchor the voice setting beside the original header player.
    const play=document.querySelector('.gaemi-chat-top [data-chat-play]')||document.querySelector('[data-chat-play]');
    if(!play||document.querySelector('[data-news-voice-picker]'))return;
    const wrap=document.createElement('div');
    wrap.className='fm-voice-picker';
    wrap.setAttribute('data-news-voice-picker','');
    wrap.innerHTML='<button type="button" class="icon-hit fm-voice-toggle" aria-label="뉴스 읽기 설정" title="뉴스 읽기 설정" aria-expanded="false" aria-controls="fmVoicePanel"><svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="5" cy="12" r="1.8"/><circle cx="12" cy="12" r="1.8"/><circle cx="19" cy="12" r="1.8"/></svg></button><div id="fmVoicePanel" class="fm-voice-panel" hidden><label for="fmVoiceSelect">뉴스 읽기 음성</label><select id="fmVoiceSelect" aria-label="뉴스 읽기 음성"></select><button type="button" class="fm-voice-preview">미리 듣기</button><p class="fm-voice-message" role="status" hidden></p></div>';
    play.after(wrap);
    const toggle=wrap.querySelector('.fm-voice-toggle');
    const panel=wrap.querySelector('.fm-voice-panel');
    const select=wrap.querySelector('select');
    const preview=wrap.querySelector('.fm-voice-preview');
    const message=wrap.querySelector('.fm-voice-message');
    let previewing=false;
    function setMessage(text) { message.textContent=text;message.hidden=!text; }
    function refreshVoices() {
      const voices=koreanVoices(),available=new Set();
      select.replaceChildren();
      const add=(value,label)=>{const o=document.createElement('option');o.value=value;o.textContent=label;select.appendChild(o);};
      add('','기본 한국어 음성');
      for(const voice of voices){
        const key=voiceKey(voice);if(available.has(key))continue;
        available.add(key);
        add(key,voice.name||key);
      }
      select.value=available.has(selectedVoiceKey)?selectedVoiceKey:'';
      if(!previewing)setMessage(!voices.length?'한국어 추가 음성이 아직 없거나 불러오는 중이야.':selectedVoiceKey&&!available.has(selectedVoiceKey)?'저장된 음성을 사용할 수 없어 기본 음성으로 읽어.':'');
    }
    function setOpen(open) {
      panel.hidden=!open;
      toggle.setAttribute('aria-expanded',String(open));
      if(open)refreshVoices();
    }
    toggle.addEventListener('click',()=>setOpen(panel.hidden));
    select.addEventListener('change',()=>{saveVoice(select.value);setMessage('');});
    preview.addEventListener('click',()=>{
      if(previewing){stop();return;}
      window.GaemiGTPNewsPlay?.stop?.();
      previewing=true;preview.textContent='미리 듣기 정지';setMessage('');
      const reset=reason=>{previewing=false;preview.textContent='미리 듣기';if(reason==='error')setMessage('이 음성을 재생하지 못했어. 다른 음성을 선택해 줘.');};
      if(!speak('안녕하세요. 지금 들어보고 있는 뉴스 음성입니다. 오늘의 시장 흐름과 주요 뉴스를 전해 드립니다.',{onEnd:reset}))reset('error');
    });
    document.addEventListener('click',e=>{if(!panel.hidden&&!wrap.contains(e.target))setOpen(false);});
    document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!panel.hidden){setOpen(false);toggle.focus();}});
    synth()?.addEventListener?.('voiceschanged',refreshVoices);
    refreshVoices();
  }

  window.addEventListener('pagehide', stop);
  window.GaemiGTPReplySpeech = Object.freeze({toggle, speak, stop, splitIntoChunks});
  if(document.readyState==='loading')document.addEventListener?.('DOMContentLoaded',mountVoicePicker,{once:true});
  else mountVoicePicker();
}());
