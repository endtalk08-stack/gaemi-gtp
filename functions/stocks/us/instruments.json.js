import { stockSectorLabels } from '../../_lib/canonical-sector-labels.js';
import { readStockClassifications } from '../../_lib/news-stock-classification.js';
// Serve the existing R2 instrument/industry snapshot to the Pages sidebar.
// No collection, Neon query, or R2 writes.
export async function onRequestGet({ env }) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'industry_source_unavailable' }, { status: 503 });
  }

  let object;
  try {
    object = await env.DATA_R2.get('stocks/us/instruments.json');
  } catch (_) {
    return Response.json({ ok: false, error: 'industry_source_unavailable' }, { status: 503 });
  }
  if (!object) {
    return Response.json({ ok: false, error: 'industry_not_collected' }, { status: 404 });
  }

  try {
    const snapshot = await object.json();
    if (!Array.isArray(snapshot?.items)) throw new Error('invalid_snapshot');
    const registry=await readStockClassifications(env);
    const items = snapshot.items
      .filter(item => typeof item?.symbol === 'string' &&
        typeof item?.industry === 'string' && item.industry.trim())
      .map(item => ({ symbol: item.symbol, industry: registry?.lookup(item.symbol)?.industry || (registry ? "" : item.industry.trim()),...(registry?.sectorLabels(item.symbol)||stockSectorLabels(item.symbol)) })).filter(item=>item.industry);

    // Walmart's issuer lists WMT under All Other General Merchandise Stores.
    // https://stock.walmart.com/company-information
    if (!items.some(item => item.symbol === 'WMT')) {
      const row=registry?.lookup('WMT');
      if(row||!registry)items.push({ symbol: 'WMT', industry: row?.industry||'종합 소매',...(registry?.sectorLabels('WMT')||stockSectorLabels('WMT')) });
    }
    return Response.json({ ok: true, items }, {
      headers: { 'Cache-Control': 'public, max-age=300, s-maxage=300' }
    });
  } catch (_) {
    return Response.json({ ok: false, error: 'invalid_industry_snapshot' }, { status: 502 });
  }
}
