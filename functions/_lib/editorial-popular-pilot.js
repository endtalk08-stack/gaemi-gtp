const dates = ['2026-12-24', '2026-12-23', '2026-12-22', '2026-12-21'];
const prefix = 'private/broadcast-popular/';
const seed = prefix + 'kr-why-alpaca-six-sources-20261221.json';
const keyFor = day => day === '2026-12-21' ? seed : prefix + 'kr-popular-pilot-' + day + '.json';
function text(val, max) { return typeof val === 'string' ? val.trim().slice(0, max) : ''; }
function time(val) { return typeof val === 'string' && Number.isFinite(Date.parse(val)) ? val : null; }
function source(row) {
  try {
    const url = new URL(row.url);
    if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password) return null;
    return {title:text(row.title,180) || url.hostname,url:url.href.slice(0,2048)};
  } catch {return null;}
}
export async function readPopularPilot(env, requested) {
  if (requested && !dates.includes(requested)) return null;
  const todayInSeoul = new Date(Date.now() + 9 * 3600000).toISOString().slice(0,10);
  const days = dates.filter(day => day <= todayInSeoul);
  for (const day of requested ? [requested] : days) {
    const object = await env.DATA_R2.get(keyFor(day));
    if (!object || object.size > 65536) continue;
    const data = await object.json();
    const asOf = time(data?.rank_as_of);
    if (!asOf?.startsWith(day) || data.completed !== true || !Array.isArray(data.rows) ||
        data.mode !== (day === '2026-12-21' ? 'private_six_source_all10' : 'private_admin_popular_pilot')) continue;
    const unique = new Set();
    const rows = data.rows.filter(row => Number.isInteger(row?.rank) && row.rank >= 1 && row.rank <= 10 &&
      !unique.has(row.rank) && unique.add(row.rank)).map(row => {
      const refs = (Array.isArray(row.selected_sources) ? row.selected_sources : []).slice(0,6).map(source).filter(Boolean);
      const matched = row.name !== '삼성전자우' || (day !== '2026-12-21' && refs.length > 0);
      const reviewable = matched && refs.length > 0 && row.status === 'raw_response' && row.reply?.kind !== 'skip';
      const keyword = reviewable ? text(row.reply?.headline_keyword,100) : '';
      const lines = reviewable && Array.isArray(row.reply?.lines)
        ? row.reply.lines.slice(0,2).map(line=>text(line,500)).filter(Boolean) : [];
      return {rank:row.rank,name:text(row.name,80),direction:['상승','하락','보합'].includes(row.direction) ? row.direction : '',
        keyword, lines, state:!matched ? 'match_pending' : (keyword || lines.length) ? 'ready' : row.status === 'flat' ? 'flat' : 'empty',
        sources:(keyword || lines.length) ? refs : []};
    }).sort((a,b)=>a.rank-b.rank);
    return {day, days, rank_as_of:asOf, rows, limited:data.stopped === 'groq_http_429'};
  }
  return {day:requested || null,days,rank_as_of:null,rows:[],limited:false};
}
