// News Pages Functions serve only well-formed items, never their sources.
import test from 'node:test';
import assert from 'node:assert/strict';

test('company intros: only well-formed sentences, source label never exposed', async () => {
  const { onRequestGet: profiles } = await import('../functions/news/ai/us/profiles.js');
  const { US_ETF_INTROS } = await import('../functions/_lib/us-etf-profiles.js');
  const env = data => ({ DATA_R2: { get: async key => {
    assert.equal(key, 'news/ai/us/PROFILES.json');
    return data === null ? null : { json: async () => data };
  } } });
  const body = await (await profiles({ env: env({ ok: true, items: {
    NVDA: { intro: '엔비디아는 AI 서버용 GPU를 만드는 회사예요.', source: 'manual' },
    'bad sym': { intro: '잘못된 티커예요.' },
    TSLA: { intro: '짧' },
    SOXL: { intro: '이전 ETF 소개를 교체한다.' },
  } }) })).json();
  assert.deepEqual(body, { ok: true, items: { NVDA: '엔비디아는 AI 서버용 GPU를 만드는 회사예요.', ...US_ETF_INTROS } });
  assert.deepEqual(await (await profiles({ env: env(null) })).json(), { ok: true, items: US_ETF_INTROS });
});

test('macro headlines: keeps translated https items only and fixes the category', async () => {
  const { onRequestGet: macro } = await import('../functions/news/macro/us.js');
  const env = data => ({ DATA_R2: { get: async key => {
    if (key === 'news/stocks/us/OWNNEWS.json') return null;
    assert.equal(key, 'news/stocks/us/MACROFEED.json');
    return data === null ? null : { json: async () => data };
  } } });
  const body = await (await macro({ env: env({ ok: true, generated_at: 'g', items: [
    { id: '0123456789abcdef', title: '연준, FOMC 성명 발표', title_en: 'FOMC statement', source: '연준',
      summary: '연준은 금리를 동결했어요.',
      category: '연준·금리', url: 'https://www.federalreserve.gov/x', published_at: new Date(Date.now()-3600000).toISOString() },
    { id: '1123456789abcdef', title: '', url: 'https://a.example', published_at: new Date(Date.now()-3600000).toISOString() },
    { id: '2123456789abcdef', title: '링크 없음', url: 'javascript:alert(1)', published_at: new Date(Date.now()-3600000).toISOString() },
    { id: '3123456789abcdef', title: '분류 이상', url: 'https://b.example', published_at: new Date(Date.now()-3660000).toISOString(),
      category: '<b>' },
    { id: '4123456789abcdef', title: '유조선 피격', url: 'https://www.financialjuice.com/home', source: 'FinancialJuice',
      published_at: new Date(Date.now()-7200000).toISOString(), category: '국제', tickers: ['AAPL', 7], issues: ['#이란'], markets: ['WTI 유가'] },
  ] }) })).json();
  // New 소분류 and the 관련 종목 / 이슈 / 시장 labels reach the widget.
  const wire = body.items.find(i => i.id === 'macro:4123456789abcdef');
  assert.deepEqual([wire.category, wire.tickers, wire.issues, wire.markets], ['국제', ['AAPL'], [], ['WTI 유가']]);
  assert.deepEqual(body.items.map(i => [i.id, i.category]),
    [['macro:0123456789abcdef', '연준·금리'], ['macro:3123456789abcdef', '정책·규제'], ['macro:4123456789abcdef', '국제']]);
  assert.equal(body.items[0].summary, '연준은 금리를 동결했어요.');
  assert.equal(body.items[1].summary, '');
  assert.deepEqual(await (await macro({ env: env(null) })).json(), { ok: true, generated_at: null, items: [] });
});

test('economic calendar: keeps clean events and number strings only', async () => {
  const { onRequestGet: calendar } = await import('../functions/news/calendar/us.js');
  const env = data => ({ DATA_R2: { get: async key => {
    assert.equal(key, 'news/stocks/us/ECONCAL.json');
    return data === null ? null : { json: async () => data };
  } } });
  const body = await (await calendar({ env: env({ ok: true, generated_at: 'g', items: [
    { id: '1', time: '2026-12-04T13:30:00.000Z', title: '비농업 고용', importance: 3, actual: null, forecast: '90K', previous: '165K' },
    { id: '2', time: 'not a date', title: '깨진 시간' },
    { id: '3', time: '2026-11-27T13:30:00.000Z', title: '상품수지 (속보)', importance: 2, actual: '-149.5B', forecast: '<b>', previous: '-134.9B' },
    { id: 'er:NVDA:2026-12-03', kind: 'earnings', time: '2026-12-02T21:21:00Z', title: '엔비디아', session: 'after',
      eps_actual: '2.68', eps_forecast: '2.49' },
    { id: 'fed:abc123', kind: 'fed_event', event_type: 'speech', time: '2026-12-11T19:15:00Z',
      title: '연준 위원 발언 · 리사 쿡', speaker: '리사 쿡', detail: 'Continuous Improvement in Financial Stability Analysis' },
    { id: 'fed:minutes', kind: 'fed_event', event_type: 'fomc_minutes', time: '2026-12-30T19:00:00Z',
      title: 'FOMC 의사록', speaker: '', detail: 'Meeting of December 8-9' },
    { id: 'fed:other', kind: 'fed_event', event_type: 'board_meeting', time: '2026-12-30T20:00:00Z', title: 'unsupported' },
    { id: 'trump:1', kind: 'president_event', time: '2026-12-12T20:00:00Z', title: '트럼프 공개 행사', detail: 'MetLife Stadium' },
  ] }) })).json();
  const nvda = body.items.find(i => i.kind === 'earnings');
  const fed = body.items.find(i => i.kind === 'fed_event');
  const trump = body.items.find(i => i.kind === 'president_event');
  assert.deepEqual([trump.title, trump.detail, trump.source], ['트럼프 공개 행사', 'MetLife Stadium', 'Roll Call']);
  assert.deepEqual([nvda.title, nvda.session, nvda.eps_actual, nvda.eps_forecast], ['엔비디아', 'after', '2.68', '2.49']);
  assert.deepEqual([fed.event_type, fed.title, fed.speaker, fed.detail, fed.source],
    ['speech', '연준 위원 발언 · 리사 쿡', '리사 쿡', 'Continuous Improvement in Financial Stability Analysis', '연준 공식 일정']);
  assert.deepEqual(body.items.find(i => i.event_type === 'fomc_minutes'), {
    id: 'fed:minutes', kind: 'fed_event', event_type: 'fomc_minutes', time: '2026-12-30T19:00:00Z',
    title: 'FOMC 의사록', speaker: '', detail: 'Meeting of December 8-9', source: '연준 공식 일정'
  });
  assert.ok(!body.items.some(i => i.id === 'fed:other'));
  assert.deepEqual(body.items.filter(i => !i.kind).map(i => [i.title, i.importance, i.actual, i.forecast, i.previous]),
    [['비농업 고용', 3, null, '90K', '165K'], ['상품수지 (속보)', 2, '-149.5B', null, '-134.9B']]);
  assert.deepEqual(await (await calendar({ env: env(null) })).json(), { ok: true, generated_at: null, items: [] });
});

test('sector keywords: latest keyword per sector, nothing when missing, broken or older than two hours', async () => {
  const { onRequestGet: sectors } = await import('../functions/news/sectors/us.js');
  const env = data => ({ DATA_R2: { get: async key => {
    assert.equal(key, 'news/stocks/us/SECTOROWN.json');
    if (data === 'broken') return { json: async () => { throw new Error('broken'); } };
    return data === null ? null : { json: async () => data };
  } } });
  const file = at => ({ ok: true, items: [], sectors: { day: 'd', slot: '10:30', at, items: [
    { key: 'theme_semiconductors', name: '반도체', etf: 'SOXX', change_pct: 2.1, rank: 1, keyword: '반도체 업종 1위' },
    { key: 'energy', name: '에너지', etf: 'XLE', change_pct: -0.4, rank: 6, keyword: '' },
    { key: 'Bad Key!', name: 'x', keyword: '업종 1위' }
  ] } });
  const fresh = await (await sectors({ env: env(file(new Date(Date.now() - 30 * 60_000).toISOString())) })).json();
  assert.equal(fresh.ok, true);
  assert.deepEqual(fresh.items, [{ key: 'theme_semiconductors', name: '반도체', keyword: '반도체 업종 1위' }]);
  const stale = await (await sectors({ env: env(file(new Date(Date.now() - 3 * 3_600_000).toISOString())) })).json();
  assert.deepEqual(stale, { ok: true, at: null, items: [] });
  assert.deepEqual(await (await sectors({ env: env(null) })).json(), { ok: true, at: null, items: [] });
  assert.deepEqual(await (await sectors({ env: env('broken') })).json(), { ok: true, at: null, items: [] });
  assert.deepEqual(await (await sectors({ env: env({ ok: true, items: [] }) })).json(), { ok: true, at: null, items: [] });
});

test('headlines: reads FinancialJuice headline keywords from MACROFEED, https links only, at most 30', async () => {
  const { onRequestGet: headlines } = await import('../functions/news/headlines.js');
  const env = data => ({ DATA_R2: { get: async key => {
    assert.equal(key, 'news/stocks/us/MACROFEED.json');
    return data === null ? null : { json: async () => data };
  } } });
  const published = new Date(Date.now() - 60_000).toISOString();
  const items = [
    { title: '번역 제목', headline_keyword: '영국 3년물 국채 수익률 상승',
      source: 'FinancialJuice', category: '속보', url: 'https://www.financialjuice.com/a', published_at: published },
    { title: '링크 이상', headline_keyword: '잘못된 링크',
      source: 'FinancialJuice', category: '속보', url: 'javascript:alert(1)', published_at: published },
    ...Array.from({ length: 40 }, (_, i) => ({
      title: '번역 기사' + i, headline_keyword: '속보 키워드' + i,
      source: 'FinancialJuice', category: '속보',
      url: 'https://www.financialjuice.com/c' + i, published_at: published,
    })),
  ];
  const body = await (await headlines({ request: new Request('https://x.test/news/headlines'), env: env({ ok: true, generated_at: 'g', items }) })).json();
  assert.equal(body.items.length, 30);
  assert.deepEqual([body.items[0].title, body.items[0].source], ['영국 3년물 국채 수익률 상승', '속보']);
  assert.ok(!body.items.some(i => i.title === '링크 이상'));
  const empty = await (await headlines({ request: new Request('https://x.test/news/headlines'), env: env(null) })).json();
  assert.deepEqual(empty, { ok: true, generated_at: null, items: [] });
});

test('macro headlines also carry 개미지티피 own news (no source link) and survive a broken own-news object', async () => {
  const { onRequestGet: macro } = await import('../functions/news/macro/us.js');
  const objects = {
    'news/stocks/us/MACROFEED.json': { ok: true, generated_at: 'g', items: [
      { id: '0123456789abcdef', title: '연준, FOMC 성명 발표', source: '연준', category: '연준', url: 'https://www.federalreserve.gov/x', published_at: new Date(Date.now()-86400000+43200000).toISOString() }] },
    'news/stocks/us/OWNNEWS.json': { ok: true, items: [
      { id: 'a123456789abcdef', title: '미국 비농업 고용 12만, 예상(9만)보다 높았어요', source: '개미지티피', category: '지표',
        summary: '발표 12만 · 예상 9만 · 이전 16만 5천', url: '', published_at: new Date(Date.now()-86400000+48600000).toISOString(), markets: ['나스닥100'],
        keyword: '비농업 고용 예상 상회' }] },
  };
  const requested = [];
  const env = broken => ({ DATA_R2: { get: async key => {
    requested.push(key);
    if (key === 'news/stocks/us/TVNEWS.json') throw new Error('TradingView category feed must not be read');
    return broken && key.endsWith('OWNNEWS.json')
      ? { json: async () => { throw new Error('bad'); } }
      : objects[key] ? { json: async () => objects[key] } : null;
  } } });
  const body = await (await macro({ env: env(false) })).json();
  assert.equal(requested.includes('news/stocks/us/TVNEWS.json'), false);
  assert.deepEqual(body.items.map(i => [i.source, i.category, i.url]), [['개미지티피', '지표', ''], ['연준', '연준', 'https://www.federalreserve.gov/x']]);
  assert.equal(body.items[0].summary, '발표 12만 · 예상 9만 · 이전 16만 5천');
  assert.equal(body.items[0].keyword, '비농업 고용 예상 상회');
  assert.equal(body.items[1].keyword, '');
  requested.length = 0;
  const safe = await (await macro({ env: env(true) })).json();
  assert.equal(safe.items.length, 1);
  assert.equal(requested.includes('news/stocks/us/TVNEWS.json'), false);
});

test('Fed own news is delivered as a title-free variable-length body', async () => {
  const { onRequestGet: macro } = await import('../functions/news/macro/us.js');
  const summary = '연준은 금융안정 위험을 점검하고 감독 체계를 개선하고 있다고 밝혔다. 보먼 부의장은 은행별 위험 평가와 감독 기준 개정을 진행하고 있다고 설명했다. 금융안정 위험도 함께 점검한다.';
  const objects = {
    'news/stocks/us/MACROFEED.json': { ok: true, generated_at: 'g', items: [] },
    'news/stocks/us/OWNNEWS.json': { ok: true, items: [{
      id: 'f123456789abcdef', title: '', source: '개미지티피', category: '연준',
      article_format: 'fed_two_sentence_summary', summary,
      published_at: new Date(Date.now()-86400000+68400000).toISOString(), ai_analyzed_at: '2026-12-10T19:01:00Z',
      keyword: '금융안정 감독체계', issues: ['금융안정 감독체계'], url: ''
    }] }
  };
  const response = await macro({ env: { DATA_R2: { get: async key =>
    objects[key] ? { json: async () => objects[key] } : null
  } } });
  const body = await response.json();
  assert.equal(body.items.length, 1);
  const fed = body.items[0];
  assert.equal(fed.category, '연준');
  assert.equal(fed.title, summary);
  assert.equal(fed.body, summary);
  assert.equal(fed.summary, '');
  assert.equal(fed.body_only, true);
  assert.equal(fed.keyword, '금융안정 감독체계');
});

test('code-generated stock earnings news shows one consolidated issue keyword only', async () => {
  const { onRequestGet: macro } = await import('../functions/news/macro/us.js');
  const own = [
    { id: 'a123456789abcdef', source: '개미지티피', category: '실적', title: '시놉시스는 장 후 실적에서 EPS 4.42달러로 예상(4.12달러)보다 7.3% 높았다. 매출은 26.1억 달러로 예상(25.6억 달러)보다 2.1% 높았다.',
      published_at: new Date(Date.now()-86400000+48600000).toISOString(), tickers: ['SNPS'], keyword: '실적 서프라이즈',
      issues: ['실적', '실적예상치상회', 'EPS예상치상회', '매출예상치상회'] },
    { id: 'b123456789abcdef', source: '개미지티피', category: '실적', title: '혼합 실적 발표에서 EPS 1.74달러로 예상(1.01달러)보다 72.3% 높았다. 매출은 예상보다 낮았다.',
      published_at: new Date(Date.now()-86400000+48660000).toISOString(), tickers: ['MIX'], keyword: '실적 서프라이즈',
      issues: ['실적', 'EPS예상치상회', '매출예상치하회'] },
    { id: 'c123456789abcdef', source: '개미지티피', category: '실적', title: '비교값 없는 실적 발표',
      published_at: new Date(Date.now()-86400000+48720000).toISOString(), tickers: ['RAW'], keyword: '실적 발표', issues: ['실적'] },
    { id: 'd123456789abcdef', source: '개미지티피', category: '투자의견', title: '증권사 목표주가 상향',
      published_at: new Date(Date.now()-86400000+48780000).toISOString(), issues: ['목표주가상향', '투자의견유지'] },
    { id: 'e123456789abcdef', source: 'Reuters', category: '실적', title: 'Reuters earnings report',
      url: 'https://www.reuters.com/example', published_at: new Date(Date.now()-86400000+48840000).toISOString(), issues: ['실적', 'EPS예상치상회'] },
    { id: 'f123456789abcdef', source: '개미지티피', category: '실적', title: 'EPS 비교 실적',
      published_at: new Date(Date.now()-86400000+48900000).toISOString(), tickers: ['PCT'], issues: ['EPS 예상치 7.3% 상회'] },
    { id: '7123456789abcdef', source: '개미지티피', category: '실적',
      title: '회사는 실적에서 매출은 11억 달러로 예상(10.8억 달러)보다 2.0% 높았다.',
      published_at: new Date(Date.now()-86400000+48960000).toISOString(), tickers: ['REV'], issues: ['실적'] }
  ];
  const env = { DATA_R2: { get: async key => {
    if (key.endsWith('/MACROFEED.json')) return { json: async () => ({ ok: true, items: [] }) };
    if (key.endsWith('/OWNNEWS.json')) return { json: async () => ({ ok: true, items: own }) };
    return null;
  } } };
  const body = await (await macro({ env })).json();
  const issueFor = id => body.items.find(row => row.id === 'macro:' + id)?.issues;
  assert.deepEqual(issueFor('a123456789abcdef'), ['EPS 예상치 7.3% 상회']);
  assert.deepEqual(issueFor('b123456789abcdef'), ['EPS 예상치 72.3% 상회']);
  assert.deepEqual(issueFor('c123456789abcdef'), ['실적 발표']);
  assert.deepEqual(issueFor('d123456789abcdef'), ['목표주가상향', '투자의견유지']);
  assert.deepEqual(issueFor('e123456789abcdef'), ['실적', 'EPS예상치상회']);
  assert.deepEqual(issueFor('f123456789abcdef'), ['EPS 예상치 7.3% 상회']);
  assert.deepEqual(issueFor('7123456789abcdef'), ['매출 예상치 2.0% 상회']);
});

test('FinancialJuice: hide structured indicator releases and preserve other factual issue extraction', async () => {
  const { onRequestGet: macro } = await import('../functions/news/macro/us.js');
  const cases = [
  [
    "Nvidia board probes CEO Huang over conflict of interest",
    "엔비디아 이사회, CEO 이해충돌 조사"
  ],
  [
    "Meta declares quarterly cash dividend of $0.525 a share payable Dec. 22, 2026",
    "메타 분기 현금배당 주당 0.525달러 발표"
  ],
  [
    "Morgan Stanley cuts Citigroup target price to $154 from $164",
    "모건스탠리 씨티그룹 목표가 164→154달러 하향"
  ],
  [
    "Deutsche Bank cuts ASML target price to €1750 from €2150",
    "도이체방크 ASML 목표가 2150→1750유로 하향"
  ],
  [
    "US Private Payrolls Actual 6k (Forecast 89k, Previous 159k ,Revision 141k)",
    "미 민간고용 6,000명 예상치 하회"
  ],
  [
    "US Government Payrolls Actual -12k (Forecast -, Previous 6k)",
    "미 정부고용 -12,000명 이전치 하회"
  ],
  [
    "Nvidia Corporation: Material weaknesses did not result in a misstatement of Nvidia's previously issued historical consolidated financial statements.",
    "엔비디아, 기존 재무제표 오류 없었다고 발표"
  ],
  [
    "Tesla CEO Elon Musk: Will probably get approval for FSD in EU, China this month.",
    "머스크, 이달 EU·중국 FSD 승인 전망"
  ],
  [
    "Nvidia CEO speaks at conference",
    ""
  ],
  [
    "Nvidia denies reports it delays launch of AI chips",
    ""
  ],
  [
    "US Private Payrolls Actual 6k (Forecast 89M, Previous 159k)",
    ""
  ],
  [
    "Morgan Stanley cuts Citigroup target price to $164 from $154",
    ""
  ],
  [
    "Tesla 2026 annual shareholder meeting concludes",
    ""
  ],
  [
    "",
    ""
  ],
  [
    "China cbank injects 223 billion yuan via overnight reverse repos at 1.25%: statement",
    ""
  ],
  [
    "Microsoft signs a cloud contract with Amazon.",
    "마이크로소프트·아마존 클라우드 계약 체결"
  ],
  [
    "Nvidia delays the launch of its next-generation AI chips.",
    "엔비디아 AI칩 출시 연기"
  ],
  [
    "OPEC+ extends oil production cuts",
    "OPEC+ 원유 감산 연장"
  ]
];
  const base = {title:'기존 번역 제목',source:'FinancialJuice',category:'속보',url:'https://www.financialjuice.com/home',published_at:new Date(Date.now()-86400000+18000000).toISOString(),tickers:['NVDA'],markets:['나스닥100'],issues:['#AI'],keyword:'AI'};
  const items = cases.map(([title_en],i)=>({...base,title_en,id:i.toString(16).padStart(16,'0')}));
  items.push({...base,id:'ffffffffffffffff',source:'백악관',category:'정책',title_en:'Unmatched official headline'});
  items.push({...base,id:'eeeeeeeeeeeeeeee',source:'개미지티피',category:'지표',title_en:'Unmatched own headline',url:''});
  const env={DATA_R2:{get:async key=>key==='news/stocks/us/MACROFEED.json'?{json:async()=>({ok:true,items})}:null}};
  const body=await(await macro({env})).json();
  const excludedWireIndexes = new Set([1, 2, 3, 4, 5, 10, 11]);
  assert.equal(body.items.length, items.length - excludedWireIndexes.size);
  for(let i=0;i<cases.length;i++){
    const row=body.items.find(r=>r.id==='macro:'+items[i].id);
    if (excludedWireIndexes.has(i)) {
      assert.equal(row, undefined, 'excluded wire item should not appear in translated news');
      continue;
    }
    const issue=cases[i][1];
    assert.equal(row.keyword,issue);
    assert.deepEqual(row.issues,issue?[issue]:[]);
    assert.equal(row.title,base.title);
    assert.deepEqual(row.tickers,base.tickers);
    assert.deepEqual(row.markets,base.markets);
  }
  for(const source of ['백악관','개미지티피']){
    const row=body.items.find(r=>r.source===source);
    assert.deepEqual(row.issues,['#AI']);
    assert.equal(row.keyword,'AI');
  }
});

test('macro feed excludes recurring FinancialJuice tables but preserves actual decision news', async () => {
  const { onRequestGet: macro } = await import('../functions/news/macro/us.js');
  const titles = ['SNB Rate Decision Probabilities', 'RBA Rate Decision Probabilities',
    'Commodities Implied Volatility', 'FX Implied Volatility', 'US Index Futures Implied Volatility',
    'S&P 500 Stocks Implied Volatility', '30-Day Correlation Matrix', '120-Day Correlation Matrix',
    '스위스 국립은행(SNB) 금리 결정 확률', '90일 상관 행렬', 'FX 내재 변동성',
    'ECB leaves interest rates unchanged', 'FX implied volatility jumps after BoJ decision'];
  const items = titles.map((title, i) => ({ id: i.toString(16).padStart(16,'0'), source:'FinancialJuice', category:'속보',
    title, title_en:title, url:'https://www.financialjuice.com/News/'+i,
    published_at:new Date(Date.now()-86400000+21600000).toISOString() }));
  items.push({...items[0], id:'ffffffffffffffff', source:'연준'});
  const env = {DATA_R2:{get:async key=>key==='news/stocks/us/MACROFEED.json'
    ? {json:async()=>({ok:true,items})}:null}};
  const body=await(await macro({env})).json();
  assert.deepEqual(body.items.map(row=>row.id).sort(), ['macro:000000000000000b','macro:000000000000000c','macro:ffffffffffffffff'].sort());
});


test('rate probability labels without Decision are excluded in English and Korean', async () => {
  const {onRequestGet:macro}=await import('../functions/news/macro/us.js');
  const blocked=['SNB Rate Probabilities','Fed Interest Rate Probabilities','SNB 금리 확률',
    '뉴질랜드 중앙은행 금리 확률','호주중앙은행(RBA) 금리 확률','일본은행 금리 확률',
    '캐나다 중앙은행 금리 확률','영란은행 금리 확률','ECB 금리 확률','연준 금리 확률',
    'S&P 500 Top Stocks Implied Volatility','S&P 500 주요 종목의 내재 변동성',
    'Currency Strength Chart: Strongest: NZD, AUD - Weakest: CHF', 'Currency Strength Chart',
    '통화 강세 차트: 가장 강한 통화: NZD, AUD - 가장 약한 통화',
    'Traders price a 75% probability of a Fed rate cut', '연준 금리 인하 확률 75%로 상승'];
  const kept=['Fed keeps interest rates unchanged','연준, 기준금리 동결',
    'Dollar strengthens after jobs data',
    'Currency strength chart shows dollar gains', '달러 강세 지속, 엔화 약세'];
  // All fixture entries represent the same timestamp; avoid a clock tick reordering them.
  const fixturePublishedAt=new Date(Date.now()-86400000+21600000).toISOString();
  const items=[...blocked,...kept].map((title,i)=>({id:i.toString(16).padStart(16,'0'),source:'FinancialJuice',category:'속보',title,title_en:title,
    url:'https://www.financialjuice.com/News/'+i,published_at:fixturePublishedAt}));
  const env={DATA_R2:{get:async key=>key==='news/stocks/us/MACROFEED.json'?{json:async()=>({ok:true,items})}:null}};
  const body=await(await macro({env})).json();
  assert.deepEqual(body.items.map(row=>row.title),kept);
});

test('own analyst English company names use existing Kiwoom names, preserving every other field', async () => {
  const {onRequestGet:macro}=await import('../functions/news/macro/us.js');
  const companies=[['RBLX','Roblox','로블록스'],['S','SentinelOne','센티넬원'],['VRT','Vertiv Holdings','버티브 홀딩스'],['CRCL','Circle Internet Group','써클 인터넷 그룹'],['MU','마이크론','마이크론 테크놀로지']];
  const own=companies.map(([symbol,english],i)=>({id:i.toString(16).padStart(16,'0'),source:'개미지티피',category:'투자의견',title:'모건스탠리 증권사가 '+english+'의 목표주가를 50달러에서 68달러로 36% 올렸다. 투자의견 비중확대는 유지했다.',published_at:new Date(Date.now()-86400000+40241000).toISOString(),issues:['목표주가 36% 상향'],keyword:'목표가 상향',tickers:[symbol],summary:''}));
  const wire={...own[0],id:'ffffffffffffffff',source:'FinancialJuice',category:'속보',url:'https://www.financialjuice.com/News/test',title_en:'Unmatched title'};
  const other={...own[0],id:'eeeeeeeeeeeeeeee',category:'실적'};
  const env=ranking=>({DATA_R2:{get:async key=>{
    if(key.endsWith('TOP100.json')) return ranking?{json:async()=>({schema_version:1,source:'kiwoom',market:'US',rank_type:'trading_value',count:companies.length,items:companies.map(([symbol,,name],i)=>({symbol,name,rank:i+1}))})}:null;
    return {json:async()=>({ok:true,items:key.endsWith('OWNNEWS.json')?[...own,other]:[wire]})};
  }}});
  const original=(await(await macro({env:env(false)})).json()).items;
  const changed=(await(await macro({env:env(true)})).json()).items;
  assert.equal(changed.length,original.length);
  for(const row of changed){
    const before=original.find(x=>x.id===row.id);
    const match=companies.find(x=>x[0]===row.tickers[0]);
    const expected=row.source==='개미지티피'&&row.category==='투자의견'&&match[0]!=='MU'
      ? before.title.replace(match[1],match[2]):before.title;
    assert.deepEqual(row,{...before,title:expected});
  }
});

test('Alpaca feed is isolated and opt-in, ignores disabled, expired and duplicate articles', async () => {
  const {onRequestGet: macro}=await import('../functions/news/macro/us.js');
  const now = new Date().toISOString();
  const existing={id:'aaaaaaaaaaaaaaaa',source:'개미지티피',category:'제품',title:'기존 뉴스',published_at:now,tickers:['AAPL'],url:''};
  const article={id:'bbbbbbbbbbbbbbbb',source:'개미지티피',category:'움직임',title:'테스트용 사건',summary:'테스트 문장입니다.\n\n실제 기사가 아닙니다.',body:'테스트 문장입니다.\n\n실제 기사가 아닙니다.',article_format:'ai_body',company_profiles:{TSLA:'전기차를 만드는 회사입니다.',OTHER:'관련 없는 소개입니다.'},keyword:'가상 합병 협상 종료',issues:['가상 합병 협상 종료'],published_at:now,ai_analyzed_at:new Date(Date.now()-60000).toISOString(),tickers:['TSLA'],url:'https://example.invalid/private'};
  // The Alpaca-only response must not clip multi-paragraph summaries at the old 900-char cap.
  article.body=article.summary=Array.from({length:4},(_,i)=>('검증용 본문 '+(i+1)+' 문장입니다. ').repeat(24).trim()).join('\n\n');
  assert.ok(article.body.length>900);
  const requested=[];
  const env=(enabled,approved,broken=false)=>({
    ALPACA_PUBLIC_NEWS_ENABLED:enabled,DATA_R2:{get:async key=>{
      requested.push(key);
      if(key.endsWith('/MACROFEED.json'))return {json:async()=>({ok:true,items:[]})};
      if(key.endsWith('/OWNNEWS.json'))return {json:async()=>({ok:true,items:[existing]})};
      if(key.endsWith('/ALPACAOWN.json')){
        if(broken)throw new Error('unavailable');
        return {json:async()=>({ok:true,publication_enabled:approved,items:[article,article,existing,{...article,id:'cccccccccccccccc',published_at:new Date(Date.now()-172800000).toISOString()}]})};
      }
      return null;
    }}
  });
  const get=async e=>(await macro({env:e})).json();
  assert.deepEqual((await get(env('false',true))).items.map(x=>x.id),['macro:'+existing.id]);
  assert.equal(requested.some(k=>k.endsWith('/ALPACAOWN.json')),false);
  assert.equal((await get(env('true',false))).items.length,1);
  assert.equal((await get(env('true',true,true))).items.length,1);
  const body=await get(env(undefined,true));
  assert.equal(body.items.length,2);
  const added=body.items.find(x=>x.id==='macro:'+article.id);
  assert.deepEqual([added.category,added.keyword,added.tickers,added.url],['움직임','가상 합병 협상 종료',['TSLA'],'']);
  assert.equal(added.article_format,'ai_body');
  assert.equal(added.ai_analyzed_at,article.ai_analyzed_at,
    'the API preserves the AI completion time separately from the source article time');
  assert.equal(added.body,article.body);
  assert.equal(added.summary,article.body);
  assert.deepEqual(added.company_profiles,{TSLA:article.company_profiles.TSLA});
});

test('own indicator labels use forecast or previous release, never fabricated forecast', async () => {
  const { onRequestGet: macro } = await import('../functions/news/macro/us.js');
  const base = {source:'개미지티피', category:'지표', published_at:new Date(Date.now()-86400000+48600000).toISOString()};
  const rows = [
    {...base,id:'b773bad665c5c994', title:'미국 상품수지는 -1,497억 달러로 발표됐다. 이전(-1,351억 달러)보다 146억 달러(10.8%) 낮아졌다.',issues:['상품수지'],keyword:'상품수지 발표'},
    {...base,id:'d81d86a24af5a30d', title:'미국 무역수지는 -1,203억 달러로 예상(-1,194억 달러)보다 9억 달러(0.8%) 낮았다. 이전(-1,045억 달러)보다 158억 달러(15.1%) 낮아졌다.',issues:['무역수지 -1,203억 달러 예상 하회']},
    {...base,id:'0123456789abcde1', title:'미국 연속 실업수당 청구는 180만으로 예상(170만)보다 10만 높았다.',issues:['연속 실업수당 청구 180만 예상 상회']},
    {...base,id:'0123456789abcde2', title:'미국 신규 실업수당 청구는 19만으로 예상과 같았다.',issues:['신규 실업수당 청구 19만 예상 부합']}
  ];
  const env = {DATA_R2:{get:async key=>({json:async()=>({ok:true,items:key.endsWith('/OWNNEWS.json')?rows:[]})})}};
  const body=await (await macro({env})).json();
  assert.deepEqual(body.items.map(r=>r.issues[0]),['상품수지 이전치 하회','무역수지 예상 하회','계속 실업수당 예상 상회','신규 실업수당 예상 부합']);
  assert.deepEqual(body.items.map(r=>r.title), rows.map(r=>r.title));
});

test('own indicator issues retain month-over-month and year-over-year periods', async () => {
  const { onRequestGet: macro } = await import('../functions/news/macro/us.js');
  const base={source:'개미지티피',category:'지표',published_at:new Date(Date.now()-86400000+48600000).toISOString()};
  const rows=[
    {...base,id:'0123456789abcde3',title:'미국 소비자물가(CPI) (전월비)는 0.3%로 예상(0.2%)보다 0.1%p 높았다.',issues:['소비자물가 예상 상회']},
    {...base,id:'0123456789abcde4',title:'미국 소비자물가(CPI) (전년비)는 2.5%로 예상(2.6%)보다 0.1%p 낮았다.',issues:['소비자물가 예상 하회']},
    {...base,id:'0123456789abcde5',title:'미국 근원 PCE (전년비) (잠정)은 2.5%로 예상과 같았다.',issues:['근원 PCE 예상 부합']},
    {...base,id:'0123456789abcde6',title:'미국 소매판매 (자동차 제외)는 0.3%로 예상과 같았다.',issues:['소매판매 예상 부합']}
  ];
  const env={DATA_R2:{get:async key=>({json:async()=>({ok:true,items:key.endsWith('/OWNNEWS.json')?rows:[]})})}};
  const body=await(await macro({env})).json();
  assert.deepEqual(body.items.map(r=>r.issues[0]),['CPI 전월비 예상 상회','CPI 전년비 예상 하회','근원 PCE 전년비 예상 부합','소매판매 예상 부합']);
  assert.deepEqual(body.items.map(r=>r.title),rows.map(r=>r.title));
});

test('approved short indicator issue aliases preserve comparison results', async () => {
  const {onRequestGet:macro}=await import('../functions/news/macro/us.js');
  const cases=[["연준 기준금리 결정","금리 결정"],["시간당 평균임금","평균임금"],["경제활동참가율","경제활동률"],["JOLTs 구인건수","JOLTs 구인"],["소비자물가","CPI"],["생산자물가","PPI"],["PCE 물가","PCE"],["필라델피아 연은 제조업지수","필라델피아 제조업"],["뉴욕 엠파이어 제조업지수","뉴욕 제조업"],["댈러스 연은 제조업지수","댈러스 제조업"],["미시간대 소비자심리","미시간 소비심리"],["미시간대 1년 기대인플레이션","1년 기대물가"],["월간 재정수지","재정수지"],["2년물 국채 입찰","2년물 입찰"],["10년물 국채 입찰","10년물 입찰"],["30년물 국채 입찰","30년물 입찰"]];
  // One timestamp for every row: a per-row Date.now() can tick mid-map and reorder the feed.
  const publishedAt=new Date(Date.now()-86400000+48600000).toISOString();
  const rows=cases.map(([name],i)=>({id:(i+200).toString(16).padStart(16,'0'),source:'개미지티피',category:'지표',title:'미국 '+name+'은 2%로 예상과 같았다.',issues:[name+' 예상 부합'],published_at:publishedAt}));
  const env={DATA_R2:{get:async key=>({json:async()=>({ok:true,items:key.endsWith('/OWNNEWS.json')?rows:[]})})}};
  const body=await(await macro({env})).json();
  assert.deepEqual(body.items.map(r=>r.issues[0]),cases.map(([,name])=>name+' 예상 부합'));
  assert.deepEqual(body.items.map(r=>r.title),rows.map(r=>r.title));
});


test('verified Korean listings share calendar and 07:10 news feeds without duplicates or changes to US rows', async()=>{
 const {onRequestGet:calendar}=await import('../functions/news/calendar/us.js');
 const {onRequestGet:macro}=await import('../functions/news/macro/us.js');
 const {readKrIpoNews}=await import('../functions/_lib/kr-ipo-public.js');
 const row={status:'confirmed',ticker:'0158J0',name:'제논',market:'코스닥',listing_date:'2026-12-24',verified_at:'2026-12-23T15:00:00+09:00',intro:'기업용 생성형 AI 솔루션을 공급하는 기업이다.',offer_price:8000,source_url:'https://kind.krx.co.kr/external/listing.htm'};
 const ipos={ok:true,version:1,items:[row,row,{...row,ticker:'123456',status:'cancelled'},{...row,ticker:'123457',source_url:'https://example.com/unverified'}]};
 const date=Date.parse('2026-12-24T07:10:00+09:00');
 const env={DATA_R2:{get:async key=>{
   const data=key==='news/stocks/kr/IPO_CALENDAR.json'?ipos:
     key==='news/stocks/us/ECONCAL.json'?{ok:true,items:[{id:'old',time:'2026-12-24T22:30:00+09:00',title:'기존 미국 지표',importance:3}]}:
     key==='news/stocks/us/MACROFEED.json'?{ok:true,items:[{id:'0123456789abcdef',title:'기존 뉴스',category:'국제',source:'연준',url:'https://www.federalreserve.gov/x',published_at:'2026-12-24T07:00:00+09:00'}]}:null;
   return data?{size:1500,json:async()=>data}:null;
 }}};
 const oldNow=Date.now;Date.now=()=>date;
 try{
   const events=(await(await calendar({env})).json()).items;
   assert.equal(events.length,2);assert.equal(events[0].kind,'kr_ipo');assert.equal(events[0].title,'제논 신규 상장');assert.equal(events[0].time,'2026-12-24T00:00:00.000Z');assert.equal(events[1].title,'기존 미국 지표');
   assert.deepEqual(await readKrIpoNews(env,date-1),[]);
   const news=(await(await macro({env})).json()).items;
   const ipo=news.filter(x=>x.article_format==='kr_ipo');
   assert.equal(ipo.length,1);assert.equal(ipo[0].category,'일정');assert.equal(ipo[0].stock_name,'제논');
   assert.match(ipo[0].body,/제논은 오늘 오전 9시 코스닥에 신규 상장할 예정이며 공모가는 8,000원이다\.\n\n제논은 기업용 생성형 AI 솔루션을 공급하는 기업이다\./);
   assert.doesNotMatch(ipo[0].body,/0158J0|IPO/);assert.equal(ipo[0].keyword,'신규 상장 예정');assert.equal(ipo[0].published_at,'2026-12-23T22:10:00.000Z');
   assert.ok(news.some(x=>x.title==='기존 뉴스'));assert.equal((await readKrIpoNews(env,date+3600000))[0].id,ipo[0].id);
   assert.deepEqual(await readKrIpoNews(env,Date.parse('2026-12-25T00:01:00+09:00')),[]);
   assert.deepEqual(await readKrIpoNews(env,date+86400000),[]);
 } finally{Date.now=oldNow;}
});

test('GoLong close bulletin projects one top theme with a sourced cause caption and preserves existing feed',async()=>{
 const {onRequestGet:macro}=await import('../functions/news/macro/us.js');
 const {readUsThemeClose}=await import('../functions/_lib/us-theme-close.js');
 const at='2026-12-22T16:35:00-05:00',now=Date.parse(at);
 const row={status:'confirmed',session_date:'2026-12-22',published_at:at,source_url:'https://golong.si/market/2026-12-22/',themes:[
 {name:'희토류',change_pct:6.78,cause_keyword:'공급망 재편 기대감에',reason:'미중 무역 갈등에 따른 희토류 공급망 재편 기대감이 상승 재료가 됐다.',evidence:[{title:'테스트 출처',url:'https://example.com/news'}],members:[
 {name:'MP머티리얼즈',change_pct:13.95,source_url:'https://golong.si/market/2026-12-22/'},
 {name:'USA레어어스',change_pct:7.31,source_url:'https://golong.si/market/2026-12-22/'}]}]};
 const data={ok:true,version:1,items:[row,row,{...row,session_date:'2026-12-21'},{...row,source_url:'https://example.com/market'},{...row,themes:[...row.themes,{name:'셰일오일',change_pct:1.96}]}]};
 const env={DATA_R2:{get:async key=>{
  const v=key==='news/stocks/us/GOLONG_THEME_CLOSE.json'?data:key.endsWith('/MACROFEED.json')?{ok:true,items:[{id:'0123456789abcdef',title:'기존 기사',source:'연준',category:'연준',url:'https://federalreserve.gov/foo',published_at:at}]}:null;
  return v?{size:1200,json:async()=>v}:null;
 }}};
 const before=Date.now;Date.now=()=>now;
 try{
  const article=(await readUsThemeClose(env,now))[0];
  assert.deepEqual(article.related_themes,['희토류']);
  assert.equal(article.keyword,'희토류 테마 공급망 재편 기대감에 강세');
  assert.equal(article.theme_movement,'up');
  assert.match(article.body,/희토류 테마가 6.78% 상승하며 테마 상승률 1위를 기록했다/);
  assert.match(article.body,/MP머티리얼즈와 USA레어어스는 각각 13.95%, 7.31% 상승했다/);
  assert.doesNotMatch(article.body,/셰일오일|골롱의 테마 구성종목|중앙값|출처/);
  assert.equal(article.source_articles.length,2);
  assert.deepEqual(await readUsThemeClose(env,now-1),[]);
  assert.deepEqual(await readUsThemeClose(env,now+86400000),[]);
  const rows=(await(await macro({env})).json()).items;
  assert.equal(rows.filter(v=>v.article_format==='us_theme_close').length,1);
  assert.equal(rows.find(v=>v.article_format==='us_theme_close').category,'테마');
  assert.ok(rows.some(v=>v.title==='기존 기사'));
  // A valid but unsupported reason/cause must never become a causal headline.
  data.items=[{...row,themes:[{...row.themes[0],evidence:[]}]}];
  const noEvidence=(await readUsThemeClose(env,now))[0];
  assert.equal(noEvidence.keyword,'희토류 테마 강세');
  assert.equal(noEvidence.theme_movement,undefined);
  assert.doesNotMatch(noEvidence.body,/공급망 재편/);
  data.items=[{...row,themes:[{...row.themes[0],change_pct:-1}]}];
  assert.equal((await readUsThemeClose(env,now))[0].keyword,'희토류 테마 등락률 1위');
 } finally {Date.now=before;}
});

test('Reuters market articles omit unrelated stock codes; corporate news keeps stock codes and content', async () => {
  const {onRequestGet: macro} = await import('../functions/news/macro/us.js');
  const now=new Date().toISOString();
  const content='비트코인 시장에 대한 구체적인 기사. '.repeat(110);
  const row={id:'4444444444444444',source:'개미지티피',provider:'Reuters',main_category:'시장',category:'가상자산',article_format:'ai_body',title:'비트코인 시장',body:content,summary:content,keyword:'비트코인 반등',issues:['비트코인 반등'],markets:['비트코인'],tickers:['NVDA','COIN','BDAI'],published_at:now,ai_analyzed_at:now,source_published_at:new Date(Date.now()-26*3600000).toISOString(),url:'https://kr.tradingview.com/news/reuters.com,2026:newsml_ABC:0/'};
  const env={DATA_R2:{get:async key=> key==='news/stocks/us/MACROFEED.json'?{json:async()=>({ok:true,items:[]})}:key==='news/stocks/us/REUTERSWEEKEND.json'?{json:async()=>({ok:true,publication_enabled:true,provider:'Reuters',items:[row,{...row,id:'5555555555555555',body:''},{...row,id:'6666666666666666',main_category:'종목',category:'제품',title:'엔비디아 제품 발표',tickers:['NVDA'],markets:[]},{...row,id:'7777777777777777',title:'국제시장 기사',category:'국제',keyword:'',issues:[],markets:[]},{...row,id:'8888888888888888',main_category:'종목',title:'키워드 없는 종목',category:'제품',keyword:''}]})}:null}};
  const data=await (await macro({env})).json();
  assert.equal(data.items.length,3);
  const noKeyword=data.items.find(x=>x.title==='국제시장 기사');assert.ok(noKeyword);assert.equal(noKeyword.keyword,'');assert.deepEqual(noKeyword.issues,[]);assert.equal(noKeyword.body,content.trim());
  const market=data.items.find(x=>x.main_category==='시장'&&x.category==='가상자산');
  const stock=data.items.find(x=>x.main_category==='종목');
  assert.equal(market.category,'가상자산');
  assert.equal(market.source_published_at,row.source_published_at);
  assert.equal(market.body,content.trim());
  assert.deepEqual(market.markets,['비트코인']);
  assert.deepEqual(market.tickers,[]);
  assert.deepEqual(stock.tickers,['NVDA']);
});

test('Quartr earnings calls are separate stock articles and start notices in the schedule', async () => {
  const {onRequestGet:macro}=await import('../functions/news/macro/us.js');
  const {onRequestGet:calendar}=await import('../functions/news/calendar/us.js');
  const now=new Date().toISOString();
  const article={id:'4abc456789abcdef',source:'개미지티피',provider:'Quartr',main_category:'종목',category:'어닝콜',
    article_format:'ai_body',title:'마이크론 전망',body:'마이크론 경영진은 수요가 증가할 것으로 전망했다.',summary:'마이크론 경영진은 수요가 증가할 것으로 전망했다.',
    keyword:'메모리 수요 증가',issues:['메모리 수요 증가'],tickers:['MU'],markets:[],published_at:now,source_published_at:now,ai_analyzed_at:now,
    url:'https://www.tradingview.com/news/example/'};
  const events=[{id:'call:1',kind:'earnings_call',ticker:'MU',title:'마이크론 어닝콜 시작 알림',time:now,detail:'TradingView 시작 알림 게시 시각'}];
  const env={DATA_R2:{get:async key=>{
    if(key==='news/stocks/us/EARNINGSCALLS.json')return {json:async()=>({ok:true,provider:'Quartr',publication_enabled:true,items:[article],events})};
    if(key==='news/stocks/us/MACROFEED.json'||key==='news/stocks/us/ECONCAL.json')return {json:async()=>({ok:true,items:[]})};
    return null;
  }}};
  const result=await(await macro({env})).json();
  const row=result.items.find(x=>x.provider==='Quartr');
  assert.equal(row.category,'어닝콜');
  assert.equal(row.main_category,'종목');
  assert.equal(row.body,article.body);
  assert.deepEqual(row.tickers,['MU']);
  const schedule=await(await calendar({env})).json();
  assert.ok(schedule.items.some(x=>x.kind==='earnings_call'&&x.title==='마이크론 어닝콜 시작 알림'&&x.time===now));
});

test('own market impact is appended only to eligible completed articles, not schedules or wire', async () => {
  const { onRequestGet: macro } = await import('../functions/news/macro/us.js');
  const now = new Date().toISOString(), impact = '예상보다 높은 원유재고는 유가에 하락 압력을 줄 수 있다.';
  const base = {source:'개미지티피',published_at:now,summary:'',tickers:[],markets:['WTI 유가'],issues:['EIA 원유재고 예상 상회'],keyword:'EIA 원유재고 예상 상회',market_impact:impact};
  const input = [
    {...base,id:'0654321000000001',category:'지표',title:'미국 EIA 원유재고는 496만으로 예상보다 높았다.'},
    {...base,id:'0654321000000002',category:'일정',title:'미국 EIA 원유재고 발표 예정이다.'},
    {...base,id:'0654321000000003',category:'실적',title:'마이크론은 EPS 예상치를 상회했다.',market_impact:'실적 기대를 뒷받침할 수 있다.',tickers:['MU'],markets:[],keyword:'실적 서프라이즈',issues:['EPS 예상치 상회']},
    {...base,id:'0654321000000004',category:'지표',title:'미국 신규 실업수당은 예상과 같았다.',market_impact:''},
  ];
  const env={DATA_R2:{get:async key=>({json:async()=>({ok:true,items:key.endsWith('/OWNNEWS.json')?input:[]})})}};
  const result=await(await macro({env})).json();
  function row(i){return result.items.find(x=>x.id==='macro:'+ input[i].id);}
  assert.equal(row(0).title,input[0].title+' '+impact);
  assert.equal(row(0).keyword,input[0].keyword);
  assert.equal(row(1).title,input[1].title);
  assert.equal(row(2).title,input[2].title+' '+input[2].market_impact);
  assert.equal(row(3).title,input[3].title);
});
