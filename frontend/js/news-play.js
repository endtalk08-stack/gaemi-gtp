/* Chat Play (개미FM 듣기, owner 2026-12-16): the play button next to the light/dark button
   reads the news articles Chat shows, top to bottom (newest first), with the device's own
   browser voice (the same reader as each article's speaker button). No TTS service or paid API.
   - The list is fixed when the button is pressed; news arriving while reading does not reorder it.
   - The article being read is marked and scrolled into view.
   - Pressing again (■) stops. Pressing ▶ again starts from the top.
   - An article's own speaker button, a new search or leaving the page stops it.
   - With no news on screen, it opens the all-news list and reads that.
   - While an article is read, its keyword shows in the big bottom caption, the same one the
     broadcast uses (news-widget.js), without 개미롱. Not while the broadcast reading is on. */
(function () {
  'use strict';
  if (window.GaemiGTPNewsPlay) return;
  // Broadcast: the top button is a true new-article live broadcast, never the
  // browser's Chat reader. Use the same TTS/character engine as the replay widget.
  if (window.GaemiGTPPageMode === 'broadcast') {
    const engine=()=>window.GaemiGTPNewsWidget;
    const toggle=()=>engine()?.toggleHeaderBroadcast?.();
    const stop=()=>engine()?.stopBroadcastReading?.();
    document.addEventListener('click',event=>{
      if(!event.target?.closest?.('[data-chat-play]'))return;
      event.preventDefault();void toggle();
    });
    window.addEventListener('pagehide',stop);
    window.GaemiGTPNewsPlay=Object.freeze({toggle,stop,isPlaying:()=>Boolean(engine()?.isHeaderLiveActive?.())});
    engine()?.updateHeaderBroadcastUI?.();
    return;
  }

  const GAP_MS = 400;          // short pause between two articles
  const LIST_WAIT_MS = 6000;   // how long to wait for the all-news list to appear
  const LIST_POLL_MS = 250;
  const READING_ATTR = 'data-chat-news-reading';
  const CATEGORY_INTROS = Object.freeze({
    '속보':'속보입니다.',
    '외신':'속보입니다.',
    '시장':'시장 뉴스입니다.',
    '종목':'종목 뉴스입니다.',
    '업종':'업종 뉴스입니다.',
    '섹터':'업종 뉴스입니다.',
    '테마':'테마 뉴스입니다.'
  });
  function articleSpeech(current,item,text) {
    if(window.GaemiGTPPageMode!=='news')return text;
    const category=String(item?.main_category||'').trim();
    const intro=CATEGORY_INTROS[category]||'';
    const changed=intro&&intro!==current.lastIntro;
    current.lastIntro=intro;
    return changed&&!String(text).trim().startsWith(intro)?intro+' '+text:text;
  }
  let run = null;
  let token = 0;
  let openingList = false;

  const reader = () => window.GaemiGTPReplySpeech;
  const supported = () => 'speechSynthesis' in window && typeof window.SpeechSynthesisUtterance !== 'undefined';

  function setButtons(playing, title) {
    document.querySelectorAll('[data-chat-play]').forEach(button => {
      button.setAttribute('aria-pressed', playing ? 'true' : 'false');
      button.setAttribute('aria-label', playing ? '뉴스 듣기 멈추기' : '화면의 뉴스 차례로 듣기');
      button.title = title || (playing ? '읽는 중 · 다시 누르면 멈춤' : '뉴스 듣기');
      button.querySelectorAll('[data-chat-play-icon]').forEach(icon => {
        const show = icon.getAttribute('data-chat-play-icon') === (playing ? 'stop' : 'play');
        icon.classList.toggle('hidden', !show);
      });
    });
  }
  function syncHomeSkip() {
    document.querySelectorAll('[data-home-news-skip]').forEach(button => {
      button.disabled = !run?.home || !run.items.length ||
        (button.getAttribute('data-home-news-skip') === 'previous' ? run.index <= 0 : run.index >= run.items.length - 1);
    });
  }
  const caption = () => window.GaemiGTPNewsWidget;
  // Home-only display of the article's saved taxonomy. No classification or data request.
  function clearHomeTaxonomy() {
    if(window.GaemiGTPPageMode!=='news')return;
    const node=document.querySelector('[data-home-play-taxonomy]');
    if(node){node.hidden=true;node.querySelectorAll('span[data-home-play-tag]').forEach(tag=>tag.textContent='');}
  }
  function showHomeTaxonomy(item) {
    if(window.GaemiGTPPageMode!=='news')return;
    const host=document.querySelector('#mainHeroView .gaemi-home-search');
    if(!host)return;
    const firstLabel=values=>Array.isArray(values)?(values.find(v=>typeof v==='string'&&v.trim())||'').trim():'';
    const sector=firstLabel(item?.related_sectors),theme=firstLabel(item?.related_themes);
    if(!sector&&!theme){clearHomeTaxonomy();return;}
    let node=host.querySelector('[data-home-play-taxonomy]');
    if(!node){
      node=document.createElement('div');
      node.className='fm-home-play-taxonomy';
      node.setAttribute('data-home-play-taxonomy','');
      node.setAttribute('role','group');
      node.setAttribute('aria-label','재생 중인 기사 분류');
      for(const kind of ['sector','theme']){
        const side=document.createElement('div');
        side.className='fm-home-play-taxonomy-side fm-home-play-taxonomy-side--'+kind;
        const tag=document.createElement('span');
        tag.setAttribute('data-home-play-tag',kind);
        side.append(tag);
        node.append(side);
      }
      host.append(node);
    }
    for(const [kind,label] of [['sector',sector],['theme',theme]]){
      const tag=node.querySelector('[data-home-play-tag="'+kind+'"]');
      tag.textContent=label;
      tag.style.setProperty('--fm-tag-units',String(Math.max(4,Array.from(label).length)));
    }
    node.hidden=false;
  }
  function showCaption(item, home) {
    try { caption()?.showChatCaption?.(item, home); } catch (_) { /* the caption is extra; reading goes on */ }
    try { if(home)showHomeTaxonomy(item);else clearHomeTaxonomy(); } catch (_) { /* reading goes on */ }
  }
  function hideCaption() {
    try { caption()?.hideChatCaption?.(); } catch (_) { /* no-op */ }
    try { clearHomeTaxonomy(); } catch (_) { /* no-op */ }
  }
  function clearMark() {
    document.querySelectorAll('[' + READING_ATTR + ']').forEach(node => node.removeAttribute(READING_ATTR));
  }
  function mark(article) {
    clearMark();
    if (!article?.isConnected) return;
    article.setAttribute(READING_ATTR, 'true');
    const still = window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches;
    try { article.scrollIntoView({ block: 'center', behavior: still ? 'auto' : 'smooth' }); } catch (_) { /* old browsers */ }
  }
  function end(title) {
    const finished = run;
    run = null;
    if (finished) {
      clearTimeout(finished.timer);
      finished.unsubscribe?.();
    }
    clearMark();
    hideCaption();
    setButtons(false, title);
    syncHomeSkip();
    return finished;
  }
  function stop() {
    const finished = end();
    // Our own reading is stopped too; its 'stopped' callback finds no run and does nothing.
    if (finished) reader()?.stop?.();
  }

  function readNext(current) {
    if (run !== current) return;
    if (current.index >= current.items.length) { end(); return; }
    const { article, text, item } = current.items[current.index];
    const mine = ++token;
    current.token = mine;
    mark(article);
    syncHomeSkip();
    showCaption(item, current.home);
    const started = reader()?.speak?.(articleSpeech(current,item,text), {
      onEnd(reason) {
        if (run !== current || current.token !== mine) return;
        if (reason === 'done') {
          hideCaption();
          current.timer = setTimeout(() => {
            if (run !== current || current.token !== mine) return;
            current.index += 1;
            readNext(current);
          }, GAP_MS);
        } else if (reason === 'error') {
          end('읽기 중단 · 다시 눌러 시작');
        } else {
          end(); // another reader (an article's speaker) took over
        }
      }
    });
    if (started === false) {
      // Nothing readable in this article: go on with the next one.
      current.index += 1;
      readNext(current);
    }
  }
  function jumpHome(direction) {
    const current = run;
    if (!current?.home || !current.items.length) return;
    const target = current.index + (direction === 'previous' ? -1 : 1);
    if (target < 0 || target >= current.items.length) return;
    clearTimeout(current.timer);
    current.token = ++token; // ignore the canceled utterance's callback
    reader()?.stop?.();
    current.index = target;
    readNext(current);
  }
  function start(items, home) {
    run = { items, index: 0, token: 0, timer: null, home };
    setButtons(true);
    readNext(run);
  }
  // iOS lets a page speak only from a tap. Speaking an empty line during the tap unlocks the
  // voice for the reading that starts once the all-news list has appeared.
  function unlockVoice() {
    try { window.speechSynthesis.speak(new window.SpeechSynthesisUtterance('')); } catch (_) { /* no-op */ }
  }
  function playableItems(home) {
    return (home ? window.GaemiGTPApp?.getHomeNewsArticlesForPlay?.() : window.GaemiGTPApp?.getNewsArticlesForPlay?.()) || [];
  }
  function waitForList(current, waited) {
    if (run !== current) return;
    const items = playableItems(current.home);
    if (items.length) {
      current.unsubscribe?.();
      current.unsubscribe = null;
      current.items = items;
      readNext(current);
      return;
    }
    if (waited >= LIST_WAIT_MS) { end('읽을 뉴스가 없습니다'); return; }
    current.timer = setTimeout(() => waitForList(current, waited + LIST_POLL_MS), LIST_POLL_MS);
  }

  function toggle(home = false) {
    if (run) { stop(); return; }
    if (!supported() || !reader()?.speak) {
      setButtons(false, '이 브라우저는 음성 읽기를 지원하지 않습니다');
      return;
    }
    // A home view may have no news consumer yet. Reuse the existing shared
    // subscription (which wakes its normal fetcher), then release once a list is fixed.
    const unsubscribe = home ? window.GaemiGTPNewsData?.subscribe?.(() => {}) : null;
    const items = playableItems(home);
    if (items.length) { unsubscribe?.(); start(items, home); return; }
    unlockVoice();
    if (!home) {
      openingList = true;
      try { window.GaemiGTPApp?.showAllNews?.(); } finally { openingList = false; }
    }
    run = { items: [], index: 0, token: 0, timer: null, home, unsubscribe };
    setButtons(true);
    waitForList(run, 0);
  }

  document.addEventListener('click', event => {
    const skip = event.target?.closest?.('[data-home-news-skip]');
    if (skip) {
      event.preventDefault();
      if (!skip.disabled) jumpHome(skip.getAttribute('data-home-news-skip'));
      return;
    }
    const button = event.target?.closest?.('[data-chat-play]');
    if (!button) return;
    event.preventDefault();
    toggle(button.hasAttribute('data-home-chat-play'));
  });
  // A new search or the all-news button replaces the list being read.
  window.addEventListener('gaemi:news-search', () => { if (!openingList) stop(); });
  window.addEventListener('pagehide', stop);

  window.GaemiGTPNewsPlay = Object.freeze({ toggle, stop, isPlaying: () => Boolean(run) });
}());
