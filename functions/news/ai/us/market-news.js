// Cloudflare Pages: independent RSS-based market own-news feed.
// This endpoint never reads or writes the existing market-move analysis MARKET.json.
const OBJECT_KEY = 'news/ai/us/MARKET_NEWS.json';
const CATEGORIES = new Set(['지수', '지표', '연준', '정책', '국제', '채권', '원자재']);
const MARKETS = new Set(['나스닥100', 'S&P500', '다우', '미 국채', '달러', 'WTI 유가',
  '금', '천연가스', '필라델피아 반도체', '비트코인']);
const text = (value, max) => typeof value === 'string' ? value.trim().slice(0, max) : '';
const list = (value, allowed, max) => Array.isArray(value)
  ? [...new Set(value.filter(item => typeof item === 'string' && allowed.has(item))].slice(0, max)) : [];

function cleanItem(raw) {
  if (!raw || typeof raw !== 'object' || raw.status !== 'ok') return null;
  const category = text(raw.category, 12);
  const title = text(raw.title, 90);
  const body = text(raw.body, 440);
  const keyword = text(raw.keyword, 48).replace(/^#+/, '').trim();
  const publishedAt = text(raw.published_at, 40);
  const generatedAt = text(raw.generated_at, 40);
  const url = text(raw.url, 1200);
  if (!CATEGORIES.has(category) || !title || !body || !keyword
      || !Number.isFinite(Date.parse(publishedAt)) || !Number.isFinite(Date.parse(generatedAt))
      || !/^https:\/\//i.test(url)) return null;
  return {
    id: text(raw.id, 24), status: 'ok', source: '개미지티피', provider: 'InvestingLive',
    category, title, body, lines: Array.isArray(raw.lines)
      ? raw.lines.filter(line => typeof line === 'string').map(line => line.trim()).slice(0, 2) : [],
    keyword, issues: [keyword], markets: list(raw.markets, MARKETS, 3),
    url, published_at: publishedAt, generated_at: generatedAt
  };
}

export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'market_own_news_unavailable', items: [] }, { status: 503 });
  }
  let object;
  try {
    object = await env.DATA_R2.get(OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'market_own_news_unavailable', items: [] }, { status: 503 });
  }
  if (!object) {
    return Response.json({ ok: true, generated_at: null, items: [] },
      { headers: { 'Cache-Control': 'public, max-age=30, s-maxage=30' } });
  }
  try {
    const data = await object.json();
    if (data?.ok !== true || !Array.isArray(data.items)) throw new Error('invalid_snapshot');
    return Response.json({
      ok: true, generated_at: text(data.generated_at, 40) || null,
      items: data.items.map(cleanItem).filter(Boolean)
    }, { headers: { 'Cache-Control': 'public, max-age=30, s-maxage=30' } });
  } catch (_) {
    return Response.json({ ok: false, error: 'invalid_market_own_news_snapshot', items: [] }, { status: 502 });
  }
}
