# Industry registry cutover — review, not deployed

One canonical versioned snapshot; preserve the original provider industry names and
identifiers. The private R2 object is exported from the validated review DB by
`scripts/industry/export_registry.py`. No raw provider data in frontend files,
no public exposure, no automatic write or deployment. The owner-only endpoint
`/admin/industry?market=US|KR[&industry=ind_...]` is the first consumer; prices
are explicitly unavailable until the market-session snapshots are validated.

## Current coverage audit
- 11,051 source scan records; 6 exact-symbol supplements; 11,057 unique instrument records and 10,475 industrial memberships, 130 unique industries.
- 155 of 162 old ticker rows matched the initial snapshot. Exact-symbol query
  resolved GOOG and BRK.B as stock, ASML/NVO/SKHY/TSM as DR (kept separately),
  BRKB not returned; old alias explicitly points to BRK.B, but no independent
  instrument is registered. No automatic alias or classification guesses.
- The raw source puts FCX and SCCO in Other Metals/Minerals. Do not silently
  create a copper industry or pretend it is the SAVE 144-industry taxonomy.
- The 11 user-approved high-level display groups now use the explicitly cited
  Solactive v2.0 §7.3 crosswalk: 129 industries, 10,474 stocks map to 11 sectors.
  General Government remains unassigned (one instrument). Keep the original
  provider parent and exact labels; broad sectors and detailed industries are
  separate fields. The private admin endpoint supports view=sectors, sector=ID,
  industry=ID. Widget display uses the 11 broad sectors; detailed rank and
  constituents remain accessible as separate data.
- The existing user-facing site and prior taxonomy are not changed by this branch.

## Cutover checklist
1. Exact-symbol reconciliation completed for old unmatched tickers; verify remaining upstream usage rights and wider coverage.
2. Version and back up old R2 company profiles, article tag records and static
   dictionaries. Retain existing company descriptions and source links; do not
   preserve their AI-made industry labels as active fallback.
3. Switch all ticker-label consumers to the same registry (stock-taxonomy.js
   derived compatibility, US and KR popularity, surge/close feeds, macro/alpaca
   export and Reuters, industry map). An unknown ticker must remain unclassified.
   Name-only Korean feeds need confirmed ticker identity; never guess from title.
4. Retire AI classification registration jobs on both markets only after
   replacement is tested. Historical article body, title, keyword and original
   URL must not change. Keep editorial typography dictionary separate from
   company classification.
5. Validate ETF holdings and links separately; distinguish ETF price returns from
   aggregate constituent performance. A daily close snapshot must record session,
   date, price basis and coverage; never present missing returns as zero. Replace
   strong/weak rank consumers and news generator together, with no legacy 22
   fixed count assumptions. Positive ranks cannot include negative returns.
6. Verify both desktop/mobile, private administrator endpoint and broadcast
   preview, source tags, no stale rank, no exposure of private dataset. Apply
   production cutover only after all checks and owner approval, preserve rollback.
   No ChartistMJ/HTS/auto-trading code in scope.
