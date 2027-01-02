/* Loader for US macro headlines (Fed, White House, BEA) translated to Korean (Pages Function -> R2). */
(function () {
  'use strict';
  function endpoint() {
    return ['news','broadcast'].includes(window.GaemiGTPPageMode) || document.documentElement.dataset.workspaceKind === 'editorial'
      ? '/news/macro/us?include=kr-popular' : '/news/macro/us';
  }
  const TTL = 30000;
  let rows = [];
  let fetchedAt = 0;
  let pending = null;

  function load() {
    if (fetchedAt && Date.now() - fetchedAt < TTL) return Promise.resolve(rows);
    if (pending) return pending;
    pending = fetch(endpoint(), { cache: 'no-store' })
      .then(response => (response.ok ? response.json() : null))
      .then(data => {
        if (data?.ok === true && Array.isArray(data.items)) {
          const sig = r => r && [r.id, r.title, r.keyword, r.editorial_edited ? r.body : '', r.image_url || '', r.indicator_intro || '', r.article_format || '', r.stock_classifications || [], r.related_classifications || null];
          const changed = JSON.stringify(data.items.map(sig)) !== JSON.stringify(rows.map(sig));
          rows = data.items;
          fetchedAt = Date.now();
          // Own 투자의견 / 실적 tags join the AI keyword rotation (industry map, 거래대금).
          if (changed) window.dispatchEvent(new CustomEvent('gaemi:us-news-ai', { detail: null }));
        }
        return rows;
      })
      .catch(() => rows)
      .finally(() => { pending = null; });
    return pending;
  }

  // Shaped like any other news item: the translated headline and the translated first
  // paragraph of the official release in the list (nothing else, so it can be read aloud);
  // the official link only in the detail view (기사 원문).
  // One short fixed 관련 이슈 for White House news, so the same kind of news groups together.
  const WH_ISSUES = [
    ['관세', /관세|무역|tariff|trade/i],
    ['법안 서명', /법안|법률|법으로|서명|bill|act\b/i],
    ['인사', /임명|지명|임기|이사회|지휘관|장관|대사|appoint|nominat/i],
    ['행정명령', /행정명령|명령|포고|지침|executive order|proclamation|memorand/i]
  ];
  function whiteHouseIssue(title, content) {
    const head = String(title || '');
    const hit = WH_ISSUES.find(([, re]) => re.test(head)) || WH_ISSUES.find(([, re]) => re.test(String(content || '').slice(0, 300)));
    return hit ? hit[0] : '백악관 발표';
  }

  function shape(row) {
    const summary = String(row.summary || '').trim();
    const aiBody = row.source === '개미지티피' && row.article_format === 'ai_body';
    // Own analyst/earnings news: sector and theme from the per-ticker table (functions/news/macro/us.js).
    const stockTagged = row.source === '개미지티피' && (row.category === '실적' || row.category === '투자의견');
    const krPopular = ['kr_popular_published_summary', 'kr_popular_surge', 'us_popular_surge', 'us_popular_close', 'kr_ipo'].includes(row.article_format);
    const themeClose = row.article_format === 'us_theme_close';
    const sectorWhyUp = ['us_sector_why_up','kr_sector_why_up','us_sector_why_down','kr_sector_why_down'].includes(row.article_format);
    const taxonomy = sectorWhyUp || themeClose || row.source === 'FinancialJuice' || aiBody || stockTagged || krPopular;
    const body = aiBody ? String(row.body || summary).trim() : summary;
    // White House: title and body as they are; only the 관련 이슈 is one short fixed word.
    const own = row.source === '백악관' ? { issues: [whiteHouseIssue(row.title, summary)] } : null;
    return {
      id: row.id, category: row.category, title: row.title,
      summary: aiBody ? body : (summary ? summary.split(/\n\s*\n/)[0] : ''),
      // Korean only (it is read aloud); the original is reached through the 기사 원문 link.
      body,
      ...((['bitcoin_two_sentence_summary', 'reuters_two_sentence_summary'].includes(row.article_format) || krPopular || themeClose || sectorWhyUp) ? { body: String(row.body || row.title || '').trim(), body_only: true, ai_analyzed_at: String(row.ai_analyzed_at || ''), article_format: row.article_format, provider: row.provider } : {}),
      ...(aiBody ? { ai: { alpaca: true, ...(row.provider === 'Reuters' ? {reuters:true} : {}) }, company_profiles: row.company_profiles || {},
        ai_analyzed_at: String(row.ai_analyzed_at || '') } : {}),
      source: row.source, published_at: row.published_at,
      ...(aiBody && row.main_category ? {main_category:row.main_category} : {}),
      ...(['Reuters','Quartr','BeInCrypto'].includes(row.provider) ? {provider:row.provider,main_category:row.main_category,source_published_at:row.source_published_at} : {}),
      ...(['indicator_release_pair','indicator_schedule_pair'].includes(row.article_format) ? {article_format:row.article_format} : {}),
      ...(typeof row.indicator_intro === 'string' && row.indicator_intro.trim() ? {indicator_intro:row.indicator_intro} : {}),
      ...(row.article_format === 'us_popular_close' ? {source_articles: row.source_articles || [], related_members: row.related_members || []} : {}),
      ...(themeClose || sectorWhyUp ? {source_articles: row.source_articles || []} : {}),
      ...(themeClose && ['up','down'].includes(row.theme_movement) ? {theme_movement:row.theme_movement} : {}),
      ...(sectorWhyUp ? {main_category:'업종',market:row.market,session_date:row.session_date,sector_code:row.sector_code,sector_name:row.sector_name} : {}),
      ...(krPopular ? {stock_name: String(row.stock_name || '').trim(),company_profiles: row.company_profiles || {}} : {}),
      ...(row.editorial_edited ? { editorial_edited: true } : {}),
      ...(row.editorial_manual ? { editorial_manual: true, image_url: row.image_url || '' } : {}),
      ...(row.source === 'FinancialJuice' ? { rule_category: String(row.rule_category || '') } : {}),
      ...(taxonomy && Array.isArray(row.related_sectors) && row.related_sectors.length
        ? { related_sectors: row.related_sectors.filter(x => typeof x === 'string' && x.trim()) } : {}),
      ...(taxonomy && Array.isArray(row.related_themes) && row.related_themes.length
        ? { related_themes: row.related_themes.filter(x => typeof x === 'string' && x.trim()) } : {}),
      ...(Array.isArray(row.stock_classifications) ? {stock_classifications:row.stock_classifications} : {}),
      ...(row.related_classifications ? {related_classifications:row.related_classifications} : {}),
      translated_at: String(row.translated_at || ''), time: '', url: row.url,
      // 관련 종목 / 이슈 / 시장 labelled on the server by fixed rules (backend/news_rules.py).
      tickers: (Array.isArray(row.tickers) ? row.tickers : []).map(t => '$' + String(t).replace(/^\$/, '')),
      issues: own ? own.issues : (Array.isArray(row.issues) ? row.issues : []),
      markets: Array.isArray(row.markets) ? row.markets : [], industries: sectorWhyUp && Array.isArray(row.industries) ? row.industries : [],
      // Short Toss-style label for boards (empty when no rule fits).
      keyword: typeof row.keyword === 'string' ? row.keyword : ''
    };
  }

  // Shaped like any other news item (the official link only in the detail view, 기사 원문).
  function newsItems() {
    return rows.map(shape);
  }

  window.GaemiGTPUsMacroNews = { load, newsItems, shape, rows: () => rows };
}());
