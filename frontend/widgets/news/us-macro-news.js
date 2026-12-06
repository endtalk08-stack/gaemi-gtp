/* Loader for US macro headlines (Fed, White House, BEA) translated to Korean (Pages Function -> R2). */
(function () {
  'use strict';
  const ENDPOINT = '/news/macro/us';
  const TTL = 30000;
  let rows = [];
  let fetchedAt = 0;
  let pending = null;

  function load() {
    if (fetchedAt && Date.now() - fetchedAt < TTL) return Promise.resolve(rows);
    if (pending) return pending;
    pending = fetch(ENDPOINT, { cache: 'no-store' })
      .then(response => (response.ok ? response.json() : null))
      .then(data => {
        if (data?.ok === true && Array.isArray(data.items)) {
          const changed = JSON.stringify(data.items.map(r => r && r.id)) !== JSON.stringify(rows.map(r => r && r.id));
          rows = data.items;
          fetchedAt = Date.now();
          // Own 투자의견 / 실적 tags join the AI keyword rotation (industry map, 거래대금).
          if (changed) window.dispatchEvent(new CustomEvent('gaemi:us-news-ai', { detail: null }));
        }
        return rows;
      })
      .catch(() => rows)
      .finally(() => { pending = null; });
    return pending;
  }

  // Shaped like any other news item: the translated headline and the translated first
  // paragraph of the official release in the list (nothing else, so it can be read aloud);
  // the official link only in the detail view (기사 원문).
  // 백악관 news reads like our own news (owner 2026-12-06): the body is the headline text, the page
  // title that the translated body repeats up front is cut off, and the title becomes the 관련 이슈.
  const WH_DATE = /^[\s\S]{0,160}?(?:백악관\s*)?20\d\d년\s*\d{1,2}월\s*\d{1,2}일\s*/;
  function whiteHouseView(row, summary) {
    const first = summary.split(/\n\s*\n/)[0].trim();
    const cut = first.replace(WH_DATE, '').trim();
    const text = cut.length >= 20 ? cut : first;
    if (!text) return null;
    return { title: text, summary: '', body: '', issues: [whiteHouseIssue(row.title, first)] };
  }

  // One short fixed 관련 이슈 for White House news, so the same kind of news groups together.
  const WH_ISSUES = [
    ['관세', /관세|무역|tariff|trade/i],
    ['법안 서명', /법안|법률|법으로|서명|bill|act\b/i],
    ['인사', /임명|지명|임기|이사회|지휘관|장관|대사|appoint|nominat/i],
    ['행정명령', /행정명령|명령|포고|지침|executive order|proclamation|memorand/i]
  ];
  function whiteHouseIssue(title, content) {
    const head = String(title || '');
    const hit = WH_ISSUES.find(([, re]) => re.test(head)) || WH_ISSUES.find(([, re]) => re.test(String(content || '').slice(0, 300)));
    return hit ? hit[0] : '백악관 발표';
  }

  function shape(row) {
    const summary = String(row.summary || '').trim();
    const own = row.source === '백악관' && summary ? whiteHouseView(row, summary) : null;
    return {
      id: row.id, category: row.category, title: own ? own.title : row.title,
      summary: own ? own.summary : (summary ? summary.split(/\n\s*\n/)[0] : ''),
      // Korean only (it is read aloud); the original is reached through the 기사 원문 link.
      body: own ? own.body : summary,
      source: row.source, published_at: row.published_at, time: '', url: row.url,
      // 관련 종목 / 이슈 / 시장 labelled on the server by fixed rules (backend/news_rules.py).
      tickers: (Array.isArray(row.tickers) ? row.tickers : []).map(t => '$' + String(t).replace(/^\$/, '')),
      issues: own ? own.issues : (Array.isArray(row.issues) ? row.issues : []),
      markets: Array.isArray(row.markets) ? row.markets : [], industries: [],
      // Short Toss-style label for boards (empty when no rule fits).
      keyword: typeof row.keyword === 'string' ? row.keyword : ''
    };
  }

  // Shaped like any other news item (the official link only in the detail view, 기사 원문).
  function newsItems() {
    return rows.map(shape);
  }

  window.GaemiGTPUsMacroNews = { load, newsItems, shape, rows: () => rows };
}());
