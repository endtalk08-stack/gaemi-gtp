import { krPopularCompanyMetadata } from './kr-popular-company-profiles.js';
import { readKrCompanyRegistry } from './kr-company-registry.js';
const missingProfile = name => typeof name === 'string' && !krPopularCompanyMetadata(name).tickers;
function companyMetadata(name, registry) { const saved=krPopularCompanyMetadata(name); return saved.tickers ? saved : (registry.get(name) || {}); }
// Owner-approved AI wording from the 14:39-ranked run; Samsung preferred shares are excluded.
const publishedAt = '2026-12-21T16:49:00+09:00';
const articles = [
  [
    "005930",
    "삼성전자",
    "HBM 점유율 1위 전망",
    "삼성전자는 2027년 고대역폭메모리(HBM) 출하량 점유율이 40%로 상승해 세계 1위를 차지할 것으로 예상된다.",
    "시장조사업체 카운터포인트리서치의 분석에 따르면 현재 1위인 SK하이닉스와의 격차가 9%포인트로 확대돼 투자 심리가 강화되고 있다.",
    "https://www.srtimes.kr/news/articleView.html?idxno=220965"
  ],
  [
    "053800",
    "안랩",
    "수출탑 수상과 양자보안 대응 기대감",
    "안랩은 2000만 달러 수출 실적을 인정받아 수출 탑 및 특별 탑을 수상했으며, 이는 해외 매출 확대 기대감으로 주가를 끌어올렸다.",
    "동시에 금융당국의 양자보안 대응 기대감이 보안주 전반에 긍정적인 영향을 미쳐 안랩의 상승세를 더욱 견고히 했다.",
    "https://www.job-post.co.kr/news/articleView.html?idxno=246732"
  ],
  [
    "",
    "엔키화이트햇",
    "해외 수주 확대",
    "엔키화이트햇은 17일 해외 보안업체와 140만달러(약 18억9112만원) 규모의 취약점 발굴 계약을 체결해 매출 성장 기대감이 고조됐다.",
    "동일 일자에 보안주 전반이 강세를 보이며 주가가 9만7000원까지 상승, 이는 해외 수주와 보호예수 해제 물량에 대한 투자심리 반영이다",
    "https://www.job-post.co.kr/news/articleView.html?idxno=246742"
  ],
  [
    "",
    "삼미금속",
    "창원 생산시설 증설",
    "삼미금속은 선박 엔진 부품 수요에 대응해 창원 생산시설을 증설하고 있어 투자자들의 기대감이 고조됐다.",
    "증설 설비가 연말~내년 초 가동될 전망이며, 이에 따라 주가가 급등세를 보이고 있다.",
    "https://www.job-post.co.kr/news/articleView.html?idxno=246756"
  ],
  [
    "",
    "페스카로",
    "자동차·로봇 보안주 부각",
    "페스카로는 자동차와 로봇 사이버보안 사업에 대한 기대감이 커지면서 21일 거래시간에 13% 이상 급등했다.",
    "특히 개인 투자자 매수세가 크게 늘어나고, 단기과열종목 지정예고가 발표돼 거래량이 전일 대비 2배 이상 급증했다.",
    "https://www.job-post.co.kr/news/articleView.html?idxno=246820"
  ],
  [
    "000660",
    "SK하이닉스",
    "투자 확대 전망",
    "SK하이닉스는 2026년 고성능 AI 메모리 수요 급증에 대응해 연간 투자액을 40조원대 상한선으로 확대한다는 계획을 발표했다.",
    "삼성전자의 투자 확대와 맞물려 양사는 올해 총 120조원 규모의 반도체 설비 투자를 진행해 메모리 시장 점유율 확대를 목표로 하고 있다.",
    "https://www.koreaherald.com/article/10976134?ref=naver",
    "2026-12-21T17:49:00+09:00"
  ],
  [
    "005380",
    "현대차",
    "경영 체질 개선 기대감",
    "현대차는 내년 승용차 17종에 원격 진단 기술을 확대 적용해 정비 효율성을 높일 계획이라고 20일 발표했다.",
    "동시에 중국 사업과 통상·노무 대응 조직을 재편해 경영 체질 개선 기대감이 반영돼 주가가 10% 급등했다.",
    "https://www.getnews.co.kr/news/articleView.html?idxno=891446",
    "2026-12-21T17:49:00+09:00"
  ],
  [
    "",
    "인터엑스",
    "코스닥 상장·기관 순매도",
    "인터엑스는 21일 코스닥에 기술특례 상장하면서 공모가 대비 150% 이상 급등했으며, 이는 신규 상장에 대한 투자 수요가 집중된 결과다.",
    "동일 거래일에 기관 투자자들의 순매도 흐름이 인터엑스에 집중되면서, 상장 첫날 거래량과 등락률이 크게 확대되었다",
    "https://www.dongascience.com/news/view/81503",
    "2026-12-21T17:49:00+09:00"
  ],
  [
    "",
    "다비오",
    "공모가 대비 하락",
    "다비오는 상장 후 두 번째 거래일에 전일 대비 8.75% 하락한 2만5550원에 거래되며, 공모가 대비 155.5% 높은 수준에서 조정세를 보였다.",
    "코스닥 장 초반에도 다비오는 7.86% 하락한 2만5800원으로 거래돼, 초기 투자 열기가 식으며 수익 실현 매물이 늘어난 것으로 풀이된다.",
    "https://www.job-post.co.kr/news/articleView.html?idxno=246753",
    "2026-12-21T17:49:00+09:00"
  ]
];
export function krPopularPublished(now = Date.now()) {
  return articles.flatMap(([ticker, name, keyword, first, second, url, at = publishedAt], i) => {
    const published = Date.parse(at);
    if (now < published || now - published >= 86400000) return [];
    const body = first + '\n\n' + second;
    return {
      id:'macro:kr-popular-20261221-'+(i+1), category:'종목', source:'개미지티피', provider:'국내 인기순위',
      stock_name:name, title:name+' · '+keyword, body, summary:body, body_only:true, article_format:'kr_popular_published_summary',
      keyword, headline_keyword:keyword, issues:[keyword], tickers:ticker ? [ticker] : [],
      url, published_at:at, markets:[], ...krPopularCompanyMetadata(name)
    };
  });
}

export async function readKrPopularIntraday(env, now = Date.now()) {
  if (env?.KR_POPULAR_PUBLIC_NEWS_ENABLED === 'false') return [];
  try {
    const obj=await env.DATA_R2.get('news/stocks/kr/POPULAROWN.json');
    if (!obj || obj.size>262144) return [];
    const data=await obj.json();
    if (data?.ok!==true || data.publication_enabled!==true ||
        data.mode!=='kr_popular_intraday_public' || !Array.isArray(data.items)) return [];
    const registry=data.items.some(r=>r && Date.parse(r.published_at)<=now && now-Date.parse(r.published_at)<86400000 && missingProfile(r.stock_name)) ? await readKrCompanyRegistry(env) : new Map();
    const seen=new Set();
    return data.items.slice(0,40).flatMap(r=>{
      // Reviewed bad records only: mixed Hancom issuers, previous-day Hyundai price,
      // repeat listings/prices for DestinPower and repeated AhnLab award.
      if ([
        'kr-popular-intraday-2026-12-22-11-10', 'kr-popular-intraday-2026-12-22-09-4',
        'kr-popular-intraday-2026-12-22-11-1', 'kr-popular-intraday-2026-12-22-13-2',
        'kr-popular-intraday-2026-12-22-13-7'
      ].includes(r?.id)) return [];
      const legacyId = /^kr-popular-intraday-\d{4}-\d{2}-\d{2}-(?:(?:09|11|13)-(?:[1-9]|10)|close-(?:[1-9]|1[0-9]|20))$/;
      const featureId = /^kr-popular-intraday-\d{4}-\d{2}-\d{2}-(?:10|11|12|13|14|16|18|19|20|close)-(?:[1-9]|1[0-9]|20)$/;
      const feature = r?.feature_only===true;
      if (!r || typeof r.id!=='string' || seen.has(r.id) ||
          (feature ? !featureId.test(r.id) || !Number.isFinite(r.change_pct) || Math.abs(r.change_pct)<10 : !legacyId.test(r.id))) return [];
      const at=Date.parse(r.published_at);
      if (!Number.isFinite(at) || at>now || now-at>=86400000 || r.published_at<'2026-12-22') return [];
      if (typeof r.stock_name!=='string' || !r.stock_name.trim() || r.stock_name.length>80 ||
          typeof r.keyword!=='string' || !r.keyword.trim() || r.keyword.length>100 ||
          !Array.isArray(r.lines) || (r.lines.length<1 || (!feature && r.id.includes("-close-") && r.lines.length!==2)) ||
          !r.lines.every(s=>typeof s==='string'&&s.trim()&&s.length<=(feature?1200:450)) ||
          (feature && r.lines.reduce((n,s)=>n+s.length,0)>3000)) return [];
      let url;
      try {url=new URL(r.url);} catch {return [];}
      if (!['https:','http:'].includes(url.protocol)||url.username||url.password||url.href.length>2048) return [];
      const body=r.lines.join('\n\n'), name=r.stock_name, keyword=r.keyword;
      const title=feature && typeof r.title==='string' && r.title.trim() && r.title.length<=180 ? r.title.trim() : name+' · '+keyword;
      seen.add(r.id);
      return [{...(Array.isArray(r.article_related_labels)?{article_related_labels:r.article_related_labels}:{}),id:'macro:'+r.id,category:feature?(r.change_pct>0?'왜 올랐어?':'왜 하락했어?'):'종목',source:'개미지티피',provider:'국내 인기순위',
        stock_name:name,title,body,summary:body,body_only:true,article_format:'kr_popular_published_summary',
        keyword,headline_keyword:keyword,issues:[keyword],tickers:[],markets:[],url:url.href,published_at:r.published_at,
        ai_analyzed_at:Number.isFinite(Date.parse(r.ai_analyzed_at))?r.ai_analyzed_at:r.published_at,...companyMetadata(name, registry)}];
    });
  } catch {return [];}
}

const SURGE_KEY = 'news/stocks/kr/POPULARSURGE.json';
const SURGE_STAGE = new Set(['10','down10']);
const KST_STAMP = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?\+09:00$/;

export async function readKrPopularSurges(env, now = Date.now()) {
  if (env?.KR_POPULAR_SURGE_PUBLIC_ENABLED !== 'true') return [];
  try {
    const obj = await env.DATA_R2.get(SURGE_KEY);
    if (!obj || obj.size > 131072) return [];
    const data = await obj.json();
    if (data?.ok !== true || !Array.isArray(data.items)) return [];
    const registry=data.items.some(r=>r?.format_version===2 && Date.parse(r.published_at)<=now && now-Date.parse(r.published_at)<86400000 && missingProfile(r.stock_name)) ? await readKrCompanyRegistry(env) : new Map();
    const seen = new Set();
    return data.items.slice(0, 180).flatMap(row => {
      if (!row || row.format_version !== 2 || typeof row.ticker !== 'string' || !/^[0-9][A-Z0-9]{5}$/.test(row.ticker) ||
          !SURGE_STAGE.has(row.stage) || !Number.isInteger(row.rank) || row.rank < 1 || row.rank > 20 ||
          !Number.isFinite(row.change_pct) || (row.stage === 'down10' ? row.change_pct > -10 : row.change_pct < 10) ||
          typeof row.stock_name !== 'string' || !row.stock_name.trim() || row.stock_name.length > 80 ||
          typeof row.keyword !== 'string' || !row.keyword.trim() || row.keyword.length > 100 ||
          !Array.isArray(row.lines) || row.lines.length < 1 || row.lines.length > 2 ||
          !row.lines.every(line => typeof line === 'string' && line.trim() && line.length <= 450)) return [];
      if (typeof row.rank_as_of !== 'string' || !KST_STAMP.test(row.rank_as_of) ||
          typeof row.published_at !== 'string' || !KST_STAMP.test(row.published_at) ||
          row.rank_as_of.slice(0, 10) !== row.published_at.slice(0, 10) ||
          row.id !== 'kr-popular-surge-' + row.rank_as_of.slice(0, 10) + '-' + row.ticker + '-' + row.stage ||
          seen.has(row.id)) return [];
      const published = Date.parse(row.published_at), captured = Date.parse(row.rank_as_of);
      if (!Number.isFinite(published) || !Number.isFinite(captured) || published - captured > 180000 ||
          captured > published + 30000 || published > now || now - published >= 86400000) return [];
      const name = row.stock_name.trim(), keyword = row.keyword.trim();
      const expectedKeyword = Math.floor(Math.abs(row.change_pct)) + (row.stage === 'down10' ? '% 이상 급락' : '% 이상 급등');
      if (keyword !== expectedKeyword) return [];
      seen.add(row.id);
      const meta = companyMetadata(name, registry);
      // Exact issuer match: preserve the registered sector/theme alongside its profile.
      const { tickers: metaTickers, ...issuerMetadata } = meta;
      const verified = metaTickers?.[0] === row.ticker ? issuerMetadata : {};
      const intro = verified.company_profiles?.[row.ticker];
      // Keep the internal captured rank for validation only; do not narrate it.
      const articleLines = [...row.lines];
      if (row.lines.length === 1 && intro) articleLines.push(name + (/[가-힣]$/.test(name) && (name.charCodeAt(name.length - 1) - 44032) % 28 ? '은 ' : '는 ') + intro);
      const body = articleLines.join('\n\n');
      return [{
        id: 'macro:' + row.id, category: '종목', source: '개미지티피', provider: '개미 FM',
        stock_name: name, title: name + ' ' + keyword, body, summary: body, body_only: true,
        article_format: 'kr_popular_surge', keyword, headline_keyword: keyword, issues: [keyword],
        tickers: [row.ticker], markets: [], url: '', published_at: row.published_at, ...verified,
      }];
    });
  } catch { return []; }
}
