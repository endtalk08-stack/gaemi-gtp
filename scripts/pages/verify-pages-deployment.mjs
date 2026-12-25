import fs from 'node:fs/promises';
import { collectLocalAssets } from './pages-assets.mjs';

const rawBase = process.argv[2];
if (!rawBase) throw new Error('Usage: node scripts/pages/verify-pages-deployment.mjs <deployment-url>');
const base = new URL(rawBase);
base.pathname = base.pathname.endsWith('/') ? base.pathname : base.pathname + '/';
base.search = '';
base.hash = '';
// Cloudflare Access (login lock): a service token, when configured, lets the
// check through. Without one, a locked site is reported and skipped.
const accessHeaders = {};
if (process.env.CF_ACCESS_CLIENT_ID && process.env.CF_ACCESS_CLIENT_SECRET) {
  accessHeaders['CF-Access-Client-Id'] = process.env.CF_ACCESS_CLIENT_ID;
  accessHeaders['CF-Access-Client-Secret'] = process.env.CF_ACCESS_CLIENT_SECRET;
}
const probe = await fetch(base, {
  headers: { 'cache-control': 'no-cache', ...accessHeaders },
  signal: AbortSignal.timeout(20000)
});
const probeBody = await probe.text();
if (/cloudflareaccess\.com/i.test(probe.url) || /Cloudflare Access|cloudflareaccess\.com/i.test(probeBody)) {
  if (Object.keys(accessHeaders).length) {
    console.error('Cloudflare Access rejected the service token at ' + base.origin + '.');
    process.exit(1);
  }
  console.log('::warning::' + base.origin + ' is behind Cloudflare Access and no service token is set; asset verification skipped.');
  process.exit(0);
}
const assets = await collectLocalAssets();
const failures = [];
let verified = 0;
const concurrency = 6;
for (let start = 0; start < assets.length; start += concurrency) {
  const batch = assets.slice(start, start + concurrency);
  await Promise.all(batch.map(async asset => {
    const url = new URL(asset.relative, base);
    try {
      const response = await fetch(url, {
        headers: { 'cache-control': 'no-cache', ...accessHeaders },
        signal: AbortSignal.timeout(20000)
      });
      if (!response.ok) throw new Error('HTTP ' + response.status);
      const actual = Buffer.from(await response.arrayBuffer());
      const expected = await fs.readFile(asset.absolute);
      if (!actual.equals(expected)) throw new Error('deployed bytes differ from checked-out source');
      verified += 1;
    } catch (error) {
      failures.push(asset.relative + ': ' + error.message);
    }
  }));
}
if (failures.length) {
  console.error('Deployment asset verification failed (' + failures.length + '/' + assets.length + '):');
  for (const failure of failures) console.error(' - ' + failure);
  process.exit(1);
}
console.log('Verified all ' + verified + ' deployed frontend files byte-for-byte at ' + base.origin + '.');

// Verify both ETF-backed broadcast routes through the same authenticated production origin.
if (base.origin === 'https://gaemigtp-main.pages.dev') {
  for(const [market,count,source] of [['kr',17,'kis:etf-multprice+component-stock-price'],['us',22,'kis:regular-etf+registered-cap-holdings']]){
    const url=new URL('/market/us-industries?view='+market+'-etf-ranks',base);
    const response=await fetch(url,{headers:{'cache-control':'no-cache',...accessHeaders},signal:AbortSignal.timeout(45000)});
    const data=await response.json(),strong=data.items?.slice(0,3),weak=data.weak_items;
    const rows=[...(strong||[]),...(weak||[])];
    if(!response.ok||data.ok!==true||data.market!==market||data.source!==source||data.sector_count!==count||data.valid_count!==count||
       strong?.length!==3||weak?.length!==3||rows.some((r,i)=>r.rank!==[1,2,3,count,count-1,count-2][i]||!Number.isFinite(r.change_pct)||r.stocks?.length!==3||r.stocks.some(s=>!Number.isFinite(s.change_pct)))||
       (market==='kr'&&(!Array.isArray(data.benchmarks)||data.benchmarks.length!==3||Object.keys(data.fixed_quotes||{}).length!==30)))throw new Error(market+' ETF rank response invalid');
    console.log('ETF_RANK_ROUTE_OK='+JSON.stringify({market,groups:rows.length,stocks:rows.reduce((n,r)=>n+r.stocks.length,0),session_date:data.session_date,stale:data.stale}));
  }
}
