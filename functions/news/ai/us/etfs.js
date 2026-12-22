// Public read-only ETF metadata: constituent weights are dated snapshots, not price data.
import { US_ETF_REGISTRY } from '../../../_lib/us-etf-profiles.js';
export async function onRequestGet() {
  return Response.json({ ok: true, ...US_ETF_REGISTRY }, { headers: { 'Cache-Control': 'public, max-age=300, s-maxage=300' } });
}
