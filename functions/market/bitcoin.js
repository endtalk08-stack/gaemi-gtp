// Public exchange quotes. Currency is an allowlist, never an arbitrary proxy URL.
export async function onRequestGet({ request }) {
  const currency = new URL(request.url).searchParams.get('currency');
  if (!['USD', 'KRW'].includes(currency)) return Response.json({ ok: false, error: 'invalid_currency' }, { status: 400 });
  try {
    const usd = currency === 'USD';
    const response = await fetch(usd
      ? 'https://api.exchange.coinbase.com/products/BTC-USD/stats'
      : 'https://api.upbit.com/v1/ticker?markets=KRW-BTC',
    { signal: AbortSignal.timeout(6000), headers: { Accept: 'application/json' }, cf: { cacheTtl: 5, cacheEverything: true } });
    if (!response.ok) throw new Error('exchange_unavailable');
    const data = await response.json(), row = usd ? data : data?.[0];
    const price = Number(usd ? row?.last : row?.trade_price);
    const open = Number(usd ? row?.open : row?.prev_closing_price);
    if (!Number.isFinite(price) || price <= 0 || !Number.isFinite(open) || open <= 0) throw new Error('invalid_quote');
    const timestamp = usd ? null : Number(row.trade_timestamp);
    if (!usd && (!Number.isFinite(timestamp) || timestamp <= 0)) throw new Error('invalid_time');
    return Response.json({ ok: true, currency, source: usd ? 'Coinbase' : 'Upbit', price,
      change_pct: (price / open - 1) * 100, change_basis: usd ? '24h' : 'UTC day',
      // Coinbase stats has no last-trade time: retrieval time is labelled separately.
      quote_at: usd ? null : new Date(timestamp).toISOString(), retrieved_at: new Date().toISOString() },
    { headers: { 'Cache-Control': 'public, max-age=5, s-maxage=5' } });
  } catch (_) {
    return Response.json({ ok: false, error: 'bitcoin_unavailable' },
      { status: 502, headers: { 'Cache-Control': 'no-store' } });
  }
}
