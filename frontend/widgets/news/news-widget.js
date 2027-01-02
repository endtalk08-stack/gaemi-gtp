/* Native News widget. UI modeled on the user-supplied compact news HTML. */
(function () {
  'use strict';
  const AI_CATEGORY = '움직임';
  const WHY_UP = '왜 올랐어?', WHY_DOWN = '왜 하락했어?';
  // 대분류 (always one row); all configured middle filters are available under every non-전체 tab.
  const MAIN = ['전체','속보','시장','업종','테마','종목'];
  const SUBS = {
    // 종목 소분류 in the order things happen: 일정 -> 의견 -> 실적 -> 기술적 -> 움직임 -> 수급 -> 회사 소식.
    // 기술적(민재 2026-12-19): 나중 키움 조건검색 기술적 뉴스 자리. 경영: 임원 인사·이사회·CEO 계약·기부 같은 회사 경영 소식.
    '종목': ['일정','투자의견','실적','어닝콜','기술적',WHY_UP,WHY_DOWN,AI_CATEGORY,'수급','계약','제품','재무','인수합병','경영','법률'],
    // 비트코인 칸은 이름만 가상자산(민재 2026-12-19). 분류 기준은 그대로, 관련 시장 이름 '비트코인'도 그대로.
    '시장': ['지수','가상자산','지표','금리','정책','국제','원자재']
  };
  SUBS['전체'] = [...SUBS['종목'], ...SUBS['시장'], '경제', 'ETF']; // Shared middle-filter vocabulary; not article reclassification.
  // Category names already stored with articles (older and longer ones) -> current 소분류.
  const LEGACY = {'실적 발표':'실적','실적 전망':'실적','실적·가이던스':'실적','증권사 평가':'투자의견',
    '계약·수주':'계약','계약·제휴':'계약','제품·기술':'제품','재무·주주환원':'재무','인수합병·경영':'인수합병',
    '법률·규제':'법률','수급·내부자':'수급','지수·마감':'지수','경제지표':'지표','연준·금리':'연준',
    '정책·규제':'정책','정책·관세':'정책','관세':'정책','국제정세':'국제','채권·환율':'채권','분석':AI_CATEGORY,
    '왜 움직였을까?':AI_CATEGORY,'코인':'ETF','왜 떨어졌어?':WHY_DOWN,'왜 하락했을까?':WHY_DOWN,'왜 올랐을까?':WHY_UP};
  // Display-only market grouping: keep source categories and keyword routing unchanged.
  // 외신 (FinancialJuice) rows keep 대분류 속보 and also take the 소분류 that the server's fixed
  // rules (backend/news_rules.py, no AI) saved as rule_category. Headlines with no rule label stay
  // in 외신 only; 실적 / 투자의견 wire rows stay there too, because our own news covers them.
  const wireSubOf = item => {
    const rule = String(item.rule_category || '').trim();
    const category = LEGACY[rule] || rule;
    if (!category || ['실적','투자의견','속보'].includes(category)) return '';
    if (category === 'ETF' && (item.markets || []).includes('비트코인')) return '가상자산';
    return category === '연준' || category === '채권' ? '금리' : category;
  };
  // Classify actual market analyses by their verified, stored direction.
  // Combined close reports may only use a direction explicitly saved by the quote validator.
  function marketDirection(item) {
    if (item?.source !== '개미지티피' || item.ai?.market !== true) return '';
    if (['usclose','krclose'].includes(item.ai.asset)) {
      return item.ai.market_direction === 'up' ? WHY_UP : item.ai.market_direction === 'down' ? WHY_DOWN : '';
    }
    const value = item.ai.unit === '%p' ? item.ai.change : item.ai.change_pct;
    return Number.isFinite(value) && value !== 0 ? (value > 0 ? WHY_UP : WHY_DOWN) : '';
  }
  const subOf = item => {
    if (item && item.source === 'FinancialJuice') return wireSubOf(item);
    const direction = marketDirection(item);
    if (direction) return direction;
    // All upcoming schedules share 일정; the actual release keeps its stored 지표/금리 category.
    if (item.category === '시장' &&
        (item.article_format === 'bitcoin_two_sentence_summary' || item.ai?.asset === 'btc')) return '가상자산';
    const category = LEGACY[item.category] || item.category;
    return category === '연준' || category === '채권' ? '금리' : category;
  };
  // 관련 시장 names (set by the server) -> the symbol each row will track.
  const MARKET_SYMBOLS = {'나스닥100':'QQQ','S&P500':'SPY','다우존스':'DIA','미 국채':'US10Y','달러':'DXY','WTI 유가':'WTI','금':'GOLD',
    '천연가스':'NG','필라델피아 반도체':'SOXX','비트코인':'BTC','코스피':'KOSPI','코스닥':'KOSDAQ'};
  const OWN_MAIN = ['ETF'];   // ETF + 비트코인 news: 대분류 업종 (no 소분류)
  // FinancialJuice wire news is 대분류 속보 only, whatever label it carries (owner 2026-12-06).
  const isThemeClose = item => item?.article_format === 'us_theme_close';
  const isSectorWhyUp = item => item?.source==='개미지티피' && ['us_sector_why_up','kr_sector_why_up','us_sector_why_down','kr_sector_why_down'].includes(item?.article_format) && item?.main_category==='업종' && [WHY_UP,WHY_DOWN].includes(LEGACY[item?.category] || item?.category);
  // A calendar event without a company ticker is a market schedule (Fed and macro).
  // The calendar's explicit corporate earnings keyword stays corporate even if its ticker is missing.
  const isMarketSchedule = item => item?.source === '개미지티피' && item.category === '일정' &&
    !(item.tickers || []).length && !item.ai?.alpaca && item.keyword !== '실적 발표 예정';
  const mainOf = item => isMarketSchedule(item) ? '시장' : isSectorWhyUp(item) ? '업종' : item?.source==='개미지티피' && item.ai?.market === true ? (OWN_MAIN.includes(item.category) ? '업종' : '시장') : item?.ai?.reuters && ['시장','종목','업종','테마'].includes(item.main_category) ? item.main_category : isThemeClose(item) ? '테마' : item?.editorial_manual && ['속보','시장','업종','테마','종목'].includes(item.category)
    ? item.category : (item && item.source === 'FinancialJuice') ? '속보' : OWN_MAIN.includes(subOf(item)) ? '업종' : (subOf(item) === '시장' || SUBS['시장'].includes(subOf(item))) ? '시장' : '종목';
  // The 시장 / 업종 / 종목 tab that also lists a 외신 row ('' when it has no rule label).
  const wireMainOf = item => {
    const category = wireSubOf(item);
    return !category ? '' : OWN_MAIN.includes(category) ? '업종'
      : SUBS['시장'].includes(category) ? '시장' : SUBS['종목'].includes(category) ? '종목' : '';
  };
  // 속보: every translated/external article (not written by 개미지티피), with or without a summary.
  const isForeign = item => Boolean(item) && item.source !== '개미지티피';
  // 속보 is the FinancialJuice wire only (owner 2026-12-06); Fed, White House and BEA stay under 시장.
  const isWire = item => Boolean(item) && item.source === 'FinancialJuice';
  // Real articles only: setItems() supplies news; 개미지티피 articles come from the AI loader.
  let items = [];
  const favoriteTickers = new Set();
  let query = '';
  let selected = '전체';
  let sub = '';
  let taxonomySelection = '';
  const replaySelection = new Map();
  const replayRef = item => JSON.stringify([String(item?.id||''),String(item?.published_at||'')]);
  let detailId = null,detailRef=null,detailTrail=[];
  let visible = Number.MAX_SAFE_INTEGER;
  const escape = value => String(value == null ? '' : value)
    .replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
    .replaceAll('"','&quot;').replaceAll("'",'&#039;');
  function widget() { return document.querySelector('[data-central-widget-id="news-feed"]'); }

  // Local Supertonic voice server: the broadcaster's own PC generates speech.
  const TTS_ENDPOINT = 'http://127.0.0.1:7788/v1/tts';
  const TTS_HEALTH_ENDPOINT = 'http://127.0.0.1:7788/v1/health';
  const VOICE_OPTIONS = [
    { value: 'M1', label: '남성 1 (M1)' },
    { value: 'M2', label: '남성 2 (M2)' },
    { value: 'M3', label: '남성 3 (M3)' },
    { value: 'M4', label: '남성 4 (M4)' },
    { value: 'M5', label: '남성 5 (M5)' },
    { value: 'F1', label: '여성 1 (F1)' },
    { value: 'F2', label: '여성 2 (F2)' },
    { value: 'F3', label: '여성 3 (F3)' },
    { value: 'F4', label: '여성 4 (F4)' },
    { value: 'F5', label: '여성 5 (F5)' }
  ];
  const BROADCAST_CATEGORIES = ['속보', '시장', '업종', '종목'];
  const DEFAULT_CATEGORY_VOICES = { 속보: 'M1', 시장: 'F1', 업종: 'F1', 종목: 'F1' };
  const categoryLabel = category => category === '속보' ? '외신' : category === '업종' ? '섹터' : category;
  const tabLabel = category => category === '테마' ? '업종' : categoryLabel(category);
  const IS_EDITORIAL = /^\/editorial(?:\.html)?\/?$/.test(window.location.pathname);
  const IS_BROADCAST_PAGE = !IS_EDITORIAL && window.GaemiGTPPageMode === 'broadcast';
  const VOICE_PREFS_KEY = IS_EDITORIAL ? 'gaemiGTP_editorial_anchor_voices_v1' : 'gaemiGTP_news_anchor_voices_v1';
  const EDITORIAL_MODE_KEY = 'gaemiGTP_editorial_read_mode_v1';
  const playMode = () => {
    if (!IS_EDITORIAL) return IS_BROADCAST_PAGE ? 'repeat' : 'live';
    try {
      const saved=localStorage.getItem(EDITORIAL_MODE_KEY);
      if (saved === 'live' || saved === 'repeat') return saved;
    } catch (_) {}
    return 'single';
  };
  function loadCategoryVoices() {
    const voices = { ...DEFAULT_CATEGORY_VOICES };
    try {
      const saved = JSON.parse(localStorage.getItem(VOICE_PREFS_KEY) || '{}');
      for (const category of BROADCAST_CATEGORIES) {
        if (VOICE_OPTIONS.some(option => option.value === saved?.[category])) {
          voices[category] = saved[category];
        }
      }
    } catch (_) {}
    return voices;
  }
  function saveCategoryVoices() {
    try { localStorage.setItem(VOICE_PREFS_KEY, JSON.stringify(broadcast.voiceByCategory)); } catch (_) {}
  }
  const broadcast = {
    running: false, ready: false, mode: playMode(), activeMode: null, source: 'widget', voiceByCategory: loadCategoryVoices(),
    settingsOpen: false, notice: '', queue: [], incomingQueue: [], seenKeys: new Set(), processing: false,
    rotateTimer: null, rotateList: [], rotateIndex: 0,
    lastSpokenCategory: null, lastSpokenAt: 0,
    audio: null, objectUrl: null, abortController: null, finishAudio: null, session: 0, repeatTimer: null,
    view: { selected: '전체', sub: '', taxonomySelection: '' },
    selectedReplay: null,
    previewing: false, previewCategory: null, previewSession: 0,
    previewController: null, previewAudio: null, previewObjectUrl: null, finishPreview: null
  };
  let deskControl = null;
  const isPlayActive = () => broadcast.running && broadcast.source !== 'header';
  const currentBroadcastMode = () => broadcast.activeMode || broadcast.mode;
  const isHeaderLiveActive = () => IS_BROADCAST_PAGE && broadcast.running && broadcast.source === 'header';
  function updateHeaderBroadcastUI() {
    if (!IS_BROADCAST_PAGE) return;
    const active=isHeaderLiveActive();
    document.querySelectorAll('[data-chat-play]').forEach(button=>{
      button.setAttribute('aria-pressed',String(active));
      button.setAttribute('aria-label',active?'생방송 정지':'생방송 시작');
      button.title=active?'생방송 중 · 다시 누르면 정지':(broadcast.source==='header'&&broadcast.notice?broadcast.notice:'생방송 시작');
      button.disabled=broadcast.previewing;
      button.querySelectorAll('[data-chat-play-icon]').forEach(icon=>{
        icon.classList.toggle('hidden',icon.getAttribute('data-chat-play-icon')!==(active?'stop':'play'));
      });
    });
  }
  const deskStory = () => detailId === null ? (allRows()[0] || null) : detailArticle();
  function broadcastIconMarkup() {
    return isPlayActive()
      ? '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="1.5"></rect></svg>'
      : '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l10-6.5z"></path></svg>';
  }
  function broadcastSettingsMarkup() {
    const locked = broadcast.running || broadcast.previewing;
    const label = isPlayActive() ? '방송 정지' : '방송 시작';
    const categoryVoices = BROADCAST_CATEGORIES.map(category => {
      const selectedVoice = broadcast.voiceByCategory[category] || DEFAULT_CATEGORY_VOICES[category];
      const previewing = broadcast.previewing && broadcast.previewCategory === category;
      return `<div class="gnw-broadcast-voice-row">
        <label class="gnw-broadcast-field">
          <span>${categoryLabel(category)} 앵커</span>
          <select class="gnw-broadcast-select" data-gnw-category-voice="${escape(category)}"
            aria-label="${escape(categoryLabel(category))} 앵커 목소리" ${locked ? 'disabled' : ''}>
            ${VOICE_OPTIONS.map(voice => `<option value="${voice.value}" ${selectedVoice === voice.value ? 'selected' : ''}>${voice.label}</option>`).join('')}
          </select>
        </label>
        <button type="button" class="gnw-broadcast-preview" data-gnw-voice-preview="${escape(category)}"
          aria-label="${escape(categoryLabel(category))} 앵커 목소리 미리 듣기" title="${escape(categoryLabel(category))} 앵커 목소리 미리 듣기"
          ${locked ? 'disabled' : ''}>${previewing ? '재생 중…' : '미리 듣기'}</button>
      </div>`;
    }).join('');
    // ▶ sits in the header next to the three dots (owner 2026-12-19): it reads the news of the tab
    // chosen in this widget. The three dots keep only the settings (방식, 앵커 목소리).
    return `<div class="gnw-broadcast-settings">
      <button type="button" class="gnw-settings-toggle gnw-play-button" data-gnw-broadcast
        aria-label="${label}" title="${label}" aria-pressed="${isPlayActive() ? 'true' : 'false'}" ${broadcast.previewing ? 'disabled' : ''}>
        ${broadcastIconMarkup()}
      </button>
      <button type="button" class="gnw-settings-toggle" data-gnw-settings-toggle
        aria-label="뉴스 방송 설정" title="뉴스 방송 설정"
        aria-expanded="${broadcast.settingsOpen ? 'true' : 'false'}">
        <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="5" cy="12" r="1.8"></circle><circle cx="12" cy="12" r="1.8"></circle><circle cx="19" cy="12" r="1.8"></circle></svg>
      </button>
      <div class="gnw-broadcast-menu" data-gnw-settings-menu role="group" aria-label="뉴스 방송 설정" ${broadcast.settingsOpen ? '' : 'hidden'}>
        <div class="gnw-broadcast-menu-title">뉴스 방송 설정</div>
        <label class="gnw-broadcast-field">
          <span>낭독 방식</span>
          <select class="gnw-broadcast-select" data-gnw-mode aria-label="낭독 방식" ${locked ? 'disabled' : ''}>
            ${IS_EDITORIAL ? '<option value="single">한 건 읽기</option>' : ''}
            <option value="live" ${broadcast.mode === 'live' ? 'selected' : ''}>생방송</option>
            <option value="repeat" ${broadcast.mode === 'repeat' ? 'selected' : ''}>재방송</option>
          </select>
        </label>
        <div class="gnw-broadcast-category-title">분류별 앵커 목소리</div>
        <div class="gnw-broadcast-voice-list">${categoryVoices}</div>
        <p class="gnw-broadcast-status" data-gnw-broadcast-status aria-live="polite" ${broadcast.notice ? '' : 'hidden'}>${escape(broadcast.notice)}</p>
      </div>
    </div>`;
  }
  // Mount once in the widget header, so list/detail refreshes never replace its controls.
  // The body fallback is for a standalone widget without a dock header.
  function mountBroadcastHeader() {
    const toggle = widget()?.querySelector('.gnw-head [data-news-toggle]');
    if (toggle && !toggle.parentElement.querySelector('[data-gnw-settings-toggle]')) {
      toggle.insertAdjacentHTML('beforebegin', broadcastSettingsMarkup());
      if (deskControl) toggle.parentElement.querySelector('.gnw-broadcast-settings')?.insertAdjacentHTML(
        'beforebegin', '<button type="button" class="gtp-editor-widget-action" data-gnw-editor-new>글쓰기</button>');
    }
  }
  function bodyBroadcastSettingsMarkup() {
    return widget()?.querySelector('.gnw-head [data-gnw-settings-toggle]') ? '' : broadcastSettingsMarkup();
  }
  function updateBroadcastUI() {
    updateHeaderBroadcastUI();
    const root = widget();
    const toggle = root?.querySelector('[data-gnw-settings-toggle]');
    const menu = root?.querySelector('[data-gnw-settings-menu]');
    const modeSelect = root?.querySelector('[data-gnw-mode]');
    const previewButtons = root?.querySelectorAll('[data-gnw-voice-preview]');
    const button = root?.querySelector('[data-gnw-broadcast]');
    const status = root?.querySelector('[data-gnw-broadcast-status]');
    const locked = broadcast.running || broadcast.previewing;
    if (toggle) toggle.setAttribute('aria-expanded', broadcast.settingsOpen ? 'true' : 'false');
    if (menu) menu.hidden = !broadcast.settingsOpen;
    if (modeSelect) {
      modeSelect.value = broadcast.mode;
      modeSelect.disabled = locked;
    }
    root?.querySelectorAll('[data-gnw-category-voice]').forEach(select => {
      const category = select.dataset.gnwCategoryVoice;
      select.value = broadcast.voiceByCategory[category] || DEFAULT_CATEGORY_VOICES[category] || 'M1';
      select.disabled = locked;
    });
    previewButtons?.forEach(previewButton => {
      const category = previewButton.dataset.gnwVoicePreview;
      const isPreviewing = broadcast.previewing && broadcast.previewCategory === category;
      previewButton.disabled = locked;
      previewButton.textContent = isPreviewing ? '재생 중…' : '미리 듣기';
    });
    if (button) {
      const label = isPlayActive() ? (deskControl ? '편집국 정지' : '방송 정지')
        : deskControl ? '편집국에서 읽기' : '방송 시작';
      button.setAttribute('aria-label', label);
      button.setAttribute('title', label);
      button.setAttribute('aria-pressed', isPlayActive() ? 'true' : 'false');
      button.disabled = broadcast.previewing;
      button.innerHTML = broadcastIconMarkup();
    }
    root?.querySelectorAll('[data-gnw-select],[data-gnw-clear-selection]').forEach(button=>{button.disabled=locked;});
    const detailChoice=root?.querySelector('[data-gnw-select]');
    if(detailChoice)detailChoice.hidden=!selectionAvailable();
    const singleButton = root?.querySelector('[data-gnw-editor-single]');
    if (singleButton && IS_EDITORIAL) {
      const selected = deskStory();
      const isThis = broadcast.running && broadcast.single && selected
        && broadcast.deskArticleKey === broadcastKey(selected);
      singleButton.textContent = isThis ? '■ 이 기사 정지' : '▶ 이 기사 읽기';
      singleButton.setAttribute('aria-pressed',String(Boolean(isThis)));
      singleButton.disabled=broadcast.previewing;
    }
    if (status) {
      status.textContent = broadcast.notice;
      status.hidden = !broadcast.notice;
    }
  }
  function stopVoicePreview() {
    ++broadcast.previewSession;
    broadcast.previewController?.abort();
    broadcast.previewController = null;
    if (broadcast.previewAudio) {
      try { broadcast.previewAudio.pause(); broadcast.previewAudio.currentTime = 0; } catch (_) {}
    }
    const finish = broadcast.finishPreview;
    broadcast.finishPreview = null;
    finish?.();
    if (broadcast.previewObjectUrl) URL.revokeObjectURL(broadcast.previewObjectUrl);
    broadcast.previewObjectUrl = null;
    broadcast.previewAudio = null;
    broadcast.previewCategory = null;
    broadcast.previewing = false;
  }
  async function previewBroadcastVoice(category) {
    if (broadcast.running || broadcast.previewing || !BROADCAST_CATEGORIES.includes(category)) return;
    stopVoicePreview();
    const session = ++broadcast.previewSession;
    const voice = broadcast.voiceByCategory[category] || DEFAULT_CATEGORY_VOICES[category];
    const controller = new AbortController();
    broadcast.previewController = controller;
    broadcast.previewCategory = category;
    broadcast.previewing = true;
    broadcast.notice = `${categoryLabel(category)} · ${voice} 목소리를 준비하고 있습니다.`;
    updateBroadcastUI();
    try {
      const response = await fetch(TTS_ENDPOINT, {
        method: 'POST', mode: 'cors', targetAddressSpace: 'loopback',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          text: '안녕하세요. 오늘의 주요 시장 뉴스와 증시 소식을 전해드리겠습니다.',
          voice, lang: 'ko', response_format: 'wav'
        }),
        signal: controller.signal
      });
      if (!response.ok) throw new Error('음성 생성 오류 (' + response.status + ')');
      const blob = await response.blob();
      if (session !== broadcast.previewSession) return;
      const objectUrl = URL.createObjectURL(blob);
      broadcast.previewObjectUrl = objectUrl;
      const audio = new Audio(objectUrl);
      broadcast.previewAudio = audio;
      await new Promise((resolve, reject) => {
        let settled = false;
        const done = () => {
          if (settled) return;
          settled = true;
          if (broadcast.finishPreview === done) broadcast.finishPreview = null;
          resolve();
        };
        const fail = () => {
          if (settled) return;
          settled = true;
          if (broadcast.finishPreview === done) broadcast.finishPreview = null;
          reject(new Error('미리 듣기 재생에 실패했습니다.'));
        };
        broadcast.finishPreview = done;
        audio.addEventListener('ended', done, { once: true });
        audio.addEventListener('error', fail, { once: true });
        Promise.resolve(audio.play()).catch(fail);
      });
      if (session === broadcast.previewSession) broadcast.notice = `${categoryLabel(category)} · ${voice} 미리 듣기가 끝났습니다.`;
    } catch (error) {
      if (session === broadcast.previewSession && error?.name !== 'AbortError') {
        broadcast.notice = error?.message || '목소리 미리 듣기에 실패했습니다.';
      }
    } finally {
      if (session === broadcast.previewSession) {
        broadcast.previewController = null;
        broadcast.previewAudio = null;
        if (broadcast.previewObjectUrl) URL.revokeObjectURL(broadcast.previewObjectUrl);
        broadcast.previewObjectUrl = null;
        broadcast.previewCategory = null;
        broadcast.finishPreview = null;
        broadcast.previewing = false;
        updateBroadcastUI();
      }
    }
  }
  // 투자의견 tags are stored without spaces ('목표주가상향'); shown as '목표주가 상향'.
  const spaceAnalystTag = tag => tag === '신규투자의견' ? '신규 투자의견'
    : tag.replace(/^(목표주가|투자의견)(상향|하향|유지|제시)$/, '$1 $2');
  const ownIssueText = value => spaceAnalystTag(String(value || '').replace(/^#+/, '').trim());
  function koreanParticle(word, kind) {
    const last = String(word || '').slice(-1);
    const code = last >= '가' && last <= '힣' ? (last.charCodeAt(0) - 0xAC00) % 28 : 0;
    if (kind === 'topic') return code ? '은' : '는';
    return code && code !== 8 ? '으로' : '로';
  }
  function ownNewsIssues(item, legacySummary) {
    const original = (item.issues || []).map(ownIssueText).filter(Boolean);
    const detailed = original.some(tag => !['투자의견', '실적'].includes(tag));
    if (detailed || !legacySummary) return original;
    const text = String(legacySummary);
    if (item.category === '투자의견') {
      const tags = [];
      const target = /목표주가[\s\S]{0,180}?(올렸|상향했|내렸|하향했|내려갔|올라갔)(?:어요|다)/.exec(text);
      const oldTitle = String(item.title || '');
      const targetAction = /목표주가\s*(상향|하향|유지|제시)/.exec(oldTitle)?.[1]
        || (target?.[1] === '올렸' || target?.[1] === '상향했' || target?.[1] === '올라갔' ? '상향'
          : target ? '하향' : '');
      if (targetAction) tags.push('목표주가' + targetAction);
      if (/투자의견[^.]*유지/.test(text)) tags.push('투자의견유지');
      else if (/투자의견[^.]*(?:내렸|낮췄|하향)/.test(text)) tags.push('투자의견하향');
      else if (/투자의견[^.]*올렸|투자의견[^.]*높였|투자의견[^.]*상향/.test(text)) tags.push('투자의견상향');
      else if (/투자의견[^.]*(?:신규|새로 시작|새로 제시)/.test(text)) tags.push('신규투자의견');
      return tags.length ? tags : original;
    }
    if (item.category === '실적') {
      const outcomes = [];
      const tags = [];
      for (const [label, pattern] of [
        ['EPS', /EPS[\s\S]{0,180}?(예상과 같았|높았|낮았)(?:어요|다)/],
        ['매출', /매출[\s\S]{0,180}?(예상과 같았|높았|낮았)(?:어요|다)/]
      ]) {
        const match = pattern.exec(text);
        if (!match) continue;
        const outcome = match[1] === '높았' ? '상회' : match[1] === '낮았' ? '하회' : '부합';
        outcomes.push(outcome);
        tags.push(label + '예상치' + outcome);
      }
      if (outcomes.length && outcomes.every(value => value === outcomes[0])) tags.unshift('실적예상치' + outcomes[0]);
      return tags.length ? ['실적', ...tags] : original;
    }
    return original;
  }
  function shortIndicatorIssueName(name) {
    const aliases = {
      '연준 기준금리 결정': '금리 결정',
      '시간당 평균임금': '평균임금',
      '경제활동참가율': '경제활동률',
      'JOLTs 구인건수': 'JOLTs 구인',
      '소비자물가': 'CPI',
      '생산자물가': 'PPI',
      'PCE 물가': 'PCE',
      '필라델피아 연은 제조업지수': '필라델피아 제조업',
      '뉴욕 엠파이어 제조업지수': '뉴욕 제조업',
      '댈러스 연은 제조업지수': '댈러스 제조업',
      '미시간대 소비자심리': '미시간 소비심리',
      '미시간대 1년 기대인플레이션': '1년 기대물가',
      '월간 재정수지': '재정수지',
      '2년물 국채 입찰': '2년물 입찰',
      '10년물 국채 입찰': '10년물 입찰',
      '30년물 국채 입찰': '30년물 입찰',
    };
    const period = name.match(/ (전월비|전년비)$/u);
    const base = period ? name.slice(0, -period[0].length) : name;
    return (Object.hasOwn(aliases, base) ? aliases[base] : base) + (period ? period[0] : '');
  }
  function isIndicatorPair(item) { return item?.source === '개미지티피' && ['indicator_release_pair','indicator_schedule_pair'].includes(item.article_format); }
  function indicatorIssueText(item, value) {
    const label = ownIssueText(value);
    if (isIndicatorPair(item)) return label;
    if (item?.category !== '지표' || item?.source !== '개미지티피') return label;
    const title = String(item.title || '');
    const forecast = title.match(/예상(?:\s*\([^)]*\))?보다[^。]{0,100}?(높았다|낮았다)/u);
    const previous = title.match(/이전\s*\([^)]*\)보다[^。]{0,100}?(높아졌다|낮아졌다)/u);
    let comparison = '';
    if (/예상과\s*같았다/u.test(title)) comparison = '예상 부합';
    else if (forecast) comparison = forecast[1] === '높았다' ? '예상 상회' : '예상 하회';
    else if (previous) comparison = previous[1] === '높아졌다' ? '이전치 상회' : '이전치 하회';
    else if (/이전\s*\([^)]*\)(?:과|와)\s*같았다/u.test(title)) comparison = '이전치 부합';
    if (!comparison) return label;
    const match = title.match(/^미국\s+(.+?)(?:은|는)\s+(?=[+\-−]?\d)/u);
    let name = match ? match[1].replace(/\s*\((전월비|전년비)\)/g, ' $1').replace(/\s*\([^)]*\)/g, '').trim() : label.replace(/\s+(?:(?:예상|이전치)\s*(?:상회|하회|부합)|발표)$/, '');
    name = name.replace(/^신규 실업수당 청구$/, '신규 실업수당').replace(/^(?:연속|계속) 실업수당 청구$/, '계속 실업수당');
    name = shortIndicatorIssueName(name);
    return name ? name + ' ' + comparison : label;
  }
  const isKrPopularSurge = item => item?.source === '개미지티피' && item?.article_format === 'kr_popular_surge';
  const isUsPopularSurge = item => item?.source === '개미지티피' && item?.article_format === 'us_popular_surge';
  const isPopularSurge = item => isKrPopularSurge(item) || isUsPopularSurge(item);
  const isFreeMarketSummary = item => item?.ai?.market === true && (item.article_format === 'market_free_summary' || item.ai.asset === 'usclose');
  const isLongFeatureArticle = item => ['kr_popular_published_summary','us_popular_close'].includes(item?.article_format) && [WHY_UP,WHY_DOWN].includes(LEGACY[item?.category] || item?.category);
  const isKrPopularArticle = item => item?.article_format === 'kr_ipo' || item?.article_format === 'kr_popular_published_summary' || item?.article_format === 'us_popular_close' || isPopularSurge(item);
  function prepareOwnFlash(item) {
    if (!item || item.source !== '개미지티피' || item.ai?.alpaca || isKrPopularArticle(item) || isIndicatorPair(item) || isThemeClose(item) || isSectorWhyUp(item)) return item;
    const summary = String(item.summary || '').trim();
    const copy = { ...item, issues: ownNewsIssues(item, summary) };
    if (!summary) return copy;
    let headline = summary;
    if (item.category === '투자의견') {
      headline = headline.replace(/\s+\((?:증권사|애널리스트 평균)[^)]*\)\s*$/, '').trim();
      headline = headline.replace(/^([^,]+),\s+(.+?)\s+목표주가/, '$1 증권사가 $2의 목표주가');
      headline = headline.replace(/^([^,]+),\s+(.+?)\s+투자의견/, '$1 증권사가 $2 투자의견');
      headline = headline.replace(/투자의견\s+'([^']+)'(?:를|을)\s*유지했(어요|다)\./g,
        (_, rating, end) => '투자의견 ' + rating + koreanParticle(rating, 'topic') + ' 유지했' + end + '.');
      headline = headline.replace(/투자의견은\s+'([^']+)'에서\s+'([^']+)'(?:으로|로)\s*내렸(어요|다)\./g,
        (_, from, to, end) => '투자의견을 ' + from + '에서 ' + to + koreanParticle(to, 'ro') + ' 낮췄' + end + '.');
      headline = headline.replace(/투자의견은\s+'([^']+)'에서\s+'([^']+)'(?:으로|로)\s*올렸(어요|다)\./g,
        (_, from, to, end) => '투자의견을 ' + from + '에서 ' + to + koreanParticle(to, 'ro') + ' 높였' + end + '.');
    } else if (item.category === '실적') {
      headline = headline.replace(/\s+\((?:EPS|매출)[^)]*\)\s*$/, '').trim();
    } else if (item.category === '지표') {
      headline = headline.replace(/\s+\(발표 [^)]*\)\s*$/, '').trim();
    } else if (item.category === '재무') {
      headline = headline.replace(/\s+\(자료: TradingView\)\s*$/, '').trim();
      if (item.keyword === 'IPO') {
        const company = String(item.title || '').match(/^(.*\([A-Z][A-Z0-9.]*\))/)?.[1]
          || String(item.title || '').split(',')[0].trim();
        if (company && headline) headline = company + '가 ' + headline;
      }
    }
    // A scheduled alert already carries the full time/forecast in its summary.
    if (headline) {
      copy.title = headline;
      copy.summary = '';
      copy.body = '';
    }
    return copy;
  }
  function normalize(raw,index) {
    if (!raw || typeof raw.title !== 'string' || !raw.title.trim()) return null;
    const category = String(raw.category || raw.cat || '종목');
    return prepareOwnFlash({
      id: String(raw.id ?? raw.url ?? index), category,
      rule_category: String(raw.rule_category || ''),
      main_category: String(raw.main_category || ''),
      sector_code: String(raw.sector_code || ''),
      sector_name: String(raw.sector_name || ''),
      title: raw.title.trim(),
      summary: String(raw.summary || raw.description || (raw.body ? String(raw.body).slice(0,220) : '')),
      body: String(raw.article_body || raw.content || raw.body || ''),
      body_only: raw.body_only === true,
      article_format: String(raw.article_format || ''),
      stock_name: String(raw.stock_name || ''),
      indicator_intro: typeof raw.indicator_intro === 'string' ? raw.indicator_intro : '',
      time: String(raw.time || ''), published_at: String(raw.published_at || raw.publishedAt || raw.pubDate || raw.date || ''),
      translated_at: String(raw.translated_at || raw.translatedAt || ''),
      source: String(raw.source || raw.publisher || ''),
      url: typeof raw.url === 'string' && /^https:\/\//.test(raw.url) ? raw.url : '',
      tickers: Array.isArray(raw.tickers) ? raw.tickers.filter(x=>typeof x === 'string').slice(0,20) : [],
      issues: Array.isArray(raw.issues) ? raw.issues.filter(x=>typeof x === 'string').slice(0,20) : [],
      stock_classifications: Array.isArray(raw.stock_classifications)?raw.stock_classifications:[],
      related_classifications: raw.related_classifications || null,
      related_sectors: taxonomyLabels(raw, 'related_sectors'),
      related_themes: taxonomyLabels(raw, 'related_themes'),
      industries: Array.isArray(raw.industries) ? raw.industries.filter(x=>typeof x === 'string').slice(0,20) : [],
      markets: Array.isArray(raw.markets) ? raw.markets.filter(x=>typeof x === 'string').slice(0,20) : [],
      keyword: String(raw.keyword || '')
    });
  }
  function alpacaAnalysisTimeText(item) {
    const date = new Date(item.ai_analyzed_at || '');
    if (Number.isNaN(date.getTime())) return '';
    return new Intl.DateTimeFormat('ko-KR', {
      timeZone: 'Asia/Seoul', hour: '2-digit', minute: '2-digit', hour12: false
    }).format(date);
  }
  function timeText(item) {
    if (item?.ai?.alpaca) return alpacaAnalysisTimeText(item);
    if (!isWire(item) && item.time) return item.time;
    if (!item.published_at) return '';
    const date=new Date(item.published_at);
    if (Number.isNaN(date.getTime())) return '';
    return new Intl.DateTimeFormat('ko-KR',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false,timeZone:'Asia/Seoul'}).format(date);
  }
  // Real articles: setItems() news plus translated US macro headlines (연준·백악관·경제지표).
  const macro = () => window.GaemiGTPUsMacroNews;
  function currentItems() {
    const extra = (macro()?.newsItems() || []).map(prepareOwnFlash);
    return extra.length ? [...items, ...extra].sort((a,b)=>(Date.parse(b.published_at)||0)-(Date.parse(a.published_at)||0)) : items;
  }
  // Bare metric labels are not news unless the article supplies meaningful content.
  // Match whole labels, not keywords, so actual numbers and event headlines survive.
  const bareMetricTitles = [
    /^(?:미국\s*)?(?:연준|연방준비제도|FOMC)\s*(?:의\s*)?금리\s*결정\s*확률$/i,
    /^S\s*&\s*P\s*500\s*(?:종목명|종목|구성\s*종목|개별\s*종목)?\s*내재\s*변동성$/i,
    /^(?:미국|미)\s*(?:\d+\s*년물\s*)?국채\s*(?:수익률|금리)$/i,
    /^(?:fed(?:eral reserve)?|fomc)\s+(?:interest\s+)?rate\s+decision\s+probabilit(?:y|ies)$/i,
    /^s\s*&\s*p\s*500\s*(?:(?:stock|constituent)\s+names?\s+|names?\s+)?implied\s+volatility$/i,
    /^u\.?s\.?\s+(?:\d+[- ]year\s+)?treasury\s+yields?$/i
  ];
  function isBareMetric(item) {
    if (String(item.summary || '').trim() || String(item.body || '').trim()) return false;
    const title = String(item.title || '').normalize('NFKC').replace(/&amp;/gi, '&')
      .replace(/[\s:：.!。]+$/u, '').trim();
    return bareMetricTitles.some(pattern => pattern.test(title));
  }
  const normalizeNewsSearch = value => {
    const raw = String(value || '').trim().toLowerCase();
    const symbol = raw.replace(/^[$#]/, '').replace(/\.(?:o|n|k)$/i, '').toUpperCase();
    return ['GOOG','GOOGL','GOOGLE','ALPHABET'].includes(symbol) ? 'alphabet' : raw;
  };
  // Taxonomy is an additional view of existing articles, never a new source or broadcast category.
  const taxonomyField = (tab = selected) => tab === '업종' ? 'related_sectors' : tab === '테마' ? 'related_themes' : '';
  // 섹터·테마 tabs list only news the site writes for them (owner 2026-12-17): our own 업종 news
  // (ETF category). Stock news (analyst, earnings, Alpaca), wire and other outside articles keep
  // their sector/theme labels but stay in their own tabs, so one article never shows in both.
  const ownSectorThemeNews = item => !isForeign(item) && (mainOf(item) === '업종' || isThemeClose(item) || (item?.ai?.reuters && mainOf(item) === '테마'));
  function articleTaxonomyLabels(item,kind) {
    const field=kind==='sector'?'sectors':'industries';
    // Existing archives may predate the new projection. Do not erase their search metadata.
    const values=item?.related_classifications ? item.related_classifications[field] : item?.[kind==='sector'?'related_sectors':'related_themes'];
    return Array.isArray(values)?[...new Set(values.filter(x=>typeof x==='string'&&x.trim()).map(x=>x.trim()))]:[];
  }
  function taxonomyLabels(item, field) {
    return Array.isArray(item?.[field])
      ? [...new Set(item[field].filter(x => typeof x === 'string').map(x => x.trim()).filter(Boolean))]
      : [];
  }
  function eligibleNews(item) {
    // 실적·투자의견 come from our own news; translated ones in these 소분류 are not shown.
    return !isBareMetric(item) && !(isForeign(item) && ['실적','투자의견'].includes(subOf(item)));
  }
  function matches(item) {
    const c=eligibleNews(item) && inCategory(item);
    const q=normalizeNewsSearch(query);
    const fields=[item.title,item.summary,item.body,item.source,item.category,...(item.tickers||[]),...taxonomyLabels(item,'related_sectors'),...taxonomyLabels(item,'related_themes'),...articleTaxonomyLabels(item,'sector'),...articleTaxonomyLabels(item,'industry')];
    return c && (!q || fields.map(normalizeNewsSearch).join(' ').includes(q));
  }
  // Theme movements may also match directional filters; market movement is now the display subcategory.
  function movementFilter(item) {
    // A theme close article has a direction only if its validated source-backed cause exists.
    if (isThemeClose(item) && item.source === '개미지티피') {
      return item.theme_movement === 'up' ? WHY_UP : item.theme_movement === 'down' ? WHY_DOWN : '';
    }
    const badge = broadcastMoveBadge(item);
    return [WHY_UP,WHY_DOWN].includes(badge) ? badge : '';
  }
  const subMatches = (item, part) => !part || subOf(item) === part || movementFilter(item) === part;
  function inCategory(item, view = { selected, sub, taxonomySelection }) {
    const { selected: tab, sub: part, taxonomySelection: label } = view;
    if (tab === '전체') return subMatches(item, part);
    if (tab === '속보') return isWire(item) && (!part || subOf(item) === part);
    const main = isWire(item) ? wireMainOf(item) : mainOf(item);
    const field = taxonomyField(tab);
    if (field) {
      if (!subMatches(item, part)) return false;
      if (item.related_classifications) {
        // New canonical article classification: broad sector and detailed industry
        // are distinct views of the same saved article, not AI-created memberships.
        if (!ownSectorThemeNews(item)) return false;
        const labels=articleTaxonomyLabels(item,tab==='업종'?'sector':'industry');
        if(label)return labels.includes(label);
        return labels.length>0 || (tab==='테마' && (isSectorWhyUp(item)||isThemeClose(item)||main==='테마'||main==='업종'));
      }
      if (isSectorWhyUp(item) && tab!=='업종') return false;
      if (item?.ai?.reuters && main !== tab) return false;
      if (isThemeClose(item) && tab !== '테마') return false;
      if (!ownSectorThemeNews(item)) return false;
      const labels = articleTaxonomyLabels(item,field==='related_sectors'?'sector':'industry');
      if (label) return labels.includes(label);
      // Keep existing ETF/industry news in the sector view even without new metadata.
      return labels.length > 0 || (tab === '업종' && main === '업종') || (item?.ai?.reuters && main === tab);
    }
    return main === tab && subMatches(item, part);
  }
  function listTimeText(item) {
    if (item?.ai?.alpaca) return alpacaAnalysisTimeText(item);
    const candidates = [item.published_at, item.publishedAt, item.pubDate, item.date];
    for (const value of candidates) {
      if (!value) continue;
      const date = new Date(value);
      if (!Number.isNaN(date.getTime())) {
        return new Intl.DateTimeFormat('ko-KR', {
          timeZone: 'Asia/Seoul', hour: '2-digit', minute: '2-digit', hour12: false
        }).format(date);
      }
    }
    const raw = String(item.time || '').trim();
    const clock = raw.match(/(?:^|\s)([01]?\d|2[0-3]):([0-5]\d)(?:\s|$)/);
    return clock ? clock[1].padStart(2, '0') + ':' + clock[2] : '';
  }
  // Display-only: preserve generated paragraphs for market news, and separate
  // legacy two-sentence economic releases without splitting decimal numbers.
  function marketDisplayCopy(item, value) {
    const copy = String(value || '');
    if (item.source !== '개미지티피' || mainOf(item) !== '시장') return copy;
    const lines = copy.trim().split(/\r?\n+/).map(line => line.trim()).filter(Boolean);
    if (lines.length === 2) return lines.join('\n\n');
    if (lines.length !== 1) return copy;
    const sentences = lines[0].replace(/([가-힣][.!?。])[ \t]+(?=\S)/gu, '$1\n\n').split('\n\n');
    return sentences.length === 2 ? sentences.join('\n\n') : copy;
  }
  // Reuters translations are delivered as a continuous Korean paragraph. Format only
  // the widget's opened article, not sharedNewsRows, the feed list, or the TTS input.
  function reutersWidgetParagraphs(item, value) {
    const copy = String(value || '');
    if (!(item?.ai?.reuters || item?.provider === 'Reuters' || item?.article_format === 'reuters_two_sentence_summary')) return copy;
    // Korean sentence-ending punctuation and optional quotation marks. Keep decimal
    // numbers, English initials/abbreviations, and quoted Korean phrases intact.
    return copy.replace(/([가-힣][”’"'」』)]*[.!?。！？][”’"'」』)]*)[ \t\r\n]+(?=\S)/gu, '$1\n\n');
  }
  const marketParagraphClass = (item, copy) => item.source === '개미지티피'
    && mainOf(item) === '시장' && /\n\s*\n/.test(copy) ? ' gnw-market-paragraphs' : '';
  function listIdentity(item) {
    const marks=window.GaemiGTPTickerMarks,main=mainOf(item);
    const symbols=[...new Set((item.tickers||[]).map(relatedSymbol).filter(s=>/^(?:[A-Z][A-Z0-9.\-]{0,14}|[0-9][A-Z0-9]{5})$/.test(s)))];
    const market=marks?.market?.(item.ai?.asset)||(item.markets||[]).map(value=>marks?.market?.(value)).find(Boolean);
    const named=String(item.stock_name||item.ai?.name||'').trim();
    if((main==='시장'||main==='속보')&&market) return {mark:market,name:market.name==='국제유가'?'유가':market.name,kind:'market'};
    if((main==='업종'||main==='테마')&&item.sector_code){
      const mark=marks?.stock?.(item.sector_code);
      const name=String(item.sector_name||item.theme_name||item.theme_label||'').trim();
      return {mark,name,kind:'sector'};
    }
    const primary=relatedSymbol(item.ai?.symbol||'');
    const symbol=primary&&symbols.includes(primary)?primary:symbols.length===1?symbols[0]:named?symbols.find(s=>relatedStockName(s)===named):'';
    if(symbol){
      const name=named||relatedStockName(symbol)||symbol;
      return {mark:marks?.stock?.(symbol),name,kind:'stock'};
    }
    return {mark:null,name:named,kind:''};
  }
  function listMark(identity) {
    const mark=identity.mark;
    if(!mark?.label)return '';
    const safeColor=/^#[a-f0-9]{6}$/i.test(mark.color||'')?mark.color:'#475569';
    const label=String(mark.label);
    const description=identity.name&&identity.name!==label?label+' '+identity.name:label;
    // Text ticker only. Every badge uses the same rectangle, including when the
    // company has a registered SVG logo. No verified ticker means no badge.
    const size=label.length<=4?10:label.length<=6?9:Math.min(8,46/label.length);
    return `<span class="gnw-list-mark" title="${escape(description)}" aria-label="${escape(description)}" style="background-color:${safeColor};font-size:${size}px">${escape(label)}</span>`;
  }
  const selectionAvailable=()=> (IS_EDITORIAL||IS_BROADCAST_PAGE) && broadcast.mode==='repeat';
  function renderListItem(item) {
    const time=listTimeText(item);
    const category=String(subOf(item)||mainOf(item)||'').trim();
    const identity=listIdentity(item);
    const title=String(item.title||item.summary||item.body||'').trim();
    // Only article-analysis labels from the canonical projection; inferred
    // company classifications must never appear as the article's subject.
    const labels=kind=>item.related_classifications?articleTaxonomyLabels(item,kind):[];
    const ref=replayRef(item);
    const row=`<button type="button" class="gnw-item${item.ai?' gnw-ai-item':''}" data-gnw-open="${escape(item.id)}" data-gnw-ref="${escape(ref)}">
      <div class="gnw-list-row"><div class="gnw-list-heading">
        ${time?`<time class="gnw-list-time">${escape(time)}</time>`:''}
        ${category?` <span class="gnw-list-category">${escape(category==='속보'?'외신':category)}</span>`:''}
        ${listMark(identity)}
        <span class="gnw-title">${escape(title)}</span>
        ${labels('sector').map(label=>` <span class="gnw-list-sector">${escape(label)}</span>`).join('')}
        ${labels('industry').map(label=>` <span class="gnw-list-industry">${escape(label)}</span>`).join('')}
      </div></div></button>`;
    return row;
  }
  // ---- 분석 tab: 개미지티피 articles on the daily US TOP20, shown like any news ----
  const ai = () => window.GaemiGTPUsNewsAi;
  function aiItems() {
    const q=normalizeNewsSearch(query);
    return (ai()?.newsItems() || []).filter(item => inCategory(item)).filter(item => !q || [item.title,item.body,...item.issues,...item.tickers]
      .map(normalizeNewsSearch).join(' ').includes(q));
  }
  function renderAiListItem(item) { return renderListItem(item); }
  const stamp = item => Date.parse(item.published_at) || 0;
  function listTimestamp(item) {
    const completionTime = item?.ai?.alpaca ? item.ai_analyzed_at : null;
    const candidates = [completionTime, item.published_at, item.publishedAt, item.pubDate, item.date];
    for (const value of candidates) {
      const timestamp = Date.parse(value);
      if (Number.isFinite(timestamp)) return timestamp;
    }
    return -Infinity;
  }
  // Read-only provider for the separate Chat news surface. Ignore this
  // widget's selected category, query, detail view and visible-row count.
  function sharedNewsRows() {
    const rows = [
      ...currentItems().filter(item => !isBareMetric(item) &&
        !(isForeign(item) && ['실적','투자의견'].includes(subOf(item)))),
      ...(ai()?.newsItems() || [])
    ];
    return rows.sort((a,b) => listTimestamp(b) - listTimestamp(a)).map(item => {
      const aiBody = Boolean(item.ai) || item.body_only === true;
      const text = aiBody ? (item.body || item.summary || item.title) :
        (articleBodyForDisplay(item) || item.title);
      return { ...item, display_body: marketDisplayCopy(item, text),
        display_time: timeText(item), main_category: mainOf(item),
        display_category: (isSectorWhyUp(item) || marketDirection(item)) ? subOf(item) : mainOf(item)==='업종' ? '섹터' : mainOf(item)==='속보' ? '외신' : (subOf(item) || mainOf(item)),
        sort_timestamp: Number.isFinite(listTimestamp(item)) ? listTimestamp(item) : null };
    });
  }
  function allRows() {
    return [...currentItems().filter(matches), ...aiItems()]
      .sort((a, b) => listTimestamp(b) - listTimestamp(a));
  }
  function renderAllList() {
    const rows=allRows().slice(0,visible);
    return rows.map(item=>item.ai ? renderAiListItem(item) : renderListItem(item)).join('');
  }

  function broadcastKey(item) {
    const id = String(item?.id || '').trim();
    const time = String(item?.published_at || '').trim();
    const title = String(item?.title || item?.body || item?.summary || '').replace(/\s+/g, ' ').trim();
    return [id, time, isIndicatorPair(item) ? '' : title].join('|');
  }
  function broadcastText(item) {
    const title = String(item?.title || '').replace(/\s+/g, ' ').trim();
    const bodyOnly = Boolean(item?.ai) || item?.body_only === true;
    const detail = String(bodyOnly ? (item.body || item.summary || '') : (item.summary || item.body || ''))
      .replace(/\s+/g, ' ').trim();
    const copy = bodyOnly ? (detail || title) : [title, detail && detail !== title ? detail : ''].filter(Boolean).join('. ');
    const intro = ['지표','일정'].includes(item?.category) && item.source === '개미지티피' ? String(item.indicator_intro || '').trim() : '';
    return [copy,intro && !copy.includes(intro) ? intro : ''].filter(Boolean).join(' ').slice(0, item?.ai?.reuters || isLongFeatureArticle(item) || isFreeMarketSummary(item) ? 6000 : 1200).trim();
  }
  // Normalize explicit numeric units and Boeing model numbers in text sent to local TTS.
  // Preserve article data, captions, ticker names and the original voice selection.
  function broadcastSpeechText(text) {
    const digits = ['영','일','이','삼','사','오','육','칠','팔','구'];
    function integer(word) {
      const value = word.replace(/,/g,'').replace(/^0+(?=\d)/,'');
      if (value === '0' || !value) return '영';
      const units = ['', '만', '억', '조', '경'];
      if (value.length > 20) return [...value].map(d => digits[Number(d)]).join(' ');
      const groups = [];
      for (let end=value.length, g=0; end>0; end-=4,g++) {
        const part = value.slice(Math.max(0,end-4),end);
        let spoken = '';
        for (let i=0; i<part.length; i++) {
          const d=Number(part[i]), power=part.length-i-1;
          if (d) spoken += (d===1 && power>0 ? '' : digits[d]) + ['', '십','백','천'][power];
        }
        if (spoken) groups.unshift((spoken==='일' && g===1 ? '' : spoken) + units[g]);
      }
      return groups.join(' ');
    }
    function number(word) {
      const sign=word[0]==='+' ? '플러스 ' : /^[−-]/.test(word) ? '마이너스 ' : '';
      const [whole,fraction]=word.replace(/^[+−-]\s*/,'').split('.');
      return sign + integer(whole) + (fraction === undefined ? '' : ' 점 ' + [...fraction].map(d=>digits[Number(d)]).join(' '));
    }
    const amount = '[+−-]?\\s*(?:\\d{1,3}(?:,\\d{3})+|\\d+|(?=\\.\\d))(?:\\.\\d+)?';
    const unit = '(?:[%％]\\s*(?:[pP](?![A-Za-z])|포인트)|퍼센트\\s*포인트|[%％]|퍼센트)';
    const pattern = new RegExp('(?<![A-Za-z0-9.,])(' + amount + ')(?:\\s*[~～–—-]\\s*(' + amount + '))?\\s*(' + unit + ')','g');
    let spoken = String(text || '').replace(pattern,(match,first,second,unitText) => {
      const keptSpace = /^\s+/.exec(match)?.[0] || '';
      const point = /[pP]|포인트/.test(unitText);
      return keptSpace + number(first.trim()) + (second ? '에서 ' + number(second.trim()) : '') + (point ? ' 퍼센트 포인트' : ' 퍼센트');
    });
    // A model identifier is not an arithmetic expression. Only read the Boeing
    // 7x7 family as digits when the article actually refers to Boeing aircraft.
    if (/(?:보잉|Boeing)/i.test(spoken)) {
      spoken = spoken.replace(/(?<![A-Za-z0-9])((?:7[2-8]7))\s*[-–]\s*(\d{1,3})(?![A-Za-z0-9-])/g,
        (_, family, variant) => [...family].map(d => digits[Number(d)]).join('') + ' 다시 ' + integer(variant));
    }
    // ISO dates are unambiguous; do not interpret their hyphens as minus signs.
    spoken = spoken.replace(/(?<![A-Za-z0-9])((?:19|20)\d{2})-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])(?![A-Za-z0-9-])/g,
      (_, year, month, day) => integer(year) + ' 년 ' + integer(month) + ' 월 ' + integer(day) + ' 일');
    // Currency symbols are spoken in the correct order, with optional magnitude.
    // Tickers such as $NVDA and mixed alphanumeric model names remain untouched.
    const currency = {'$':'달러','₩':'원','€':'유로','£':'파운드'};
    const prefix = new RegExp('(?<![A-Za-z0-9])([$₩€£])(' + amount + ')(?:\\s*(천|만|억|조|경))?(?![A-Za-z0-9]|[.,]\\d)','g');
    spoken = spoken.replace(prefix, (match, symbol, value, scale, at, input) => {
      // Avoid guessing an unparsed English magnitude or reading a repeated unit.
      if (/^\s*(?:million|billion|trillion|thousand|[KMBT](?![A-Za-z])|달러|원|유로|파운드)/i.test(input.slice(at+match.length))) return match;
      return number(value.trim()) + (scale || '') + ' ' + currency[symbol];
    });
    // Only explicitly stated units: dates, prices, financial quantities and
    // Korean magnitudes. Leave bare numbers/codes and ordinary text alone.
    const counts = '(?:년|개월|월|일|분기|주|달러|유로|파운드|엔|위안|원(?!자)|만|억|조|경|명|건|개|대|배|톤|포인트|bp(?![A-Za-z]))';
    const quantities = new RegExp('(?<![A-Za-z0-9.,$₩€£¥-])(' + amount + ')\\s*(' + counts + ')','g');
    spoken = spoken.replace(quantities, (match,value,unitText) => {
      const keptSpace = /^\s+/.exec(match)?.[0] || '';
      const converted = number(value.trim());
      if (/^[만억조경]$/.test(unitText)) return keptSpace + converted + unitText;
      return keptSpace + converted + ' ' + (unitText==='bp' ? '베이시스 포인트' : unitText);
    });
    return spoken;
  }
  function broadcastCategory(item) {
    if (isWire(item)) return '속보';
    if (isThemeClose(item) || (item?.ai?.reuters && mainOf(item)==='테마')) return '업종';
    const category = mainOf(item);
    return BROADCAST_CATEGORIES.includes(category) ? category : '종목';
  }
  function voiceForBroadcastItem(item) {
    const category = broadcastCategory(item);
    return broadcast.voiceByCategory[category] || DEFAULT_CATEGORY_VOICES[category] || 'F1';
  }
  // 방송 자막: while an article is read aloud, one big thumbnail-style line sits at the bottom of the
  // screen, worded like the headline ticker (headlines.js): name + keyword, the name added only
  // when the keyword lacks it. No category label; no keyword, no caption. It shows only while the
  // broadcast is speaking, so ordinary visitors never see it.
  const cleanCaptionText = value => typeof value === 'string'
    ? value.replace(/^#+/, '').trim().replace(/\s+/g, ' ') : '';
  const CAPTION_MARKET_CATEGORIES = new Set(['시장', '지수', '지표', '금리', '연준', '정책', '국제', '채권', '원자재', 'ETF']);
  // Is the name already in the keyword? A name counts with a comma, particle, bracket or
  // number right after it ("비트코인, …", "비트코인이 …", "나스닥100 …") and anywhere in the
  // keyword, but not inside a longer word ("금" is not in "금리"). Korean stock names keep
  // the plain contains check; English names and tickers must stand as their own word.
  const CAPTION_NAME_AFTER = '(?=$|[^a-z가-힣]|(?:이|가|은|는|의|을|를|과|와|도|로|으로|에|에서|만)(?:$|[^가-힣]))';
  function captionNameIn(keyword, name, koreanAnywhere) {
    const lower = String(keyword || '').toLowerCase();
    const wanted = String(name || '').toLowerCase().replace(/\s+/g, ' ').trim();
    if (!wanted) return false;
    const body = wanted.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/ /g, '\\s*');
    if (koreanAnywhere && /[가-힣]/.test(wanted)) return new RegExp(body).test(lower);
    return new RegExp('(?:^|[^0-9a-z가-힣])' + body + CAPTION_NAME_AFTER).test(lower);
  }
  function captionAlreadyNamed(keyword, subject, marketOrIndustry, row, symbol, stockName) {
    if (marketOrIndustry) {
      return [subject, row?.ai?.name, ...(row?.markets || []), ...(row?.industries || [])]
        .some(name => typeof name === 'string' && captionNameIn(keyword, name, false));
    }
    const ticker = String(symbol || '').toUpperCase();
    const names = [stockName, row?.ai?.name, row?.name, ticker,
      ticker === 'GOOGL' || ticker === 'GOOG' ? '구글' : ''];
    return String(keyword || '').toLowerCase().includes(String(subject || '').toLowerCase())
      || names.some(name => typeof name === 'string' && captionNameIn(keyword, name, true));
  }
  // Captions are spoken-language labels, never an unresolved exchange code.
  function captionCompanyName(symbol, ...candidates) {
    return candidates.map(cleanCaptionText).find(name => name &&
      !/^[0-9][0-9A-Z]{5}$/.test(name) &&
      (!symbol || relatedSymbol(name) !== relatedSymbol(symbol))) || '';
  }
  function captionStockKeyword(keyword, symbol, name) {
    const code = String(symbol || '').trim().replace(/^\$/, '');
    if (!code) return keyword;
    const escaped = code.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const boundary = '(?=$|[^0-9a-z가-힣]|(?:이|가|은|는|의|을|를|과|와)(?:$|[^가-힣]))';
    // Only handle the article's own symbol, not percentages or unrelated abbreviations.
    const bracket = new RegExp('\\s*\\(\\$?' + escaped + '\\)', 'ig');
    const dollar = new RegExp('\\$' + escaped + boundary, 'ig');
    let out = keyword.replace(bracket, '').replace(dollar, () => name);
    if (code.length > 2 && !['ETF','EPS'].includes(code.toUpperCase())) {
      const prefix = new RegExp('^' + escaped + boundary + '[,·: ]*', 'i');
      out = out.replace(prefix, () => name && !captionNameIn(out, name, true) ? name + ' ' : '');
    }
    return cleanCaptionText(out);
  }
  // Alpaca only: verified issuer display names, including brands identical to their ticker.
  // Never infer a company from the article's headline (which may lead with a different issuer).
  const ALPACA_CAPTION_NAMES = Object.freeze({
    ASML: 'ASML', AMD: 'AMD', ARM: 'Arm', SKHY: 'SK하이닉스', TSM: 'TSMC',
    BABA: '알리바바', ASTS: 'AST 스페이스모바일', GEV: 'GE 버노바', BMNR: '비트마인',
    MYND: '마인드 AI', DXLG: '데스티네이션 XL 그룹', CSBR: '챔피언스 온콜로지', SHEL: '쉘'
  });
  function broadcastCaption(item) {
    if (isIndicatorPair(item) || isThemeClose(item) || isSectorWhyUp(item)) return cleanCaptionText(item.keyword);
    if (isUsPopularSurge(item) || item?.article_format === 'us_popular_close') {
      const name = cleanCaptionText(item.stock_name);
      const keyword = cleanCaptionText(item.keyword);
      return name && keyword ? (keyword === name || keyword.startsWith(name + ' ') ? keyword : name + ' ' + keyword) : '';
    }
    if (isKrPopularArticle(item)) {
      const symbol = String(item.tickers?.[0] || '').replace(/^\$/, '');
      const name = captionCompanyName(symbol, item.stock_name, relatedStockName(symbol));
      const keyword = captionStockKeyword(cleanCaptionText(item.keyword), symbol, name);
      if (!keyword) return '';
      return name && !keyword.startsWith(name + ' ') && keyword !== name ? name + ' ' + keyword : keyword;
    }
    const issues = Array.isArray(item?.issues) ? item.issues : [];
    // 외신: the server's keyword already names its subject (backend/us_macro_news.py prompt).
    if (isWire(item)) return cleanCaptionText(issues[0]) || cleanCaptionText(item.keyword);
    // Reuters articles already carry an AI-written issue. A related market is
    // searchable metadata, not the subject of every policy or stock article.
    if (item?.ai?.reuters || item?.provider==='Reuters') {
      const keyword = cleanCaptionText(item.keyword) || issues.map(cleanCaptionText).find(Boolean) || '';
      if (item.main_category !== '종목' || !keyword) return keyword;
      // Each related ticker shares ONE event. Resolve the issuer from a verified
      // company name at the start of the generated title, not related-symbol order.
      const symbols = [...new Set((item.tickers || []).map(relatedSymbol).filter(Boolean))];
      const names = symbols.flatMap(symbol => {
        const name = captionCompanyName(symbol, relatedStockName(symbol),
          symbols.length === 1 ? item.stock_name : '') || ALPACA_CAPTION_NAMES[symbol] || '';
        return name ? [{symbol,name}] : [];
      });
      const title = cleanCaptionText(item.title);
      // Existing stock search alias maps 하이닉스 to SK하이닉스.
      const aliases = name => name === 'SK하이닉스' ? [name,'하이닉스'] : [name];
      const startsName = (text,name) => new RegExp('^' + name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + CAPTION_NAME_AFTER, 'i').test(text);
      const leads = names.filter(({name}) => aliases(name).some(alias => startsName(title,alias)))
        .sort((a,b) => b.name.length-a.name.length);
      const issuer = leads[0] || (symbols.length===1 ? names[0] : null);
      if (!issuer) return keyword;
      let issue = captionStockKeyword(keyword, issuer.symbol, issuer.name);
      if (issuer.name==='SK하이닉스' && startsName(issue,'하이닉스')) issue=issuer.name+issue.slice('하이닉스'.length);
      return issue && !aliases(issuer.name).some(name=>captionNameIn(issue,name,true)) ? issuer.name + ' ' + issue : issue;
    }
    if (item?.source !== '개미지티피') {
      return cleanCaptionText(item?.keyword) || issues.map(cleanCaptionText).find(Boolean) || '';
    }
    const keyword = cleanCaptionText(ai()?.ownTag?.(item.category, issues))
      || cleanCaptionText(item.keyword) || cleanCaptionText(item.ai?.headline_keyword)
      || issues.map(cleanCaptionText).find(Boolean) || '';
    if (!keyword) return '';
    const category = LEGACY[item.category] || item.category || '';
    const marketOrIndustry = item.ai?.market === true || CAPTION_MARKET_CATEGORIES.has(category);
    const symbol = String(item.tickers?.[0] || item.ai?.symbol || '').replace(/^\$/, '');
    const titleName = item.category === '기술적'
      ? String(item.title || '').match(/^장전 개미 인기종목\s+(.+?)의 일봉\s/)?.[1] : '';
    const alpacaName = item.ai?.alpaca ? ALPACA_CAPTION_NAMES[relatedSymbol(symbol)] || '' : '';
    const stockName = marketOrIndustry ? '' : (captionCompanyName(symbol,
      relatedStockName(symbol), item.stock_name, item.ai?.name, item.name, titleName) || alpacaName);
    const subject = marketOrIndustry
      ? item.ai?.name || item.markets?.[0] || item.industries?.[0] || ''
      : stockName;
    const captionKeyword = marketOrIndustry ? keyword : captionStockKeyword(keyword, symbol, stockName);
    const named = subject && captionAlreadyNamed(captionKeyword, subject, marketOrIndustry, item, '', stockName);
    if (item.category === '기술적' && /^장전 개미 인기종목\s/.test(item.title || '')) {
      const issue = issues.map(cleanCaptionText).find(value => /^기술적 신호\s/.test(value));
      if (issue) return subject ? subject + ', ' + issue : issue;
    }
    if (!captionKeyword) return '';
    return subject && !named ? subject + ' ' + captionKeyword : captionKeyword;
  }
  // Size on a 1920px-wide screen: 130px, shrinking to 90px, then two lines.
  const CAPTION_KEYWORD_SIZES = [130, 120, 110, 100, 90];
  function captionElement() {
    let element = document.querySelector('[data-gnw-onair-caption]');
    if (!element) {
      element = document.createElement('div');
      element.className = 'gnw-onair-caption';
      element.classList.toggle('is-live-broadcast-caption', window.GaemiGTPPageMode === 'broadcast');
      element.setAttribute('data-gnw-onair-caption', '');
      element.setAttribute('aria-hidden', 'true');
      element.innerHTML = '<div class="gnw-onair-breaking" data-gnw-onair-breaking>속보</div>'
        + '<div class="gnw-onair-keyword" data-gnw-onair-keyword></div>';
      document.body.appendChild(element);
    }
    return element;
  }
  // The badge follows the analysis's saved direction, never the current quote or a cause word.
  function broadcastMoveBadge(item) {
    if (item?.source !== '개미지티피') return '';
    const category = LEGACY[item.category] || item.category;
    if ([WHY_UP,WHY_DOWN].includes(category)) return category;
    return marketDirection(item);
  }
  // breaking: the same flag that makes the broadcast say "속보입니다" (new news during a repeat broadcast).
  function showBroadcastCaption(item, breaking, chatReading = false) {
    const text = broadcastCaption(item);
    if (!text) { hideBroadcastCaption(); return; }
    const element = captionElement();
    const chatPeek = chatReading && document.documentElement.classList.contains('gaemi-news-page');
    element.classList.toggle('is-chat-read-caption', chatPeek);
    if (chatPeek && !element.querySelector('[data-gnw-chat-peek]')) {
      const mascot = document.createElement('span');
      mascot.className = 'gnw-chat-peek';
      mascot.setAttribute('data-gnw-chat-peek', '');
      mascot.setAttribute('aria-hidden', 'true');
      mascot.innerHTML = '<svg class="gnw-chat-peek-drawing" viewBox="0 0 580 440" aria-hidden="true" focusable="false" xmlns="http://www.w3.org/2000/svg"><g fill="none" stroke="currentColor" stroke-width="25" stroke-linecap="round" stroke-linejoin="round"><path d="M58 105 L140 18 L204 151 M376 151 L442 18 L523 103"/><path d="M112 348 A181 181 0 1 1 468 348"/><path d="M9 397 H85 M187 397 H393 M495 397 H571"/><ellipse cx="136" cy="387" rx="45" ry="42"/><ellipse cx="444" cy="387" rx="45" ry="42"/></g><g fill="currentColor"><circle class="fm-gaemi-eye" cx="212" cy="326" r="19"/><circle class="fm-gaemi-eye" cx="368" cy="326" r="19"/></g></svg>';
      element.appendChild(mascot);
    }
    const keywordEl = element.querySelector('[data-gnw-onair-keyword]');
    keywordEl.textContent = text;
    const movement = IS_BROADCAST_PAGE && !chatReading ? broadcastMoveBadge(item) : '';
    element.querySelector('[data-gnw-onair-breaking]').textContent = movement || (isWire(item) && (IS_BROADCAST_PAGE && !chatReading || !breaking) ? '외신' : '속보');
    element.classList.toggle('is-movement', Boolean(movement));
    element.classList.toggle('is-breaking', Boolean(breaking));
    element.classList.add('is-visible');
    fitCaptionKeyword(element, keywordEl);
    placeCharacterAboveCaption(element, keywordEl);
    placeCaptionAboveComposer(element);
  }
  // News-page captions follow the visible composer; broadcast geometry is independent.
  function placeCaptionAboveComposer(element) {
    const root = document.documentElement;
    if (!root.classList.contains('gaemi-news-page')) return;
    const narrow = window.matchMedia?.('(max-width: 480px)').matches;
    const chatPeek = element.classList.contains('is-chat-read-caption');
    if (!narrow && !chatPeek) return;
    const composer = ['#mainContent > .gaemi-chat-bottom', '.gaemi-home-composer']
      .map((selector) => document.querySelector(selector))
      .find((el) => el && el.offsetParent !== null && el.getBoundingClientRect().height > 0);
    element.style.removeProperty('--gaemi-caption-center');
    element.style.removeProperty('--gaemi-caption-width');
    if (!composer) { element.style.removeProperty('--gaemi-caption-bottom'); return; }
    // The phone bubble retains space for the original mascot; desktop matches the input width.
    const edge = chatPeek ? (composer.querySelector('form') || composer) : composer;
    const rect = edge.getBoundingClientRect();
    const gap = Math.max(12, Math.round(window.innerHeight - rect.top + (narrow && chatPeek ? 38 : 12)));
    element.style.setProperty('--gaemi-caption-bottom', gap + 'px');
    if (!narrow && Number.isFinite(rect.left) && rect.width > 0) {
      element.style.setProperty('--gaemi-caption-center', (rect.left + rect.width / 2) + 'px');
      element.style.setProperty('--gaemi-caption-width', rect.width + 'px');
    }
  }
  function fitCaptionKeyword(element, keywordEl) {
    // Portrait capture: CSS keeps the text readable and wraps at word boundaries.
    // Do not force the entire keyword into a single line at ever smaller sizes.
    if (IS_BROADCAST_PAGE && window.matchMedia?.('(max-width:640px) and (min-height:541px)').matches) {
      element.style.removeProperty('--gnw-onair-size');
      return;
    }
    for (const size of CAPTION_KEYWORD_SIZES) {
      element.style.setProperty('--gnw-onair-size', (size / 19.2) + 'vw');
      if (keywordEl.scrollWidth <= keywordEl.clientWidth) return;
    }
    // Still too long at 90px: shrink the letters to the width so it stays one line (owner 2026-12-15).
    let size = Math.floor(90 * keywordEl.clientWidth / Math.max(1, keywordEl.scrollWidth));
    element.style.setProperty('--gnw-onair-size', (size / 19.2) + 'vw');
    while (size > 1 && keywordEl.scrollWidth > keywordEl.clientWidth) {
      size -= 2;
      element.style.setProperty('--gnw-onair-size', (size / 19.2) + 'vw');
    }
  }
  // 개미롱 stands right above the keyword (owner 2026-12-15). Layout offsets ignore the caption's
  // slide-in transform, so this is where the keyword ends up, even while it is still sliding in.
  function placeCharacterAboveCaption(element, keywordEl) {
    const aboveKeyword = element.offsetHeight - keywordEl.offsetTop;
    if (!(aboveKeyword > 0)) return;
    document.documentElement.style.setProperty('--gnw-onair-above-caption',
      Math.round(aboveKeyword + window.innerWidth * 0.004) + 'px');
  }

  // Re-anchor the active broadcast overlay if the owner resizes the recording window.
  if (IS_BROADCAST_PAGE) window.addEventListener?.('resize', () => {
    const element = document.querySelector('[data-gnw-onair-caption].is-visible');
    const keywordEl = element?.querySelector('[data-gnw-onair-keyword]');
    if (!keywordEl) return;
    fitCaptionKeyword(element, keywordEl);
    placeCharacterAboveCaption(element, keywordEl);
  });

  // Broadcast only: show the current spoken article's saved classification next
  // to the real on-air mascot. Silent headline rotation never enters this path.
  // Display the already-saved subject and news classification above the mascot.
  // No changes to article metadata, filtering, caption text, or speech.
  function broadcastHeadlineMetadata(item) {
    const labels = values => [...new Set((Array.isArray(values) ? values : []).map(cleanCaptionText).filter(Boolean))];
    const main = mainOf(item);
    const rawSub = subOf(item);
    const movement = broadcastMoveBadge(item);
    const sub = movement || (rawSub && rawSub !== main ? rawSub : '');
    let subject = '';
    if (item.ai?.market === true) {
      subject = cleanCaptionText(item.ai.name) || labels(item.markets).join(' · ') || labels(item.industries).join(' · ');
    } else if (main === '시장') {
      subject = labels(item.markets).join(' · ');
    } else if (main === '종목') {
      const symbols = [...new Set(labels(item.tickers).map(relatedSymbol).filter(Boolean))];
      const symbol = symbols.length === 1 ? symbols[0] : relatedSymbol(item.ai?.symbol || '');
      const technicalName = item.category === '기술적'
        ? String(item.title || '').match(/^장전 개미 인기종목\s+(.+?)의 일봉\s/)?.[1] : '';
      const title = cleanCaptionText(item.title);
      const explicitName = captionCompanyName(symbol, item.stock_name, item.ai?.name, item.name, technicalName);
      const knownNames = symbols.map(code => captionCompanyName(code, relatedStockName(code)) || ALPACA_CAPTION_NAMES[code] || '').filter(Boolean);
      const titleName = knownNames.filter(name => title.toLowerCase().startsWith(name.toLowerCase()))
        .sort((a,b) => b.length-a.length)[0] || '';
      // The source article's explicit leading subject (e.g. "라파엘 홀딩스, ...")
      // is useful when an exact issuer isn't in the currently loaded name table.
      // Never mistake a generic headline clause for a company name.
      const lead = title.match(/^([^,，:：]{1,38})[,，:：]\s*/)?.[1]?.trim() || '';
      const namedLead = lead && lead.split(/\s+/).length <= 5 &&
        !/(?:당국|정부|대통령|장관|투자자|관계자|증시|시장|주가|업계|전망|분석|발표|상승|하락)$/.test(lead) ? lead : '';
      const reuters = item.ai?.reuters || item.provider === 'Reuters';
      if (reuters) {
        // A related ticker is not necessarily the actual issuer. Preserve the
        // article's own leading subject instead of displaying an unrelated firm.
        subject = explicitName || titleName || namedLead ||
          knownNames.filter(name => captionNameIn(title,name,true)).join(' · ');
      } else {
        subject = explicitName || (symbol ? relatedStockName(symbol) || ALPACA_CAPTION_NAMES[symbol] || '' : titleName)
          || (symbols.length === 1 ? namedLead || symbol : knownNames.filter(name => captionNameIn(title,name,true)).join(' · '));
      }
    } else if (main === '업종') {
      subject = labels(item.industries).join(' · ') || labels(item.related_sectors).join(' · ');
    } else if (main === '테마') {
      subject = cleanCaptionText(item.ai?.name || item.name) || labels(item.related_themes).join(' · ');
    } else if (main === '속보') {
      subject = labels(item.markets).join(' · ');
    }
    return {subject, main, sub, direction: movement === WHY_UP ? 'up' : movement === WHY_DOWN ? 'down' : ''};
  }
  function showBroadcastHeadline(item) {
    if (!IS_BROADCAST_PAGE) return;
    const meta = broadcastHeadlineMetadata(item);
    let node = document.querySelector('[data-gnw-onair-headline]');
    if (!node) {
      node = document.createElement('div');
      node.className = 'gnw-onair-headline';
      node.setAttribute('data-gnw-onair-headline', '');
      node.setAttribute('aria-hidden', 'true');
      node.innerHTML = '<div class="gnw-onair-subject" data-gnw-onair-subject></div><div class="gnw-onair-classification"><span data-gnw-onair-main></span><span data-gnw-onair-sub></span></div>';
      document.body.appendChild(node);
    }
    const displayMain = isSectorWhyUp(item)||isThemeClose(item)||meta.main==='테마'?'업종':categoryLabel(meta.main);
    node.querySelector('[data-gnw-onair-subject]').textContent = meta.subject || displayMain;
    node.querySelector('[data-gnw-onair-main]').textContent = meta.subject ? displayMain : '';
    node.querySelector('[data-gnw-onair-sub]').textContent = meta.sub;
    node.dataset.mainCategory = meta.main;
    node.dataset.direction = meta.direction;
    node.hidden = false;
  }
  function hideBroadcastHeadline() {
    const node = document.querySelector('[data-gnw-onair-headline]');
    if (node) node.hidden = true;
  }
  function hideBroadcastTaxonomy() {
    hideBroadcastHeadline();
    const node = document.querySelector('[data-gnw-onair-taxonomy]');
    if (!node) return;
    node.hidden = true;
    node.querySelectorAll('[data-gnw-onair-tag]').forEach(tag => { tag.textContent = ''; });
  }
  function showBroadcastTaxonomy(item) {
    if (!IS_BROADCAST_PAGE) return;
    // Use every saved sector/theme exactly as registered. No ranking or guessing.
    const sectors = articleTaxonomyLabels(item,'sector');
    const themes = articleTaxonomyLabels(item,'industry');
    let node = document.querySelector('[data-gnw-onair-taxonomy]');
    if (!node) {
      node = document.createElement('div');
      node.className = 'gnw-onair-taxonomy';
      node.setAttribute('data-gnw-onair-taxonomy', '');
      node.setAttribute('aria-hidden', 'true');
      for (const kind of ['sector','theme']) {
        const side = document.createElement('div');
        side.className = 'gnw-onair-taxonomy-side gnw-onair-taxonomy-side--' + kind;
        side.setAttribute('data-gnw-onair-side', kind);
        node.appendChild(side);
      }
      document.body.appendChild(node);
    }
    for (const [kind,labels] of [['sector',sectors],['theme',themes]]) {
      const side = node.querySelector('[data-gnw-onair-side="' + kind + '"]');
      // Missing classifications leave that side empty, including its heading.
      if (!labels.length) { side.replaceChildren(); continue; }
      // Fit large lists in additional columns instead of dropping registered labels.
      const columns = Math.max(1, Math.ceil(labels.length / 6));
      side.style.setProperty('--gnw-tag-columns', String(columns));
      side.style.setProperty('--gnw-tag-rows', String(Math.max(1, Math.ceil(labels.length / columns))));
      const heading = document.createElement('div');
      heading.className = 'gnw-onair-taxonomy-title';
      heading.setAttribute('data-gnw-onair-side-title', kind);
      heading.textContent = kind === 'sector' ? '섹터' : '업종';
      side.replaceChildren(heading);
      for (const label of labels) {
        const tag = document.createElement('span');
        tag.setAttribute('data-gnw-onair-tag', kind);
        tag.textContent = label;
        tag.style.setProperty('--gnw-tag-units', String(Math.max(3, Array.from(label).length)));
        side.appendChild(tag);
      }
    }
    node.hidden = !sectors.length && !themes.length;
  }
  function hideBroadcastCaption() {
    document.querySelector('[data-gnw-onair-caption]')?.classList.remove('is-visible');
  }
  // Chat Play (news-play.js, owner 2026-12-17): the same caption while Chat reads an article, with
  // no 개미롱 and no 속보 band. The broadcast reading owns the caption while it is on, so Chat
  // leaves it alone then: the two never show or hide each other's line.
  function showChatCaption(item, home = false) {
    if (broadcast.running) return false;
    const homeCaption = home && document.querySelector('[data-home-news-caption]');
    if (homeCaption) {
      hideBroadcastCaption();
      const text = broadcastCaption(item);
      homeCaption.textContent = text;
      homeCaption.hidden = !text;
      return Boolean(text);
    }
    if (!broadcastCaption(item)) { hideBroadcastCaption(); return false; }
    showBroadcastCaption(item, false, true);
    return true;
  }
  function hideChatCaption() {
    if (broadcast.running) return;
    const homeCaption = document.querySelector('[data-home-news-caption]');
    if (homeCaption) { homeCaption.hidden = true; homeCaption.textContent = ''; }
    hideBroadcastCaption();
  }
  // 방송 캐릭터 개미롱: while a news item is read aloud, the direction its own keyword states picks
  // rise or fall at the top center, looping until that item ends. The live price is not used, so a
  // cheer never meets bad news (owner 2026-12-15, option 2). Three kinds only:
  //   마감시황 지수 (us_market_ai.py)  "AI 불안과 연준 고위 인사 매파 발언으로 하락" -> fall
  //   자체 실적 (us_econ_calendar.py)  "EPS 예상치 12.3% 상회" / "실적 서프라이즈" -> rise, 하회·쇼크 -> fall
  //   자체 투자의견 (us_analyst_news.py) "목표주가 상향" / "투자의견 하향" -> rise / fall
  // 지표, 외신, 연준, 비트코인 and other news show nothing ("임금 상승 부담", "국채 금리 상승" are bad
  // news that say 상승). Keep the two file names so new drawings can replace them as they are.
  // 일정 개미롱 (owner 2026-12-15): the own one-hour-ahead 일정 news for an economic release or an
  // earnings report (us_econ_calendar.py upcoming_news: issues "22:30 발표 예정" / "발표 시간 미정")
  // shows prayer.webp, praying, looping until that item ends. Alpaca 일정 news has an AI keyword
  // as its issue instead, so it shows nothing.
  const BROADCAST_CHARACTER_SRC = { rise: '/character/rise.webp', fall: '/character/fall.webp',
    prayer: '/character/prayer.webp' };
  const BROADCAST_SCHEDULE_ISSUE = /^(?:\d{1,2}:\d{2} 발표 예정|발표 시간 미정)$/;
  // us_market_ai.py assets that are stock indices (rates, dollar, gold, oil and bitcoin are not).
  const BROADCAST_CHARACTER_ASSETS = new Set(['nasdaq', 'sp500', 'dow', 'sox']);
  // The prompt makes the keyword end with the direction ("반도체주 반등으로 상승"), so the LAST
  // direction word wins over a cause like "유가 급락으로 상승". 보합 / 혼조 have no direction.
  const BROADCAST_INDEX_WORDS = { rise: ['급등', '상승', '반등', '강세', '올랐', '오름'],
    fall: ['급락', '하락', '약세', '내렸', '떨어졌', '떨어짐'], none: ['보합', '혼조'] };
  const BROADCAST_EARNINGS_WORDS = { rise: ['상회', '서프라이즈'], fall: ['하회', '쇼크'], none: ['부합'] };
  const BROADCAST_ANALYST_WORDS = { rise: ['상향'], fall: ['하향'], none: [] };
  function lastBroadcastMove(text, words) {
    const all = [...words.rise, ...words.fall, ...words.none];
    const found = String(text || '').match(new RegExp('(' + all.join('|') + ')', 'g'));
    const last = found ? found[found.length - 1] : '';
    return words.rise.includes(last) ? 'rise' : words.fall.includes(last) ? 'fall' : '';
  }
  function broadcastCharacterMove(item) {
    if (item?.ai?.market === true) {
      if (!BROADCAST_CHARACTER_ASSETS.has(item.ai.asset)) return '';
      const issues = Array.isArray(item.issues) ? item.issues : [];
      const text = cleanCaptionText(issues[0]) || String(item.ai?.story?.lines?.[0] || item.title || '');
      return lastBroadcastMove(text, BROADCAST_INDEX_WORDS);
    }
    if (item?.source !== '개미지티피') return '';
    const category = LEGACY[item.category] || item.category || '';
    if (category === '일정') {
      const issues = Array.isArray(item.issues) ? item.issues : [];
      return issues.some(issue => BROADCAST_SCHEDULE_ISSUE.test(cleanCaptionText(issue))) ? 'prayer' : '';
    }
    // The keyword the caption shows, so the character always agrees with the words on screen.
    if (category === '실적') return lastBroadcastMove(broadcastCaption(item), BROADCAST_EARNINGS_WORDS);
    if (category === '투자의견') return lastBroadcastMove(broadcastCaption(item), BROADCAST_ANALYST_WORDS);
    return '';
  }
  // 상승·하락 개미롱 끔 (owner 2026-12-15, 생방송 중 "속보랑 겹쳐"): rise / fall do not show for now.
  // 속보 and 일정 (prayer) keep showing. To turn them back on, set this to true.
  const BROADCAST_RISE_FALL_ON = false;
  function broadcastRiseFallOn() {
    return BROADCAST_RISE_FALL_ON || window.GaemiGTPOnairRiseFall === true;
  }
  // The move that actually shows for this item, after the rise / fall switch.
  function broadcastCharacterShown(item) {
    // The dedicated stock-surge animation does not re-enable the other rise/fall scenes.
    if (isPopularSurge(item)) {
      // The stored alert ID is immutable even if the headline is edited.
      if (String(item.id || '').endsWith('-down10')) return 'fall';
      const move = lastBroadcastMove(cleanCaptionText(item.keyword || item.issues?.[0]), BROADCAST_INDEX_WORDS);
      return move === 'fall' || move === 'rise' ? move : '';
    }
    const move = broadcastCharacterMove(item);
    return BROADCAST_CHARACTER_ONCE.has(move) && !broadcastRiseFallOn() ? '' : move;
  }
  // With no other 개미롱 for this item, 말하는 개미롱 comes in and talks instead; with one
  // (일정 prayer, or rise / fall when they are on), only that one shows.
  function showBroadcastCharacter(item) {
    const move = broadcastCharacterShown(item);
    if (!move) { hideBroadcastCharacter(); showBroadcastTalker(); return; }
    hideBroadcastTalker();
    let element = document.querySelector('[data-gnw-onair-character]');
    if (!element) {
      element = document.createElement('div');
      element.className = 'gnw-onair-character';
      element.setAttribute('data-gnw-onair-character', '');
      element.setAttribute('aria-hidden', 'true');
      element.innerHTML = '<img alt="" decoding="async">';
      document.body.appendChild(element);
    }
    const image = element.querySelector('img');
    if (BROADCAST_CHARACTER_ONCE.has(move)) {
      // rise / fall play once and stop on their last frame, so every item starts them over.
      image.src = onceCharacterSrc(move);
      element.dataset.move = move;
    } else if (element.dataset.move !== move) {
      image.src = BROADCAST_CHARACTER_SRC[move];
      element.dataset.move = move;
    }
    element.classList.add('is-visible');
  }
  // 상승·하락 개미롱 (owner 2026-12-15): play once, then hold until that item ends. rise.webp keeps
  // its 9 frames and stops on the last one (arms up); fall.webp keeps its first 5 frames and stops
  // on the kneeling, crying one. The hold is the last frame's duration inside the file.
  const BROADCAST_CHARACTER_ONCE = new Set(['rise', 'fall']);
  const onceCharacterBlobs = {};
  const onceCharacterLoads = {};
  const onceCharacterUrls = {};
  let onceCharacterPlays = 0;
  function preloadOnceCharacters() {
    for (const move of BROADCAST_CHARACTER_ONCE) {
      if (onceCharacterBlobs[move] || onceCharacterLoads[move]) continue;
      onceCharacterLoads[move] = Promise.resolve()
        .then(() => fetch(BROADCAST_CHARACTER_SRC[move]))
        .then(response => (response?.ok && typeof response.blob === 'function' ? response.blob() : null))
        .then(blob => { onceCharacterBlobs[move] = blob || null; })
        .catch(() => {})
        .finally(() => { onceCharacterLoads[move] = null; });
    }
  }
  function onceCharacterSrc(move) {
    if (onceCharacterUrls[move]) {
      try { URL.revokeObjectURL(onceCharacterUrls[move]); } catch (_) {}
      onceCharacterUrls[move] = null;
    }
    // A new address makes the browser play the animation from its first frame every time.
    if (onceCharacterBlobs[move]) {
      onceCharacterUrls[move] = URL.createObjectURL(onceCharacterBlobs[move]);
      return onceCharacterUrls[move];
    }
    return BROADCAST_CHARACTER_SRC[move] + '?play=' + (++onceCharacterPlays);
  }
  function hideBroadcastCharacter() {
    document.querySelector('[data-gnw-onair-character]')?.classList.remove('is-visible');
  }
  // 말하는 개미롱 (owner 2026-12-19, "자막 위에 가운데 나오는거"): while the broadcast reads an
  // article aloud, 개미롱 rises up right above the big caption, in the middle (the same place as the
  // other 개미롱, so a long caption keeps the full width), moves his mouth with the voice, and sinks
  // back when the reading ends. Smaller than the others so the news list behind shows. He is
  // separate from the caption and changes nothing about it ("자막이랑 따로"). Three
  // drawings that differ only around the mouth (character/talk/mouth_*.webp, keep the names so new
  // drawings can replace them) are swapped. The mouth follows how loud the Supertonic voice is:
  // the same WAV is decoded once more on the side (the playing audio is not touched) and every
  // 60ms of it gets closed / half / open. If that decoding fails, the mouth just opens and closes
  // in turn while the voice plays. Not on the silent headline rotation and not on Chat's reading.
  // The 3-second 속보 runner shows first, then he comes in; on 일정 news prayer shows instead.
  // To turn him off, set this to false (or window.GaemiGTPOnairTalker = false on the broadcast PC).
  const BROADCAST_TALKER_ON = true;
  function broadcastTalkerOn() {
    return BROADCAST_TALKER_ON && window.GaemiGTPOnairTalker !== false;
  }
  const BROADCAST_TALKER_MOUTHS = ['closed', 'half', 'open'];
  const BROADCAST_TALKER_STEP_S = 0.06;
  const BROADCAST_TALKER_TICK_MS = 30;
  const BROADCAST_TALKER_FALLBACK_MS = 120;
  const talker = { audio: null, envelope: null, timer: null };
  function talkerElement() {
    let element = document.querySelector('[data-gnw-onair-talker]');
    if (!element) {
      element = document.createElement('div');
      element.className = 'gnw-onair-talker';
      element.setAttribute('data-gnw-onair-talker', '');
      element.setAttribute('aria-hidden', 'true');
      element.dataset.mouth = 'closed';
      element.innerHTML = BROADCAST_TALKER_MOUTHS
        .map(mouth => `<img alt="" decoding="async" data-mouth="${mouth}" src="/character/talk/mouth_${mouth}.webp">`)
        .join('');
      document.body.appendChild(element);
    }
    return element;
  }
  // Loudness of the voice per 60ms, as closed / half / open, measured against the loud parts of
  // this same article so a quiet voice still opens the mouth.
  async function talkerEnvelope(blob) {
    const Offline = window.OfflineAudioContext || window.webkitOfflineAudioContext;
    if (!Offline || typeof blob?.arrayBuffer !== 'function') return null;
    const context = new Offline(1, 1, 16000);
    const buffer = await context.decodeAudioData(await blob.arrayBuffer());
    const samples = buffer.getChannelData(0);
    const step = Math.max(1, Math.round(buffer.sampleRate * BROADCAST_TALKER_STEP_S));
    const levels = [];
    for (let start = 0; start < samples.length; start += step) {
      const end = Math.min(samples.length, start + step);
      let sum = 0;
      for (let i = start; i < end; i++) sum += samples[i] * samples[i];
      levels.push(Math.sqrt(sum / (end - start)));
    }
    const loud = levels.filter(level => level > 0.002).sort((a, b) => a - b);
    const top = loud.length ? loud[Math.floor(loud.length * 0.9)] : 0;
    if (!(top > 0)) return null;
    return levels.map(level => (level < top * 0.18 ? 'closed' : level < top * 0.55 ? 'half' : 'open'));
  }
  // Called before the voice starts; the side decoding runs while it plays.
  function prepareBroadcastTalker(audio, blob) {
    endBroadcastTalker();
    if (!broadcastTalkerOn()) return;
    talker.audio = audio;
    Promise.resolve()
      .then(() => talkerEnvelope(blob))
      .then(envelope => { if (talker.audio === audio) talker.envelope = envelope; })
      .catch(() => {});
  }
  function talkerMouth() {
    const audio = talker.audio;
    if (!audio || audio.paused === true || audio.ended === true) return 'closed';
    if (talker.envelope) {
      const time = Number(audio.currentTime);
      if (!(time >= 0)) return 'closed';
      return talker.envelope[Math.floor(time / BROADCAST_TALKER_STEP_S)] || 'closed';
    }
    return ['half', 'open', 'half', 'closed'][Math.floor(Date.now() / BROADCAST_TALKER_FALLBACK_MS) % 4];
  }
  function showBroadcastTalker() {
    if (!talker.audio || !broadcastTalkerOn()) return;
    const element = talkerElement();
    element.dataset.mouth = talkerMouth();
    element.classList.add('is-visible');
    if (talker.timer) return;
    talker.timer = setInterval(() => {
      const mouth = talkerMouth();
      if (element.dataset.mouth !== mouth) element.dataset.mouth = mouth;
    }, BROADCAST_TALKER_TICK_MS);
  }
  // Existing verified issuer registries only; no quote/news/model request.
  function editorialMentionEntries(article) {
    const entries = new Map();
    const put = (raw, name, explicit=false) => {
      const symbol = relatedSymbol(raw);
      name = String(name || '').trim();
      if (!symbol || !name) return;
      const previous = entries.get(symbol);
      if (previous) {
        if (!previous.aliases.includes(name)) previous.aliases.push(name);
        if (explicit) previous.explicit = true;
        return;
      }
      entries.set(symbol,{symbol,name:relatedStockName(symbol)||name,aliases:[name],explicit});
    };
    for (const table of [RELATED_STOCK_NAMES,KR_RELATED_STOCK_NAMES,ALPACA_CAPTION_NAMES]) {
      for (const [symbol,name] of Object.entries(table)) put(symbol,name);
    }
    for (const [symbol,name] of relatedRankingNames) put(symbol,name);
    const tickers = [...new Set((Array.isArray(article?.tickers)?article.tickers:[]).map(relatedSymbol).filter(Boolean))];
    for (const symbol of tickers) {
      const name=relatedStockName(symbol)||(tickers.length===1?article.stock_name:'')||ALPACA_CAPTION_NAMES[symbol];
      if(name) put(symbol,name,true);
    }
    // Sector articles often have no stock ticker array, but may already supply
    // verified constituent metadata. Never invent tickers from text.
    for(const member of Array.isArray(article?.related_members)?article.related_members:[]) {
      const ticker=member?.ticker||member?.symbol;
      const name=member?.name_ko||member?.name||relatedStockName(ticker);
      if(ticker&&name)put(ticker,name,true);
    }
    return [...entries.values()];
  }
  function registeredMentionTerms(article) {
    const terms=[...(window.GaemiGTPTickerMarks?.mentionTerms?.()||[]),...(window.GaemiGTPMentionTaxonomy||[]),...(window.GaemiGTPMentionIndicators||[]),
      {kind:'theme',label:'DRAM',aliases:['D램','디램','모바일 D램','모바일D램','모바일 디램','모바일 DRAM']},
      {kind:'keyword',label:'연준'},{kind:'keyword',label:'매파',aliases:['매파적']},{kind:'keyword',label:'비둘기파',aliases:['비둘기파적']},
      {kind:'keyword',label:'AI 투자',aliases:['AI투자']},
      {kind:'keyword',label:'금리',aliases:['기준금리','국채금리','국채 금리','기준 금리']},
      {kind:'keyword',label:'보안'},{kind:'keyword',label:'해킹'},{kind:'keyword',label:'데이터'},{kind:'keyword',label:'투자'},{kind:'keyword',label:'트럼프'},
      {kind:'keyword',label:'실적',aliases:['실적 발표']},{kind:'keyword',label:'매출',aliases:['매출액']},
      {kind:'keyword',label:'영업이익',aliases:['영업 이익']},{kind:'keyword',label:'순이익',aliases:['순 이익']},
      {kind:'keyword',label:'EPS',aliases:['주당순이익','주당 순이익']},
      {kind:'keyword',label:'상회',aliases:['예상 상회','예상치 상회','예상을 상회','예상치를 상회']},
      {kind:'keyword',label:'하회',aliases:['예상 하회','예상치 하회','예상을 하회','예상치를 하회']},
      {kind:'keyword',label:'부합',aliases:['예상 부합','예상치 부합','예상과 부합','예상치에 부합']},
      {kind:'keyword',label:'가이던스'},{kind:'keyword',label:'전망 상향',aliases:['전망을 상향']},{kind:'keyword',label:'전망 하향',aliases:['전망을 하향']}];
    for(const [label,symbol] of Object.entries(MARKET_SYMBOLS))terms.push({kind:'market',label,aliases:[symbol]});
    // Article metadata already uses the registered classification vocabulary.
    for(const [kind,field] of [['sector','related_sectors'],['sector','industries'],['theme','related_themes']]){
      for(const label of taxonomyLabels(article,field))terms.push({kind,label});
    }
    for(const label of taxonomyLabels(article,'markets')){
      if(window.GaemiGTPTickerMarks?.market?.(label))terms.push({kind:'market',label});
    }
    return terms;
  }
  function speechMentionMatches(api,spoken,article){
    if(!api)return [];
    try{return api.collect(spoken,editorialMentionEntries(article),registeredMentionTerms(article))||[];}
    catch(_){return [];}
  }
  // Same pop as the vertical recorder, only while the live broadcast voice plays.
  // This is a transparent layer anchored above the existing caption, not a widget.
  const liveMention={audio:null,timer:null,node:null};
  function stopBroadcastMention(audio=null){
    if(audio&&liveMention.audio!==audio)return;
    clearInterval(liveMention.timer);liveMention.timer=null;liveMention.audio=null;
    if(liveMention.node)liveMention.node.hidden=true;
  }
  function startBroadcastMention(audio,spoken,item){
    if(!IS_BROADCAST_PAGE)return;
    stopBroadcastMention();
    const api=window.GaemiGTPEditorialStockMentions;
    const matches=speechMentionMatches(api,spoken,item);
    if(!matches.length)return;
    liveMention.audio=audio;
    let timings=null,lastName='',lastWidth=0,measuredWidth=1;
    function paint(){
      if(liveMention.audio!==audio||!broadcast.running||audio.paused||audio.ended){
        if(liveMention.node)liveMention.node.hidden=true;return;
      }
      const envelope=talker.audio===audio?talker.envelope:null;
      const duration=Number.isFinite(audio.duration)&&audio.duration>0?audio.duration:envelope?.length*BROADCAST_TALKER_STEP_S;
      if(!timings&&Number.isFinite(duration)&&duration>0)timings=api.cues(spoken,matches,duration,envelope,BROADCAST_TALKER_STEP_S);
      const cue=api.active(timings,Number(audio.currentTime));
      if(!cue){if(liveMention.node)liveMention.node.hidden=true;return;}
      let node=liveMention.node;
      if(!node){
        node=document.createElement('div');node.className='gnw-onair-mention-pop';node.setAttribute('data-gnw-onair-mention-pop','');node.setAttribute('aria-hidden','true');
        node.appendChild(document.createElement('span'));node.hidden=true;document.body.appendChild(node);liveMention.node=node;
      }
      node.hidden=false;
      const span=node.firstElementChild,max=window.innerWidth*.96;
      if(lastName!==cue.name||lastWidth!==max){
        span.textContent=cue.name;span.style.fontSize='';span.style.transform='';
        let px=parseFloat(window.getComputedStyle(span).fontSize);
        if(!Number.isFinite(px))px=Math.min(window.innerWidth*260/1080,window.innerHeight*.1354);
        measuredWidth=Math.max(1,span.offsetWidth||cue.name.length*px*.8);
        if(measuredWidth>max){px*=max/measuredWidth;span.style.fontSize=px+'px';measuredWidth=Math.max(1,span.offsetWidth||max);}
        lastName=cue.name;lastWidth=max;
      }
      const enter=Math.max(0,Math.min(1,cue.age/.16));
      const scalePop=enter<.65?.84+.25*(enter/.65):1.09-.09*((enter-.65)/.35);
      const alpha=Math.max(0,Math.min(1,cue.age/.05,cue.interrupted?1:cue.remaining/.18));
      const xScale=Math.min(scalePop*Math.min(1.22,max/measuredWidth),max/measuredWidth);
      span.style.transform='translateY('+(-8*(1-enter)/1080*window.innerWidth)+'px) scale('+xScale+','+scalePop+')';
      node.style.opacity=String(alpha);
    }
    const safePaint=()=>{try{paint();}catch(_){stopBroadcastMention(audio);}};
    safePaint();if(liveMention.audio===audio)liveMention.timer=setInterval(safePaint,BROADCAST_TALKER_TICK_MS);
  }
  // The Shorts widget has its own one-shot audio and mouth state. It never
  // enters the regular broadcast queue or creates the bottom caption.
  let editorialShortSession = null;
  function editorialShortMetadata(item) {
    // Use the same verified subject, category, movement and taxonomy as the live character.
    // The recorder reuses data without mutating the article or the broadcast presentation.
    const meta = broadcastHeadlineMetadata(item);
    const sectors = articleTaxonomyLabels(item,'sector');
    const themes = articleTaxonomyLabels(item,'industry');
    const caption = String(broadcastCaption(item)||'');
    const subject = meta.subject || categoryLabel(meta.main) || '개미 FM';
    const keyword = subject && caption.startsWith(subject+' ') ? caption.slice(subject.length+1) : caption;
    return {subject,market:'',main:meta.subject?(isSectorWhyUp(item)||isThemeClose(item)||meta.main==='테마'?'업종':categoryLabel(meta.main)):'',sub:meta.sub,direction:meta.direction,keyword,
      sectors,themes,tags:[...sectors,...themes]};
  }
  function playEditorialShort(article, report, options = {}) {
    if (!IS_EDITORIAL || !deskControl || typeof report !== 'function') return null;
    if (broadcast.running || broadcast.previewing || editorialShortSession) { report('busy'); return null; }
    const directText = typeof options.directText === 'string' ? options.directText.trim().slice(0,1200) : '';
    const text = directText || (article ? broadcastText(article) : '');
    if (!text) { report('failed'); return null; }
    const spoken = broadcastSpeechText(text);
    // Administrator/Shorts only: full words or no pop. Registered mentions are
    // used solely to preserve exact issuer names inside the complete word stream.
    const fullSpeech = options.fullSpeechEffects === true;
    const mentionApi = fullSpeech ? window.GaemiGTPEditorialStockMentions : null;
    const registered = fullSpeech ? speechMentionMatches(mentionApi,spoken,directText ? null : article) : [];
    const mentions = fullSpeech ? (mentionApi?.fullSpeechMentions?.(spoken,registered,editorialMentionEntries(directText ? null : article))||[]) : [];
    let mentionCues = null;
    const request = new AbortController();
    let audio = null, url = null, mouthTimer = null, envelope = null, ended = false;
    const session = {stop:()=>finish('stopped')};
    editorialShortSession = session;
    function finish(status) {
      if (ended) return;
      ended = true;
      request.abort();
      clearInterval(mouthTimer);
      if (audio) try { audio.pause(); } catch (_) {}
      if (url) URL.revokeObjectURL(url);
      if (editorialShortSession === session) editorialShortSession = null;
      report(status);
    }
    async function read() {
      report('loading');
      try {
        const response = await fetch(TTS_ENDPOINT, {
          method:'POST', mode:'cors', targetAddressSpace:'loopback',
          headers:{'Content-Type':'application/json'},
          body:JSON.stringify({text:spoken,voice:voiceForBroadcastItem(directText ? {category:'종목'} : article),lang:'ko',response_format:'wav'}),
          signal:request.signal
        });
        if (!response.ok) throw Error('voice_unavailable');
        const blob = await response.blob();
        if (ended) return;
        url = URL.createObjectURL(blob);
        audio = new Audio(url);
        audio.addEventListener('ended',()=>finish('finished'),{once:true});
        audio.addEventListener('error',()=>finish('failed'),{once:true});
        talkerEnvelope(blob).then(value=>{envelope=value;}).catch(()=>{});
        // In the administrator only, let the local video recorder attach to this existing
        // audio element and start after TTS becomes available, before any speech plays.
        if (typeof options.prepareAudio === 'function') await options.prepareAudio(audio);
        if (ended) return;
        await audio.play();
        if (ended) return;
        report('speaking');
        const started=Date.now();
        mouthTimer=setInterval(()=>{
          if (ended) return;
          const mouth = audio.paused ? 'closed'
            : envelope ? (envelope[Math.floor(audio.currentTime/BROADCAST_TALKER_STEP_S)] || 'closed')
            : ['half','open','half','closed'][Math.floor((Date.now()-started)/120)%4];
          const duration=Number.isFinite(audio.duration)&&audio.duration>0?audio.duration:envelope?.length*BROADCAST_TALKER_STEP_S;
          if (mentionApi&&mentions.length&&!mentionCues&&Number.isFinite(duration)&&duration>0) {
            mentionCues=mentionApi.cues(spoken,mentions,duration,envelope,BROADCAST_TALKER_STEP_S,fullSpeech);
          }
          // Both preview and recorder use the playing WAV's time, not Date.now().
          const mention=!audio.paused&&mentionApi?mentionApi.active(mentionCues,audio.currentTime):null;
          report('mouth',mouth,mention);
        },BROADCAST_TALKER_TICK_MS);
      } catch (_) { if(!ended)finish('failed'); }
    }
    void read();
    return session;
  }
  function hideBroadcastTalker() {
    clearInterval(talker.timer);
    talker.timer = null;
    const element = document.querySelector('[data-gnw-onair-talker]');
    if (!element) return;
    element.classList.remove('is-visible');
    element.dataset.mouth = 'closed';
  }
  function endBroadcastTalker() {
    hideBroadcastTalker();
    talker.audio = null;
    talker.envelope = null;
  }
  // 속보 개미롱 (owner 2026-12-15): on news read as breaking (the same flag as the 속보 tag and
  // "속보입니다"), breaking.webp runs through with a megaphone once (about 3 seconds) and goes.
  // If that article's keyword also says up or down, rise/fall follows for the rest of the reading.
  const BROADCAST_BREAKING_SRC = '/character/breaking.webp';
  const BROADCAST_BREAKING_MS = 3000;
  let breakingBlob = null;
  let breakingBlobLoad = null;
  let breakingPlays = 0;
  let breakingTimer = null;
  let breakingObjectUrl = null;
  // Loaded once per broadcast start, so each 속보 can start the drawing from its first frame
  // with a fresh blob address instead of downloading it again.
  function preloadBreakingCharacter() {
    if (breakingBlob || breakingBlobLoad) return;
    breakingBlobLoad = Promise.resolve()
      .then(() => fetch(BROADCAST_BREAKING_SRC))
      .then(response => (response?.ok && typeof response.blob === 'function' ? response.blob() : null))
      .then(blob => { breakingBlob = blob || null; })
      .catch(() => {})
      .finally(() => { breakingBlobLoad = null; });
  }
  function playBroadcastBreakingCharacter(item) {
    hideBroadcastCharacter();
    let element = document.querySelector('[data-gnw-onair-breaking-character]');
    if (!element) {
      element = document.createElement('div');
      element.className = 'gnw-onair-breaking-character';
      element.setAttribute('data-gnw-onair-breaking-character', '');
      element.setAttribute('aria-hidden', 'true');
      element.innerHTML = '<img alt="" decoding="async">';
      document.body.appendChild(element);
    }
    const image = element.querySelector('img');
    if (breakingObjectUrl) {
      try { URL.revokeObjectURL(breakingObjectUrl); } catch (_) {}
      breakingObjectUrl = null;
    }
    // A new address makes the browser play the animation from its first frame every time.
    if (breakingBlob) {
      breakingObjectUrl = URL.createObjectURL(breakingBlob);
      image.src = breakingObjectUrl;
    } else {
      image.src = BROADCAST_BREAKING_SRC + '?play=' + (++breakingPlays);
    }
    element.classList.add('is-visible');
    clearTimeout(breakingTimer);
    breakingTimer = setTimeout(() => {
      breakingTimer = null;
      hideBroadcastBreakingCharacter();
      showBroadcastCharacter(item);
    }, BROADCAST_BREAKING_MS);
  }
  function hideBroadcastBreakingCharacter() {
    clearTimeout(breakingTimer);
    breakingTimer = null;
    document.querySelector('[data-gnw-onair-breaking-character]')?.classList.remove('is-visible');
  }
  // 새 뉴스 읽기 헤드라인 순환: restore on the live broadcast page (owner 2026-12-24).
  // While 새 뉴스 자동 낭독 waits, the newest 20 captions
  // take turns silently and without 개미롱 for 3 seconds.
  // The caption slides in, stays for that time, goes down, and the
  // screen stays clear for 3 seconds before the next one, so the bottom of the site shows half
  // the time ("하나씩 나오게", owner 2026-12-15). After the 20th the list is read again from the
  // newest. A new article stops the rotation at once and is read as before (caption + voice +
  // 개미롱); the rotation starts again from the newest when the reading ends. 모아 읽기 does not rotate.
  const BROADCAST_ROTATE_COUNT = 20;
  const broadcastRotateShowMs = () => window.GaemiGTPPageMode === 'broadcast'
    ? (window.GaemiGTPHeadlines?.dwellMs || 5000) : 3000;
  const BROADCAST_ROTATE_GAP_MS = 3000;
  function headlineRotationAllowed() {
    // The broadcast page now reserves the opening caption for actual speech.
    return !IS_BROADCAST_PAGE && broadcast.running && broadcast.ready && currentBroadcastMode() === 'live' && !broadcast.processing
      && !broadcast.incomingQueue.length && !broadcast.queue.length;
  }
  function stopHeadlineRotation() {
    const wasRotating = Boolean(broadcast.rotateTimer) || broadcast.rotateList.length > 0;
    clearTimeout(broadcast.rotateTimer);
    broadcast.rotateTimer = null;
    broadcast.rotateList = [];
    broadcast.rotateIndex = 0;
    if (wasRotating) hideBroadcastCaption();
  }
  function startHeadlineRotation() {
    stopHeadlineRotation();
    if (headlineRotationAllowed()) showNextRotatingHeadline();
  }
  function showNextRotatingHeadline() {
    broadcast.rotateTimer = null;
    if (!headlineRotationAllowed()) return;
    if (broadcast.rotateIndex >= broadcast.rotateList.length) {
      broadcast.rotateList = broadcastRows().filter(item => broadcastCaption(item))
        .slice(0, BROADCAST_ROTATE_COUNT);
      broadcast.rotateIndex = 0;
    }
    const item = broadcast.rotateList[broadcast.rotateIndex++];
    if (!item) {
      hideBroadcastCaption();
      broadcast.rotateTimer = setTimeout(showNextRotatingHeadline, BROADCAST_ROTATE_GAP_MS);
      return;
    }
    showBroadcastCaption(item, false);
    broadcast.rotateTimer = setTimeout(() => {
      broadcast.rotateTimer = null;
      if (!headlineRotationAllowed()) return;
      hideBroadcastCaption();
      broadcast.rotateTimer = setTimeout(showNextRotatingHeadline, BROADCAST_ROTATE_GAP_MS);
    }, broadcastRotateShowMs());
  }
  function allBroadcastRows() {
    return [...currentItems(), ...(ai()?.newsItems() || [])]
      .filter(item => item && !isBareMetric(item) && broadcastText(item))
      .sort((a, b) => stamp(b) - stamp(a));
  }
  // 방송은 ▶를 누를 때 고른 탭(분류·소분류·섹터/테마 선택)의 뉴스만 읽는다 (owner 2026-12-19:
  // "전체 누르면 전체 방송, 종목 누르면 종목 뉴스만"). 방송 중 탭을 바꿔도 끌 때까지 그대로다.
  function inBroadcastTab(item) {
    return (item.ai || eligibleNews(item)) && inCategory(item, broadcast.view);
  }
  function broadcastRows() {
    return allBroadcastRows().filter(inBroadcastTab);
  }
  function scanIncomingNews() {
    if (!broadcast.running || !broadcast.ready || broadcast.single || broadcast.selectedReplay) return;
    const incoming = allBroadcastRows().filter(item => {
      const key = broadcastKey(item);
      if (broadcast.seenKeys.has(key)) return false;
      const prefix = [String(item.id || '').trim(), String(item.published_at || '').trim()].join('|') + '|';
      const correction = (item.editorial_edited || isIndicatorPair(item)) && [...broadcast.seenKeys].some(seen => seen.startsWith(prefix));
      broadcast.seenKeys.add(key);
      if (correction) return false;
      return inBroadcastTab(item);
    }).sort((a, b) => stamp(a) - stamp(b));
    if (!incoming.length) return;
    stopHeadlineRotation();
    broadcast.incomingQueue.push(...incoming);
    void drainBroadcastQueue();
  }
  const BROADCAST_RENDER_SETTLE_MS = 50;
  const BROADCAST_REINTRO_GAP_MS = 3 * 60 * 1000;
  const BROADCAST_CATEGORY_INTROS = {
    속보: '외신입니다.',
    시장: '시장 뉴스입니다.',
    업종: '섹터 뉴스입니다.',
    종목: '종목 뉴스입니다.'
  };
  // Keep the existing TTS request size; long Reuters bodies are read in order, not truncated.
  async function speakBroadcastItem(item, session, breaking) {
    let remaining = broadcastText(item);
    if (!(item?.ai?.reuters || isLongFeatureArticle(item) || isFreeMarketSummary(item)) || remaining.length <= 1100) return speakBroadcastPart(item,session,breaking,remaining,false);
    let continuation = false;
    while (remaining && broadcast.running && broadcast.session === session) {
      let end = Math.min(remaining.length,1100);
      if (end < remaining.length) {
        const boundary = Math.max(remaining.lastIndexOf('. ',end-1),remaining.lastIndexOf('? ',end-1),remaining.lastIndexOf('! ',end-1));
        if (boundary > 550) end=boundary+1;
        else { const space=remaining.lastIndexOf(' ',end-1); if(space>550) end=space; }
      }
      await speakBroadcastPart(item,session,breaking && !continuation,remaining.slice(0,end).trim(),continuation);
      remaining=remaining.slice(end).trim(); continuation=true;
    }
  }
  async function speakBroadcastPart(item, session, breaking, text, continuation) {
    if (!text) return;
    const category = broadcastCategory(item);
    const now = Date.now();
    const isLive = currentBroadcastMode() === 'live';
    const silentLongEnough = broadcast.lastSpokenAt > 0
      && now - broadcast.lastSpokenAt >= BROADCAST_REINTRO_GAP_MS;
    const categoryChanged = broadcast.lastSpokenCategory !== category;
    const intro = BROADCAST_CATEGORY_INTROS[category];
    const spokenText = continuation ? text : breaking ? `속보입니다. ${text}`
      : intro && (isLive || categoryChanged || silentLongEnough) ? `${intro} ${text}` : text;
    const spoken = broadcastSpeechText(spokenText);
    const controller = new AbortController();
    broadcast.abortController = controller;
    const response = await fetch(TTS_ENDPOINT, {
      method: 'POST',
      mode: 'cors',
      targetAddressSpace: 'loopback',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: spoken, voice: voiceForBroadcastItem(item), lang: 'ko', response_format: 'wav' }),
      signal: controller.signal
    });
    if (broadcast.abortController === controller) broadcast.abortController = null;
    if (!response.ok) {
      let detail = '';
      try {
        const payload = await response.json();
        detail = payload?.error?.message || payload?.detail || '';
      } catch (_) {}
      throw new Error(detail || '음성 생성 오류 (' + response.status + ')');
    }
    const blob = await response.blob();
    if (!broadcast.running || broadcast.session !== session) return;
    const objectUrl = URL.createObjectURL(blob);
    broadcast.objectUrl = objectUrl;
    const audio = new Audio(objectUrl);
    broadcast.audio = audio;
    let finish = null;
    const playback = new Promise((resolve, reject) => {
      let settled = false;
      const done = () => {
        if (settled) return;
        settled = true;
        if (broadcast.finishAudio === done) broadcast.finishAudio = null;
        resolve();
      };
      const fail = () => {
        if (settled) return;
        settled = true;
        if (broadcast.finishAudio === done) broadcast.finishAudio = null;
        reject(new Error('음성 재생에 실패했습니다.'));
      };
      finish = done;
      broadcast.finishAudio = done;
      audio.addEventListener('ended', done, { once: true });
      audio.addEventListener('error', fail, { once: true });
      prepareBroadcastTalker(audio, blob);
      showBroadcastCaption(item, breaking);
      // Never overlap the one-off stock-surge mascot with the breaking mascot.
      if (isPopularSurge(item)) {
        hideBroadcastBreakingCharacter();
        showBroadcastCharacter(item);
      } else if (breaking) playBroadcastBreakingCharacter(item);
      else showBroadcastCharacter(item);
      showBroadcastTaxonomy(item);
      showBroadcastHeadline(item);
      Promise.resolve(audio.play()).then(() => {
        if (broadcast.session === session && broadcast.running) {try{startBroadcastMention(audio,spoken,item);}catch(_){stopBroadcastMention(audio);}notifyDeskAudio('speaking');}
      }).catch(fail);
    });
    try {
      await playback;
      if (broadcast.running && broadcast.session === session) {
        broadcast.lastSpokenCategory = breaking ? null : category;
        broadcast.lastSpokenAt = Date.now();
      }
    } finally {
      stopBroadcastMention(audio);
      hideBroadcastTaxonomy();
      hideBroadcastCaption();
      hideBroadcastBreakingCharacter();
      hideBroadcastCharacter();
      endBroadcastTalker();
      if (broadcast.finishAudio === finish) broadcast.finishAudio = null;
      if (broadcast.audio === audio) broadcast.audio = null;
      if (broadcast.objectUrl === objectUrl) {
        URL.revokeObjectURL(objectUrl);
        broadcast.objectUrl = null;
      }
    }
  }
  async function drainBroadcastQueue() {
    if (broadcast.processing || !broadcast.running || !broadcast.ready) return;
    broadcast.processing = true;
    const session = broadcast.session;
    try {
      // Let the news widget paint the newly rendered article before starting its audio.
      await new Promise(resolve => setTimeout(resolve, BROADCAST_RENDER_SETTLE_MS));
      while (broadcast.running && broadcast.session === session
        && (broadcast.incomingQueue.length || broadcast.queue.length)) {
        const incoming = broadcast.incomingQueue.shift();
        let item = incoming || broadcast.queue.shift();
        if (!broadcast.single && /^(?:macro:|ai:market:|editor:)/.test(item.id || '')) {
          const latest = allBroadcastRows().find(row => row.id === item.id && row.published_at === item.published_at);
          if (!latest) continue;
          item = latest;
        }
        await speakBroadcastItem(item, session, Boolean(incoming) && currentBroadcastMode() !== 'live');
      }
    } catch (error) {
      if (broadcast.running && broadcast.session === session) {
        broadcast.running = false;
        broadcast.ready = false;
        broadcast.activeMode=null;
        syncAiRefresh();
        broadcast.queue.length = 0;
        broadcast.incomingQueue.length = 0;
        notifyDeskAudio('playback_failed');
        console.warn('News voice playback failed:', error);
      }
    } finally {
      broadcast.processing = false;
      if (broadcast.single && broadcast.session === session && broadcast.running) {
        stopBroadcast();
        notifyDeskAudio('finished');
      }
      updateBroadcastUI();
      if (broadcast.running && (broadcast.incomingQueue.length || broadcast.queue.length)) void drainBroadcastQueue();
      else if (isRepeatMode(currentBroadcastMode())) scheduleBroadcastRepeat();
      else startHeadlineRotation();
    }
  }
  // 반복 읽기: the list is read newest first, then again from the newest until the broadcast is
  // stopped. News of the chosen tab arriving meanwhile is read once right away as breaking news and
  // joins the next round.
  const BROADCAST_REPEAT_GAP_MS = 3000;
  const BROADCAST_REPEAT_IDLE_MS = 30000;
  const BROADCAST_REPEAT_WINDOW_MS = 24 * 60 * 60 * 1000;
  // 재방송 (owner 2026-12-26): the 24-hour news of the chosen tab, again and again. 종목방송 is now
  // the 종목 tab + 재방송.
  function isRepeatMode(mode) {
    return mode === 'repeat';
  }
  function repeatBroadcastRows() {
    const now = Date.now();
    let rows;
    if(broadcast.selectedReplay){
      // Resolve exact article identities in click order, not feed timestamp order.
      const byRef=new Map();
      for(const item of allBroadcastRows()){
        const ref=replayRef(item);
        if(!byRef.has(ref))byRef.set(ref,item);
      }
      rows=broadcast.selectedReplay.map(ref=>byRef.get(ref)).filter(Boolean);
    }else rows=broadcastRows();
    return rows.filter(item => now - stamp(item) < BROADCAST_REPEAT_WINDOW_MS && (!broadcast.selectedReplay||stamp(item)<=now));
  }
  function scheduleBroadcastRepeat(delay = BROADCAST_REPEAT_GAP_MS) {
    if (!broadcast.running || !broadcast.ready || !isRepeatMode(currentBroadcastMode()) || broadcast.repeatTimer) return;
    const session = broadcast.session;
    broadcast.repeatTimer = setTimeout(() => {
      broadcast.repeatTimer = null;
      if (!broadcast.running || broadcast.session !== session || broadcast.processing
        || broadcast.incomingQueue.length || broadcast.queue.length) return;
      const rows = repeatBroadcastRows();
      for (const item of rows) broadcast.seenKeys.add(broadcastKey(item));
      broadcast.queue.push(...rows);
      if (broadcast.queue.length) void drainBroadcastQueue();
      else if(broadcast.selectedReplay)stopBroadcast();
      else scheduleBroadcastRepeat(BROADCAST_REPEAT_IDLE_MS);    // no news to read yet: look again later
    }, delay);
  }
  const notifyDeskAudio = code => {
    if (IS_EDITORIAL && deskControl)
      deskControl.onPlayback?.(code);
  };
  function exactBroadcastStory(ref) {
    if (!ref || typeof ref.id !== 'string' || typeof ref.published_at !== 'string') return null;
    return allBroadcastRows().find(item =>
      String(item.id) === ref.id && String(item.published_at) === ref.published_at) || null;
  }
  async function startBroadcast(options = {}) {
    if (IS_EDITORIAL) editorialShortSession?.stop();
    if (broadcast.running) return {ok:true,code:'ready',running:true};
    const session = ++broadcast.session;
    const mode = IS_BROADCAST_PAGE && options.source==='header' ? 'live' : broadcast.mode;
    broadcast.source=IS_BROADCAST_PAGE&&options.source==='header'?'header':'widget';
    broadcast.activeMode=mode;
    broadcast.selectedReplay=mode==='repeat' && broadcast.source!=='header' && !options.story && !options.selectedDeskArticle && replaySelection.size?[...replaySelection.keys()]:null;
    if(IS_BROADCAST_PAGE)window.GaemiGTPReplySpeech?.stop?.();
    broadcast.running = true;
    syncAiRefresh();
    broadcast.notice = '';
    broadcast.ready = false;
    broadcast.lastSpokenCategory = null;
    broadcast.lastSpokenAt = 0;
    broadcast.queue.length = 0;
    broadcast.incomingQueue.length = 0;
    broadcast.seenKeys = new Set();
    const deskArticle = IS_EDITORIAL && deskControl ? options.selectedDeskArticle || null : null;
    broadcast.single = Boolean(options.story || deskArticle);
    broadcast.deskArticleKey = deskArticle ? broadcastKey(deskArticle) : '';
    broadcast.view = options.view || { selected, sub, taxonomySelection };
    updateBroadcastUI();
    preloadBreakingCharacter();
    preloadOnceCharacters();
    if (broadcastTalkerOn()) talkerElement(); // loads the three mouth drawings before the first article
    try {
      const healthResponse = await fetch(TTS_HEALTH_ENDPOINT, {
        method: 'GET', mode: 'cors', targetAddressSpace: 'loopback'
      });
      if (!healthResponse.ok) throw new Error('음성 서버가 응답하지 않습니다.');
      const health = await healthResponse.json();
      if (health?.status !== 'ok') throw new Error('음성 엔진이 준비되지 않았습니다.');
      if (!broadcast.running || broadcast.session !== session) return;
      if (!deskArticle) await Promise.all([ai()?.load?.(), macro()?.load?.()]);
      if (!broadcast.running || broadcast.session !== session) return;
      if (broadcast.single) {
        const item = deskArticle || exactBroadcastStory(options.story);
        if (!item) {
          stopBroadcast();
          return {ok:false,code:'no_story',running:false};
        }
        broadcast.queue.push(item);
        broadcast.ready = true;
        void drainBroadcastQueue();
        return {ok:true,code:'ready',running:true};
      }
      // Every article present now counts as seen, so only later arrivals are read as new.
      const repeatRows = isRepeatMode(mode) ? repeatBroadcastRows() : [];
      const repeatKeys = isRepeatMode(mode) && !broadcast.selectedReplay ? new Set(repeatRows.map(broadcastKey)) : null;
      const rows = allBroadcastRows();
      for (const item of rows) {
        const key = broadcastKey(item);
        if (broadcast.seenKeys.has(key)) continue;
        broadcast.seenKeys.add(key);
        if (repeatKeys?.has(key)) broadcast.queue.push(item);
      }
      if(broadcast.selectedReplay)broadcast.queue.push(...repeatRows);
      broadcast.ready = true;
      if (broadcast.queue.length) void drainBroadcastQueue();
      else if (broadcast.selectedReplay) { stopBroadcast();return {ok:false,code:'no_story',running:false}; }
      else if (isRepeatMode(mode)) scheduleBroadcastRepeat(BROADCAST_REPEAT_IDLE_MS);
      else startHeadlineRotation();
      return {ok:true,code:'ready',running:true};
    } catch (error) {
      if (broadcast.running && broadcast.session === session) {
        broadcast.running = false;
        broadcast.ready = false;
        broadcast.activeMode=null;
        syncAiRefresh();
        broadcast.single = false;
        broadcast.notice = error?.message || '음성 서버 연결에 실패했습니다.';
        notifyDeskAudio('playback_failed');
        console.warn('News voice server connection failed:', error);
      }
      return {ok:false,code:'voice_unavailable',running:false};
    } finally {
      updateBroadcastUI();
    }
  }
  function stopBroadcast() {
    if (!broadcast.running) return;
    stopBroadcastMention();
    hideBroadcastTaxonomy();
    ++broadcast.session;
    broadcast.running = false;
    broadcast.ready = false;
    broadcast.activeMode=null;
    broadcast.single = false;
    broadcast.selectedReplay=null;
    broadcast.queue.length = 0;
    broadcast.incomingQueue.length = 0;
    clearTimeout(broadcast.repeatTimer);
    broadcast.repeatTimer = null;
    stopHeadlineRotation();
    broadcast.abortController?.abort();
    broadcast.abortController = null;
    if (broadcast.audio) {
      try { broadcast.audio.pause(); broadcast.audio.currentTime = 0; } catch (_) {}
    }
    const finish = broadcast.finishAudio;
    broadcast.finishAudio = null;
    finish?.();
    syncAiRefresh();
    updateBroadcastUI();
  }
  // The header controls the same broadcast engine without adding or opening the news widget.
  // Switching sources stops the prior run; the widget's selected default mode stays unchanged.
  function toggleHeaderBroadcast(){
    if(!IS_BROADCAST_PAGE||broadcast.previewing)return;
    if(isHeaderLiveActive()){stopBroadcast();return;}
    if(broadcast.running)stopBroadcast();
    return startBroadcast({source:'header',view:{selected:'전체',sub:'',taxonomySelection:''}});
  }
  let aiRefreshTimer = null;
  function refreshAi() {
    const loads=[ai()?.load?.()].filter(Boolean);
    Promise.all(loads).then(() => {
      // AI refresh cadence remains unchanged.
      if (detailId===null && widget()) render();
      scanIncomingNews();
    });
  }
  let macroRefreshTimer = null;
  function refreshMacro() {
    const load = macro()?.load?.();
    if (load) Promise.resolve(load).then(() => {
      if (detailId===null && widget()) render();
      scanIncomingNews();
    });
  }
  function syncAiRefresh() {
    const active = broadcast.running || Boolean(widget()) || Boolean(window.GaemiGTPNewsData?.hasSubscribers?.());
    if (active && !aiRefreshTimer) aiRefreshTimer = setInterval(refreshAi, 60000);
    if (active && !macroRefreshTimer) macroRefreshTimer = setInterval(refreshMacro, 30000);
    if (!active && aiRefreshTimer) { clearInterval(aiRefreshTimer); aiRefreshTimer = null; }
    if (!active && macroRefreshTimer) { clearInterval(macroRefreshTimer); macroRefreshTimer = null; }
  }

  window.addEventListener('gaemi:news-consumers-change', () => {
    if (window.GaemiGTPNewsData?.hasSubscribers?.() && !aiRefreshTimer && !macroRefreshTimer) {
      refreshAi();
      refreshMacro();
    }
    syncAiRefresh();
  });
  window.addEventListener('gaemi:widget-change', syncAiRefresh);

  // All non-전체 tabs expose the same configured filters, even on a day with
  // no corresponding articles. Also retain any real middle label supplied by
  // the feed. A filter never changes the article's saved main classification.
  function selectedSubcategories() {
    if(selected==='전체')return [];
    const rows=[...currentItems(),...(ai()?.newsItems()||[])].filter(item=>eligibleNews(item));
    const observed=rows.flatMap(item=>[subOf(item),movementFilter(item)]).filter(x=>x&&!MAIN.includes(x));
    return [...new Set([...SUBS['전체'],...observed,...(sub?[sub]:[])])];
  }
  function renderList(host) {
    const existingControl=host.querySelector(".gnw-tabbar > .gnw-broadcast-settings");
    const middle=selectedSubcategories();
    if(replaySelection.size&&!broadcast.running){
      const now=Date.now(),valid=new Set(allBroadcastRows().filter(item=>now-stamp(item)<BROADCAST_REPEAT_WINDOW_MS&&stamp(item)<=now).map(replayRef));
      for(const ref of replaySelection.keys())if(!valid.has(ref))replaySelection.delete(ref);
    }
    host.innerHTML = `
      <div class="gnw-tabbar">
      <div class="gnw-categories" role="group" aria-label="뉴스 분류">
        ${MAIN.map(c=>`<button type="button" data-gnw-cat="${escape(c)}"${c==='전체'?' data-widget-drag-handle="news-feed" title="누른 채로 끌면 위젯 이동"':''} class="gnw-category${c===selected?' is-active':''}" aria-pressed="${c===selected?'true':'false'}">${escape(tabLabel(c))}</button>`).join('')}
      </div>
        ${bodyBroadcastSettingsMarkup()}
      </div>
      ${middle.length?`<div class="gnw-subcategories" role="group" aria-label="세부 분류"><div class="gnw-subgroup">${middle.map(c=>`<button type="button" data-gnw-sub="${escape(c)}" class="gnw-subcategory${c===sub?' is-active':''}" aria-pressed="${c===sub?'true':'false'}">${escape(c)}</button>`).join('')}</div></div>`:''}
      ${selectionAvailable()&&replaySelection.size?`<div class="gnw-replay-selection"><span>선택 ${replaySelection.size}건</span><button type="button" data-gnw-clear-selection ${broadcast.running?'disabled':''}>선택 해제</button></div>`:''}
      <div class="gnw-list">
        ${renderAllList()}
      </div>
    `;
    const replacement=host.querySelector(".gnw-tabbar > .gnw-broadcast-settings");
    if(existingControl&&replacement)replacement.replaceWith(existingControl);
  }
  // Display-only cleanup for White House policy releases whose scraped first paragraph
  // repeats a near-identical translated headline before the official dateline.
  function compactArticleText(value) {
    return String(value || '').normalize('NFKC').toLowerCase().replace(/[\s\p{P}\p{S}]+/gu, '');
  }
  function articleHeadlineSimilarity(left, right) {
    const a = compactArticleText(left), b = compactArticleText(right);
    const max = Math.max(a.length, b.length);
    if (!max || Math.abs(a.length - b.length) / max > 0.35) return 0;
    let previous = Array.from({ length: b.length + 1 }, (_, i) => i);
    for (let i = 1; i <= a.length; i++) {
      const current = [i];
      for (let j = 1; j <= b.length; j++) {
        current[j] = Math.min(current[j - 1] + 1, previous[j] + 1,
          previous[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      }
      previous = current;
    }
    return 1 - previous[b.length] / max;
  }
  function articleBodyForDisplay(item) {
    const body = String(item?.body || item?.summary || '');
    if (!body || item?.source !== '백악관' || item?.category !== '정책') return body;
    const dateline = /백악관\s*20\d{2}년\s*\d{1,2}월\s*\d{1,2}일\s*/u.exec(body);
    if (!dateline || dateline.index > 280) return body;
    const repeatedLead = body.slice(0, dateline.index).trim();
    if (articleHeadlineSimilarity(repeatedLead, item.title) < 0.74) return body;
    const remaining = body.slice(dateline.index + dateline[0].length)
      .replace(/^[\s:：,，.。·—–-]+/u, '').trim();
    return remaining || body;
  }

  // Display-only fallback copied from the existing earnings/analyst Korean name tables.
  // Current AI names and Kiwoom TOP100 names are preferred; never infer a company from a headline.
  // Existing registered domestic stock codes from the KR taxonomy and broadcast groups.
  // Exact code lookup only, not company-name guesses or new market-data calls.
  const KR_RELATED_STOCK_NAMES = Object.freeze({"108490":"로보티즈","267260":"HD현대일렉","273940":"데스틴파워","277810":"레인보우로봇","298040":"효성중공업","307950":"현대오토에버","373220":"LG엔솔","402340":"SK스퀘어","451760":"컨텍","454910":"두산로보틱스","480200":"인터엑스","034020":"두산에너빌리티","054920":"한컴위드","005930":"삼성전자","000660":"SK하이닉스","005380":"현대차","053800":"안랩","0091L0":"엔키화이트햇","0012G0":"다비오","012210":"삼미금속","0015S0":"페스카로","009150":"삼성전기","066570":"LG전자","011070":"LG이노텍","000270":"기아","012330":"현대모비스","006400":"삼성SDI","018260":"삼성SDS","064400":"LG CNS","010120":"LS일렉트릭","015760":"한국전력","093320":"케이아이엔엑스","000500":"가온전선","083450":"GST","052690":"한전기술","034730":"SK","003550":"LG"});
  const RELATED_STOCK_NAMES = Object.freeze({
    "AAPL": "애플", "ABBV": "애브비", "ABNB": "에어비앤비", "ABT": "애보트", "ACN": "액센츄어",
    "ADAM": "아다마스 트러스트", "ADBE": "어도비", "ADI": "아날로그 디바이스", "ADSK": "오토데스크", "AEE": "애머런",
    "AFYA": "아피야", "AHR": "아메리칸 헬스케어 REIT", "AKR": "아카디아 리얼티 트러스트", "ALB": "앨버말", "ALL": "올스테이트",
    "AMAT": "어플라이드 머티리얼즈", "AMGN": "암젠", "AMTM": "아멘텀 홀딩스", "AMZN": "아마존", "ANET": "아리스타 네트웍스",
    "ANT": "앤트로픽", "AORT": "아티비온", "APA": "APA 코퍼레이션", "APP": "앱러빈", "ARR": "아머 레지던셜 리츠",
    "ASH": "애쉬랜드", "ASO": "아카데미 스포츠 앤 아웃도어스", "ATNM": "악티늄 파마슈티컬스", "AVA": "아비스타", "AVAV": "에어로바이런먼트",
    "AVGO": "브로드컴", "AXON": "액손", "AZO": "오토존", "BA": "보잉", "BAC": "뱅크오브아메리카",
    "BANC": "캘리포니아 은행", "BBOT": "브릿지바이오 온콜로지 테라퓨틱스", "BF.A": "브라운포먼", "BIRK": "버컨스톡 홀딩", "BKNG": "부킹홀딩스",
    "BLK": "블랙록", "BOKF": "BOK 파이낸셜", "BRK.A": "버크셔 해서웨이", "BRK.B": "버크셔 해서웨이", "BRX": "브릭스모어 프로퍼티 그룹",
    "C": "씨티그룹", "CADL": "캔델 테라퓨틱스", "CALC": "캘시메디카", "CAPR": "캐프리코 테라퓨틱스", "CASY": "케이시스 제너럴 스토어스",
    "CAT": "캐터필러", "CBIO": "크레센트 바이오파마", "CDNS": "케이던스", "CEG": "컨스텔레이션 에너지", "CHH": "초이스 호텔스 인터내셔널",
    "CHMI": "체리힐 모기지 인베스트먼트", "CNM": "코어 & 메인", "COGT": "코젠트 바이오사이언시스", "COIN": "코인베이스", "COLB": "컬럼비아 뱅킹 시스템",
    "COMP": "컴패스", "COST": "코스트코", "CPA": "코파 홀딩스", "CPB": "캠벨", "CPT": "캠든 프로퍼티 트러스트",
    "CQP": "셰니어 에너지 파트너스", "CRM": "세일즈포스", "CROX": "크록스", "CRWD": "크라우드스트라이크", "CRWV": "코어위브",
    "CSCO": "시스코", "CUBE": "큐브스마트", "CVX": "셰브론", "DBI": "디자이너 브랜즈", "DC": "다코타 골드",
    "DDOG": "데이터독", "DE": "디어", "DEI": "더글러스 에밋", "DELL": "델", "DG": "달러 제너럴",
    "DIS": "디즈니", "DLTR": "달러트리", "DOC": "헬스피크 프로퍼티스", "DPZ": "도미노피자", "DRH": "다이아몬드락 하스피탈리티",
    "DXCM": "덱스컴", "DYN": "다인 테라퓨틱스", "EGP": "이스트그룹 프로퍼티스", "EVRG": "에버지", "EW": "에드워즈 라이프사이언시스",
    "EXE": "익스팬드 에너지", "EXR": "엑스트라 스페이스 스토리지", "FCNCA": "퍼스트 시티즌스 뱅크셰어스", "FHB": "퍼스트 하와이안", "FHN": "퍼스트 호라이즌",
    "FRBT": "포브라이트", "FTNT": "포티넷", "FUN": "식스 플래그스 엔터테인먼트", "GE": "GE 에어로스페이스", "GH": "가단트 헬쓰",
    "GILD": "길리어드", "GIS": "제너럴밀스", "GOOG": "알파벳", "GOOGL": "알파벳", "GOSS": "고사머 바이오",
    "GPC": "제뉴인 파츠", "GPK": "그래픽 패키징 홀딩", "GPOR": "걸프포트 에너지", "GRRR": "고릴라 테크놀로지", "GS": "골드만삭스",
    "H": "하얏트 호텔", "HD": "홈디포", "HGV": "힐튼 그랜드 베케이션스", "HIMS": "힘스 & 허즈", "HLT": "힐튼 월드와이드 홀딩스",
    "HMR": "하이드마 마리타임", "HON": "하니웰", "HOOD": "로빈후드", "HPP": "허드슨 퍼시픽 프로퍼티즈", "HST": "호스트 호텔스 & 리조트",
    "HYMC": "하이크로프트 마이닝 홀딩", "IBP": "인스톨드 빌딩 프로덕츠", "IDYA": "아이디야 바이오사이언스", "INTC": "인텔", "INTU": "인튜이트",
    "IONQ": "아이온큐", "IP": "인터내셔널 페이퍼", "IREN": "아이렌", "ISRG": "인튜이티브 서지컬", "IVT": "인벤트러스트 프로퍼티스",
    "JAN": "야누스 리빙", "JNJ": "존슨앤드존슨", "JPM": "JP모건", "KIM": "킴코 리얼티", "KNTK": "키네틱 홀딩스",
    "KO": "코카콜라", "KR": "크로거", "KRG": "카이트 리얼티 그룹 트러스트", "KSS": "콜스", "KTOS": "크라토스 디펜스 & 시큐리티 솔",
    "LIN": "린데", "LINC": "링컨 에듀케이셔널 서비스", "LIND": "린드블라드 익스퍼디션스 홀딩스", "LLY": "일라이 릴리", "LMT": "록히드 마틴",
    "LNG": "셰니어 에너지", "LOW": "로우스", "LRCX": "램리서치", "LULU": "룰루레몬", "MA": "마스터카드",
    "MAA": "미드아메리카 아파트 커뮤니티", "MAR": "메리어트 인터내셔널", "MCD": "맥도날드", "MCHP": "마이크로칩", "MDB": "몽고DB",
    "MDT": "메드트로닉", "META": "메타", "MLTX": "문레이크 이뮤노테라퓨틱스", "MRK": "머크", "MRVL": "마벨",
    "MS": "모건스탠리", "MSFT": "마이크로소프트", "MSTR": "스트래티지", "MU": "마이크론", "NEE": "넥스트에라 에너지",
    "NEO": "네오지노믹스", "NFLX": "넷플릭스", "NKE": "나이키", "NNE": "나노 뉴클리어 에너지", "NOW": "서비스나우",
    "NU": "누 홀딩스", "NVDA": "엔비디아", "OHI": "오메가 헬스케어 인베스터스", "OKLO": "오클로", "OMC": "옴니콤 그룹",
    "ON": "온세미", "ONB": "올드 내셔널 뱅코프", "OPTU": "옵티멈 커뮤니케이션스", "ORCL": "오라클", "PAGS": "파그세구로 디지털",
    "PANW": "팔로알토 네트웍스", "PAYX": "페이첵스", "PD": "페이져듀티", "PEB": "페블브룩 호텔 트러스트", "PEP": "펩시코",
    "PFE": "화이자", "PGR": "프로그레시브", "PK": "파크 호텔 & 리조트", "PKG": "패키징 코퍼레이션 오브 아메리카", "PLTR": "팔란티어",
    "PM": "필립모리스", "PNFP": "피너클 파이낸셜 파트너스", "PPTA": "퍼페투아 리소시스", "PRKS": "유나이티드 파크 & 리조트", "PYPL": "페이팔",
    "QCOM": "퀄컴", "RBRK": "루브릭", "RDDT": "레딧", "REG": "리젠시 센터스", "RHP": "라이먼 호스피탤리티 프로퍼티스",
    "RKLB": "로켓랩", "RLJ": "RLJ 로징 트러스트", "SBRA": "사브라 헬스케어 리츠", "SBUX": "스타벅스", "SCHW": "찰스 슈왑",
    "SHO": "선스톤 호텔 인베스터스", "SHOP": "쇼피파이", "SLGN": "실간 홀딩스", "SM": "SM 에너지", "SMCI": "슈퍼마이크로",
    "SMMT": "서밋 테라퓨틱스 ADR", "SNAP": "스냅", "SNDK": "샌디스크", "SNOW": "스노우플레이크", "SNPS": "시놉시스",
    "SO": "서던", "SPCX": "스페이스X", "SPGI": "S&P 글로벌", "SPOT": "스포티파이 테크놀러지", "SSB": "사우스스테이트 뱅크",
    "STDN": "스탠더드 뉴클리어", "STNE": "스톤코", "STX": "씨게이트", "SW": "스머핏 웨스트락", "SYK": "스트라이커",
    "TEM": "템퍼스 AI", "TGT": "타깃", "TLSA": "티지아나 라이프 사이언스 ADR", "TMO": "써모피셔", "TRGP": "타르가 리소스",
    "TSLA": "테슬라", "TTWO": "테이크-투 인터랙티브 소프트웨어", "TXN": "텍사스 인스트루먼트", "UBER": "우버", "ULTA": "울타 뷰티",
    "UMBF": "UMB 파이낸셜", "UNH": "유나이티드헬스", "UNP": "유니언 퍼시픽", "USAR": "USA 레어어스", "V": "비자",
    "VAC": "메리어트 버케이션 월드와이드", "VG": "벤처 글로벌", "VICR": "비코", "VST": "비스트라", "VTEX": "브이텍스",
    "VTR": "벤타스", "VZ": "버라이즌", "W": "웨이페어", "WAL": "웨스턴 얼라이언스 뱅코프", "WDAY": "워크데이",
    "WDC": "웨스턴디지털", "WEC": "WEC 에너지 그룹", "WELL": "웰타워", "WFC": "웰스파고", "WH": "윈덤 호텔 & 리조트",
    "WMT": "월마트", "WSM": "윌리엄 소노마", "XIFR": "XPLR 인프라스트럭처", "XOM": "엑손모빌", "XYZ": "블록",
    "Z": "질로우 그룹 Class C", "ZBH": "짐머 바이오멧 홀딩스", "ZGN": "에르메네질도 제냐", "ZIM": "ZIM 인티그레이티드 시핑 서비시스", "ZION": "자이언스 뱅코프",
    "ZIONP": "자이언스 뱅코프 우선주 시리즈 A", "ZS": "지스케일러"
  });
  let relatedRankingNames = new Map();
  let relatedRankingAt = 0;
  let relatedRankingPending = null;
  function relatedSymbol(ticker) {
    const symbol = String(ticker || '').trim().replace(/^\$/, '').replace(/\.(?:O|N|K)$/i, '').toUpperCase();
    return symbol === 'GOOG' || symbol === 'GOOGL' ? 'GOOGL' : symbol;
  }
  function relatedStockName(ticker) {
    const symbol = relatedSymbol(ticker);
    if (symbol === 'GOOGL' || symbol === 'ALPHABET' || symbol === 'GOOGLE') return '알파벳';
    if (/^[0-9][0-9A-Z]{5}$/.test(symbol)) {
      const registered = KR_RELATED_STOCK_NAMES[symbol];
      if (registered) return registered;
      // Existing own domestic stories already carry a verified issuer display name.
      // Use it only when the exact, single ticker matches; no external requests.
      const row = (window.GaemiGTPUsMacroNews?.rows?.() || []).find(r =>
        ['kr_popular_published_summary','kr_popular_surge','kr_ipo'].includes(r.article_format) &&
        Array.isArray(r.tickers) && r.tickers.length === 1 && relatedSymbol(r.tickers[0]) === symbol &&
        typeof r.stock_name === 'string' && r.stock_name.trim() && relatedSymbol(r.stock_name) !== symbol);
      return row?.stock_name?.trim() || '';
    }
    // Short names of the trading-value TOP100 / sector map (market-sidebar.js) come first,
    // so news shows "메타" rather than the ranking's long "메타 플랫폼스(페이스북)".
    const shortName = window.GaemiGTPTradingValueNames?.nameFor?.(symbol);
    if (typeof shortName === 'string' && shortName.trim()) return shortName.trim();
    const name = relatedRankingNames.get(symbol) ||
      (Object.prototype.hasOwnProperty.call(RELATED_STOCK_NAMES,symbol) ? RELATED_STOCK_NAMES[symbol] : '');
    return typeof name === 'string' && name !== symbol ? name : '';
  }
  function loadRelatedRankingNames() {
    if (relatedRankingPending || (relatedRankingAt && Date.now()-relatedRankingAt<300000)) return relatedRankingPending;
    relatedRankingAt = Date.now();
    return relatedRankingPending = Promise.resolve().then(()=>fetch('/market/us-top100',{cache:'default'}))
      .then(response=>response.ok?response.json():null)
      .then(data=>{
        if(data?.ok!==true || !data.captured_at || !Array.isArray(data.items)) return;
        const next = new Map(data.items.filter(row=>typeof row?.name==='string' && /[가-힣]/.test(row.name))
          .map(row=>[relatedSymbol(row.symbol),row.name.trim()]));
        const changed = [...next].some(([symbol,name])=>relatedRankingNames.get(symbol)!==name);
        // Keep known names if a symbol leaves the current trading-value ranking.
        next.forEach((name,symbol)=>relatedRankingNames.set(symbol,name));
        if(changed && detailId!==null && window.document?.querySelector('[data-gnw-root]')) render();
      }).catch(()=>{}).finally(()=>{relatedRankingPending=null;});
  }

  function detailArticle() {
    const rows=[...currentItems(),...(ai()?.newsItems()||[])];
    return detailRef ? rows.find(item=>replayRef(item)===detailRef) : rows.find(item=>String(item.id)===String(detailId));
  }
  function nextDetailArticle() {
    const index=detailTrail.indexOf(detailRef);
    if(index<0)return null;
    const available=new Map([...currentItems(),...(ai()?.newsItems()||[])].map(item=>[replayRef(item),item]));
    for(let i=index+1;i<detailTrail.length;i++)if(available.has(detailTrail[i]))return available.get(detailTrail[i]);
    return null;
  }
  function closeDetail() { detailId=null;detailRef=null;detailTrail=[]; }
  function replayOrder(ref){return [...replaySelection.keys()].indexOf(ref)+1;}
  function updateDetailChoice(button){
    const order=replayOrder(button.dataset.gnwSelect);
    button.textContent=order||'□';
    button.classList.toggle('is-selected',order>0);
    button.setAttribute('aria-pressed',String(order>0));
    button.setAttribute('aria-label',order?'재방송 '+order+'번 선택 해제':'재방송 기사 선택');
  }
  function detailReplayMarkup(item){
    const time=Date.parse(item.published_at),now=Date.now();
    if(!(IS_EDITORIAL||IS_BROADCAST_PAGE)||!item.id||!Number.isFinite(time)||time>now||now-time>=BROADCAST_REPEAT_WINDOW_MS)return '';
    const ref=replayRef(item),order=replayOrder(ref);
    return `<button type="button" data-gnw-select="${escape(ref)}" class="gnw-detail-choice${order?' is-selected':''}" aria-label="${order?'재방송 '+order+'번 선택 해제':'재방송 기사 선택'}" aria-pressed="${order>0}" ${selectionAvailable()?'':'hidden'} ${broadcast.running||broadcast.previewing?'disabled':''}>${order||'□'}</button>`;
  }
  function renderDetail(host) {
    // The next arrow follows the exact filtered list as it was opened.
    const item=detailArticle();
    if(!item){closeDetail();renderList(host);return;}
    const next=nextDetailArticle();
    deskControl?.selectForShorts?.(item,editorialShortMetadata(item));
    const chips=(arr)=>arr?.length ? arr.map(x=>`<span class="gnw-chip">${escape(x)}</span>`).join('') : '';
    const issueChips=(arr)=>arr?.length ? arr.map(x=>`<span class="gnw-chip">${escape(item.source === '개미지티피' ? indicatorIssueText(item, x) : x)}</span>`).join('') : '';
    const isAiNews = Boolean(item.ai) || item.body_only === true;
    const displayBody=reutersWidgetParagraphs(item, articleBodyForDisplay(item));
    const paragraphs=String(displayBody||'').split(/\n\s*\n/).map(x=>x.trim()).filter(Boolean);
    const bodyHtml=!isAiNews && paragraphs.length
      ? `<div class="gnw-article-body"><h4>기사 본문</h4>${paragraphs.map(p=>`<p>${escape(p).replaceAll('\\n','<br>')}</p>`).join('')}</div>`
      : (!isAiNews && item.summary ? `<div class="gnw-article-body"><p>${escape(item.summary)}</p></div>` : '');
    const nameForRelated = ticker => isKrPopularArticle(item) && item.stock_name ? item.stock_name : relatedStockName(ticker);
    if ((item.tickers||[]).some(ticker=>!nameForRelated(ticker))) loadRelatedRankingNames();
    const relatedTickers = [...new Map((item.tickers||[]).map(ticker => [relatedSymbol(ticker), ticker])).values()];
    const stockRows=relatedTickers.map(ticker=>{
      const active=favoriteTickers.has(ticker);
      const symbol=relatedSymbol(ticker);
      const intro=isKrPopularArticle(item) ? (item.company_profiles?.[symbol] || '') : (ai()?.introFor?.(ticker) || item.company_profiles?.[symbol] || '');
      const name=nameForRelated(ticker);
      return `<div class="gnw-stock-entry"><div class="gnw-stock-item">
        <span class="gnw-stock-label"><span class="gnw-stock-name" title="${escape(name || symbol)}">${escape(name || symbol)}</span>${name && !isKrPopularArticle(item) ? `<span class="gnw-stock-ticker">${escape(symbol)}</span>` : ''}</span>
        <button type="button" class="gnw-favorite${active?' is-active':''}" data-gnw-favorite="${escape(ticker)}" aria-label="${escape(ticker)} 관심종목" aria-pressed="${active?'true':'false'}">
          <svg viewBox="0 0 24 24" aria-hidden="true"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"></polygon></svg>
        </button>
      </div>${intro ? `<p class="gnw-stock-intro">${escape(intro)}</p>` : ''}</div>`;
    }).join('');
    // 관련 시장 rows look like 관련 종목 rows; the move after the news will sit on the right later.
    const marketRows=(item.markets||[]).map(name=>`<div class="gnw-stock-entry"><div class="gnw-stock-item gnw-market-item">
        <span class="gnw-stock-name">${escape(name)}</span>
        ${MARKET_SYMBOLS[name] ? `<span class="gnw-market-symbol">${escape(MARKET_SYMBOLS[name])}</span>` : ''}
      </div></div>`).join('');
    const detailTime = timeText(item);
    // Only the author credit changes; source still drives news categories and links.
    const detailByline = item.source === '개미지티피' ? '개매 FM' : item.source;
    const detailCopy = marketDisplayCopy(item, isAiNews ? reutersWidgetParagraphs(item, item.body || item.summary || item.title) : item.title);
    host.innerHTML=`
      <div class="gnw-detail-toolbar">
        <div class="gnw-detail-nav">
          <button type="button" class="gnw-back" data-gnw-back aria-label="뉴스 목록으로 돌아가기">←</button>
          ${detailReplayMarkup(item)}
          <button type="button" class="gnw-next" data-gnw-next aria-label="다음 기사" title="다음 기사" ${next?'':'disabled'}>→</button>
        </div>
        ${deskControl || bodyBroadcastSettingsMarkup() ? `<div class="gnw-detail-actions">
          ${deskControl ? '<button type="button" class="gtp-editor-widget-action" data-gnw-editor-single aria-pressed="false">▶ 이 기사 읽기</button>' : ''}
          ${deskControl?.selectForShorts ? '<button type="button" class="gtp-editor-widget-action" data-gnw-shorts>쇼츠로 보기</button>' : ''}
          ${deskControl?.canEdit?.(item) ? '<button type="button" class="gtp-editor-widget-action" data-gnw-editor-edit>기사 수정</button>' : ''}
          ${bodyBroadcastSettingsMarkup()}
        </div>` : ''}
      </div>
      <div class="gnw-detail-card">
        ${`<h3 class="gnw-detail-title${isAiNews ? ' gnw-ai-detail-body' : ''}${marketParagraphClass(item, detailCopy)}${isKrPopularArticle(item) ? ' gnw-kr-popular-paragraphs' : ''}">${escape(detailCopy)}</h3>`}
        <div class="gnw-meta">
          ${detailByline ? `<span class="gnw-detail-source">${escape(detailByline)}</span>` : '<span></span>'}
          ${detailTime || !item.ai?.alpaca ? `<time class="gnw-time">${escape(detailTime)}</time>` : ''}
        </div>
      </div>
      ${/^\/news\/editorial-photo\?id=[a-f0-9-]{36}$/.test(item.image_url || '') ? `<figure class="gnw-article-body"><img src="${escape(item.image_url)}" alt="기사 첨부 사진" loading="lazy" style="max-width:100%;height:auto"></figure>` : ''}
      ${bodyHtml}
      ${item.indicator_intro ? `<section class="gnw-detail-section"><h4>지표 설명</h4><p class="gnw-stock-intro">${escape(item.indicator_intro)}</p></section>` : ''}
      ${item.issues?.length ? `<section class="gnw-detail-section"><h4>관련 이슈</h4><div class="gnw-chips">${issueChips(item.issues)}</div></section>` : ''}
      ${articleTaxonomyLabels(item,'sector').length ? `<section class="gnw-detail-section"><h4>관련 섹터</h4><div class="gnw-chips">${chips(articleTaxonomyLabels(item,'sector'))}</div></section>` : ''}
      ${articleTaxonomyLabels(item,'industry').length ? `<section class="gnw-detail-section"><h4>관련 업종</h4><div class="gnw-chips">${chips(articleTaxonomyLabels(item,'industry'))}</div></section>` : ''}
      ${item.tickers?.length ? `<section class="gnw-detail-section"><h4>관련 종목</h4><div class="gnw-stock-list">${stockRows}</div></section>` : ''}
      ${item.markets?.length ? `<section class="gnw-detail-section"><h4>관련 시장</h4><div class="gnw-stock-list">${marketRows}</div></section>` : ''}
      ${item.industries?.length ? `<section class="gnw-detail-section"><h4>기사 관련 이슈</h4><div class="gnw-chips">${chips(item.industries)}</div></section>` : ''}
      ${item.article_format === 'us_popular_close' && item.related_members?.length ? `<section class="gnw-detail-section"><h4>관련 구성종목</h4><div class="gnw-chips">${chips(item.related_members.map(m=>m.name))}</div></section>` : ''}
      ${isThemeClose(item) && !IS_EDITORIAL ? '' : (item.article_format === 'us_popular_close' || isThemeClose(item)) && item.source_articles?.length ? item.source_articles.filter(r=>/^https?:\/\//.test(r.url)).map(r=>`<a class="gnw-source-link" href="${escape(r.url)}" target="_blank" rel="noopener noreferrer">${escape(r.title)} ↗</a>`).join('<br>') : item.url ? `<a class="gnw-source-link" href="${escape(item.url)}" target="_blank" rel="noopener noreferrer">기사 원문 ↗</a>` : ''}
    `;
  }
  function render() {
    const host=widget()?.querySelector('[data-gnw-root]');
    if(!host)return;
    mountBroadcastHeader();
    if(detailId !== null)renderDetail(host);else renderList(host);
    updateBroadcastUI();
  }
  function mount() { render(); refreshAi(); refreshMacro(); syncAiRefresh(); ai()?.loadIntros?.(); }
  // Intros arrive after the first paint; refresh an open detail view.
  window.addEventListener('gaemi:us-company-intros',()=>{ if(detailId !== null) render(); });
  window.addEventListener('gaemi:us-news-ai', () => {
    // The AI loader dispatches this event as soon as its data changes. Refresh the
    // visible feed first; drainBroadcastQueue then gives the browser a paint window.
    if (detailId === null && widget()) render();
    scanIncomingNews();
  });
  function setItems(raw) {
    items=(Array.isArray(raw)?raw:[]).map(normalize).filter(Boolean).sort((a,b)=>(Date.parse(b.published_at)||0)-(Date.parse(a.published_at)||0));
    closeDetail();selected='전체';sub='';taxonomySelection='';query='';visible=Number.MAX_SAFE_INTEGER;render();scanIncomingNews();
    window.GaemiGTPNewsData?.notify?.();
  }
  document.addEventListener('click',e=>{
    const toggle=e.target.closest('[data-news-toggle]');
    if(toggle) {
      const open=toggle.getAttribute('aria-expanded')!=='false';
      toggle.setAttribute('aria-expanded',String(!open));
      toggle.setAttribute('aria-label','뉴스 '+(open?'펼치기':'접기'));
      toggle.title=toggle.getAttribute('aria-label');
      const target=document.getElementById(toggle.getAttribute('aria-controls'));
      if(target) target.hidden=open;
      if(broadcast.settingsOpen) { broadcast.settingsOpen=false; updateBroadcastUI(); }
      return;
    }
    if(e.target.closest('[data-news-close]')) { window.GaemiGTPWidgetDock?.remove?.('news-feed'); return; }
    const host=e.target.closest('[data-central-widget-id="news-feed"]');
    if(!host) {
      if (broadcast.settingsOpen) {
        broadcast.settingsOpen = false;
        updateBroadcastUI();
      }
      return;
    }
    const settingsToggle = e.target.closest('[data-gnw-settings-toggle]');
    if (settingsToggle) {
      broadcast.settingsOpen = !broadcast.settingsOpen;
      updateBroadcastUI();
      return;
    }
    if (!e.target.closest('[data-gnw-settings-menu]') && broadcast.settingsOpen) {
      broadcast.settingsOpen = false;
      updateBroadcastUI();
    }
    const previewButton = e.target.closest('[data-gnw-voice-preview]');
    if (previewButton) {
      void previewBroadcastVoice(previewButton.dataset.gnwVoicePreview);
      return;
    }
    const broadcastButton = e.target.closest('[data-gnw-broadcast]');
    if (broadcastButton) {
      if (isHeaderLiveActive()) {
        stopBroadcast();
        void startBroadcast();
      } else if (broadcast.running) {
        stopBroadcast();
        if (deskControl) notifyDeskAudio('stopped');
      } else if (deskControl && (detailId !== null || broadcast.mode === 'single') && !(broadcast.mode==='repeat'&&replaySelection.size)) {
        const item=deskStory();
        if (!item) deskControl.onPlayback?.('no_story');
        else void startBroadcast({story:{id:String(item.id),published_at:String(item.published_at || '')}});
      } else void startBroadcast();
      return;
    }
    if (deskControl && e.target.closest('[data-gnw-editor-single]')) {
      const item=detailId===null?null:deskStory();
      if (!item) return;
      const wasThis=broadcast.running && broadcast.single && broadcast.deskArticleKey===broadcastKey(item);
      if (broadcast.running) stopBroadcast();
      if (wasThis) notifyDeskAudio('stopped');
      else void startBroadcast({selectedDeskArticle:item});
      return;
    }
    if (deskControl?.selectForShorts && e.target.closest('[data-gnw-shorts]')) {
      const item=detailId===null?null:deskStory();
      if(item)deskControl.selectForShorts(item,editorialShortMetadata(item),{focus:true});
      return;
    }
    if (deskControl && e.target.closest('[data-gnw-editor-new]')) { deskControl.newArticle(); return; }
    if (deskControl && e.target.closest('[data-gnw-editor-edit]')) { const item=deskStory(); if(item) deskControl.edit(item); return; }
    const favorite=e.target.closest('[data-gnw-favorite]');
    if(favorite){
      const ticker=favorite.dataset.gnwFavorite;
      if(favoriteTickers.has(ticker))favoriteTickers.delete(ticker);else favoriteTickers.add(ticker);
      const active=favoriteTickers.has(ticker);
      favorite.classList.toggle('is-active',active);
      favorite.setAttribute('aria-pressed',active?'true':'false');
      return;
    }
    const choice=e.target.closest('[data-gnw-select]');
    if(choice){
      if(!broadcast.running&&!broadcast.previewing&&selectionAvailable()&&detailId!==null){
        const ref=choice.dataset.gnwSelect;
        if(replaySelection.has(ref))replaySelection.delete(ref);
        else {
          const candidate=allBroadcastRows().find(item=>replayRef(item)===ref);
          const now=Date.now();
          if(candidate&&stamp(candidate)<=now&&now-stamp(candidate)<BROADCAST_REPEAT_WINDOW_MS)replaySelection.set(ref,true);
        }
        updateDetailChoice(choice);
      }
      return;
    }
    if(e.target.closest('[data-gnw-clear-selection]')){
      if(!broadcast.running){replaySelection.clear();render();}
      return;
    }
    const cat=e.target.closest('[data-gnw-cat]');
    if(cat){
      broadcast.settingsOpen = false;
      selected=cat.dataset.gnwCat;sub='';taxonomySelection='';visible=Number.MAX_SAFE_INTEGER;render();
      refreshAi();
      syncAiRefresh();
      return;
    }
    const subBtn=e.target.closest('[data-gnw-sub]');
    if(subBtn){broadcast.settingsOpen=false;sub=sub===subBtn.dataset.gnwSub?'':subBtn.dataset.gnwSub;visible=Number.MAX_SAFE_INTEGER;render();return;}
    const open=e.target.closest('[data-gnw-open]');
    if(open){
      broadcast.settingsOpen=false;
      detailId=open.dataset.gnwOpen;detailRef=open.dataset.gnwRef||null;
      detailTrail=[...new Set(allRows().slice(0,visible).map(replayRef))];
      render();return;
    }
    if(e.target.closest('[data-gnw-next]')){
      const next=nextDetailArticle();
      if(next){broadcast.settingsOpen=false;detailId=String(next.id);detailRef=replayRef(next);render();}
      return;
    }
    if(e.target.closest('[data-gnw-back]')){broadcast.settingsOpen=false;closeDetail();render();return;}
  });
  document.addEventListener('change', e => {
    const host = e.target.closest('[data-central-widget-id="news-feed"]');
    if (!host) return;
    if (broadcast.running) return;
    const modeSelect = e.target.closest('[data-gnw-mode]');
    if (modeSelect) {
      broadcast.mode = modeSelect.value === 'repeat' ? 'repeat' : IS_EDITORIAL && modeSelect.value === 'single' ? 'single' : 'live';
      if (IS_EDITORIAL) try { localStorage.setItem(EDITORIAL_MODE_KEY,broadcast.mode); } catch (_) {}
      if(detailId===null)render();else updateBroadcastUI();
      return;
    }
    const categoryVoiceSelect = e.target.closest('[data-gnw-category-voice]');
    if (categoryVoiceSelect) {
      const category = categoryVoiceSelect.dataset.gnwCategoryVoice;
      if (BROADCAST_CATEGORIES.includes(category) && VOICE_OPTIONS.some(voice => voice.value === categoryVoiceSelect.value)) {
        broadcast.voiceByCategory[category] = categoryVoiceSelect.value;
        saveCategoryVoices();
        broadcast.notice = '';
        updateBroadcastUI();
      }
    }
  });
  // 뉴스 페이지 검색창 아래 분류 칩(category-chips.js)이 쓰는 분류: 위젯 탭과 똑같은 기준(inCategory).
  // 탭 이름은 화면 이름으로(속보 → 외신, 업종 → 섹터). 소분류 이름도 같이 돌려준다.
  function categoriesOf(item) {
    const out = new Set();
    if (eligibleNews(item)) {
      for (const tab of MAIN) {
        if (inCategory(item, { selected: tab, sub: '', taxonomySelection: '' })) out.add(tabLabel(tab));
      }
    }
    const sub = subOf(item);
    if (sub) out.add(sub);
    const movement = movementFilter(item);
    if (movement) out.add(movement);
    return [...out];
  }
  // captionOf: the same keyword caption the broadcast shows while reading an article (뉴스 페이지 첫 화면 최신 기사 5줄, 민재 2026-12-21).
  window.GaemiGTPNewsWidget={mount,setItems,articleTaxonomyLabels,relatedStockName,loadRelatedRankingNames,showChatCaption,hideChatCaption,categoriesOf,
    captionOf: broadcastCaption,
    ...(IS_BROADCAST_PAGE?{toggleHeaderBroadcast,stopBroadcastReading:stopBroadcast,isHeaderLiveActive,updateHeaderBroadcastUI}:{}),
    playEditorialShort, configureEditorial(control){if (IS_EDITORIAL) { deskControl=control;render(); }}};
  window.GaemiGTPNewsData?.registerReader?.(sharedNewsRows);
}());