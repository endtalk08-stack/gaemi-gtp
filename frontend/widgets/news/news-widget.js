/* Native News widget. UI modeled on the user-supplied compact news HTML. */
(function () {
  'use strict';
  const AI_CATEGORY = '움직임';
  // 대분류 (always one row) and 소분류 (shown under 종목 / 시장 only).
  const MAIN = ['전체','속보','시장','업종','종목'];
  const SUBS = {
    // 종목 소분류 in the order things happen: 일정 -> 의견 -> 실적 -> 움직임 -> 수급 -> 회사 소식.
    '종목': ['일정','투자의견','실적',AI_CATEGORY,'수급','계약','제품','재무','인수합병','법률'],
    '시장': ['지수','지표','연준','정책','국제','채권','원자재']
  };
  SUBS['전체'] = [...SUBS['종목'], ...SUBS['시장']];   // 전체 lists every 소분류
  // Category names already stored with articles (older and longer ones) -> current 소분류.
  const LEGACY = {'실적 발표':'실적','실적 전망':'실적','실적·가이던스':'실적','증권사 평가':'투자의견',
    '계약·수주':'계약','계약·제휴':'계약','제품·기술':'제품','재무·주주환원':'재무','인수합병·경영':'인수합병',
    '법률·규제':'법률','수급·내부자':'수급','지수·마감':'지수','경제지표':'지표','연준·금리':'연준',
    '정책·규제':'정책','정책·관세':'정책','관세':'정책','국제정세':'국제','채권·환율':'채권','분석':AI_CATEGORY,
    '왜 움직였을까?':AI_CATEGORY,'코인':'ETF'};
  const subOf = item => LEGACY[item.category] || item.category;
  // 관련 시장 names (set by the server) -> the symbol each row will track.
  const MARKET_SYMBOLS = {'나스닥100':'QQQ','S&P500':'SPY','미 국채':'US10Y','달러':'DXY','WTI 유가':'WTI','금':'GOLD',
    '천연가스':'NG','필라델피아 반도체':'SOXX','비트코인':'BTC'};
  const OWN_MAIN = ['ETF'];   // ETF + 비트코인 news: 대분류 업종 (no 소분류)
  // FinancialJuice wire news is 대분류 속보 only, whatever label it carries (owner 2026-12-06).
  const mainOf = item => (item && item.source === 'FinancialJuice') ? '속보' : OWN_MAIN.includes(subOf(item)) ? '업종' : (subOf(item) === '시장' || SUBS['시장'].includes(subOf(item))) ? '시장' : '종목';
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
  let detailId = null;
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
  const VOICE_PREFS_KEY = 'gaemiGTP_news_anchor_voices_v1';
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
    running: false, ready: false, mode: 'live', voiceByCategory: loadCategoryVoices(),
    settingsOpen: false, notice: '', queue: [], seenKeys: new Set(), processing: false,
    lastSpokenCategory: null, lastSpokenAt: 0,
    audio: null, objectUrl: null, abortController: null, finishAudio: null, session: 0,
    previewing: false, previewCategory: null, previewSession: 0,
    previewController: null, previewAudio: null, previewObjectUrl: null, finishPreview: null
  };
  function broadcastIconMarkup() {
    return broadcast.running
      ? '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="1.5"></rect></svg>'
      : '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l10-6.5z"></path></svg>';
  }
  function broadcastSettingsMarkup() {
    const locked = broadcast.running || broadcast.previewing;
    const label = broadcast.running ? '방송 정지' : '방송 시작';
    const categoryVoices = BROADCAST_CATEGORIES.map(category => {
      const selectedVoice = broadcast.voiceByCategory[category] || DEFAULT_CATEGORY_VOICES[category];
      const previewing = broadcast.previewing && broadcast.previewCategory === category;
      return `<div class="gnw-broadcast-voice-row">
        <label class="gnw-broadcast-field">
          <span>${category} 앵커</span>
          <select class="gnw-broadcast-select" data-gnw-category-voice="${escape(category)}"
            aria-label="${escape(category)} 앵커 목소리" ${locked ? 'disabled' : ''}>
            ${VOICE_OPTIONS.map(voice => `<option value="${voice.value}" ${selectedVoice === voice.value ? 'selected' : ''}>${voice.label}</option>`).join('')}
          </select>
        </label>
        <button type="button" class="gnw-broadcast-preview" data-gnw-voice-preview="${escape(category)}"
          aria-label="${escape(category)} 앵커 목소리 미리 듣기" title="${escape(category)} 앵커 목소리 미리 듣기"
          ${locked ? 'disabled' : ''}>${previewing ? '재생 중…' : '미리 듣기'}</button>
      </div>`;
    }).join('');
    return `<div class="gnw-broadcast-settings">
      <button type="button" class="gnw-settings-toggle" data-gnw-settings-toggle
        aria-label="뉴스 방송 설정" title="뉴스 방송 설정"
        aria-expanded="${broadcast.settingsOpen ? 'true' : 'false'}">
        <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="5" r="1.8"></circle><circle cx="12" cy="12" r="1.8"></circle><circle cx="12" cy="19" r="1.8"></circle></svg>
      </button>
      <div class="gnw-broadcast-menu" data-gnw-settings-menu role="group" aria-label="뉴스 방송 설정" ${broadcast.settingsOpen ? '' : 'hidden'}>
        <div class="gnw-broadcast-menu-title">뉴스 방송 설정</div>
        <label class="gnw-broadcast-field">
          <span>낭독 방식</span>
          <select class="gnw-broadcast-select" data-gnw-mode aria-label="낭독 방식" ${locked ? 'disabled' : ''}>
            <option value="live" ${broadcast.mode === 'live' ? 'selected' : ''}>새 뉴스 자동 낭독</option>
            <option value="current" ${broadcast.mode === 'current' ? 'selected' : ''}>현재 뉴스 모아 읽기</option>
          </select>
        </label>
        <div class="gnw-broadcast-category-title">분류별 앵커 목소리</div>
        <div class="gnw-broadcast-voice-list">${categoryVoices}</div>
        <div class="gnw-broadcast-menu-actions">
          <button type="button" class="gnw-broadcast-button" data-gnw-broadcast
            aria-label="${label}" title="${label}" aria-pressed="${broadcast.running ? 'true' : 'false'}" ${broadcast.previewing ? 'disabled' : ''}>
            ${broadcast.running ? '방송 정지' : '방송 시작'} ${broadcastIconMarkup()}
          </button>
        </div>
        <p class="gnw-broadcast-status" data-gnw-broadcast-status aria-live="polite" ${broadcast.notice ? '' : 'hidden'}>${escape(broadcast.notice)}</p>
      </div>
    </div>`;
  }
  function updateBroadcastUI() {
    const root = widget()?.querySelector('[data-gnw-root]');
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
      const label = broadcast.running ? '방송 정지' : '방송 시작';
      button.setAttribute('aria-label', label);
      button.setAttribute('title', label);
      button.setAttribute('aria-pressed', broadcast.running ? 'true' : 'false');
      button.disabled = broadcast.previewing;
      button.innerHTML = `${broadcast.running ? '방송 정지' : '방송 시작'} ${broadcastIconMarkup()}`;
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
    broadcast.notice = `${category} · ${voice} 목소리를 준비하고 있습니다.`;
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
      if (session === broadcast.previewSession) broadcast.notice = `${category} · ${voice} 미리 듣기가 끝났습니다.`;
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
  function prepareOwnFlash(item) {
    if (!item || item.source !== '개미지티피') return item;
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
      title: raw.title.trim(),
      summary: String(raw.summary || raw.description || (raw.body ? String(raw.body).slice(0,220) : '')),
      body: String(raw.article_body || raw.content || raw.body || ''),
      time: String(raw.time || ''), published_at: String(raw.published_at || raw.publishedAt || raw.pubDate || raw.date || ''),
      source: String(raw.source || raw.publisher || ''),
      url: typeof raw.url === 'string' && /^https:\/\//.test(raw.url) ? raw.url : '',
      tickers: Array.isArray(raw.tickers) ? raw.tickers.filter(x=>typeof x === 'string').slice(0,20) : [],
      issues: Array.isArray(raw.issues) ? raw.issues.filter(x=>typeof x === 'string').slice(0,20) : [],
      industries: Array.isArray(raw.industries) ? raw.industries.filter(x=>typeof x === 'string').slice(0,20) : [],
      markets: Array.isArray(raw.markets) ? raw.markets.filter(x=>typeof x === 'string').slice(0,20) : [],
      keyword: String(raw.keyword || '')
    });
  }
  function timeText(item) {
    if (item.time) return item.time;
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
  function matches(item) {
    // 실적·투자의견 come from our own news; translated ones in these 소분류 are not shown.
    const c=!isBareMetric(item) && !(isForeign(item) && ['실적','투자의견'].includes(subOf(item))) && inCategory(item);
    const q=query.trim().toLowerCase();
    return c && (!q || [item.title,item.summary,item.body,item.source,item.category,...(item.tickers||[])].join(' ').toLowerCase().includes(q));
  }
  function inCategory(item) {
    if (selected === '전체') return !sub || subOf(item) === sub;
    if (selected === '속보') return isWire(item) && (!sub || subOf(item) === sub);
    return mainOf(item) === selected && (!sub || subOf(item) === sub);
  }
  function listTimeText(item) {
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
    const clock = raw.match(/(?:^|\\s)([01]?\\d|2[0-3]):([0-5]\\d)(?:\\s|$)/);
    return clock ? clock[1].padStart(2, '0') + ':' + clock[2] : '21:00';
  }
  function renderListItem(item) {
    const time = listTimeText(item);
    return `<button type="button" class="gnw-item" data-gnw-open="${escape(item.id)}">
      <div class="gnw-list-row">
        <div class="gnw-list-heading">
          ${time ? `<time class="gnw-list-time">${escape(time)}</time>` : ''}
          <span class="gnw-title">${escape(item.title)}</span>
        </div>
      </div>
    </button>`;
  }
  // ---- 분석 tab: 개미지티피 articles on the daily US TOP20, shown like any news ----
  const ai = () => window.GaemiGTPUsNewsAi;
  function aiItems() {
    const q=query.trim().toLowerCase();
    return (ai()?.newsItems() || []).filter(item => inCategory(item)).filter(item => !q || [item.title,item.body,...item.issues,...item.tickers]
      .join(' ').toLowerCase().includes(q));
  }
  function renderAiListItem(item) {
    const time=listTimeText(item);
    // AI news is published as a body-only news item: show every generated sentence in the feed.
    const body = escape(String(item.body || item.summary || item.title || '').replace(/\s*\n+\s*/g, ' ').trim());
    return `<button type="button" class="gnw-item gnw-ai-item" data-gnw-open="${escape(item.id)}">
      <div class="gnw-list-row">
        <div class="gnw-list-heading">
          ${time ? `<time class="gnw-list-time">${escape(time)}</time>` : ''}
          <span class="gnw-title gnw-ai-body">${body}</span>
        </div>
      </div>
    </button>`;
  }
  const stamp = item => Date.parse(item.published_at) || 0;
  function allRows() {
    return [...currentItems().filter(matches), ...aiItems()].sort((a,b)=>stamp(b)-stamp(a));
  }
  function renderAllList() {
    const rows=allRows().slice(0,visible);
    return rows.map(item=>item.ai ? renderAiListItem(item) : renderListItem(item)).join('');
  }

  function broadcastKey(item) {
    const id = String(item?.id || '').trim();
    const time = String(item?.published_at || '').trim();
    const title = String(item?.title || item?.body || item?.summary || '').replace(/\s+/g, ' ').trim();
    return [id, time, title].join('|');
  }
  function broadcastText(item) {
    const title = String(item?.title || '').replace(/\s+/g, ' ').trim();
    const detail = String(item?.ai ? (item.body || item.summary || '') : (item.summary || item.body || ''))
      .replace(/\s+/g, ' ').trim();
    const copy = item?.ai ? (detail || title) : [title, detail && detail !== title ? detail : ''].filter(Boolean).join('. ');
    return copy.slice(0, 1200).trim();
  }
  function broadcastCategory(item) {
    if (isWire(item)) return '속보';
    const category = mainOf(item);
    return BROADCAST_CATEGORIES.includes(category) ? category : '종목';
  }
  function voiceForBroadcastItem(item) {
    const category = broadcastCategory(item);
    return broadcast.voiceByCategory[category] || DEFAULT_CATEGORY_VOICES[category] || 'F1';
  }
  function allBroadcastRows() {
    return [...currentItems(), ...(ai()?.newsItems() || [])]
      .filter(item => item && !isBareMetric(item) && broadcastText(item))
      .sort((a, b) => stamp(b) - stamp(a));
  }
  function scanIncomingNews() {
    if (!broadcast.running || !broadcast.ready || broadcast.mode !== 'live') return;
    const incoming = allBroadcastRows().filter(item => {
      const key = broadcastKey(item);
      if (broadcast.seenKeys.has(key)) return false;
      broadcast.seenKeys.add(key);
      return true;
    }).sort((a, b) => stamp(a) - stamp(b));
    if (!incoming.length) return;
    broadcast.queue.push(...incoming);
    void drainBroadcastQueue();
  }
  const BROADCAST_REINTRO_GAP_MS = 3 * 60 * 1000;
  const BROADCAST_CATEGORY_INTROS = {
    속보: '속보입니다.',
    시장: '시장 뉴스입니다.',
    업종: '업종 뉴스입니다.',
    종목: '종목 뉴스입니다.'
  };
  async function speakBroadcastItem(item, session) {
    const text = broadcastText(item);
    if (!text) return;
    const category = broadcastCategory(item);
    const now = Date.now();
    const silentForThreeMinutes = broadcast.lastSpokenAt > 0
      && now - broadcast.lastSpokenAt >= BROADCAST_REINTRO_GAP_MS;
    const categoryChanged = broadcast.lastSpokenCategory !== category;
    const intro = BROADCAST_CATEGORY_INTROS[category];
    const spokenText = intro && (categoryChanged || silentForThreeMinutes)
      ? `${intro} ${text}`
      : text;
    const controller = new AbortController();
    broadcast.abortController = controller;
    const response = await fetch(TTS_ENDPOINT, {
      method: 'POST',
      mode: 'cors',
      targetAddressSpace: 'loopback',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: spokenText, voice: voiceForBroadcastItem(item), lang: 'ko', response_format: 'wav' }),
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
      Promise.resolve(audio.play()).catch(fail);
    });
    try {
      await playback;
      if (broadcast.running && broadcast.session === session) {
        broadcast.lastSpokenCategory = category;
        broadcast.lastSpokenAt = Date.now();
      }
    } finally {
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
      while (broadcast.running && broadcast.session === session && broadcast.queue.length) {
        const item = broadcast.queue.shift();
        await speakBroadcastItem(item, session);
      }
      // "현재 뉴스 읽기" is a one-time queue. It does not switch into live monitoring.
      if (broadcast.mode === 'current' && broadcast.running && broadcast.session === session && !broadcast.queue.length) {
        broadcast.running = false;
        broadcast.ready = false;
      }
    } catch (error) {
      if (broadcast.running && broadcast.session === session) {
        broadcast.running = false;
        broadcast.ready = false;
        broadcast.queue.length = 0;
        console.warn('News voice playback failed:', error);
      }
    } finally {
      broadcast.processing = false;
      updateBroadcastUI();
      if (broadcast.running && broadcast.queue.length) void drainBroadcastQueue();
    }
  }
  async function startBroadcast() {
    if (broadcast.running) return;
    const session = ++broadcast.session;
    const mode = broadcast.mode;
    broadcast.running = true;
    broadcast.notice = '';
    broadcast.ready = false;
    broadcast.lastSpokenCategory = null;
    broadcast.lastSpokenAt = 0;
    broadcast.queue.length = 0;
    broadcast.seenKeys = new Set();
    updateBroadcastUI();
    try {
      const healthResponse = await fetch(TTS_HEALTH_ENDPOINT, {
        method: 'GET', mode: 'cors', targetAddressSpace: 'loopback'
      });
      if (!healthResponse.ok) throw new Error('음성 서버가 응답하지 않습니다.');
      const health = await healthResponse.json();
      if (health?.status !== 'ok') throw new Error('음성 엔진이 준비되지 않았습니다.');
      if (!broadcast.running || broadcast.session !== session) return;
      await Promise.all([ai()?.load?.(), macro()?.load?.()]);
      if (!broadcast.running || broadcast.session !== session) return;
      const rows = allBroadcastRows();
      if (mode === 'current') {
        // Read the news currently available, newest first, exactly once.
        broadcast.seenKeys = new Set(rows.map(broadcastKey));
        broadcast.queue.push(...rows);
        broadcast.ready = true;
        if (rows.length) void drainBroadcastQueue();
        else {
          broadcast.running = false;
          broadcast.ready = false;
        }
      } else {
        // Live mode skips everything already present and waits for future arrivals.
        rows.forEach(item => broadcast.seenKeys.add(broadcastKey(item)));
        broadcast.ready = true;
        scanIncomingNews();
      }
    } catch (error) {
      if (broadcast.running && broadcast.session === session) {
        broadcast.running = false;
        broadcast.ready = false;
        broadcast.notice = error?.message || '음성 서버 연결에 실패했습니다.';
        console.warn('News voice server connection failed:', error);
      }
    } finally {
      updateBroadcastUI();
    }
  }
  function stopBroadcast() {
    if (!broadcast.running) return;
    ++broadcast.session;
    broadcast.running = false;
    broadcast.ready = false;
    broadcast.queue.length = 0;
    broadcast.abortController?.abort();
    broadcast.abortController = null;
    if (broadcast.audio) {
      try { broadcast.audio.pause(); broadcast.audio.currentTime = 0; } catch (_) {}
    }
    const finish = broadcast.finishAudio;
    broadcast.finishAudio = null;
    finish?.();
    updateBroadcastUI();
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
    const active = Boolean(widget());
    if (active && !aiRefreshTimer) aiRefreshTimer = setInterval(refreshAi, 60000);
    if (active && !macroRefreshTimer) macroRefreshTimer = setInterval(refreshMacro, 30000);
    if (!active && aiRefreshTimer) { clearInterval(aiRefreshTimer); aiRefreshTimer = null; }
    if (!active && macroRefreshTimer) { clearInterval(macroRefreshTimer); macroRefreshTimer = null; }
  }

  // Every 대분류 shows the same 소분류 block (fixed height, so the list never jumps);
  // groups that do not apply to the selected 대분류 are dimmed and disabled.
  const subsOn = group => ['전체','속보'].includes(selected) || selected === group;
  function renderList(host) {
    host.innerHTML = `
      <div class="gnw-tabbar">
      <div class="gnw-categories" role="group" aria-label="뉴스 분류">
        ${MAIN.map(c=>`<button type="button" data-gnw-cat="${escape(c)}"${c==='전체'?' data-widget-drag-handle="news-feed" title="누른 채로 끌면 위젯 이동"':''} class="gnw-category${c===selected?' is-active':''}" aria-pressed="${c===selected?'true':'false'}">${escape(c)}</button>`).join('')}
      </div>
        ${broadcastSettingsMarkup()}
      </div>
      <div class="gnw-subcategories" role="group" aria-label="세부 분류">
        ${['종목','시장'].map(name=>[name,SUBS[name],subsOn(name)]).map(([name,group,on])=>`<div class="gnw-subgroup gnw-subgroup--${name==='종목'?'stock':'market'}${on?'':' is-off'}">${group.map((c,i)=>`${name==='종목'&&i===5?'<span class="gnw-subbreak" aria-hidden="true"></span>':''}<button type="button" data-gnw-sub="${escape(c)}" class="gnw-subcategory${c===sub?' is-active':''}" aria-pressed="${c===sub?'true':'false'}"${on?'':' disabled'}>${escape(c)}</button>`).join('')}</div>`).join('')}
      </div>
      <div class="gnw-list">
        ${renderAllList()}
      </div>
    `;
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

  function renderDetail(host) {
    // 분석 articles use the same detail view as every other news item.
    const item=String(detailId).startsWith('ai:')
      ? (ai()?.newsItems() || []).find(x=>x.id===detailId)
      : currentItems().find(x=>x.id===detailId);
    if(!item){detailId=null;renderList(host);return;}
    const chips=(arr)=>arr?.length ? arr.map(x=>`<span class="gnw-chip">${escape(x)}</span>`).join('') : '';
    const issueChips=(arr)=>arr?.length ? arr.map(x=>`<span class="gnw-chip">${escape(item.source === '개미지티피' ? ownIssueText(x) : x)}</span>`).join('') : '';
    const isAiNews = Boolean(item.ai);
    const displayBody=articleBodyForDisplay(item);
    const paragraphs=String(displayBody||'').split(/\n\s*\n/).map(x=>x.trim()).filter(Boolean);
    const bodyHtml=!isAiNews && paragraphs.length
      ? `<div class="gnw-article-body"><h4>기사 본문</h4>${paragraphs.map(p=>`<p>${escape(p).replaceAll('\\n','<br>')}</p>`).join('')}</div>`
      : (!isAiNews && item.summary ? `<div class="gnw-article-body"><p>${escape(item.summary)}</p></div>` : '');
    const stockRows=(item.tickers||[]).map(ticker=>{
      const active=favoriteTickers.has(ticker);
      const intro=ai()?.introFor?.(ticker) || '';
      return `<div class="gnw-stock-entry"><div class="gnw-stock-item">
        <span class="gnw-stock-name">${escape(String(ticker).replace(/^\$/, ''))}</span>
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
    host.innerHTML=`
      <div class="gnw-detail-toolbar">
        <button type="button" class="gnw-back" data-gnw-back aria-label="뉴스 목록으로 돌아가기">←</button>
        ${broadcastSettingsMarkup()}
      </div>
      <div class="gnw-detail-card">
        ${`<h3 class="gnw-detail-title${isAiNews ? ' gnw-ai-detail-body' : ''}">${escape(isAiNews ? (item.body || item.summary || item.title) : item.title)}</h3>`}
        <div class="gnw-meta">
          ${item.source ? `<span class="gnw-detail-source">${escape(item.source)}</span>` : '<span></span>'}
          <time class="gnw-time">${escape(timeText(item))}</time>
        </div>
      </div>
      ${bodyHtml}
      ${item.issues?.length ? `<section class="gnw-detail-section"><h4>관련 이슈</h4><div class="gnw-chips">${issueChips(item.issues)}</div></section>` : ''}
      ${item.tickers?.length ? `<section class="gnw-detail-section"><h4>관련 종목</h4><div class="gnw-stock-list">${stockRows}</div></section>` : ''}
      ${item.markets?.length ? `<section class="gnw-detail-section"><h4>관련 시장</h4><div class="gnw-stock-list">${marketRows}</div></section>` : ''}
      ${item.industries?.length ? `<section class="gnw-detail-section"><h4>관련 산업·테마</h4><div class="gnw-chips">${chips(item.industries)}</div></section>` : ''}
      ${item.url ? `<a class="gnw-source-link" href="${escape(item.url)}" target="_blank" rel="noopener noreferrer">기사 원문 ↗</a>` : ''}
    `;
  }
  function render() {
    const host=widget()?.querySelector('[data-gnw-root]');
    if(!host)return;
    if(detailId !== null)renderDetail(host);else renderList(host);
  }
  function mount() { render(); refreshAi(); refreshMacro(); syncAiRefresh(); ai()?.loadIntros?.(); }
  // Intros arrive after the first paint; refresh an open detail view.
  window.addEventListener('gaemi:us-company-intros',()=>{ if(detailId !== null) render(); });
  window.addEventListener('gaemi:us-news-ai', scanIncomingNews);
  function setItems(raw) {
    items=(Array.isArray(raw)?raw:[]).map(normalize).filter(Boolean).sort((a,b)=>(Date.parse(b.published_at)||0)-(Date.parse(a.published_at)||0));
    detailId=null;selected='전체';sub='';query='';visible=Number.MAX_SAFE_INTEGER;render();scanIncomingNews();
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
    const host=e.target.closest('[data-gnw-root]');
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
      if (broadcast.running) stopBroadcast();
      else void startBroadcast();
      return;
    }
    const favorite=e.target.closest('[data-gnw-favorite]');
    if(favorite){
      const ticker=favorite.dataset.gnwFavorite;
      if(favoriteTickers.has(ticker))favoriteTickers.delete(ticker);else favoriteTickers.add(ticker);
      const active=favoriteTickers.has(ticker);
      favorite.classList.toggle('is-active',active);
      favorite.setAttribute('aria-pressed',active?'true':'false');
      return;
    }
    const cat=e.target.closest('[data-gnw-cat]');
    if(cat){
      broadcast.settingsOpen = false;
      selected=cat.dataset.gnwCat;sub='';visible=Number.MAX_SAFE_INTEGER;render();
      refreshAi();
      syncAiRefresh();
      return;
    }
    const subBtn=e.target.closest('[data-gnw-sub]');
    if(subBtn){broadcast.settingsOpen=false;sub=sub===subBtn.dataset.gnwSub?'':subBtn.dataset.gnwSub;visible=Number.MAX_SAFE_INTEGER;render();return;}
    const open=e.target.closest('[data-gnw-open]');
    if(open){broadcast.settingsOpen=false;detailId=open.dataset.gnwOpen;render();return;}
    if(e.target.closest('[data-gnw-back]')){broadcast.settingsOpen=false;detailId=null;render();return;}
  });
  document.addEventListener('change', e => {
    const host = e.target.closest('[data-gnw-root]');
    if (!host || broadcast.running) return;
    const modeSelect = e.target.closest('[data-gnw-mode]');
    if (modeSelect) {
      broadcast.mode = modeSelect.value === 'current' ? 'current' : 'live';
      updateBroadcastUI();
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
  window.GaemiGTPNewsWidget={mount,setItems};
}());