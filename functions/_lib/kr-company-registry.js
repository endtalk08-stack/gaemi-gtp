import { STOCK_TAXONOMY_VERSION } from './stock-taxonomy.js';
const KEY = 'private/broadcast-popular/kr-company-profiles-v2.json';
const LEGACY_KEY = 'private/broadcast-popular/kr-company-profiles.json';
const VERSION = 'tv-20270102-11-sector';
const cache=new WeakMap(),legacyCache=new WeakMap();
const CODE = /^[0-9][A-Z0-9]{5}$/;
const ID = /^[a-z0-9_]{1,60}$/;
const text = (value, max) => typeof value === 'string' && value.trim() && value.length <= max ? value.trim() : '';

// The existing backend writes labels from the common taxonomy, never from model-generated free text.
// Read only for public opt-in domestic articles whose static profile is missing.
async function readRegistry(env,key,canonical) {
  try {
    const obj = await env.DATA_R2.get(key);
    if (!obj || obj.size > 2000000) return new Map();
    const data = await obj.json();
    if (data?.ok !== true || data.taxonomy_version !== (canonical?VERSION:STOCK_TAXONOMY_VERSION) ||
        (canonical && data.schema_version!==2) ||
        !data.items || typeof data.items !== 'object' || Array.isArray(data.items)) return new Map();
    const rows = new Map();
    const ambiguous = new Set();
    for (const [code, row] of Object.entries(data.items)) {
      if (!row || !CODE.test(code) || row.ticker !== code ||
          !text(row.name,80) || !text(row.intro,180) || !ID.test(row.sector_id || '') ||
          !text(row.sector_label,80) || !Array.isArray(row.theme_ids) || !Array.isArray(row.theme_labels) ||
          row.theme_ids.length !== row.theme_labels.length || row.theme_ids.length > 40 ||
          !row.theme_ids.every(t => typeof t === 'string' && ID.test(t)) ||
          new Set(row.theme_ids).size !== row.theme_ids.length ||
          !row.theme_labels.every(t => text(t,80))) continue;
      const name = row.name.trim();
      if (rows.has(name)) { rows.delete(name); ambiguous.add(name); continue; }
      if (ambiguous.has(name)) continue;
      rows.set(name, {tickers:[code], company_profiles:{[code]:row.intro.trim()},
        related_sectors:[row.sector_label], related_sector_ids:[row.sector_id],
        related_themes:row.theme_labels, related_theme_ids:row.theme_ids,
        taxonomy_version:data.taxonomy_version});
    }
    return rows;
  } catch {
    return new Map();
  }
}

// Only exact issuer-name lookups may fall back to the existing older registry.
export async function readKrLegacyCompanyRegistry(env) {
  const binding=env?.DATA_R2;if(!binding||typeof binding.get!=='function')return new Map();
  const saved=legacyCache.get(binding),now=Date.now();if(saved?.until>now)return saved.value;
  const value=readRegistry(env,LEGACY_KEY,false);
  legacyCache.set(binding,{until:now+300000,value});return value;
}
export async function readKrCompanyRegistry(env) {
  const binding=env?.DATA_R2;if(!binding||typeof binding.get!=='function')return new Map();
  const saved=cache.get(binding),now=Date.now();if(saved?.until>now)return saved.value;
  const value=(async()=>{const canonical=await readRegistry(env,KEY,true);return canonical.size?canonical:readKrLegacyCompanyRegistry(env);})();
  cache.set(binding,{until:now+300000,value});return value;
}
