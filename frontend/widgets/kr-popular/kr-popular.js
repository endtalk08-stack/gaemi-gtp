(function () {
  'use strict';
  const endpoint = '/market/kr-popular';
  const preview = new URLSearchParams(location.search).get('kr-rank-demo') === '1' &&
    (['localhost', '127.0.0.1'].includes(location.hostname) ||
      /^pr-\d+\.gaemigtp-main\.pages\.dev$/.test(location.hostname));
  const mountSelector = '[data-kr-popular-target]';
  const number = new Intl.NumberFormat('ko-KR', { maximumFractionDigits: 2 });
  const stamp = new Intl.DateTimeFormat('ko-KR', {
    timeZone: 'Asia/Seoul', month: 'numeric', day: 'numeric',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  });
  let generation = 0, active, timer, abort, last, mountVisible = false;
  function label(cls, str) {
    const node = document.createElement('span');
    node.className = cls;
    node.textContent = str;
    return node;
  }
  const missing = value => typeof value !== 'number' || !Number.isFinite(value);
  const visible = node => Boolean(node?.isConnected && node.getClientRects().length && !document.hidden);
  function paint(data, error) {
    if (!active?.isConnected) return;
    const out = active.querySelector('.kr-popular__rows');
    if (!out) return;
    const updated = active.querySelector('.kr-popular__note');
    const message = active.querySelector('.kr-popular__message');
    updated.textContent = preview ? '테스트 데이터' : '최근 1분 조회';
    out.replaceChildren();
    const used = new Set();
    const rows = (Array.isArray(data?.items) ? data.items : []).filter(
      r => r && Number.isInteger(r.rank) && r.rank >= 1 && r.rank <= 10 &&
        typeof r.name === 'string' && r.name && !used.has(r.rank) && used.add(r.rank)
    ).sort((a, b) => a.rank - b.rank);
    for (const item of rows) {
      const row = document.createElement('li');
      row.className = 'market-stock-row kr-popular__row';
      const name = label('market-stock-name', item.name);
      name.title = item.name;
      const rate = item.change_pct;
      const displayed = missing(rate) ? '—' : (rate > 0 ? '+' : '') + rate.toFixed(2) + '%';
      const change = label('kr-popular__rate', displayed);
      change.dataset.direction = missing(rate) ? 'none' : rate > 0 ? 'up' : rate < 0 ? 'down' : 'flat';
      const price = label('kr-popular__price', missing(item.price) ? '—' : number.format(item.price) + '원');
      if (item.quote_at && Number.isFinite(Date.parse(item.quote_at))) {
        price.title = '시세 기준 ' + stamp.format(new Date(item.quote_at));
      }
      const logo = label('market-stock-logo', '');
      logo.setAttribute('aria-hidden', 'true');
      logo.append(label('market-stock-logo-fallback', [...item.name.trim()].slice(0, 2).join('')));
      const content = document.createElement('div');
      content.className = 'market-stock-content market-stock-oneline';
      const quote = document.createElement('span');
      quote.className = 'kr-popular__quote';
      quote.append(price, change);
      const headline = document.createElement('span');
      headline.className = 'kr-popular__headline';
      headline.append(name, quote);
      const issue = label('market-stock-issue kr-popular__issue', preview && item.rank === 1 ? '예시 · 반도체 설비 투자 확대와 차세대 메모리 생산 계획 발표, 주요 협력사 공급 일정과 신규 생산라인 가동 시점도 함께 공개' : '');
      issue.hidden = !issue.textContent;
      content.append(headline);
      row.append(label('market-stock-rank', String(item.rank).padStart(2, '0')), logo, content, issue);
      out.append(row);
    }
    const rankAt = data?.rank_as_of;
    const show = rankAt && Number.isFinite(Date.parse(rankAt));
    const notes = [];
    if (preview) notes.push('예시 순위·예시 시세');
    else if (show) notes.push('순위 기준 ' + stamp.format(new Date(rankAt)));
    if (error && rows.length) notes.push('업데이트 지연 · 이전 데이터');
    else if (!rows.length) notes.push(error ? '아직 키움 데이터를 받지 못했어요.' : '불러오는 중…');
    message.textContent = notes.join(' · ');
    message.hidden = !notes.length || active.classList.contains('is-folded');
  }
  async function load(myGeneration, signal) {
    if (myGeneration !== generation || signal.aborted || !visible(active)) return;
    try {
      const url = preview ? '/widgets/kr-popular/kr-popular-sample.json' : endpoint;
      const res = await fetch(url, { signal, cache: 'no-store' });
      const json = res.ok ? await res.json() : null;
      if (!json?.ok || !Array.isArray(json.items) || !json.items.length) throw Error('unavailable');
      if (myGeneration !== generation || signal.aborted) return;
      last = json;
      paint(last, json.stale === true);
    } catch {
      if (myGeneration === generation && !signal.aborted) paint(last, true);
    }
  }
  function sync() {
    const next = document.querySelector(mountSelector);
    const nextVisible = visible(next);
    if (next === active && ((timer && mountVisible === nextVisible) || !next || document.hidden)) return;
    mountVisible = nextVisible;
    generation++;
    clearInterval(timer);
    timer = 0;
    abort?.abort();
    active = next;
    if (!active) return;
    if (!active.querySelector('.kr-popular__rows')) {
      active.className = 'gtv kr-popular';
      active.innerHTML = '<div class="gtv-head" data-widget-drag-handle="kr-popular">' +
        '<span class="gtv-head__title">개미인기종목</span><span class="kr-popular__note"></span>' +
        '<button type="button" class="gtv-head__button" data-kr-popular-toggle aria-expanded="true" aria-controls="krPopularRows" aria-label="개미인기종목 접기" title="접기"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6"></path></svg></button>' +
        '<button type="button" class="gtv-head__button" data-kr-popular-close aria-label="개미인기종목 위젯 닫기" title="닫기"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18 6 6 18"></path><path d="m6 6 12 12"></path></svg></button></div>' +
        '<p class="kr-popular__message" role="status"></p><ol id="krPopularRows" class="kr-popular__rows"></ol>';
      active.querySelector('[data-kr-popular-close]').addEventListener('click', () => {
        window.GaemiGTPWidgetDock?.remove?.('kr-popular');
      });
      active.querySelector('[data-kr-popular-toggle]').addEventListener('click', event => {
        const toggle = event.currentTarget;
        const widget = toggle.closest('[data-kr-popular-target]');
        const folded = widget.classList.toggle('is-folded');
        toggle.setAttribute('aria-expanded', String(!folded));
        toggle.setAttribute('aria-label', '개미인기종목 ' + (folded ? '펼치기' : '접기'));
        toggle.title = folded ? '펼치기' : '접기';
        widget.querySelector('.kr-popular__rows').hidden = folded;
        const msg = widget.querySelector('.kr-popular__message');
        msg.hidden = folded || !msg.textContent;
      });
      paint(last, false);
    }
    if (document.hidden) return;
    abort = new AbortController();
    const current = generation;
    const signal = abort.signal;
    void load(current, signal);
    timer = setInterval(() => {
      if (visible(active)) void load(current, signal);
    }, 60_000);
  }
  window.addEventListener('gaemi:widget-change', sync);
  window.addEventListener('gaemi:widget-placement', sync);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && timer) {
      generation++;
      clearInterval(timer);
      timer = 0;
      abort?.abort();
    } else sync();
  });
  document.addEventListener('DOMContentLoaded', () => {
    if (preview && window.GaemiGTPPageMode === 'broadcast') {
      // Workspace startup restores the old surface at DOM ready. Preview only:
      // open the broadcast News surface after initialization/restoration.
      let frames = 0;
      const showDemo = () => {
        if (window.workspaceUIReady !== true && ++frames < 120) {
          window.requestAnimationFrame(showDemo);
          return;
        }
        window.GaemiCenterNews?.showNews?.();
        if (!document.body.classList.contains('right-panel-open')) window.toggleRightPanel?.();
        window.GaemiGTPWidgetDock?.add?.('kr-popular');
        window.GaemiGTPWidgetDock?.move?.('kr-popular', 'right', { preserveWorkspace: true });
        sync();
      };
      window.requestAnimationFrame(showDemo);
    }
    sync();
  });
}());
