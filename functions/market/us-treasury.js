// Cloudflare Pages: US Treasury 2-year and 10-year yields (daily par yield curve, official
// end-of-day data from home.treasury.gov). Delayed by design: one value per trading day.
const SOURCE = 'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/';
const KEEP = 30;

export function parseCurve(csv) {
  const lines = String(csv || '').trim().split(/\r?\n/);
  if (lines.length < 2) return [];
  const head = lines[0].split(',').map(h => h.replace(/"/g, '').trim());
  const col = name => head.indexOf(name);
  const d = col('Date'), y2 = col('2 Yr'), y10 = col('10 Yr');
  if (d < 0 || y2 < 0 || y10 < 0) return [];
  const rows = [];
  for (const line of lines.slice(1)) {
    const cells = line.split(',');
    const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec((cells[d] || '').trim());
    const two = Number(cells[y2]), ten = Number(cells[y10]);
    if (!m || !cells[y2] || !cells[y10] || !Number.isFinite(two) || !Number.isFinite(ten)) continue;
    rows.push({ date: `${m[3]}-${m[1]}-${m[2]}`, y2: two, y10: ten });
  }
  return rows.sort((a, b) => a.date.localeCompare(b.date));
}

async function year(y) {
  const url = SOURCE + y + '/all?type=daily_treasury_yield_curve&field_tdr_date_value=' + y + '&_format=csv';
  const response = await fetch(url, {
    headers: { 'User-Agent': 'gaemiGTP/1.0' }, signal: AbortSignal.timeout(5000), cf: { cacheTtl: 1800, cacheEverything: true }
  });
  if (!response.ok) throw new Error('treasury_http_' + response.status);
  return parseCurve(await response.text());
}

// The new year's CSV may be empty or time out before its first trading day.
// Fetch the two relevant years concurrently during the carry-over period,
// so a new-year outage cannot hide the previous trading day's official yield.
export async function loadCurve(now = new Date(), fetchYear = year) {
  const current = now.getUTCFullYear();
  let rows;
  if (now.getUTCMonth() < 2) {
    const [recent, previous] = await Promise.all([
      fetchYear(current).catch(() => []),
      fetchYear(current - 1).catch(() => [])
    ]);
    rows = recent.length >= KEEP ? recent : [...previous, ...recent];
  } else {
    rows = await fetchYear(current);
    if (rows.length < KEEP) rows = [...(await fetchYear(current - 1).catch(() => [])), ...rows];
  }
  return rows.slice(-KEEP);
}

export async function onRequestGet() {
  try {
    const rows = await loadCurve();
    if (rows.length < 2) throw new Error('treasury_empty');
    return Response.json({ ok: true, source: 'U.S. Treasury', rows },
      { headers: { 'Cache-Control': 'public, max-age=600, s-maxage=600' } });
  } catch (_) {
    return Response.json({ ok: false, error: 'treasury_unavailable', rows: [] }, { status: 502 });
  }
}
