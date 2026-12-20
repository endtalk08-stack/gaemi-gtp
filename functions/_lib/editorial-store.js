export const DESK_KEY = 'editorial/desk-v1.json';
export const PHOTO_PREFIX = 'editorial/photos/';
export const IMAGE_ID = /^[a-f0-9-]{36}$/;
export const MANUAL_ID = /^editor:[a-f0-9-]{36}$/;
export const CATEGORIES = ['종목','시장','업종','테마','속보','실적','기술적','지수','금리','정책','일정'];
const own = (object, key) => Object.hasOwn(object, key) ? object[key] : null;
export const string = (x, n) => typeof x === 'string' ? x.trim().slice(0,n) : '';
export const macroKey = item => 'macro|' + item.id + '|' + item.published_at;
export const marketKey = item => 'market|' + item.asset + '|' + item.generated_at;
const MARKET_NAMES = {nasdaq:'나스닥100',sp500:'S&P500',sox:'필라델피아 반도체',btc:'비트코인',us10y:'미 국채',dxy:'달러',gold:'금',wti:'WTI 유가'};
export const defaultMarketRelations = row => [MARKET_NAMES[row.asset] || row.name].filter(Boolean);

export function editorialRelations(raw) {
  const result = {};
  for (const key of ['related_sectors','related_themes','tickers','markets']) {
    if (!Object.hasOwn(raw || {}, key)) continue;
    const supplied = raw[key];
    const parts = Array.isArray(supplied) ? supplied.slice(0,100) : string(supplied,2000).split(key === 'tickers' ? /[\s,]+/ : /[,\r\n]+/);
    const values = parts.map(x=>string(x,80)).filter(Boolean).map(x=>key === 'tickers' ? x.toUpperCase().replace(/^\$/,'') : x);
    if (key === 'tickers' && values.some(x=>!/^[A-Z0-9][A-Z0-9.-]{0,14}$/.test(x))) throw new Error('invalid_tickers');
    result[key] = [...new Set(values)].slice(0,20);
  }
  return result;
}

function applyRelations(row, edits) {
  const next = {...row};
  for (const key of ['related_sectors','related_themes','tickers','markets']) {
    if (!Array.isArray(edits[key])) continue;
    const changed = JSON.stringify(row[key] || []) !== JSON.stringify(edits[key]);
    next[key] = edits[key];
    if (changed && (key === 'related_sectors' || key === 'related_themes')) delete next[key === 'related_sectors' ? 'related_sector_ids' : 'related_theme_ids'];
  }
  return next;
}

export async function readDesk(env) {
  const object = await env.DATA_R2.get(DESK_KEY);
  if (!object) return { etag: null, value: {version: 1, articles: {}, changes: {}} };
  const value = await object.json();
  if (!value || value.version !== 1 || !value.articles || !value.changes)
    throw new Error('editorial_store_invalid');
  return { etag: object.etag, value };
}

export async function readPublicDesk(env) {
  try { return (await readDesk(env)).value; }
  catch (_) { return { articles: {}, changes: {} }; }
}

export async function writeDesk(env, etag, value) {
  const onlyIf = etag ? {etagMatches: etag} : {etagDoesNotMatch: '*'};
  return !!(await env.DATA_R2.put(DESK_KEY, JSON.stringify(value), {onlyIf, httpMetadata:{contentType:'application/json'}}));
}

const photoUrl = id => IMAGE_ID.test(id || '') ? '/news/editorial-photo?id=' + id : '';
export const editorPhotoUrl = photoUrl;
export function photoPublished(desk, id) {
  return Object.values(desk.articles).some(row => row.status === 'published' && row.published?.photo === id);
}

export function applyMacroEditorial(rows, desk) {
  const adjusted = rows.flatMap(row => {
    const change = own(desk.changes, macroKey(row));
    if (change?.hidden) return [];
    if (!change?.edits) return [row];
    const { title, body, keyword } = change.edits;
    const keywords = keyword === row.keyword ? {} : {keyword, headline_keyword: keyword, issues: keyword ? [keyword] : []};
    return [{...applyRelations(row, change.edits), title, summary: body, body, ...keywords, editorial_edited: true}];
  });
  const cutoff = Date.now() - 86400000;
  const manual = Object.values(desk.articles).filter(row => row.status === 'published' && row.published && Date.parse(row.published_at) >= cutoff)
    .map(row => {
      const p = row.published;
      return {
        id: row.id, title: p.title, body: p.body, summary: p.body, keyword: p.keyword, headline_keyword: p.keyword,
        issues: p.keyword ? [p.keyword] : [], source: '개미 FM', category: p.category, published_at: row.published_at,
        tickers: p.tickers || [], markets: p.markets || [], related_sectors: p.related_sectors || [], related_themes: p.related_themes || [],
        url: p.url, image_url: photoUrl(p.photo), editorial_manual: true
      };
    });
  return [...adjusted, ...manual].sort((a,b) => Date.parse(b.published_at) - Date.parse(a.published_at));
}

export function applyMarketEditorial(rows, desk) {
  return rows.flatMap(row => {
    const change = own(desk.changes, marketKey(row));
    if (change?.hidden) return [];
    if (!change?.edits) return [row];
    const {title,body,keyword} = change.edits;
    return [{...applyRelations(row, change.edits), title, lines: (body || title).split(/\n+/).map(x=>x.trim()).filter(Boolean),
      headline: keyword, keywords: keyword ? [keyword] : [], editorial_edited:true}];
  });
}

export function editorialInput(raw) {
  const title = string(raw?.title, 500).replace(/\s*\r?\n\s*/g,' '), body = string(raw?.body, 10000), keyword = string(raw?.keyword, 80);
  if (!title) throw new Error('title_required');
  const url = string(raw?.url, 1500);
  if (url && !/^https:\/\/[^\s]+$/i.test(url)) throw new Error('invalid_source');
  return {title,body,keyword,category:CATEGORIES.includes(raw?.category)?raw.category:'종목',url,...editorialRelations(raw)};
}
