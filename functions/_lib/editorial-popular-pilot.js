const dates = ['2026-12-24', '2026-12-23', '2026-12-22', '2026-12-21'];
const prefix = 'private/broadcast-popular/';
const seed = prefix + 'kr-why-alpaca-six-sources-20261221.json';
const rounds = day => day === '2026-12-21' ? [day] : [...(day >= '2026-12-24' ? [day+'@19',day] : dates.includes(day) ? [day] : []), day+'@13', day+'@11', day+'@09'];
const slotLabel = { '09':'09:00 종목뉴스', '11':'11:00 종목뉴스', '13':'13:00 종목뉴스', '19':'19:00 특징주', close:'15:30 왜 움직였나' };
const keyFor = (day, slot) => slot ? prefix + 'kr-popular-summary-' + day + '-' + slot + '.json' : day === '2026-12-21' ? seed : prefix + 'kr-popular-pilot-' + day + '.json';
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
  const seoulNow = Date.now()+9*3600000;
  const days = Array.from({length:7},(_,i)=>new Date(seoulNow-i*86400000).toISOString().slice(0,10)).filter(day=>day>='2026-12-21');
  if (requested && !days.flatMap(rounds).includes(requested)) return null;
  const sessions = days.flatMap(rounds).map(value => {
    const [day,slot] = value.split('@');
    return {value, label:day+' · '+(day==='2026-12-21' ? '이전 테스트' : slotLabel[slot || 'close'])};
  });
  for (const value of requested ? [requested] : sessions.map(s=>s.value)) {
    const [day,slot] = value.split('@');
    if (!days.includes(day)) continue;
    const object = await env.DATA_R2.get(keyFor(day,slot));
    if (!object || object.size > 262144) continue;
    const data = await object.json();
    const asOf = time(data?.rank_as_of);
    if (slot && object.size > 65536 && data?.feature_only !== true) continue;
    if (!asOf?.startsWith(day) || data.completed !== true || !Array.isArray(data.rows) ||
        (slot && data.slot !== slot) ||
        data.mode !== (slot ? 'private_admin_popular_summary' : day === '2026-12-21' ? 'private_six_source_all10' : 'private_admin_popular_pilot')) continue;
    const unique = new Set();
    const rows = data.rows.filter(row => Number.isInteger(row?.rank) && row.rank >= 1 && row.rank <= (data.feature_only===true || !slot && day !== '2026-12-21' ? 20 : 10) &&
      !unique.has(row.rank) && unique.add(row.rank)).map(row => {
      const refs = (Array.isArray(row.selected_sources) ? row.selected_sources : []).slice(0,6).map(source).filter(Boolean);
      const matched = row.name !== '삼성전자우' || (day !== '2026-12-21' && refs.length > 0);
      const reviewable = matched && refs.length > 0 && row.status === 'raw_response' && row.reply?.kind !== 'skip';
      const keyword = reviewable ? text(row.reply?.headline_keyword,100) : '';
      let lines = reviewable && Array.isArray(row.reply?.lines)
        ? (data.feature_only===true || slot ? row.reply.lines : row.reply.lines.slice(0,2)).map(line=>text(line,data.feature_only===true?1200:500)).filter(Boolean) : [];
      // The closing model can return the two sentences as one string.
      // Display the saved wording unchanged, rather than discarding it.
      if (reviewable && (data.feature_only===true || !slot && day !== '2026-12-21' && data.slot === 'close') && typeof row.reply?.lines === 'string') {
        const body = row.reply.lines.trim();
        if (body && body.toLowerCase() !== 'skip') {
          const boundary = /[.!?。！？](?=\s+\S)/u.exec(body);
          lines = data.feature_only===true ? body.split(/(?<=[.!?。！？])\s+/u).filter(Boolean) : boundary ? [body.slice(0,boundary.index+1),body.slice(boundary.index+1).trimStart()] : [body];
        }
      }
      return {rank:row.rank,name:text(row.name,80),direction:['상승','하락','보합'].includes(row.direction) ? row.direction : '',
        keyword, lines, state:!matched ? 'match_pending' : (keyword || lines.length) ? 'ready' : row.status === 'flat' ? 'flat' : 'empty',
        sources:(keyword || lines.length) ? refs : []};
    }).sort((a,b)=>a.rank-b.rank);
    return {day:value, days, sessions, rank_as_of:asOf, rows, limited:data.stopped === 'groq_http_429'};
  }
  return {day:requested || null,days,sessions,rank_as_of:null,rows:[],limited:false};
}
