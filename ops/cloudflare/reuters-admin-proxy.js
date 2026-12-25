const ISSUER = 'https://damp-hall-5106.cloudflareaccess.com';
const AUDIENCE = 'd09411423fda82aa02a2c7d5d63822bd087e89537608af4f4ae606f054b0fe7a';
const OWNER = 'endtalk08@gmail.com';
let cache = new Map();

function decode(value) {
  if (!/^[\w-]+$/.test(value)) throw new Error('invalid_token');
  return Uint8Array.from(atob(value.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));
}
const parse = s => JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(decode(s)));

async function signingKeys(issuer, refresh = false) {
  const known = cache.get(issuer);
  if (!refresh && known && Date.now() < known.until) return known.keys;
  const response = await fetch(issuer + '/cdn-cgi/access/certs', { signal: AbortSignal.timeout(5000) });
  if (!response.ok) throw new Error('access_keys_unavailable');
  const data = await response.json();
  if (!Array.isArray(data.keys)) throw new Error('access_keys_unavailable');
  cache.set(issuer, { keys: data.keys, until: Date.now() + 300000 });
  return data.keys;
}

export async function authorizeEditor(request, env, getKeys = signingKeys) {
  try {
    const host = env.EDITORIAL_HOST || 'gaemigtp-main.pages.dev';
    const url = new URL(request.url);
    if (url.protocol !== 'https:' || url.hostname !== host) return false;
    if (request.method !== 'GET' && (
      request.headers.get('origin') !== url.origin ||
      (request.headers.has('sec-fetch-site') && request.headers.get('sec-fetch-site') !== 'same-origin')
    )) return false;
    const token = request.headers.get('Cf-Access-Jwt-Assertion') || '';
    if (token.length > 12000) return false;
    const parts = token.split('.');
    if (parts.length !== 3) return false;
    const [header, claims] = parts.slice(0, 2).map(parse);
    const issuer = env.EDITORIAL_ACCESS_ISSUER || ISSUER;
    if (!/^https:\/\/[a-z0-9-]+\.cloudflareaccess\.com$/.test(issuer)) return false;
    const aud = env.EDITORIAL_ACCESS_AUD || AUDIENCE;
    const owner = (env.EDITORIAL_OWNER_EMAIL || OWNER).toLowerCase().trim();
    const now = Math.floor(Date.now() / 1000);
    if (header.alg !== 'RS256' || typeof header.kid !== 'string' || !/^[\w-]{8,128}$/.test(header.kid) ||
      Object.hasOwn(header, 'crit') || claims.iss !== issuer ||
      !Array.isArray(claims.aud) || !claims.aud.includes(aud) ||
      !Number.isInteger(claims.exp) || claims.exp <= now ||
      (claims.nbf !== undefined && (!Number.isInteger(claims.nbf) || claims.nbf > now)) ||
      typeof claims.email !== 'string' || claims.email.trim().toLowerCase() !== owner) return false;
    const find = keys => keys.find(j => j.kid === header.kid && j.kty === 'RSA' && (!j.alg || j.alg === 'RS256'));
    const jwk = find(await getKeys(issuer)) || find(await getKeys(issuer, true));
    if (!jwk) return false;
    const key = await crypto.subtle.importKey('jwk', jwk, { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false, ['verify']);
    return await crypto.subtle.verify('RSASSA-PKCS1-v1_5', key, decode(parts[2]),
      new TextEncoder().encode(parts[0] + '.' + parts[1]));
  } catch (_) { return false; }
}

export default {
 async fetch(request,env){
  if(!await authorizeEditor(request,env))return Response.json({ok:false,error:'editor_access_required'},{status:403});
  const action=new URL(request.url).searchParams.get('action');
  if(!((request.method==='GET'&&['snapshot','health'].includes(action))||(request.method==='POST'&&['list','summary'].includes(action))))return Response.json({ok:false,error:'invalid_request'},{status:400});
  const body=request.method==='POST'?await request.text():undefined;
  if(body&&body.length>4096)return Response.json({ok:false,error:'invalid_request'},{status:400});
  return env.REUTERS_ORIGIN.fetch('http://reuters-admin.internal/'+action,{method:request.method,headers:{'Content-Type':'application/json'},body});
 }
};
