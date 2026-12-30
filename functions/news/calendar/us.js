import { readKrIpoSchedule } from '../../_lib/kr-ipo-public.js';
// Cloudflare Pages: US economic calendar for the 주요일정 widget, written to R2 by the
// DigitalOcean job backend/us_econ_calendar.py: TradingView economic releases and earnings,
// plus official Fed speech, testimony, FOMC minutes and press-conference schedule rows. Read-only.
const OBJECT_KEY = 'news/stocks/us/ECONCAL.json';
const CACHE = { 'Cache-Control': 'public, max-age=15, s-maxage=15' };
const text = (value, max) => (typeof value === 'string' ? value.trim().slice(0, max) : '');
const value = v => (typeof v === 'string' && /^[-+0-9.,%KMBT]{1,16}$/.test(v.trim()) ? v.trim() : null);

function cleanItem(raw) {
  const title = text(raw?.title, 70);
  const time = text(raw?.time, 40);
  if (!title || Number.isNaN(Date.parse(time))) return null;
  if (raw.kind === 'earnings_call') {
    return {id:text(raw.id,40),kind:'earnings_call',time,title,
      ticker:text(raw.ticker,15),detail:text(raw.detail,150),source:'TradingView'};
  }
  if (raw.kind === 'fed_event') {
    const eventType = ['fomc_press_conference', 'fomc_minutes', 'testimony', 'speech'].includes(raw.event_type) ? raw.event_type : null;
    if (!eventType) return null;
    return {
      id: text(raw.id, 40), kind: 'fed_event', event_type: eventType, time, title,
      speaker: text(raw.speaker, 80), detail: text(raw.detail, 600), source: '연준 공식 일정'
    };
  }
  if (raw.kind === 'president_event') {
    return { id: text(raw.id, 40), kind: 'president_event', time, title,
      detail: text(raw.detail, 600), source: 'Roll Call' };
  }
  if (raw.kind === 'earnings') {
    return {
      id: text(raw.id, 40), kind: 'earnings', time, title,
      session: raw.session === 'before' || raw.session === 'after' ? raw.session : null,
      // TradingView's clock is only a stand-in (시간 미정); the date is still right.
      time_tbd: raw.time_tbd === true,
      eps_actual: value(raw.eps_actual), eps_forecast: value(raw.eps_forecast)
    };
  }
  if (raw.kind === 'dividend' || raw.kind === 'ipo') {
    // 배당: actual = this dividend, previous = the last one. IPO: actual = offer price, forecast = range.
    return {
      id: text(raw.id, 40), kind: raw.kind, time, title,
      actual: value(raw.actual), forecast: value(raw.forecast), previous: value(raw.previous)
    };
  }
  const periods = Array.isArray(raw.periods) && raw.periods.length === 2 && raw.periods[0]?.period === '전월비' && raw.periods[1]?.period === '전년비'
    ? raw.periods.map(r=>({period:r.period,actual:value(r.actual),forecast:value(r.forecast),previous:value(r.previous)})) : null;
  return {
    ...(periods ? {periods} : {}),
    id: text(raw.id, 20), time, title, importance: raw.importance === 3 ? 3 : 2,
    actual: value(raw.actual), forecast: value(raw.forecast), previous: value(raw.previous)
  };
}

async function readCallNotices(env) {
  try {
    const object=await env.DATA_R2.get('news/stocks/us/EARNINGSCALLS.json');
    if (!object) return [];
    const data=await object.json();
    if (data?.ok !== true || data.provider !== 'Quartr' || data.publication_enabled !== true || !Array.isArray(data.events)) return [];
    return data.events.filter(x=>x?.kind==='earnings_call').slice(-400).map(cleanItem).filter(Boolean);
  } catch (_) { return []; }
}
export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'calendar_unavailable', items: [] }, { status: 503 });
  }
  let object;
  try {
    object = await env.DATA_R2.get(OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'calendar_unavailable', items: [] }, { status: 503 });
  }
  const krIpo = await readKrIpoSchedule(env);
  const callNotices = await readCallNotices(env);
  if (!object) return Response.json({ ok: true, generated_at: null, items: [...krIpo,...callNotices].sort((a,b)=>Date.parse(a.time)-Date.parse(b.time)) }, { headers: CACHE });
  try {
    const data = await object.json();
    if (data?.ok !== true || !Array.isArray(data.items)) throw new Error('invalid');
    const base=data.items.map(cleanItem).filter(Boolean).slice(0,400);
    const items=krIpo.length || callNotices.length ? [...base,...krIpo,...callNotices].sort((a,b)=>Date.parse(a.time)-Date.parse(b.time)) : base;
    return Response.json({ ok: true, generated_at: text(data.generated_at, 40) || null, items }, { headers: CACHE });
  } catch (_) {
    return Response.json({ ok: false, error: 'invalid_calendar', items: [] }, { status: 502 });
  }
}
