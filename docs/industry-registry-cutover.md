# Industry registry cutover — review, not deployed

One canonical versioned snapshot; preserve the original provider industry names and
identifiers. The private R2 object is exported from the validated review DB by
`scripts/industry/export_registry.py`. No raw provider data in frontend files,
no public exposure, no automatic write or deployment. The owner-only endpoint
`/admin/industry?market=US|KR[&industry=ind_...]` is the first consumer; prices
are explicitly unavailable until the market-session snapshots are validated.

## Current coverage audit
- 11,051 instrument records; 10,473 industrial memberships, 130 unique industries.
- 155 of 162 old ticker rows match exactly. ASML, BRK.B, BRKB, GOOG, NVO, SKHY,
  TSM require verification through exact symbol mode or authorized primary source.
  No automatic alias, ADR or classification guesses.
- The raw source puts FCX and SCCO in Other Metals/Minerals. Do not silently
  create a copper industry or pretend it is the SAVE 144-industry taxonomy.
- The 11 high-level display groups are a separate, later crosswalk, not an
  arbitrary membership assignment. Keep source parent to audit the mapping.
- The existing user-facing site and prior taxonomy are not changed by this branch.

## Cutover checklist
1. Complete exact-symbol reconciliation and source/usage rights verification.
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
