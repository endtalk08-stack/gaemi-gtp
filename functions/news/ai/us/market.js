import { attachStockClassifications } from '../../../_lib/news-stock-classification.js';
import { applyMarketEditorial, readPublicDesk } from '../../../_lib/editorial-store.js';
// Cloudflare Pages: serve the market AI move analysis (나스닥, 금, 유가 ...) written to R2 by
// the DigitalOcean job (backend/us_market_ai.py --publish). Read-only.
const OBJECT_KEY = 'news/ai/us/MARKET.json';
const KR_OBJECT_KEY = 'news/ai/us/KRMARKET.json';
const KR_ASSETS = new Set(['kospi', 'kosdaq', 'krclose', 'usdkrw']);
// Hide individual US closing articles and duplicate SOX market analysis, including older snapshots.
const EXCLUDED_US_CLOSE_ASSETS = new Set(['sp500', 'dow', 'sox']);
const ASSET = /^[a-z0-9]{2,12}$/;
const text = (value, max) => (typeof value === 'string' ? value.trim().slice(0, max) : '');
const number = value => (typeof value === 'number' && Number.isFinite(value) ? value : null);

// Legacy snapshots predate the single completed AI keyword. Only those need a display fallback.
const MARKET_SUBJECT = {
  kospi: /코스피(?:\s*지수)?/i,
  kosdaq: /코스닥(?:\s*지수)?/i,
  usclose: /뉴욕\s?증시/i,
  krclose: /국내\s?증시/i,
  nasdaq: /나스닥(?:\s*(?:100|종합))?(?:\s*지수)?/i,
  sp500: /(?:S\s*&\s*P\s*500|스탠더드앤드푸어스\s*500)(?:\s*지수)?/i,
  dow: /다우(?:\s*존스)?(?:\s*산업평균)?(?:\s*지수)?/i,
  sox: /(?:필라델피아\s*반도체(?:\s*지수)?|SOX)/i,
  dxy: /(?:미국\s*)?(?:달러\s*(?:인덱스|지수)|달러화(?:\s*가치)?|달러|DXY)/i,
  us10y: /(?:(?:미국|미|美)\s*)?(?:(?:10년(?:물|\s*만기)?\s*)?국채(?:\s*10년물)?\s*(?:금리|수익률)|10년물\s*(?:금리|수익률)|금리|US10Y)/i,
  btc: /(?:비트코인|BTC(?:\/USD|\/KRW)?)(?:\s*(?:가격|시세))?/i,
  gold: /(?:국제\s*)?(?:금(?:값|\s*(?:가격|선물|현물))?|GOLD)/i,
  wti: /(?:국제\s*)?(?:WTI(?:\s*(?:유가|원유|가격|선물))?|유가|원유(?:\s*가격)?)/i,
  usdkrw: /(?:원[·/\-]?달러|달러[·/\-]?원|달러|USDKRW)(?:\s*환율)?/i,
};
function marketLabel(asset, lines) {
  const subject = new RegExp('^' + MARKET_SUBJECT[asset].source
    + String.raw`\s*(?:\([^)]*\)\s*)?(?:은|는|이|가|[,，])\s*`, 'i');
  const first = lines[0] || '';
  const label = first.replace(subject, '')
    .replace(/(상승|하락|반등|급등|급락|강세|약세|보합)(?:했(?:다|어요)|하였다|였다|이다|세를 보였다)[.!?。]?\s*$/, '$1')
    .replace(/(?:올랐다|올랐어요)[.!?。]?\s*$/, '상승')
    .replace(/(?:내렸다|내렸어요|떨어졌다|떨어졌어요)[.!?。]?\s*$/, '하락')
    .replace(/[.!?。\s]+$/, '');
  return /^(?:상승|하락|반등|급등|급락|강세|약세|보합)$/.test(label) ? '' : label;
}

function cleanItem(raw) {
  if (!raw || typeof raw !== 'object' || raw.status !== 'ok' || !ASSET.test(String(raw.asset || ''))) return null;
  const keywords = Array.isArray(raw.keywords)
    ? raw.keywords.filter(k => typeof k === 'string').map(k => k.trim().replace(/^#+/, '').trim()).filter(Boolean).slice(0, 3) : [];
  const combined = raw.asset === 'usclose' || raw.asset === 'krclose';
  const free = combined || raw.article_format === 'market_free_summary';
  const lines = Array.isArray(raw.lines) ? raw.lines.map(line => text(line, free ? 6000 : 220)).filter(Boolean) : [];
  const market = Object.hasOwn(MARKET_SUBJECT, raw.asset);
  if (lines.length < 1 || (free ? lines.join('').length > 6000 : lines.length > 3)) return null;
  const savedHeadline = typeof raw.headline === 'string' ? raw.headline.trim() : '';
  const completed = keywords.length === 1 && savedHeadline === keywords[0];
  const headline = market && !completed ? marketLabel(raw.asset, lines) : savedHeadline;
  if (!keywords.length && (!headline || !/[가-힣]/.test(headline))) return null;
  return {
    ...(Array.isArray(raw.article_related_labels)?{article_related_labels:raw.article_related_labels.filter(x=>typeof x==='string'&&x.length<=80).slice(0,40)}:{}),
    ...(headline ? { headline } : {}),
    asset: raw.asset, name: text(raw.name, 40) || raw.asset, status: 'ok',
    change_pct: number(raw.change_pct), change: number(raw.change),
    unit: raw.unit === '%p' ? '%p' : '%',
    ...(free ? { article_format:'market_free_summary' } : {}),
    ...(raw.asset === 'usdkrw' && raw.quote_session === 'seoul_1530_close' ? { quote_session: raw.quote_session, session_date: text(raw.session_date,10) } : {}),
    ...(combined && ['up','down'].includes(raw.market_direction) ? { market_direction:raw.market_direction } : {}),
    ...(combined ? { related_assets: raw.asset === 'krclose' ? ['kospi','kosdaq'] : ['nasdaq','sp500','dow'], session_date: text(raw.session_date,10) } : {}),
    keywords: market ? (headline ? [headline] : []) : keywords, lines, generated_at: text(raw.generated_at, 40)
  };
}

function snapshotRows(data, isKr) {
  if (data?.ok !== true || !Array.isArray(data.items)) throw new Error('invalid_snapshot');
  const rows = data.items.filter(raw => raw?.asset !== 'usdkrw' || (isKr && raw?.quote_session === 'seoul_1530_close')).map(cleanItem).filter(row => row && KR_ASSETS.has(row.asset) === isKr
    && Date.parse(row.generated_at) >= Date.now() - 86400000);
  if (isKr && rows.some(row => row.asset === 'krclose')) return rows.filter(row => !['kospi','kosdaq'].includes(row.asset));
  if (isKr) return rows;
  const usRows = rows.filter(row => !EXCLUDED_US_CLOSE_ASSETS.has(row.asset));
  return usRows.some(row => row.asset === 'usclose') ? usRows.filter(row => row.asset !== 'nasdaq') : usRows;
}

export async function marketFeed({ env, request }, original = false, withKorea = false) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'analysis_source_unavailable', items: [] }, { status: 503 });
  }
  const includeKr = withKorea || (request && new URL(request.url).searchParams.get('include') === 'kr');
  // The USD/KRW 15:30 close belongs to the Korean snapshot but remains part
  // of the existing default market feed. Only the Korean indexes stay opt-in.
  const kr = Promise.resolve().then(async () => {
    const object = await env.DATA_R2.get(KR_OBJECT_KEY);
    if (!object) return [];
    const rows = snapshotRows(await object.json(), true);
    return includeKr ? rows : rows.filter(row => row.asset === 'usdkrw');
  }).catch(() => []);
  let object;
  try {
    object = await env.DATA_R2.get(OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'analysis_source_unavailable', items: [] }, { status: 503 });
  }
  if (!object && !(await kr).length) {
    return Response.json({ ok: true, generated_at: null, items: [] },
      { headers: { 'Cache-Control': 'public, max-age=60, s-maxage=60' } });
  }
  try {
    const data = object ? await object.json() : null;
    const rows = (object ? snapshotRows(data, false) : []).concat(await kr);
    const projected=original?rows:applyMarketEditorial(rows,await readPublicDesk(env));
    const items=!original&&projected.some(row=>Array.isArray(row.article_related_labels))?await attachStockClassifications(env,projected):projected;
    return Response.json({
      ok: true, generated_at: text(data?.generated_at, 40) || null,
      items
    }, { headers: { 'Cache-Control': 'public, max-age=60, s-maxage=60' } });
  } catch (_) {
    return Response.json({ ok: false, error: 'invalid_analysis_snapshot', items: [] }, { status: 502 });
  }
}

export async function onRequestGet(context) { return marketFeed(context); }
