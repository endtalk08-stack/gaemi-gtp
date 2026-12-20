export const DESK_KEY = 'editorial/desk-v1.json';
export const PHOTO_PREFIX = 'editorial/photos/';
export const IMAGE_ID = /^[a-f0-9-]{36}$/;
export const MANUAL_ID = /^editor:[a-f0-9-]{36}$/;
export const CATEGORIES = ['종목','시장','업종','테마','속보','실적','기술적','지수','금리','정책','일정'];
const own = (object, key) => Object.hasOwn(object, key) ? object[key] : null;
export const string = (x, n) => typeof x === 'string' ? x.trim().slice(0,n) : '';
export const macroKey = item => 'macro|' + item.id + '|' + item.published_at;
export const marketKey = item => 'market|' + item.asset + '|' + item.generated_at;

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
    return [{...row, title, summary: body, body, keyword, headline_keyword: keyword, issues: keyword ? [keyword] : [], editorial_edited: true}];
  });
  const cutoff = Date.now() - 86400000;
  const manual = Object.values(desk.articles).filter(row => row.status === 'published' && row.published && Date.parse(row.published_at) >= cutoff)
    .map(row => {
      const p = row.published;
      return {
        id: row.id, title: p.title, body: p.body, summary: p.body, keyword: p.keyword, headline_keyword: p.keyword,
        issues: p.keyword ? [p.keyword] : [], source: '개미 FM', category: p.category, published_at: row.published_at,
        tickers: p.tickers, markets: [], url: p.url, image_url: photoUrl(p.photo), editorial_manual: true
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
    return [{...row, title, lines: (body || title).split(/\n+/).map(x=>x.trim()).filter(Boolean),
      headline: keyword, keywords: keyword ? [keyword] : [], editorial_edited:true}];
  });
}

export function editorialInput(raw) {
  const title = string(raw?.title, 200), body = string(raw?.body, 10000), keyword = string(raw?.keyword, 80);
  if (!title) throw new Error('title_required');
  const url = string(raw?.url, 1500);
  if (url && !/^https:\/\/[^\s]+$/i.test(url)) throw new Error('invalid_source');
  const tickers = [...new Set(string(raw?.tickers, 100).toUpperCase().split(/[\s,]+/).filter(x=>/^[A-Z0-9][A-Z0-9.-]{0,11}$/.test(x)))].slice(0,5);
  return {title,body,keyword,category:CATEGORIES.includes(raw?.category)?raw.category:'종목',tickers,url};
}
