// Cloudflare Pages: US macro headlines (Fed, White House, BEA) translated to Korean,
// written to R2 by the DigitalOcean job backend/us_macro_news.py. Read-only.
const OBJECT_KEY = 'news/stocks/us/MACROFEED.json';
// 개미지티피 own news (경제지표 발표 ...), written by backend/us_econ_calendar.py. No source link.
const OWN_KEY = 'news/stocks/us/OWNNEWS.json';
const OWN_SOURCE = '개미지티피';
// TradingView category-title feed is intentionally excluded. Official-source and own news remain.
// 소분류 names written by backend/news_rules.py (and the older long names, mapped in the widget).
const CATEGORIES = new Set(['연준·금리', '정책·규제', '경제지표', '실적', '투자의견', '계약', '제품', '재무', '인수합병',
  '법률', '수급', '지수', '지표', '연준', '정책', '국제', '채권', '원자재', 'ETF', '종목', '시장']);
const list = (value, max, size) => (Array.isArray(value) ? value : [])
  .filter(v => typeof v === 'string' && v.trim()).map(v => v.trim().slice(0, size)).slice(0, max);
const text = (value, max) => (typeof value === 'string' ? value.trim().slice(0, max) : '');
const CACHE = { 'Cache-Control': 'public, max-age=60, s-maxage=60' };

// Only hide company-specific news with known foreign issuers. Do not infer nationality
// from a US listing or from a country mentioned in a macro/policy headline.
// Keep mixed US/foreign company stories and unclassified symbols to avoid losing US news.
// This is a display-only denylist, not a complete company-country directory.
const FOREIGN_ISSUERS = new Set([
  'TSM', 'ASML', 'ARM', 'SHOP', 'NXPI', 'ACN', 'LULU', 'NVO', 'MDT', 'LIN',
  'BABA', 'BIDU', 'JD', 'PDD', 'NIO', 'XPEV', 'LI', 'TM', 'SONY', 'SAP',
]);
const COMPANY_CATEGORIES = new Set(['실적', '계약', '제품', '재무', '인수합병', '법률', '수급', '종목']);
function hideForeignCompany(raw) {
  if (raw?.category === '투자의견') return false;
  const companyNews = COMPANY_CATEGORIES.has(raw?.category)
    || (raw?.source === OWN_SOURCE && raw?.category === '일정' && raw?.issues?.includes?.('#실적'));
  if (!companyNews || !Array.isArray(raw.tickers)) return false;
  const symbols = raw.tickers.filter(v => typeof v === 'string' && v.trim())
    .map(v => v.trim().toUpperCase().split(':').pop());
  return symbols.length > 0 && symbols.every(symbol => FOREIGN_ISSUERS.has(symbol));
}

function cleanItem(raw) {
  if (hideForeignCompany(raw)) return null;
  const title = text(raw?.title, 200);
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
    tickers: list(raw.tickers, 5, 12), issues: list(raw.issues, 5, 20), markets: list(raw.markets, 5, 20),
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
