// Cloudflare Pages: US macro headlines (Fed, White House, BEA) translated to Korean,
// written to R2 by the DigitalOcean job backend/us_macro_news.py. Read-only.
const OBJECT_KEY = 'news/stocks/us/MACROFEED.json';
// 개미지티피 own news (경제지표 발표 ...), written by backend/us_econ_calendar.py. No source link.
const OWN_KEY = 'news/stocks/us/OWNNEWS.json';
const OWN_SOURCE = '개미지티피';
// TradingView category-title feed is intentionally excluded. Official-source and own news remain.
// 소분류 names written by backend/news_rules.py (and the older long names, mapped in the widget).
const CATEGORIES = new Set(['연준·금리', '정책·규제', '경제지표', '실적', '투자의견', '계약', '제품', '재무', '인수합병',
  '법률', '수급', '지수', '지표', '일정', '연준', '정책', '국제', '채권', '원자재', 'ETF', '종목', '시장', '속보']);
const list = (value, max, size) => (Array.isArray(value) ? value : [])
  .filter(v => typeof v === 'string' && v.trim()).map(v => v.trim().slice(0, size)).slice(0, max);
const text = (value, max) => (typeof value === 'string' ? value.trim().slice(0, max) : '');
const CACHE = { 'Cache-Control': 'public, max-age=15, s-maxage=15' };

function wireFactIssue(rawTitle) {
  const title = String(rawTitle || '').trim().replace(/\s+/g, ' ');
  if (!title || title.length >= 300) return '';
  const names = {nvidia:'엔비디아',apple:'애플',microsoft:'마이크로소프트',amazon:'아마존',meta:'메타',tesla:'테슬라',oracle:'오라클',tsmc:'TSMC',citigroup:'씨티그룹',asml:'ASML',google:'구글',broadcom:'브로드컴',amd:'AMD',qualcomm:'퀄컴',intel:'인텔'};
  const name = s => names[String(s).toLowerCase()] || '';
  const n = s => Number(String(s).replace(/,/g, ''));
  const format = x => x.toLocaleString('en-US', {maximumFractionDigits: 3});
  const company = '(Nvidia|Apple|Microsoft|Amazon|Meta|Tesla|Oracle|TSMC|Citigroup|ASML|Google|Broadcom|AMD|Qualcomm|Intel)';
  // Require a complete event pattern. Never fall back to a word/hashtag match.
  const rules = [
    [/^US (Average Earnings YoY|Average Earnings MoM|Average Workweek Hrs|Labor Force Participation|Private Payrolls|Government Payrolls|Manufacturing Payrolls|Initial Jobless Claims|Continuing Jobless Claims|CPI(?: YoY| MoM)?|Core CPI(?: YoY| MoM)?|PPI(?: YoY| MoM)?|Core PCE Price Index(?: YoY| MoM)?|Retail Sales(?: MoM)?|ISM Services PMI|ISM Manufacturing PMI|Unemployment Rate) Actual (-?[\d.,]+)(%|k)? \(Forecast (-?[\d.,]+|-)(%|k)?, Previous (-?[\d.,]+)(%|k)?(?:\s*,[^)]*)?\)\.?$/i, m => {
      const labels = {'average earnings yoy':'평균임금 전년비','average earnings mom':'평균임금 전월비','average workweek hrs':'주당 평균 근로시간','labor force participation':'경제활동참가율','private payrolls':'민간고용','government payrolls':'정부고용','manufacturing payrolls':'제조업 고용','initial jobless claims':'신규 실업수당 청구','continuing jobless claims':'계속 실업수당 청구','cpi':'CPI','cpi yoy':'CPI 전년비','cpi mom':'CPI 전월비','core cpi':'근원 CPI','core cpi yoy':'근원 CPI 전년비','core cpi mom':'근원 CPI 전월비','ppi':'PPI','ppi yoy':'PPI 전년비','ppi mom':'PPI 전월비','core pce price index':'근원 PCE 물가','core pce price index yoy':'근원 PCE 물가 전년비','core pce price index mom':'근원 PCE 물가 전월비','retail sales':'소매판매','retail sales mom':'소매판매 전월비','ism services pmi':'ISM 서비스업 PMI','ism manufacturing pmi':'ISM 제조업 PMI','unemployment rate':'실업률'};
      const label=labels[m[1].toLowerCase()], unit=(m[3]||'').toLowerCase();
      const v=n(m[2]), forecast=m[4]!=='-', base=n(forecast?m[4]:m[6]), baseUnit=(forecast?m[5]:m[7])||'';
      if (!label || !Number.isFinite(v) || !Number.isFinite(base) || unit!==baseUnit.toLowerCase()) return '';
      if (!forecast && /\b(?:Revised|Revision)\b/i.test(m[0])) return '';
      const value=unit==='k'?format(v*1000)+(m[1].toLowerCase().includes('claims')?'건':'명'):format(v)+(unit||(/workweek/i.test(m[1])?'시간':''));
      const cmp=v>base?'상회':v<base?'하회':'일치';
      return '미 '+label+' '+value+' '+(forecast?'예상치 '+cmp:'이전치 '+cmp);
    }],
    [new RegExp('^'+company+' says its confirmed (Arizona) investment remains \\$([\\d.]+) billion\\.?
  const title = text(raw?.title, 500);
  const url = text(raw?.url, 500);
  const published = text(raw?.published_at, 40);
  const own = raw?.source === OWN_SOURCE;
  const wire = raw?.source === 'FinancialJuice';
  const factIssue = wire ? wireFactIssue(raw.title_en) : '';
  if (!title || (!own && !/^https:\/\//.test(url)) || Number.isNaN(Date.parse(published))) return null;
  if (!/^[a-f0-9]{16}$/.test(String(raw.id || ''))) return null;
  return {
    id: 'macro:' + raw.id, title, title_en: text(raw.title_en, 300), summary: text(raw.summary, 900),
    url: own ? '' : url, published_at: published,
    source: text(raw.source, 20) || '미국 정부',
    category: CATEGORIES.has(raw.category) ? raw.category : '정책·규제',
    // 관련 종목 / 이슈 / 시장 labelled on the server (backend/news_rules.py).
    tickers: list(raw.tickers, 5, 12), issues: wire ? (factIssue ? [factIssue] : []) : list(raw.issues, 5, 40), markets: list(raw.markets, 5, 20),
    keyword: wire ? factIssue : text(raw.keyword, 20)
  };
}

async function readItems(env, key) {
  const object = await env.DATA_R2.get(key);
  if (!object) return { items: [], generated_at: null };
  const data = await object.json();
  if (data?.ok !== true || !Array.isArray(data.items)) throw new Error('invalid');
  return { items: data.items, generated_at: text(data.generated_at, 40) || null };
}

export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  let macro;
  try {
    macro = await readItems(env, OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  // Our own news is optional: a missing or broken object never hides the macro headlines.
  let own = { items: [] };
  try { own = await readItems(env, OWN_KEY); } catch (_) {}
  const items = [...macro.items, ...own.items].map(cleanItem).filter(Boolean)
    .sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at)).slice(0, 500);
  return Response.json({ ok: true, generated_at: macro.generated_at, items }, { headers: CACHE });
}
,'i'), m=>name(m[1])+', 애리조나 투자 '+format(n(m[3])*10)+'억달러 유지 확인'],
    [/^([\w.-]+) enters AWS private pricing addendum with Amazon Web Services: SEC filing\.?$/i,m=>m[1]+'·AWS 가격 약정 체결 공시'],
    [new RegExp('^'+company+' board probes CEO ([\\w.-]+) over conflict of interest\\.?
  const title = text(raw?.title, 500);
  const url = text(raw?.url, 500);
  const published = text(raw?.published_at, 40);
  const own = raw?.source === OWN_SOURCE;
  if (!title || (!own && !/^https:\/\//.test(url)) || Number.isNaN(Date.parse(published))) return null;
  if (!/^[a-f0-9]{16}$/.test(String(raw.id || ''))) return null;
  return {
    id: 'macro:' + raw.id, title, title_en: text(raw.title_en, 300), summary: text(raw.summary, 900),
    url: own ? '' : url, published_at: published,
    source: text(raw.source, 20) || '미국 정부',
    category: CATEGORIES.has(raw.category) ? raw.category : '정책·규제',
    // 관련 종목 / 이슈 / 시장 labelled on the server (backend/news_rules.py).
    tickers: list(raw.tickers, 5, 12), issues: list(raw.issues, 5, 40), markets: list(raw.markets, 5, 20),
    keyword: text(raw.keyword, 20)
  };
}

async function readItems(env, key) {
  const object = await env.DATA_R2.get(key);
  if (!object) return { items: [], generated_at: null };
  const data = await object.json();
  if (data?.ok !== true || !Array.isArray(data.items)) throw new Error('invalid');
  return { items: data.items, generated_at: text(data.generated_at, 40) || null };
}

export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  let macro;
  try {
    macro = await readItems(env, OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  // Our own news is optional: a missing or broken object never hides the macro headlines.
  let own = { items: [] };
  try { own = await readItems(env, OWN_KEY); } catch (_) {}
  const items = [...macro.items, ...own.items].map(cleanItem).filter(Boolean)
    .sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at)).slice(0, 500);
  return Response.json({ ok: true, generated_at: macro.generated_at, items }, { headers: CACHE });
}
,'i'),m=>name(m[1])+' 이사회, CEO 이해충돌 조사'],
    [new RegExp('^'+company+' delays 10-Q filing, cites material weaknesses in internal control over financial reporting\\.?
  const title = text(raw?.title, 500);
  const url = text(raw?.url, 500);
  const published = text(raw?.published_at, 40);
  const own = raw?.source === OWN_SOURCE;
  if (!title || (!own && !/^https:\/\//.test(url)) || Number.isNaN(Date.parse(published))) return null;
  if (!/^[a-f0-9]{16}$/.test(String(raw.id || ''))) return null;
  return {
    id: 'macro:' + raw.id, title, title_en: text(raw.title_en, 300), summary: text(raw.summary, 900),
    url: own ? '' : url, published_at: published,
    source: text(raw.source, 20) || '미국 정부',
    category: CATEGORIES.has(raw.category) ? raw.category : '정책·규제',
    // 관련 종목 / 이슈 / 시장 labelled on the server (backend/news_rules.py).
    tickers: list(raw.tickers, 5, 12), issues: list(raw.issues, 5, 40), markets: list(raw.markets, 5, 20),
    keyword: text(raw.keyword, 20)
  };
}

async function readItems(env, key) {
  const object = await env.DATA_R2.get(key);
  if (!object) return { items: [], generated_at: null };
  const data = await object.json();
  if (data?.ok !== true || !Array.isArray(data.items)) throw new Error('invalid');
  return { items: data.items, generated_at: text(data.generated_at, 40) || null };
}

export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  let macro;
  try {
    macro = await readItems(env, OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  // Our own news is optional: a missing or broken object never hides the macro headlines.
  let own = { items: [] };
  try { own = await readItems(env, OWN_KEY); } catch (_) {}
  const items = [...macro.items, ...own.items].map(cleanItem).filter(Boolean)
    .sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at)).slice(0, 500);
  return Response.json({ ok: true, generated_at: macro.generated_at, items }, { headers: CACHE });
}
,'i'),m=>name(m[1])+' 분기보고서 제출 연기·내부통제 취약'],
    [new RegExp('^'+company+"(?: Corporation)?: Material weaknesses did not result in a misstatement of "+company+"'s previously issued historical consolidated financial statements\\.?$",'i'),m=>name(m[1])===name(m[2])?name(m[1])+', 기존 재무제표 오류 없었다고 발표':''],
    [new RegExp('^'+company+': Material weaknesses could result in material misstatement to co\\x27s financial statements not prevented/detected on timely basis\\.?
  const title = text(raw?.title, 500);
  const url = text(raw?.url, 500);
  const published = text(raw?.published_at, 40);
  const own = raw?.source === OWN_SOURCE;
  if (!title || (!own && !/^https:\/\//.test(url)) || Number.isNaN(Date.parse(published))) return null;
  if (!/^[a-f0-9]{16}$/.test(String(raw.id || ''))) return null;
  return {
    id: 'macro:' + raw.id, title, title_en: text(raw.title_en, 300), summary: text(raw.summary, 900),
    url: own ? '' : url, published_at: published,
    source: text(raw.source, 20) || '미국 정부',
    category: CATEGORIES.has(raw.category) ? raw.category : '정책·규제',
    // 관련 종목 / 이슈 / 시장 labelled on the server (backend/news_rules.py).
    tickers: list(raw.tickers, 5, 12), issues: list(raw.issues, 5, 40), markets: list(raw.markets, 5, 20),
    keyword: text(raw.keyword, 20)
  };
}

async function readItems(env, key) {
  const object = await env.DATA_R2.get(key);
  if (!object) return { items: [], generated_at: null };
  const data = await object.json();
  if (data?.ok !== true || !Array.isArray(data.items)) throw new Error('invalid');
  return { items: data.items, generated_at: text(data.generated_at, 40) || null };
}

export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  let macro;
  try {
    macro = await readItems(env, OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  // Our own news is optional: a missing or broken object never hides the macro headlines.
  let own = { items: [] };
  try { own = await readItems(env, OWN_KEY); } catch (_) {}
  const items = [...macro.items, ...own.items].map(cleanItem).filter(Boolean)
    .sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at)).slice(0, 500);
  return Response.json({ ok: true, generated_at: macro.generated_at, items }, { headers: CACHE });
}
,'i'),m=>name(m[1])+', 재무제표 오류 발생 위험 경고'],
    [new RegExp('^'+company+' reviews Taiwan shipments for export rule compliance\\.?
  const title = text(raw?.title, 500);
  const url = text(raw?.url, 500);
  const published = text(raw?.published_at, 40);
  const own = raw?.source === OWN_SOURCE;
  if (!title || (!own && !/^https:\/\//.test(url)) || Number.isNaN(Date.parse(published))) return null;
  if (!/^[a-f0-9]{16}$/.test(String(raw.id || ''))) return null;
  return {
    id: 'macro:' + raw.id, title, title_en: text(raw.title_en, 300), summary: text(raw.summary, 900),
    url: own ? '' : url, published_at: published,
    source: text(raw.source, 20) || '미국 정부',
    category: CATEGORIES.has(raw.category) ? raw.category : '정책·규제',
    // 관련 종목 / 이슈 / 시장 labelled on the server (backend/news_rules.py).
    tickers: list(raw.tickers, 5, 12), issues: list(raw.issues, 5, 40), markets: list(raw.markets, 5, 20),
    keyword: text(raw.keyword, 20)
  };
}

async function readItems(env, key) {
  const object = await env.DATA_R2.get(key);
  if (!object) return { items: [], generated_at: null };
  const data = await object.json();
  if (data?.ok !== true || !Array.isArray(data.items)) throw new Error('invalid');
  return { items: data.items, generated_at: text(data.generated_at, 40) || null };
}

export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  let macro;
  try {
    macro = await readItems(env, OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  // Our own news is optional: a missing or broken object never hides the macro headlines.
  let own = { items: [] };
  try { own = await readItems(env, OWN_KEY); } catch (_) {}
  const items = [...macro.items, ...own.items].map(cleanItem).filter(Boolean)
    .sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at)).slice(0, 500);
  return Response.json({ ok: true, generated_at: macro.generated_at, items }, { headers: CACHE });
}
,'i'),m=>name(m[1])+' 대만 출하 수출규정 준수 검토'],
    [new RegExp('^'+company+': Re-evaluating and reviewing its disclosures following recent hearings before US congressional committees\\.?
  const title = text(raw?.title, 500);
  const url = text(raw?.url, 500);
  const published = text(raw?.published_at, 40);
  const own = raw?.source === OWN_SOURCE;
  if (!title || (!own && !/^https:\/\//.test(url)) || Number.isNaN(Date.parse(published))) return null;
  if (!/^[a-f0-9]{16}$/.test(String(raw.id || ''))) return null;
  return {
    id: 'macro:' + raw.id, title, title_en: text(raw.title_en, 300), summary: text(raw.summary, 900),
    url: own ? '' : url, published_at: published,
    source: text(raw.source, 20) || '미국 정부',
    category: CATEGORIES.has(raw.category) ? raw.category : '정책·규제',
    // 관련 종목 / 이슈 / 시장 labelled on the server (backend/news_rules.py).
    tickers: list(raw.tickers, 5, 12), issues: list(raw.issues, 5, 40), markets: list(raw.markets, 5, 20),
    keyword: text(raw.keyword, 20)
  };
}

async function readItems(env, key) {
  const object = await env.DATA_R2.get(key);
  if (!object) return { items: [], generated_at: null };
  const data = await object.json();
  if (data?.ok !== true || !Array.isArray(data.items)) throw new Error('invalid');
  return { items: data.items, generated_at: text(data.generated_at, 40) || null };
}

export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  let macro;
  try {
    macro = await readItems(env, OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  // Our own news is optional: a missing or broken object never hides the macro headlines.
  let own = { items: [] };
  try { own = await readItems(env, OWN_KEY); } catch (_) {}
  const items = [...macro.items, ...own.items].map(cleanItem).filter(Boolean)
    .sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at)).slice(0, 500);
  return Response.json({ ok: true, generated_at: macro.generated_at, items }, { headers: CACHE });
}
,'i'),m=>name(m[1])+', 미 의회 청문회 후 공시 재검토'],
    [/^Nvidia's Huang to testify before US House Intel panel on December (\d+): statement\.?$/i,m=>'엔비디아 황 CEO 12월 '+m[1]+'일 미 하원 증언 예정'],
    [/^US lawmakers publish transcript of Nvidia CEO Jensen Huang's closed-door testimony from December (\d+)\.?$/i,m=>'미 의회, 엔비디아 CEO 비공개 증언록 공개'],
    [new RegExp('^'+company+': Former exec (\\w+) part of board investigation\\.?
  const title = text(raw?.title, 500);
  const url = text(raw?.url, 500);
  const published = text(raw?.published_at, 40);
  const own = raw?.source === OWN_SOURCE;
  if (!title || (!own && !/^https:\/\//.test(url)) || Number.isNaN(Date.parse(published))) return null;
  if (!/^[a-f0-9]{16}$/.test(String(raw.id || ''))) return null;
  return {
    id: 'macro:' + raw.id, title, title_en: text(raw.title_en, 300), summary: text(raw.summary, 900),
    url: own ? '' : url, published_at: published,
    source: text(raw.source, 20) || '미국 정부',
    category: CATEGORIES.has(raw.category) ? raw.category : '정책·규제',
    // 관련 종목 / 이슈 / 시장 labelled on the server (backend/news_rules.py).
    tickers: list(raw.tickers, 5, 12), issues: list(raw.issues, 5, 40), markets: list(raw.markets, 5, 20),
    keyword: text(raw.keyword, 20)
  };
}

async function readItems(env, key) {
  const object = await env.DATA_R2.get(key);
  if (!object) return { items: [], generated_at: null };
  const data = await object.json();
  if (data?.ok !== true || !Array.isArray(data.items)) throw new Error('invalid');
  return { items: data.items, generated_at: text(data.generated_at, 40) || null };
}

export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  let macro;
  try {
    macro = await readItems(env, OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  // Our own news is optional: a missing or broken object never hides the macro headlines.
  let own = { items: [] };
  try { own = await readItems(env, OWN_KEY); } catch (_) {}
  const items = [...macro.items, ...own.items].map(cleanItem).filter(Boolean)
    .sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at)).slice(0, 500);
  return Response.json({ ok: true, generated_at: macro.generated_at, items }, { headers: CACHE });
}
,'i'),m=>name(m[1])+', 전 임원 '+(m[2]==='Puri'?'푸리':m[2])+' 이사회 조사 대상 발표'],
    [/^Nvidia: probe includes violations of company policies by .+? linked to relationship with ex-sales leader at Super Micro Computer\.?$/i,m=>'엔비디아, 슈퍼마이크로 전 임원 관련 사규 위반 조사'],
    [/^Exxon Mobil executives inspected key heavy oil project in Venezuela in which China's CNPC has a stake - sources\.?$/i,m=>'엑손모빌 임원 베네수엘라 중질유 사업 시찰 보도'],
    [new RegExp('^Yield on '+company+"'s (\\d{4}) maturity dollar bond rises to record high of ([\\d.]+)% - Tradeweb\\.?$",'i'),m=>name(m[1])+' '+m[2]+'년 만기 달러채 금리 '+m[3]+'% 최고치'],
    [new RegExp('^'+company+"'s (\\d+)-year credit default swaps widen to new peak, up ([\\d.]+) bps at ([\\d.]+) - Markit Data\\.?$",'i'),m=>name(m[1])+' '+m[2]+'년 CDS '+m[4]+'bp 최고치'],
    [new RegExp('^'+company+' declares quarterly cash dividend of \\$([\\d.]+) a share payable .+
  const title = text(raw?.title, 500);
  const url = text(raw?.url, 500);
  const published = text(raw?.published_at, 40);
  const own = raw?.source === OWN_SOURCE;
  if (!title || (!own && !/^https:\/\//.test(url)) || Number.isNaN(Date.parse(published))) return null;
  if (!/^[a-f0-9]{16}$/.test(String(raw.id || ''))) return null;
  return {
    id: 'macro:' + raw.id, title, title_en: text(raw.title_en, 300), summary: text(raw.summary, 900),
    url: own ? '' : url, published_at: published,
    source: text(raw.source, 20) || '미국 정부',
    category: CATEGORIES.has(raw.category) ? raw.category : '정책·규제',
    // 관련 종목 / 이슈 / 시장 labelled on the server (backend/news_rules.py).
    tickers: list(raw.tickers, 5, 12), issues: list(raw.issues, 5, 40), markets: list(raw.markets, 5, 20),
    keyword: text(raw.keyword, 20)
  };
}

async function readItems(env, key) {
  const object = await env.DATA_R2.get(key);
  if (!object) return { items: [], generated_at: null };
  const data = await object.json();
  if (data?.ok !== true || !Array.isArray(data.items)) throw new Error('invalid');
  return { items: data.items, generated_at: text(data.generated_at, 40) || null };
}

export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  let macro;
  try {
    macro = await readItems(env, OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  // Our own news is optional: a missing or broken object never hides the macro headlines.
  let own = { items: [] };
  try { own = await readItems(env, OWN_KEY); } catch (_) {}
  const items = [...macro.items, ...own.items].map(cleanItem).filter(Boolean)
    .sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at)).slice(0, 500);
  return Response.json({ ok: true, generated_at: macro.generated_at, items }, { headers: CACHE });
}
,'i'),m=>name(m[1])+' 분기 현금배당 주당 '+m[2]+'달러 발표'],
    [/^Tesla shareholders vote in favor of stock awards for Musk as part of (\d{4}) executive compensation plan\.?$/i,m=>'테슬라 주주, 머스크 '+m[1]+'년 주식보상안 찬성'],
    [new RegExp('^'+company+' offering one-time stock awards to some employees after market slump\\.?
  const title = text(raw?.title, 500);
  const url = text(raw?.url, 500);
  const published = text(raw?.published_at, 40);
  const own = raw?.source === OWN_SOURCE;
  if (!title || (!own && !/^https:\/\//.test(url)) || Number.isNaN(Date.parse(published))) return null;
  if (!/^[a-f0-9]{16}$/.test(String(raw.id || ''))) return null;
  return {
    id: 'macro:' + raw.id, title, title_en: text(raw.title_en, 300), summary: text(raw.summary, 900),
    url: own ? '' : url, published_at: published,
    source: text(raw.source, 20) || '미국 정부',
    category: CATEGORIES.has(raw.category) ? raw.category : '정책·규제',
    // 관련 종목 / 이슈 / 시장 labelled on the server (backend/news_rules.py).
    tickers: list(raw.tickers, 5, 12), issues: list(raw.issues, 5, 40), markets: list(raw.markets, 5, 20),
    keyword: text(raw.keyword, 20)
  };
}

async function readItems(env, key) {
  const object = await env.DATA_R2.get(key);
  if (!object) return { items: [], generated_at: null };
  const data = await object.json();
  if (data?.ok !== true || !Array.isArray(data.items)) throw new Error('invalid');
  return { items: data.items, generated_at: text(data.generated_at, 40) || null };
}

export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  let macro;
  try {
    macro = await readItems(env, OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  // Our own news is optional: a missing or broken object never hides the macro headlines.
  let own = { items: [] };
  try { own = await readItems(env, OWN_KEY); } catch (_) {}
  const items = [...macro.items, ...own.items].map(cleanItem).filter(Boolean)
    .sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at)).slice(0, 500);
  return Response.json({ ok: true, generated_at: macro.generated_at, items }, { headers: CACHE });
}
,'i'),m=>name(m[1])+' 일부 직원에 일회성 주식보상 제공'],
    [new RegExp('^'+company+": Company created 'fleet intelligence' technology to verify identity and location of chips\\.?$",'i'),m=>name(m[1])+' 칩 식별·위치 확인 기술 개발 발표'],
    [new RegExp('^'+company+': Established global intelligence organization monitoring global supply chain\\.?
  const title = text(raw?.title, 500);
  const url = text(raw?.url, 500);
  const published = text(raw?.published_at, 40);
  const own = raw?.source === OWN_SOURCE;
  if (!title || (!own && !/^https:\/\//.test(url)) || Number.isNaN(Date.parse(published))) return null;
  if (!/^[a-f0-9]{16}$/.test(String(raw.id || ''))) return null;
  return {
    id: 'macro:' + raw.id, title, title_en: text(raw.title_en, 300), summary: text(raw.summary, 900),
    url: own ? '' : url, published_at: published,
    source: text(raw.source, 20) || '미국 정부',
    category: CATEGORIES.has(raw.category) ? raw.category : '정책·규제',
    // 관련 종목 / 이슈 / 시장 labelled on the server (backend/news_rules.py).
    tickers: list(raw.tickers, 5, 12), issues: list(raw.issues, 5, 40), markets: list(raw.markets, 5, 20),
    keyword: text(raw.keyword, 20)
  };
}

async function readItems(env, key) {
  const object = await env.DATA_R2.get(key);
  if (!object) return { items: [], generated_at: null };
  const data = await object.json();
  if (data?.ok !== true || !Array.isArray(data.items)) throw new Error('invalid');
  return { items: data.items, generated_at: text(data.generated_at, 40) || null };
}

export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  let macro;
  try {
    macro = await readItems(env, OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  // Our own news is optional: a missing or broken object never hides the macro headlines.
  let own = { items: [] };
  try { own = await readItems(env, OWN_KEY); } catch (_) {}
  const items = [...macro.items, ...own.items].map(cleanItem).filter(Boolean)
    .sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at)).slice(0, 500);
  return Response.json({ ok: true, generated_at: macro.generated_at, items }, { headers: CACHE });
}
,'i'),m=>name(m[1])+' 글로벌 공급망 감시 조직 신설 발표'],
    [/^YouTube TV raises base plan to \$([\d.]+)\/mo from \$([\d.]+) - TechCrunch\.?$/i,m=>n(m[1])>n(m[2])?'유튜브 TV 월요금 '+m[2]+'→'+m[1]+'달러 인상 보도':''],
    [new RegExp('^(Morgan Stanley|Deutsche Bank|Goldman Sachs|JPMorgan|Barclays|UBS|Citigroup) (cuts|raises) '+company+' target price to ([$€])([\\d.,]+) from \\4([\\d.,]+)\\.?
  const title = text(raw?.title, 500);
  const url = text(raw?.url, 500);
  const published = text(raw?.published_at, 40);
  const own = raw?.source === OWN_SOURCE;
  if (!title || (!own && !/^https:\/\//.test(url)) || Number.isNaN(Date.parse(published))) return null;
  if (!/^[a-f0-9]{16}$/.test(String(raw.id || ''))) return null;
  return {
    id: 'macro:' + raw.id, title, title_en: text(raw.title_en, 300), summary: text(raw.summary, 900),
    url: own ? '' : url, published_at: published,
    source: text(raw.source, 20) || '미국 정부',
    category: CATEGORIES.has(raw.category) ? raw.category : '정책·규제',
    // 관련 종목 / 이슈 / 시장 labelled on the server (backend/news_rules.py).
    tickers: list(raw.tickers, 5, 12), issues: list(raw.issues, 5, 40), markets: list(raw.markets, 5, 20),
    keyword: text(raw.keyword, 20)
  };
}

async function readItems(env, key) {
  const object = await env.DATA_R2.get(key);
  if (!object) return { items: [], generated_at: null };
  const data = await object.json();
  if (data?.ok !== true || !Array.isArray(data.items)) throw new Error('invalid');
  return { items: data.items, generated_at: text(data.generated_at, 40) || null };
}

export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  let macro;
  try {
    macro = await readItems(env, OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  // Our own news is optional: a missing or broken object never hides the macro headlines.
  let own = { items: [] };
  try { own = await readItems(env, OWN_KEY); } catch (_) {}
  const items = [...macro.items, ...own.items].map(cleanItem).filter(Boolean)
    .sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at)).slice(0, 500);
  return Response.json({ ok: true, generated_at: macro.generated_at, items }, { headers: CACHE });
}
,'i'),m=>{
      const brokers={'morgan stanley':'모건스탠리','deutsche bank':'도이체방크','goldman sachs':'골드만삭스',jpmorgan:'JP모건',barclays:'바클레이스',ubs:'UBS',citigroup:'씨티그룹'};
      const down=m[2].toLowerCase()==='cuts';if(down?n(m[5])>=n(m[6]):n(m[5])<=n(m[6]))return '';
      return brokers[m[1].toLowerCase()]+' '+name(m[3])+' 목표가 '+m[6]+'→'+m[5]+(m[4]==='€'?'유로':'달러')+(down?' 하향':' 상향');
    }],
    [/^Tesla and SpaceX aiming to announce merger by Christmas - CNBC\.?$/i,m=>'테슬라·스페이스X 성탄절 전 합병 발표 목표 보도'],
    [/^French transport minister: France to support approval of Tesla's self-driving technology at EU meeting December (\d+)(?:th)?\.?$/i,m=>'프랑스, 테슬라 자율주행 EU 승인 지지 방침'],
    [/^Tesla CEO Elon Musk: Will probably get approval for FSD in EU, China this month\.?$/i,m=>'머스크, 이달 EU·중국 FSD 승인 전망'],
    [/^Nasdaq: (Anthropic), pbc to enter Nasdaq-100 index effective December (\d+), (\d{4})\.?$/i,m=>'앤트로픽 '+m[3]+'년 12월 '+m[2]+'일 나스닥100 편입 발표'],
    [/^Traders (maintain|pare|trim) bets on (additional )?Fed rate (hikes?|cuts?) (next week|in \d{4}|after Jobs data)\.?$/i,m=>{
      const time=m[4].toLowerCase()==='next week'?'다음 주':m[4].toLowerCase()==='after jobs data'?'고용지표 후':m[4].slice(3)+'년';
      return time+' 연준 '+(m[2]?'추가 ':'')+'금리'+(m[3].toLowerCase().startsWith('hike')?'인상':'인하')+' 베팅 '+(m[1].toLowerCase()==='maintain'?'유지':'축소');
    }],
    [/^OECD forecasts US GDP growth of ([\d.]+)% in (\d{4}) \(vs ([\d.]+)% in September\), ([\d.]+)% in (\d{4}) \(vs ([\d.]+)%\), ([\d.]+)% in (\d{4})\.?$/i,m=>'OECD '+m[2]+'년 미 성장률 전망 '+m[3]+'→'+m[1]+'%'+(n(m[1])>n(m[3])?' 상향':n(m[1])<n(m[3])?' 하향':' 유지')],
    [/^Outlook \d{4}: Barclays forecasts US real GDP growth to slow from ([\d.]+)% on a Q4\/Q4 basis in (\d{4}) to ([\d.]+)% in (\d{4}) and ([\d.]+)% in (\d{4})\.?$/i,m=>'바클레이스 '+m[4]+'년 미 실질 GDP 성장률 '+m[3]+'% 전망'],
    [/^Trump signs Permitting bill to hasten energy project approvals\.?$/i,m=>'트럼프 에너지사업 인허가 단축 법안 서명'],
    [/^Qatar energy minister Kaabi: North Field West project to be delayed as equipment imports blocked by Hormuz disruption\.?$/i,m=>'카타르 에너지장관, 호르무즈 차질로 사업 지연 전망'],
    [/^Qatar Energy Minister Kaabi: Qatarenergy to extend force majeure periodically depending on navigation through Strait of Hormuz\.?$/i,m=>'카타르에너지 불가항력 선언 조건부 연장 방침'],
    [/^UKMTO: tanker hit by unidentified projectile causing fire, now extinguished\.?$/i,m=>'UKMTO, 유조선 화재 진화 발표'],
    [/^Iran's IRGC claims (\d+) tankers hit mines since last night - Tasnim\.?$/i,m=>'이란 혁명수비대, 유조선 '+m[1]+'척 피해 주장'],
    [/^Iran's Revolutionary Guards: five tankers explode after illicit oil transfers via unauthorized routes near Strait of Hormuz - Mehr\.?$/i,m=>'이란 혁명수비대, 호르무즈 유조선 5척 폭발 주장'],
    [/^Ukraine foreign minister: Russian companies have been forced to shut ([\d,]+) oil wells this year\.?$/i,m=>'우크라이나 외무장관, 러시아 유정 '+m[1]+'곳 폐쇄 주장'],
    [/^US to allow China critical minerals and magnets despite Trump ban\. Pentagon tells contractors it will offer waivers on Jan\. 1 ban\.$/i,m=>'미 국방부, 중국산 핵심광물·자석 금지 예외 방침'],
    [/^USTR Greer: Backs Commerce Dept move to close chip loophole\.?$/i,m=>'미 무역대표, 상무부 반도체 규제 허점 차단 지지'],
    // Additional conservative complete templates; no prediction or negation is discarded.
    [new RegExp('^'+company+' delays (?:the )?(?:launch|release) of (?:its )?(?:next-generation )?AI chips?\\.?
  const title = text(raw?.title, 500);
  const url = text(raw?.url, 500);
  const published = text(raw?.published_at, 40);
  const own = raw?.source === OWN_SOURCE;
  if (!title || (!own && !/^https:\/\//.test(url)) || Number.isNaN(Date.parse(published))) return null;
  if (!/^[a-f0-9]{16}$/.test(String(raw.id || ''))) return null;
  return {
    id: 'macro:' + raw.id, title, title_en: text(raw.title_en, 300), summary: text(raw.summary, 900),
    url: own ? '' : url, published_at: published,
    source: text(raw.source, 20) || '미국 정부',
    category: CATEGORIES.has(raw.category) ? raw.category : '정책·규제',
    // 관련 종목 / 이슈 / 시장 labelled on the server (backend/news_rules.py).
    tickers: list(raw.tickers, 5, 12), issues: list(raw.issues, 5, 40), markets: list(raw.markets, 5, 20),
    keyword: text(raw.keyword, 20)
  };
}

async function readItems(env, key) {
  const object = await env.DATA_R2.get(key);
  if (!object) return { items: [], generated_at: null };
  const data = await object.json();
  if (data?.ok !== true || !Array.isArray(data.items)) throw new Error('invalid');
  return { items: data.items, generated_at: text(data.generated_at, 40) || null };
}

export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  let macro;
  try {
    macro = await readItems(env, OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  // Our own news is optional: a missing or broken object never hides the macro headlines.
  let own = { items: [] };
  try { own = await readItems(env, OWN_KEY); } catch (_) {}
  const items = [...macro.items, ...own.items].map(cleanItem).filter(Boolean)
    .sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at)).slice(0, 500);
  return Response.json({ ok: true, generated_at: macro.generated_at, items }, { headers: CACHE });
}
,'i'),m=>name(m[1])+' AI칩 출시 연기'],
    [new RegExp('^'+company+' signs (?:a )?(?:new )?cloud contract with '+company+'\\.?
  const title = text(raw?.title, 500);
  const url = text(raw?.url, 500);
  const published = text(raw?.published_at, 40);
  const own = raw?.source === OWN_SOURCE;
  if (!title || (!own && !/^https:\/\//.test(url)) || Number.isNaN(Date.parse(published))) return null;
  if (!/^[a-f0-9]{16}$/.test(String(raw.id || ''))) return null;
  return {
    id: 'macro:' + raw.id, title, title_en: text(raw.title_en, 300), summary: text(raw.summary, 900),
    url: own ? '' : url, published_at: published,
    source: text(raw.source, 20) || '미국 정부',
    category: CATEGORIES.has(raw.category) ? raw.category : '정책·규제',
    // 관련 종목 / 이슈 / 시장 labelled on the server (backend/news_rules.py).
    tickers: list(raw.tickers, 5, 12), issues: list(raw.issues, 5, 40), markets: list(raw.markets, 5, 20),
    keyword: text(raw.keyword, 20)
  };
}

async function readItems(env, key) {
  const object = await env.DATA_R2.get(key);
  if (!object) return { items: [], generated_at: null };
  const data = await object.json();
  if (data?.ok !== true || !Array.isArray(data.items)) throw new Error('invalid');
  return { items: data.items, generated_at: text(data.generated_at, 40) || null };
}

export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  let macro;
  try {
    macro = await readItems(env, OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  // Our own news is optional: a missing or broken object never hides the macro headlines.
  let own = { items: [] };
  try { own = await readItems(env, OWN_KEY); } catch (_) {}
  const items = [...macro.items, ...own.items].map(cleanItem).filter(Boolean)
    .sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at)).slice(0, 500);
  return Response.json({ ok: true, generated_at: macro.generated_at, items }, { headers: CACHE });
}
,'i'),m=>name(m[1])+'·'+name(m[2])+' 클라우드 계약 체결'],
    [/^OPEC\+ extends oil production cuts\.?$/i,m=>'OPEC+ 원유 감산 연장'],
    [/^US CPI rises ([\d.]+)%, above the ([\d.]+)% forecast\.?$/i,m=>n(m[1])>n(m[2])?'미 CPI '+m[1]+'%, 예상치 상회':''],
  ];
  for (const [pattern, render] of rules) {
    const match = pattern.exec(title);
    if (match) {
      const issue = render(match);
      return typeof issue === 'string' && issue.length <= 60 ? issue : '';
    }
  }
  return '';
}

function cleanItem(raw) {
  const title = text(raw?.title, 500);
  const url = text(raw?.url, 500);
  const published = text(raw?.published_at, 40);
  const own = raw?.source === OWN_SOURCE;
  if (!title || (!own && !/^https:\/\//.test(url)) || Number.isNaN(Date.parse(published))) return null;
  if (!/^[a-f0-9]{16}$/.test(String(raw.id || ''))) return null;
  return {
    id: 'macro:' + raw.id, title, title_en: text(raw.title_en, 300), summary: text(raw.summary, 900),
    url: own ? '' : url, published_at: published,
    source: text(raw.source, 20) || '미국 정부',
    category: CATEGORIES.has(raw.category) ? raw.category : '정책·규제',
    // 관련 종목 / 이슈 / 시장 labelled on the server (backend/news_rules.py).
    tickers: list(raw.tickers, 5, 12), issues: list(raw.issues, 5, 40), markets: list(raw.markets, 5, 20),
    keyword: text(raw.keyword, 20)
  };
}

async function readItems(env, key) {
  const object = await env.DATA_R2.get(key);
  if (!object) return { items: [], generated_at: null };
  const data = await object.json();
  if (data?.ok !== true || !Array.isArray(data.items)) throw new Error('invalid');
  return { items: data.items, generated_at: text(data.generated_at, 40) || null };
}

export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  let macro;
  try {
    macro = await readItems(env, OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  // Our own news is optional: a missing or broken object never hides the macro headlines.
  let own = { items: [] };
  try { own = await readItems(env, OWN_KEY); } catch (_) {}
  const items = [...macro.items, ...own.items].map(cleanItem).filter(Boolean)
    .sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at)).slice(0, 500);
  return Response.json({ ok: true, generated_at: macro.generated_at, items }, { headers: CACHE });
}
