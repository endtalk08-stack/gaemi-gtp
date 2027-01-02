/* 지표 자체뉴스의 기존 관련 이슈를 저장된 관련 시장에 연결해 시장 카드에 표시한다. */
(function () {
  'use strict';
  const MAX_AGE_MS = 24 * 3600 * 1000;
  // Only the broadcast view switches from rotation to the most recent related news.
  const latestOnly = () => document.documentElement.hasAttribute('data-broadcast-market-layout');
  function latestTag(entries, now = Date.now()) {
    return entries.filter(entry => {
      const time = Date.parse(entry.at);
      return Number.isFinite(time) && time <= now && now - time < MAX_AGE_MS;
    }).sort((a, b) => Date.parse(b.at) - Date.parse(a.at)).slice(0, 1);
  }
  function boardTags(entries,now=Date.now(),limit=3) {
    const seen=new Set();return entries.filter(entry=>{
      const time=Date.parse(entry.at);return typeof entry.tag==='string'&&entry.tag.trim()&&Number.isFinite(time)&&time<=now&&now-time<MAX_AGE_MS;
    }).sort((a,b)=>Date.parse(b.at)-Date.parse(a.at)).filter(entry=>{
      const key=entry.tag.trim();if(seen.has(key))return false;seen.add(key);return true;
    }).slice(0,limit);
  }
  function boardAge(at,now=Date.now()) {
    const stamp=Date.parse(at);
    if(!Number.isFinite(stamp)||stamp>now)return '';
    const minutes=Math.floor((now-stamp)/60000);
    return minutes<1?'방금':minutes<60?minutes+'분전':Math.floor(minutes/60)+'시간전';
  }
  function refreshBoardAges(line,now=Date.now()) {
    for(const age of line.querySelectorAll('.us-board-news-time')){
      const value=boardAge(age.dateTime,now);
      if(age.textContent!==value)age.textContent=value;
    }
  }
  function renderBoardTags(line,tags,limit=3,showAge=false,mode='board-three') {
    const key=JSON.stringify([tags,limit,showAge,mode]);
    if(line.gaemiBoardKey===key){if(showAge)refreshBoardAges(line);return;}
    line.gaemiBoardKey=key;line.dataset.marketTags=mode;line.dataset.boardNewsCount=String(limit);
    const rows=tags.map(entry=>{
      const r=document.createElement('div');r.className='us-board-news-row';
      const crop=document.createElement('span');crop.className='us-board-news-crop';
      const title=document.createElement(typeof entry.href==='string'&&entry.href.startsWith('https://')?'a':'span');title.className='us-board-news-title';title.textContent=entry.tag;title.title=entry.tag;
      if(title.tagName==='A'){title.href=entry.href;title.target='_blank';title.rel='noopener noreferrer';}
      crop.append(title);r.append(crop);
      if(showAge){
        const age=document.createElement('time');age.className='us-board-news-time';age.dateTime=entry.at;
        age.textContent=boardAge(entry.at);r.append(age);
      }
      return r;
    });line.replaceChildren(...rows);
  }
  function fitBoardTags(){
    for(const crop of document.querySelectorAll('[data-market-tags="board-three"] .us-board-news-crop')){
      const title=crop.firstElementChild;if(!title||!crop.clientWidth)continue;
      const shift=Math.ceil(title.scrollWidth-crop.clientWidth);
      if(shift>2){title.style.setProperty('--board-news-shift',-shift+'px');title.style.setProperty('--board-news-duration',Math.max(8,4+shift/35)+'s');title.classList.add('us-board-news-scroll');}
      else{title.classList.remove('us-board-news-scroll');title.style.removeProperty('--board-news-shift');title.style.removeProperty('--board-news-duration');}
    }
  }
  function withQqqReason(card, tags) {
    const reason = card.querySelector('[data-qqq-reason]:not([hidden])');
    const tag = reason?.textContent.trim();
    const at = reason?.dataset.publishedAt;
    const href = reason?.getAttribute('href');
    return tag && at && href ? [...tags, { tag, at, href }] : tags;
  }
  // Use the related markets already saved on each own-news row; do not infer from keyword text.
  const MARKET_CARDS = {
    '나스닥100': ['qqq'],
    'S&P500': ['spy'],
    '다우': ['dia'],
    '미 국채': ['us-2y', 'us-10y'],
    '달러': ['dollar-index', 'usdkrw'],
    'WTI 유가': ['wti'],
    '금': ['gold'],
    '필라델피아 반도체': ['sox'],
    '비트코인': ['btc-usd', 'btc-krw'],
    '코스피': ['kospi-index'],
    '코스닥': ['kosdaq-index']
  };

  // The standalone Nasdaq market column uses only existing saved Nasdaq market news.
  // Reuters and unlabeled outside headlines do not qualify for the Nasdaq widget.
  function nasdaqMarketTags(rows,now=Date.now()) {
    return (Array.isArray(rows)?rows:[]).filter(r=>{
      if(!r||!Array.isArray(r.markets)||!r.markets.some(m=>MARKET_CARDS[String(m).trim()]?.includes('qqq')))return false;
      const t=Date.parse(r.published_at);
      if(!Number.isFinite(t)||t>now||now-t>=MAX_AGE_MS)return false;
      if(r.provider==='Reuters')return false;
      if(r.source==='FinancialJuice')return ['시장','지수','지표','금리','연준','연준·금리','정책','정책·규제','정책·관세'].includes(r.rule_category||r.category);
      return false;
    }).flatMap(r=>{
      const tag=String(r.keyword||(r.issues||[])[0]||'').replace(/^#+/,'').trim();
      return tag?[{tag,at:r.published_at,...(typeof r.url==='string'&&r.url.startsWith('https://')?{href:r.url}:{})}]:[];
    });
  }

  const REUTERS_MARKET_CATEGORIES = new Set(['원자재', '금리']);
  // Match the existing typed news search's Bitcoin taxonomy priority.
  // This changes only widget eligibility, not news search or saved articles.
  const bitcoinTaxonomyMatch = row => ['related_sectors','related_themes'].some(field=>
    Array.isArray(row?.[field]) && row[field].some(label=>typeof label==='string' &&
      label.trim().replace(/^#+\s*/,'').normalize('NFKC').replace(/[\s\p{P}\p{S}]+/gu,'').toLowerCase()==='비트코인'));
  const bitcoinSearchIsTaxonomy = rows => Array.isArray(rows) && rows.some(bitcoinTaxonomyMatch);
  const bitcoinCard = id => id==='btc-usd' || id==='btc-krw';
  function tagsByCard(rows, now = Date.now()) {
    const out = {};
    const bitcoinThemeOnly = bitcoinSearchIsTaxonomy(rows);
    const fresh = (Array.isArray(rows) ? rows : [])
      .filter(r => r && r.source === '개미지티피' && (r.category === '지표' || (r.category === '시장' && r.article_format === 'bitcoin_two_sentence_summary')
        // Reuters commodity and rate summaries (gold, oil, Treasuries) reach the cards their saved markets name.
        || (REUTERS_MARKET_CATEGORIES.has(r.category) && r.article_format === 'reuters_two_sentence_summary')
        // Current whole-provider own articles have ai_body and explicit saved market labels.
        || (r.main_category === '시장' && r.article_format === 'ai_body')
        || r.market_relation==='industry'))
      .map(r => ({ r, t: Date.parse(r.published_at) }))
      .filter(x => Number.isFinite(x.t) && now - x.t <= MAX_AGE_MS && now - x.t >= -300000)
      .sort((a, b) => b.t - a.t);
    for (const { r } of fresh) {
      const ids = new Set((Array.isArray(r.markets) ? r.markets : [])
        .flatMap(name => MARKET_CARDS[String(name || '').trim()] || []));
      for (const id of ids) {
        if (id==='qqq' && r.provider==='Reuters') continue;
        if (bitcoinCard(id) && bitcoinThemeOnly && !bitcoinTaxonomyMatch(r)) continue;
        const tag = String((r.issues || [])[0] || r.keyword || '')
          .replace(/^#+/, '').trim();
        if (!tag) continue;
        const list = out[id] || (out[id] = []);
        if (!list.some(entry => entry.tag === tag)) {
          list.push({ tag, at: r.published_at });
        }
      }
    }
    return out;
  }

  // Remarks (owner 2026-12-16): the market story is 지표발표 -> 발언 -> 마감시황.
  // Only 외신 (FinancialJuice) rows the server's fixed rules labelled 정책 or 연준 (금리 tab)
  // whose English title starts with Trump or a Fed official as the speaker ("Fed's Waller: ...").
  // Other countries' and meeting news never match. The saved Korean keyword is shown; no new AI.
  const REMARK_CATEGORIES = { '정책': '정책', '정책·규제': '정책', '정책·관세': '정책', '연준': '연준', '연준·금리': '연준' };
  const REMARK_CARDS = {
    '정책': ['qqq', 'spy', 'dia'],
    '연준': ['qqq', 'spy', 'dia', 'us-2y', 'us-10y', 'dollar-index', 'usdkrw']
  };
  const MAX_REMARKS_PER_CARD = 3;
  const TRUMP_SPEAKER = /^(?:(?:US|U\.S\.)\s+)?(?:President\s+)?(?:Donald\s+)?Trump\s*(?:\([^)]{0,40}\))?\s*:/i;
  const FED_SPEAKER = new RegExp('^(?:(?:US\\s+)?Fed(?:eral Reserve)?(?:[\'’]s|\\s+(?:Chair(?:man)?|Vice Chair(?:man)?(?: for Supervision)?|Governor|President))?\\s+)?'
    + '(?:Chair(?:man)?\\s+)?(?:[A-Z][a-z]+\\s+)?'
    + '(?:Powell|Jefferson|Waller|Bowman|Cook|Barr|Miran|Williams|Goolsbee|Daly|Hammack|Logan|Musalem|Kashkari|Barkin|Bostic|Schmid|Collins|Harker|Paulson|Kugler)'
    + '\\s*(?:\\([^)]{0,40}\\))?\\s*:');
  function remarksByCard(rows, now = Date.now()) {
    const out = {};
    const fresh = (Array.isArray(rows) ? rows : [])
      .filter(r => r && r.source === 'FinancialJuice' && REMARK_CATEGORIES[String(r.rule_category || '').trim()])
      .filter(r => {
        const title = String(r.title_en || '').trim();
        const kind = REMARK_CATEGORIES[String(r.rule_category).trim()];
        return kind === '정책' ? TRUMP_SPEAKER.test(title) : FED_SPEAKER.test(title) || TRUMP_SPEAKER.test(title);
      })
      .map(r => ({ r, t: Date.parse(r.published_at) }))
      .filter(x => Number.isFinite(x.t) && now - x.t <= MAX_AGE_MS && now - x.t >= -300000)
      .sort((a, b) => b.t - a.t);
    for (const { r } of fresh) {
      const tag = String((r.issues || [])[0] || r.keyword || '').replace(/^#+/, '').trim();
      if (!tag) continue;
      for (const id of REMARK_CARDS[REMARK_CATEGORIES[String(r.rule_category).trim()]]) {
        const list = out[id] || (out[id] = []);
        if (list.length < MAX_REMARKS_PER_CARD && !list.some(entry => entry.tag === tag)) list.push({ tag, at: r.published_at });
      }
    }
    return out;
  }

  // Market AI keywords (backend/us_market_ai.py -> /news/ai/us/market): same one-line rolling tags.
  const AI_CARDS = { krclose: ['night-futures','kospi-index'], usclose: ['qqq','spy','dia'], kospi: ['night-futures','kospi-index'], kosdaq: 'kosdaq-index', nasdaq: 'qqq', sp500: 'spy', dow: 'dia', sox: 'sox', us10y: 'us-10y', dxy: 'dollar-index', gold: 'gold', wti: 'wti', usdkrw: 'usdkrw', btc: ['btc-usd', 'btc-krw'] };
  function aiTagsByCard(items, now = Date.now()) {
    const out = {};
    for (const item of Array.isArray(items) ? items : []) {
      const ids = AI_CARDS[item?.asset];
      const at = Date.parse(item?.generated_at);
      if (!ids || item.status !== 'ok' || !Number.isFinite(at) || now - at > MAX_AGE_MS || at - now > 300000) continue;
      const tags = (Array.isArray(item.keywords) ? item.keywords : []).map(k => String(k || '').replace(/^#+/, '').trim()).filter(Boolean).slice(0, 3);
      const headline = typeof item.headline === 'string' ? item.headline.trim() : '';
      if (item.asset === 'sox' && !headline) continue;
      const labels = headline ? [headline] : tags;
      if (labels.length) for (const id of Array.isArray(ids) ? ids : [ids]) {
        out[id] = labels.map(tag => ({ tag, at: item.generated_at, timeKind: 'analysis' }));
      }
    }
    return out;
  }
  async function loadAi() {
    try {
      const includeKr = Boolean(document.querySelector('.central-widget-card--kospi:is([data-central-widget-id="night-futures"],[data-central-widget-id="kospi-index"],[data-central-widget-id="kosdaq-index"])'));
      const response = await fetch(includeKr ? '/news/ai/us/market?include=kr' : '/news/ai/us/market', { cache: 'no-store' });
      const data = response.ok ? await response.json() : null;
      return data?.ok === true ? aiTagsByCard(data.items) : {};
    } catch (_) { return {}; }
  }

  // Preserve the existing marquee for every market card; use compositor transforms only for gold.
  const PC_QUERY = '(min-width: 1024px)';
  const MARQUEE_SPEED = 40; // px per second
  const GOLD_CARD = '.central-widget-card--kospi[data-central-widget-id="gold"]';
  function fitTag(text) {
    if (latestOnly()) {
      // The fixed broadcast keyword neither rotates nor crawls horizontally.
      for (const node of [text, text.querySelector(':scope > .market-tag-marquee-inner')].filter(Boolean)) {
        node.classList.remove('is-marquee', 'is-marquee-inner');
        node.style.removeProperty('--market-tag-shift');
        node.style.removeProperty('--market-tag-time');
      }
      return;
    }
    const pc = window.matchMedia?.(PC_QUERY)?.matches === true;
    if (!text.closest(GOLD_CARD)) {
      const indent = text.classList.contains('is-marquee') ? parseFloat(getComputedStyle(text).textIndent) || 0 : 0;
      const shift = pc ? Math.ceil(text.scrollWidth - text.clientWidth - Math.min(0, indent)) : 0;
      if (shift <= 1 || !text.clientWidth) {
        if (text.classList.contains('is-marquee')) {
          text.classList.remove('is-marquee');
          text.style.removeProperty('--market-tag-shift');
          text.style.removeProperty('--market-tag-time');
        }
        return;
      }
      const line = text.closest('[data-market-tags]');
      const rotating = (typeof line?.gaemiTags === 'function' ? line.gaemiTags() : []).length > 1;
      let seconds = Math.max(4, shift / MARQUEE_SPEED / 0.6);
      if (rotating) seconds = Math.min(seconds, 4.6);
      const value = -shift + 'px';
      if (text.classList.contains('is-marquee') && text.style.getPropertyValue('--market-tag-shift') === value) return;
      text.style.setProperty('--market-tag-shift', value);
      text.style.setProperty('--market-tag-time', seconds.toFixed(2) + 's');
      text.classList.add('is-marquee');
      return;
    }
    let inner = text.querySelector(':scope > .market-tag-marquee-inner');
    if (!inner) {
      inner = document.createElement('span');
      inner.className = 'market-tag-marquee-inner';
      while (text.firstChild) inner.append(text.firstChild);
      text.append(inner);
    }
    const shift = pc ? Math.ceil(inner.scrollWidth - text.clientWidth) : 0;
    if (shift <= 1 || !text.clientWidth) {
      inner.classList.remove('is-marquee-inner');
      inner.style.removeProperty('--market-tag-shift');
      inner.style.removeProperty('--market-tag-time');
      return;
    }
    const line = text.closest('[data-market-tags]');
    const rotating = (typeof line?.gaemiTags === 'function' ? line.gaemiTags() : []).length > 1;
    let seconds = Math.max(4, shift / MARQUEE_SPEED / 0.6);
    if (rotating) seconds = Math.min(seconds, 4.6);
    const value = -shift + 'px';
    if (inner.classList.contains('is-marquee-inner')
        && inner.style.getPropertyValue('--market-tag-shift') === value) return;
    inner.style.setProperty('--market-tag-shift', value);
    inner.style.setProperty('--market-tag-time', seconds.toFixed(2) + 's');
    inner.classList.add('is-marquee-inner');
  }
  let fitFrame = 0;
  function fitTags() {
    if (fitFrame) return;
    const later = window.requestAnimationFrame || (callback => window.setTimeout(callback, 16));
    fitFrame = later(() => {
      fitFrame = 0;
      document.querySelectorAll('.central-widget-card__market-tags .ai-stock-keyword-text').forEach(fitTag);
      fitBoardTags();
    });
  }
  function watchTags(line) {
    if (line.dataset.tagMarquee === 'true') return;
    line.dataset.tagMarquee = 'true';
    if (window.MutationObserver) new MutationObserver(fitTags).observe(line, { childList: true, subtree: true });
    if (window.ResizeObserver) new ResizeObserver(fitTags).observe(line);
  }
  window.addEventListener('resize', fitTags);
  document.fonts?.ready?.then(fitTags);

  let macro = {};
  let bitcoinThemeOnly = false;
  let nasdaqRelated = [];
  let remarks = {};
  let ai = {};
  let pending = null;
  function paint() {
    document.querySelectorAll('.central-widget-card--kospi[data-central-widget-id],.central-widget-card--kospi[data-us-board-market-id]').forEach(card => {
      const id = card.dataset.centralWidgetId || card.dataset.usBoardMarketId;
      let line = card.querySelector(':scope > [data-market-tags]');
      if(card.hasAttribute('data-market-group-source')) {line?.remove();return;}
      // Nasdaq futures and QQQ share the same saved market news, not new requests.
      const newsId=id==='nasdaq-futures'?'qqq':id;
      const relatedIds=card.hasAttribute('data-market-group') && id==='usdkrw' ? ['dollar-index','usdkrw'] : card.hasAttribute('data-market-group') && id==='kospi-index' ? ['kospi-index','kosdaq-index','night-futures'] : [newsId];
      const tags=relatedIds.flatMap(key=>[...(macro[key]||[]),...(remarks[key]||[]),...(bitcoinCard(key)&&bitcoinThemeOnly?[]:(ai[key]||[]))]);
      const latest = latestOnly();
      const board=Boolean(latest&&card.closest('.industry-sector-us-board')&&['nasdaq-futures','btc-usd','wti'].includes(id));
      const nasdaq=id==='nasdaq-futures';
      // The central broadcast QQQ shows up to four headlines in its two-cell space; the sidebar stays at three.
      // No quote changes and no new data or model request.
      const nasdaqList=latest&&!board&&id==='qqq'&&Boolean(card.closest('#centralWidgetDockBody, [data-portable-widget-slot="left"]'));
      if(nasdaqList){
        const limit=card.closest('#centralWidgetDockBody')?4:3;
        const selected=boardTags(withQqqReason(card,[...tags,...nasdaqRelated]),Date.now(),limit);
        if(line&&line.dataset.marketTags!=='nasdaq-list'){line.remove();line=null;}
        if(!line){line=document.createElement('div');line.className='central-widget-card__market-tags';card.appendChild(line);}
        renderBoardTags(line,selected,limit,true,'nasdaq-list');return;
      }
      if(line?.dataset.marketTags==='nasdaq-list'){line.remove();line=null;}
      // Nasdaq has three headlines; the compact oil and BTC cards
      // show one each. Only Nasdaq displays a small relative age on the right.
      if(board){
        const selected=boardTags(withQqqReason(card,tags),Date.now(),nasdaq?3:1);
        if(!selected.length){line?.remove();return;}
        // Replace the old rotating element only when switching modes, so
        // its existing rotation timer can release the disconnected node.
        if(line&&line.dataset.marketTags!=='board-three'){line.remove();line=null;}
        if(!line){line=document.createElement('div');line.className='central-widget-card__market-tags';card.appendChild(line);}
        renderBoardTags(line,selected,nasdaq?3:1,nasdaq);watchTags(line);return;
      }
      if(line?.dataset.marketTags==='board-three'){line.remove();line=null;}
      if (latest ? !latestTag(withQqqReason(card, tags)).length : !tags.length) { line?.remove(); return; }
      if (!line) {
        line = document.createElement('div');
        line.className = 'central-widget-card__market-tags';
        card.appendChild(line);
      }
      // One tag at a time, rolling like the 거래대금 keywords (owner 2026-12-05).
      const loader = window.GaemiGTPUsNewsAi;
      if (loader?.renderRotating) {
        line.dataset.marketTags = latest ? 'latest' : 'rotating';
        const key = JSON.stringify([latest, tags]);
        if (!line.gaemiTags || line.gaemiTagsKey !== key) {
          line.gaemiTagsKey = key;
          line.gaemiTags = () => {
            const linked = withQqqReason(card, tags);
            return latest ? latestTag(linked) : linked;
          };
        }
        loader.renderRotating(line, line.gaemiTags);
        watchTags(line);
      } else {
        line.dataset.marketTags = latest ? 'latest' : '';
        const text = (latest ? latestTag(withQqqReason(card, tags)) : tags).map(entry => entry.tag).join(' · ');
        if (line.textContent !== text) line.textContent = text;
        line.title = text;
      }
    });
    fitTags();
  }

  function refresh() {
    if (pending) return pending;
    const feed = window.GaemiGTPUsMacroNews;
    if (!feed?.load) return;
    const indicatorLoad = Promise.resolve().then(() => feed.load())
      .then(rows => { bitcoinThemeOnly=bitcoinSearchIsTaxonomy(rows); macro = tagsByCard(rows); nasdaqRelated=nasdaqMarketTags(rows); remarks = remarksByCard(rows); paint(); })
      .catch(() => {});
    const analysisLoad = loadAi().then(tags => { ai = tags; paint(); });
    pending = Promise.all([indicatorLoad, analysisLoad]).finally(() => { pending = null; });
    return pending;
  }

  window.addEventListener('gaemi:widget-change', () => { paint(); void refresh(); });
  window.addEventListener('gaemi:us-news-ai', () => {
    if (!latestOnly()) return;
    const rows = window.GaemiGTPUsMacroNews?.rows?.();
    if (!Array.isArray(rows)) return;
    bitcoinThemeOnly=bitcoinSearchIsTaxonomy(rows);
    macro = tagsByCard(rows);
    nasdaqRelated=nasdaqMarketTags(rows);
    remarks = remarksByCard(rows);
    paint();
  });
  document.addEventListener('DOMContentLoaded', refresh);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) void refresh(); });
  window.setInterval(() => { if (!document.hidden) { paint(); void refresh(); } }, 60000);
  window.GaemiGTPMarketTags = { refresh, paint, tagsByCard, remarksByCard, aiTagsByCard };
}());
