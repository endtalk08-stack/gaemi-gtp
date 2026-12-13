// Cloudflare Pages: serve the daily US TOP20 AI move analysis written to R2 by
// the DigitalOcean job (backend/us_news_ai_daily.py). Read-only.
const OBJECT_KEY = 'news/ai/us/TOP20.json';
const SYMBOL = /^[A-Z][A-Z0-9.-]{0,14}$/;
const text = (value, max) => (typeof value === 'string' ? value.trim().slice(0, max) : '');
const number = value => (typeof value === 'number' && Number.isFinite(value) ? value : null);

// Keep legacy compact tags readable; new AI tags retain their own natural spacing.
const LEGACY_TAG_LABELS = new Map([
  ['#엔비디아CEO반도체우회반출증언', '#엔비디아 CEO 반도체 우회 반출 증언']
]);
const issueTag = value => {
  const tag = text(value, 42);
  return LEGACY_TAG_LABELS.get(tag) || tag;
};

function cleanItem(raw) {
  if (!raw || typeof raw !== 'object' || !SYMBOL.test(String(raw.symbol || ''))) return null;
  const status = raw.status === 'ok' ? 'ok' : raw.status === 'no_news' ? 'no_news' : null;
  if (!status) return null;
  const item = {
    status, symbol: raw.symbol, name: text(raw.name, 60) || raw.symbol,
    rank: Number.isInteger(raw.rank) ? raw.rank : null,
    price: number(raw.price), change_pct: number(raw.change_pct),
    generated_at: text(raw.generated_at, 40)
  };
  if (status === 'ok') {
    if (!Array.isArray(raw.stories) && raw.type === 'news' && !text(raw.headline || raw.news_headline, 80)) return null;
    const rawStories = Array.isArray(raw.stories) ? raw.stories : [{
      type: raw.type === 'news' ? 'issue' : 'reason',
      tag: '#' + text(raw.headline_keyword, 36).replace(/^#+/, ''),
      lines: Array.isArray(raw.lines) ? raw.lines.slice(0, 2) : [],
      hashtags: Array.isArray(raw.keywords)
        ? raw.keywords.filter(k => k !== raw.headline_keyword).map(k => '#' + text(k, 36).replace(/^#+/, ''))
        : []
    }];
    const stories = rawStories.slice(0, 2).map(story => {
      if (!story || !['reason', 'issue'].includes(story.type)) return null;
      const tag = issueTag(story.tag);
      const lines = Array.isArray(story.lines) ? story.lines.map(line => text(line, 220)).filter(Boolean) : [];
      const hashtags = Array.isArray(story.hashtags)
        ? story.hashtags.map(value => text(value, 42)).filter(value => value.startsWith('#')) : [];
      if (!tag.startsWith('#') || lines.length < 2 || lines.length > 3) return null;
      const cleaned = { type: story.type, tag, lines, hashtags };
      // Pass only the publication time; source URLs and titles remain private.
      const times = (Array.isArray(story.sources) ? story.sources : [])
        .map(source => Date.parse(source?.published_at)).filter(Number.isFinite);
      if (times.length) cleaned.published_at = new Date(Math.max(...times)).toISOString();
      return cleaned;
    }).filter(Boolean);
    if (!stories.length) return null;
    item.stories = stories;
    // Every keyword the AI gave (owner 2026-12-05: all of them shown).
    if (Array.isArray(raw.keywords)) {
      const keywords = raw.keywords.filter(k => typeof k === 'string').map(k => k.trim().replace(/^#+/, '').trim()).filter(Boolean);
      if (keywords.length) item.keywords = keywords;
    }
  }
  const industry = text(raw.industry, 40);
  if (industry) item.industry = industry;
  return item;
}

export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'analysis_source_unavailable', items: [] }, { status: 503 });
  }
  let object;
  try {
    object = await env.DATA_R2.get(OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'analysis_source_unavailable', items: [] }, { status: 503 });
  }
  if (!object) {
    // Not generated yet: the widget shows when the next analysis runs.
    return Response.json({ ok: true, exchange_day: null, generated_at: null, items: [] },
      { headers: { 'Cache-Control': 'public, max-age=60, s-maxage=60' } });
  }
  try {
    const data = await object.json();
    if (data?.ok !== true || !Array.isArray(data.items)) throw new Error('invalid_snapshot');
    const items = data.items.map(cleanItem).filter(row => row && Date.parse(row.generated_at) >= Date.now() - 86400000);
    return Response.json({
      ok: true, exchange_day: text(data.exchange_day, 10) || null,
      generated_at: text(data.generated_at, 40) || null,
      complete: data.complete !== false, items
    }, { headers: { 'Cache-Control': 'public, max-age=60, s-maxage=60' } });
  } catch (_) {
    return Response.json({ ok: false, error: 'invalid_analysis_snapshot', items: [] }, { status: 502 });
  }
}
