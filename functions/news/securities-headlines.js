// The existing DigitalOcean Google News RSS job writes this feed to R2.
const OBJECT_KEY = 'news/stocks/us/HEADLINES.json';
const STOCK = /코스피|코스닥|증시|증권|주식시장|주식투자|나스닥|다우지수|S&P\s*500|(?<![가-힣])주가|목표주가|시가총액|시총|상장폐지|상장기업|공모주|기업공개|\b(?:ETF|IPO|NYSE)\b|순매수|순매도|자사주|배당주|배당금|주주환원|증안펀드|투자의견/i;
const CORPORATE = /(?:반도체|AI|인공지능|자동차|바이오|제약|로봇|배터리|조선|방산|기업|상장사|삼성전자|SK하이닉스|엔비디아|테슬라|애플|마이크로소프트|브로드컴).{0,45}(?:실적|영업이익|매출|수주|공시|공급계약|투자계획|인수합병|증설)|(?:실적|영업이익|매출|수주|공시|공급계약|인수합병).{0,35}(?:반도체|AI|인공지능|자동차|바이오|제약|로봇|배터리|기업|상장사|삼성전자|SK하이닉스|엔비디아|테슬라|애플|마이크로소프트|브로드컴)/i;
const NONMARKET = /프로야구|프로축구|골프대회|연예인|방송인|드라마|예능|가수|배우|사건[· ]?사고|살인|음주운전|교통사고|날씨|운세|로또/;
const STRONG_MARKET = /코스피|코스닥|증시|주식시장|나스닥|목표주가|(?<![가-힣])주가|시총|시가총액|\b(?:ETF|IPO)\b|영업이익|매출|공시|상장/i;

const PRICE_MOVE_REASON_QUESTION = /(?:상승|하락|급등|급락|반등|반락|오르|내리|오른|내린)[^?？.!…]{0,18}(?:이유|까닭)\s*(?:는|가\s*뭘까|가\s*뭔가요)?\s*[?？]|왜\s*[^?？.!…]{0,12}(?:(?:상승|하락|급등|급락|반등|반락)(?:했나|하나|했을까|할까|하는가)|(?:오르|내리|떨어지)(?:나|는가)|(?:올랐|내렸|떨어졌)(?:나|을까))\s*[?？]/;

export function cleanItems(items, now = Date.now()) {
  return (Array.isArray(items) ? items : []).flatMap(item => {
    const title = typeof item?.title === 'string' ? item.title.trim() : '';
    const source = typeof item?.source === 'string' ? item.source.trim() : '';
    const suffix = source ? ' - ' + source : '';
    const headline = suffix && title.endsWith(suffix) ? title.slice(0, -suffix.length).trim() : title;
    const published = Date.parse(item?.published_at);
    if (!headline || PRICE_MOVE_REASON_QUESTION.test(headline) || !Number.isFinite(published) || published < now - 86400000 || published > now + 300000) return [];

    const subject = headline.replace(/(?:이번|지난|다음|첫|둘째|마지막)\s*주가(?=\s|$)/g, '');
    if (NONMARKET.test(subject) && !STRONG_MARKET.test(subject)) return [];
    if (!STOCK.test(subject) && !CORPORATE.test(subject)) return [];
    return [{ title: headline, ...(source ? { source } : {}), published_at: item.published_at }];
  }).sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at)).slice(0, 30);
}

export async function onRequestGet({ env }) {
  try {
    const object = await env.DATA_R2.get(OBJECT_KEY);
    const feed = object ? await object.json() : null;
    return Response.json({ items: cleanItems(feed?.items) }, {
      headers: { 'Cache-Control': 'public, max-age=60' },
    });
  } catch (_) {
    return Response.json({ items: [] }, { status: 502 });
  }
}
