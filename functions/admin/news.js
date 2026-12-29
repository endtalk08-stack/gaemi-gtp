import { readPopularPilot } from '../_lib/editorial-popular-pilot.js';
import { makeShortScript, shortScriptStatus } from '../_lib/editorial-short-script.js';
import { authorizeEditor } from '../_lib/editorial-auth.js';
import { macroFeed } from '../news/macro/us.js';
import { marketFeed } from '../news/ai/us/market.js';
import { CATEGORIES, readDesk, writeDesk, macroKey, marketKey, string, editorialInput, PHOTO_PREFIX, IMAGE_ID, MANUAL_ID } from '../_lib/editorial-store.js';

const headers = {'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'};
const reply = (data,status=200) => Response.json(data,{status,headers});
const reject = (error,status=400) => reply({ok:false,error},status);
const photoLimit = 550000;
const bodyLimit = 780000;
const securePhotoHeaders = {'Content-Type':'image/jpeg','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'none'; sandbox"};

async function originals(env) {
  const request = {env};
  const results = await Promise.allSettled([macroFeed(request,true,true),marketFeed(request,true,true)]);
  const parse = async r => r.status === 'fulfilled' && r.value.ok ? (await r.value.json()).items : null;
  const [wire, market] = await Promise.all(results.map(parse));
  return {
    sources: {news: Array.isArray(wire), market: Array.isArray(market)},
    rows: [...(wire || []).map(row => ({
      id: macroKey(row), type:'auto', title:row.title, body:row.body || row.summary || '', keyword:row.keyword || '',
      source:row.source, category:row.category, url:row.url, published_at:row.published_at
    })), ...(market || []).map(row => ({
      id:marketKey(row), type:'auto', title:row.title || row.lines[0], body:row.lines.join('\n'), keyword:row.headline || row.keywords[0] || '',
      source:'시장 AI', category:'시장', published_at:row.generated_at
    }))]
  };
}
function adminRow(r) {
  return {id:r.id,type:'manual',status:r.status,published_at:r.published_at,updated_at:r.updated_at,
    ...r.draft,tickers:r.draft.tickers.join(', '), photo:r.draft.photo || '', rev:r.updated_at};
}
async function parseRequest(req) {
  if (!req.body || !/^application\/json(?:;|$)/i.test(req.headers.get('content-type') || '')) return null;
  const reader = req.body.getReader();
  const chunks = []; let length = 0;
  for (;;) {
    const {done,value} = await reader.read();
    if (done) break;
    length += value.length;
    if (length > bodyLimit) { await reader.cancel(); return null; }
    chunks.push(value);
  }
  const buf = new Uint8Array(length); let start=0;
  for (const bytes of chunks) {buf.set(bytes,start);start+=bytes.length;}
  try { const v = JSON.parse(new TextDecoder().decode(buf)); return v && typeof v === 'object' && !Array.isArray(v) ? v : null; }
  catch (_) { return null; }
}
function jpeg(value) {
  if (value === undefined || value === '') return null;
  if (typeof value !== 'string' || value.length > Math.ceil(photoLimit*4/3)+4 || !/^[A-Za-z0-9+/]+={0,2}$/.test(value)) throw new Error('invalid_photo');
  const bytes = Uint8Array.from(atob(value), c=>c.charCodeAt(0));
  if (bytes.length < 32 || bytes.length > photoLimit || bytes[0] !== 255 || bytes[1] !== 216 ||
      bytes.at(-2) !== 255 || bytes.at(-1) !== 217) throw new Error('invalid_photo');
  return bytes;
}

export async function onRequest({ request, env }) {
  if (!await authorizeEditor(request, env)) return reject('editor_access_required',403);
  const params = new URL(request.url).searchParams;
  if (params.get('view') === 'short-script') {
    if (request.method === 'GET') return shortScriptStatus(env);
    if (request.method !== 'POST') return reject('method_not_allowed',405);
    const body=await parseRequest(request);
    return body?makeShortScript(body,env):reject('invalid_request');
  }
  if (params.get('view') === 'popular-analysis') {
    if (request.method !== 'GET') return reject('method_not_allowed',405);
    if (!env.DATA_R2?.get) return reject('editor_storage_unavailable',503);
    try {
      const data=await readPopularPilot(env,params.get('day'));
      return data ? reply({ok:true,...data}) : reject('invalid_day',400);
    } catch {return reject('editor_storage_unavailable',503);}
  }
  if (!env.DATA_R2?.get || !env.DATA_R2?.put) return reject('editor_storage_unavailable',503);
  if (request.method !== 'GET' && request.method !== 'POST') return reject('method_not_allowed',405);
  try {
    const {value,etag} = await readDesk(env);
    if (request.method === 'GET') {
      const image = new URL(request.url).searchParams.get('photo');
      if (image !== null) {
        if (!IMAGE_ID.test(image) || !Object.values(value.articles).some(r=>r.draft.photo===image || r.published?.photo===image))
          return reject('photo_not_found',404);
        const obj=await env.DATA_R2.get(PHOTO_PREFIX + image);
        return obj ? new Response(obj.body,{headers:securePhotoHeaders}) : reject('photo_not_found',404);
      }
      const {rows,sources} = await originals(env);
      const auto = rows.map(row => {
        const c=value.changes[row.id];
        return {...row,...(c?.edits || {}),status:c?.hidden?'hidden':'published',updated_at:c?.updated_at || '', rev:c?.updated_at || ''};
      });
      const manual = Object.values(value.articles).map(adminRow);
      const items=[...manual,...auto].sort((a,b)=>Date.parse(b.published_at || b.updated_at || 0)-Date.parse(a.published_at || a.updated_at || 0));
      return reply({ok:true, items, categories:CATEGORIES,sources});
    }
    const body = await parseRequest(request);
    if (!body) return reject('invalid_request');
    const id = string(body.id, 230);
    const action = body.action;
    const now = new Date().toISOString();
    let result;
    let newPhoto = '';
    if (action === 'save' || action === 'publish') {
      if (id && !MANUAL_ID.test(id)) return reject('invalid_story');
      const current=id ? value.articles[id] : null;
      if (id && !current) return reject('not_found',404);
      if (current && (body.rev || '') !== current.updated_at) return reject('stale_story',409);
      if (!current && Object.keys(value.articles).length >= 800) return reject('article_limit',409);
      let draft, photo;
      try {draft=editorialInput(body);photo=jpeg(body.photo_b64);}
      catch(e){return reject(['title_required','invalid_source','invalid_photo'].includes(e.message)?e.message:'invalid_photo');}
      draft.photo=body.remove_photo === true?'':(current?.draft.photo||'');
      if (photo) {
        newPhoto=crypto.randomUUID();
        await env.DATA_R2.put(PHOTO_PREFIX + newPhoto, photo, {httpMetadata:{contentType:'image/jpeg'}});
        draft.photo=newPhoto;
      }
      const row={...current, id: id || 'editor:' + crypto.randomUUID(), updated_at:now,
        draft, status:current?.status || 'draft'};
      if (action === 'publish') {
        row.status='published'; row.published_at ||= now; row.published={...draft};
      }
      value.articles[row.id]=row; result=adminRow(row);
    } else if (MANUAL_ID.test(id) && ['hide','restore'].includes(action)) {
      const row=value.articles[id];
      if (!row) return reject('not_found',404);
      if ((body.rev || '') !== row.updated_at) return reject('stale_story',409);
      row.status=action==='hide'?'hidden':row.published?'published':'draft';
      row.updated_at=now; result=adminRow(row);
    } else if (['correct','hide','restore'].includes(action) && /^(?:macro|market)\|/.test(id)) {
      const {rows}=await originals(env);
      const row=rows.find(r=>r.id===id);
      if (!row) return reject('not_found',404);
      const prior=value.changes[id] || {};
      if ((body.rev || '') !== (prior.updated_at || '')) return reject('stale_story',409);
      const cutoff=Date.now()-7*86400000;
      for (const [key,c] of Object.entries(value.changes)) {
        if (Date.parse(c.article_date)<cutoff) delete value.changes[key];
      }
      if (action==='correct') {
        let fields;
        try { fields=editorialInput(body); } catch(e){return reject(e.message);}
        prior.edits={title:fields.title,body:fields.body,keyword:fields.keyword};
      }
      if (action==='hide') prior.hidden=true;
      if (action==='restore') prior.hidden=false;
      prior.updated_at=now; prior.article_date=row.published_at;
      value.changes[id]=prior;
      result={...row,...(prior.edits || {}), status:prior.hidden?'hidden':'published',rev:now};
    } else return reject('invalid_action');
    if (!await writeDesk(env,etag,value)) {
      if (newPhoto) try {await env.DATA_R2.delete(PHOTO_PREFIX + newPhoto);} catch(_) {}
      return reject('stale_story',409);
    }
    return reply({ok:true,item:result});
  } catch (_) {return reject('editor_storage_unavailable',503);}
}
