// Apply the same exclusions to the news widget and headline ticker, including targeted routine wire tables.
const INDICATOR = /\b(?:consumer price(?:s)?(?: index)?|cpi|hicp|producer price(?:s)?(?: index)?|ppi|pce|gdp|pmi|ism|inflation|retail sales|trade balance|balance of trade|exports?|imports?|industrial production|industrial output|manufacturing production|factory orders|durable goods|jobless claims|unemployment(?: rate)?|payrolls?|employment (?:change|rate)|wage growth|average earnings|hourly earnings|average weekly earnings|labor force|labour force|job openings|vacancies|adp|jolts|challenger layoffs|consumer confidence|consumer sentiment|business confidence|economic sentiment|housing starts|building permits|home sales|house prices?|house price index|current account|budget balance|fiscal balance|budget deficit|government borrowing|public sector net borrowing|interest rates?|policy rates?|cash rates?|repo rates?|bank rates?|refinancing rates?|deposit rates?|lending rates?|bid[- ]to[- ]cover|bond yields?|gilt yields?|treasury yields?|auction yields?|government bond yields?|retail price index|rpi|industrial orders|capacity utilization|capacity utilisation|business inventories|wholesale inventories|vehicle sales|auto sales|car sales|construction output|construction pmi|services pmi|manufacturing pmi|purchasing managers(?:'|’) index|zew|ifo|gfk|sentix|empire state|philadelphia fed|philly fed|chicago pmi|effective fed funds rate|secured overnight financing rate|sofr|sonia|euribor|tonar|wasde|usda|crop production|crop yield|crop progress|grain stocks|cotton stocks|cotton exports?|soybean stocks|corn stocks|wheat stocks|export sales|cattle on feed|livestock inventories|milk production|coffee stocks|sugar stocks|palm oil stocks|crude oil inventories|crude oil stocks|oil inventories|oil stockpiles|gasoline inventories|distillate inventories|refinery utilization|refinery utilisation|natural gas storage|natural gas inventories|eia petroleum status|api crude oil|money supply|credit growth|bank lending|loan growth|mortgage approvals|new loans|total social financing|foreign exchange reserves|foreign reserves|fx reserves|official reserves|bond issuance|bond auction|gilt auction|treasury auction|debt auction|auction result|average yield)\b|소비자물가(?:지수)?|생산자물가(?:지수)?|국내총생산|경제성장률|구매관리자지수|실업수당|실업률|비농업고용|고용지표|고용변화|평균임금|시간당임금|임금상승률|소매판매|무역수지|수출|수입|산업생산|공장주문|내구재|소비자신뢰|소비자심리|기업신뢰|경기심리|주택착공|건축허가|주택판매|경상수지|재정수지|재정적자|기준금리|정책금리|현금금리|레포금리|국채입찰|국채수익률|국채금리|낙찰금리|입찰수요|채권수익률|산업주문|설비가동률|자동차판매|건설생산|농작물 생산|작물 생산|작황|곡물 재고|면화 재고|대두 재고|옥수수 재고|밀 재고|수출 판매|가축 사육|우유 생산|커피 재고|설탕 재고|팜유 재고|원유 재고|휘발유 재고|정제 가동률|천연가스 저장|천연가스 재고|통화량|신규 대출|외환보유액|채권 발행|국채 입찰|평균 낙찰 금리|낙찰 수익률/i;
const NUMBER = /[-+]?\d[\d,]*(?:\.\d+)?\s*(?:%|[kmb]|bn|mn|billion|million|thousand)?/i;
const ACTUAL = /\bactual(?:\s+(?:value|result))?\b|실제(?:치)?|발표치|확정치/i;
const COMPARISON = /\b(?:vs|versus)\.?\s*.{0,100}\b(?:forecast|previous|prior|expected|consensus)\b|\b(?:forecast|previous|prior|expected|consensus)\b.{0,100}\b(?:vs|versus)\.?\s*|\b(?:vs|versus)\.?\s*.{0,50}[-+]?\d|(?:예상치|이전치|직전치|예상|이전)\s*[:：]?\s*[-+]?\d/i;
const PERIOD = /\b(?:yoy|mom|qoq|y\/y|m\/m|q\/q|year[- ]on[- ]year|month[- ]on[- ]month|quarter[- ]on[- ]quarter)\b|전년비|전월비|전분기비|전년동기|전월대비|전분기대비/i;
const EDITION = /\b(?:final|flash|preliminary|prelim|advance|seasonally adjusted)\b|최종|잠정|예비|속보치/i;
const AUCTION_RELEASE = /\b(?:bond|gilt|treasury|debt)\b.{0,40}\b(?:auction|issuance)\b|\b(?:issue|issues|issued)\b.{0,40}\b(?:bond|gilt|treasury|debt)\b|\b(?:average yield|auction result|bid[- ]to[- ]cover)\b|(?:채권|국채).{0,30}(?:입찰|발행|낙찰)|(?:평균 낙찰 금리|낙찰 수익률)/i;
const AUCTION_ALLOTMENT = /(?=.*\b(?:treasury bills?|t-bills?|bonds?|gilts?|treasury|debt)\b)(?=.*\bauctions?\b)\b.*\b(?:partial allotment|allotment (?:ratio|percentage))\b|(?:국채|채권).{0,30}(?:경매|입찰).{0,80}(?:부분 배정|일부 배정|배정 비율)/i;
const DAILY_FIXING = /\b(?:effective fed funds rate|secured overnight financing rate|sofr|sonia|euribor|tonar)\b.*\bvs\.?\s+.*\d/i;

function isReleaseTitle(value) {
  const title = String(value || '').replace(/^\s*FinancialJuice:\s*/i, '').replace(/\s+/g, ' ').trim();
  if (!title || !NUMBER.test(title)) return false;
  if (AUCTION_ALLOTMENT.test(title)) return true;
  if (!INDICATOR.test(title)) return false;
  return DAILY_FIXING.test(title) || ACTUAL.test(title) || COMPARISON.test(title)
    || PERIOD.test(title) || EDITION.test(title) || AUCTION_RELEASE.test(title);
}

// FinancialJuice's own release format, "<name> Actual 4.435% (Forecast -, Previous 4.390%)": a data
// release whatever the indicator is called. Releases come from our own calendar news only.
const RELEASE_FORMAT = /\bActual\s+[-+]?[$€£¥]?\d[\d,]*(?:\.\d+)?\s*[%A-Za-z]*\s*\((?:Forecast|Previous)\b/i;

export function isFinancialJuiceIndicatorRelease(raw) {
  if (!raw || typeof raw !== 'object' || raw.source !== 'FinancialJuice') return false;
  const titleEn = String(raw.title_en || '').replace(/^\s*FinancialJuice:\s*/i, '');
  return RELEASE_FORMAT.test(titleEn) || isReleaseTitle(raw.title_en) || isReleaseTitle(raw.title);
}

const ANALYST = /\b(?:price target|target price)\b|목표\s*(?:주가|가격)|\b(?:upgrades?|downgrades?|initiates? coverage|reiterates? (?:a )?(?:buy|sell|hold|neutral|overweight|underweight|outperform|underperform)(?: rating)?)\b.{0,100}\b(?:to (?:buy|sell|hold|neutral|overweight|underweight|outperform|underperform)|rating|coverage)\b|투자의견.{0,50}(?:상향|하향|유지|개시)/i;
const RIG_COUNT = /\b(?:baker hughes.{0,40})?(?:oil|gas|total) rig counts?\b|(?:베이커\s*휴즈.{0,20})?(?:석유|원유|가스|총|전체)\s*시추기\s*(?:수|개수)/i;
const SENTIMENT_PRINT = /^(?:(?:crypto|stock market|cnn)\s+)?fear\s*(?:&|and)\s*greed index\s*[:：]|^(?:(?:주식|코인|가상자산)\s*)?공포\s*(?:및|·|와)?\s*탐욕\s*지수\s*[:：]/i;
const RATE_BETS = /^(?:traders|money markets|rate futures|fed funds futures|markets)\b(?=.*\b(?:bets?|wagers?|odds|probability|pricing|priced?)\b)(?=.*\b(?:rate (?:cuts?|hikes?)|fed (?:cuts?|hikes?))\b)|^(?:트레이더들|시장|금리선물|연준).{0,90}(?:금리\s*(?:인상|인하)).{0,50}(?:베팅|확률)/i;
const COMPANY_NEWS = /\b(?:reports?|posts?|beats?|misses?)\b.{0,45}\b(?:quarterly earnings|earnings estimates|eps estimates)\b|\b(?:declares?|raises?|cuts?)\b.{0,30}\b(?:quarterly|cash) dividend\b|\b(?:ceo|cto|cfo)\b[^:]{0,80}:\s*(?:adds?|added|launch(?:es|ed)|rolls? out)\b|\b(?:donating|donates?) stock to Trump Accounts\b|분기 (?:실적|배당금).{0,35}(?:발표|인상|인하)|CEO[^:：]{0,80}[:：].{0,110}(?:보안|WAF).{0,30}규칙 추가/i;
const POLICY = /\b(?:government|senate|parliament|regulators?|federal trade commission|department of justice|antitrust|sanctions?)\b|정부|상원|의회|규제당국|반독점|제재/i;
const EMPTY_ALERT = /^(?:watch live|live stream|생중계)\s*[:：].+(?:\bspeaks|발언|연설)\s*[.!]?$/i;
const INCOMPLETE_QUOTE = /^(?:fed['’]s\s+[^:]+:\s*)?in an?\s.+\b(?:labor|labour) market with the workforce not growing\s*[,.]?$/i;
const OPTIONS_EXPIRY = /\boptions?\s+expir\w*\b|옵션\s*만기/i;
const CFTC_POSITION_REPORT = /^(?:CFTC\s+(?:(?:weekly\s+)?positions\b|position(?:ing)?\s+report\b|commitments?\s+of\s+traders\b|traders?\s+in\s+financial\s+futures\b|COT\s+report\b)|(?:CFTC\s+)?commitments?\s+of\s+traders\b|(?:CFTC\s+)?COT\s+report\b|CFTC\s+(?:주간\s*)?(?:투기적\s*)?포지션(?:\s*(?:보고|현황|데이터|리포트))?)/i;
const MAJOR_STOCK_IMPLIED_VOLATILITY = /^(?:(?=.*\b(?:s&p\s*500|top|major)\b)(?=.*\bstocks?\b)(?=.*\bimplied\s+volatilit(?:y|ies)\b).*|(?=.*(?:s&p\s*500|주요|대표))(?=.*종목)(?=.*내재\s*변동성).*)$/i;

// Corporate results are already covered by own news; do not discard market commentary.
const EARNINGS_CONTEXT = /^(?:(?:the\s+)?(?:fed(?:eral reserve)?|ecb|boj|boe|us|u\.s\.|uk|china|japan|white house|opec|iea|s&p\s*500|nasdaq|dow|wall street|corporate|global|aggregate|sector|industry|market)\b|(?:미국|연준|백악관|유럽중앙은행|일본은행|중국|일본|영국|시장|업종|전체|기업\s*전체)(?:\s|[:：]))|\b(?:shares?|stocks?)\s+(?:rise[sn]?|rose|fall[s]?|fell|jump[s]?|jumped|drop[s]?|dropped|gain[s]?|gained|slide[s]?|slid|rall(?:y|ies|ied)|plunge[sd]?)\b|\b(?:after|following|ahead of|on the back of)\s+(?:(?:its|the)\s+)?(?:Q[1-4]|quarterly|full[- ]year)\s+(?:earnings|results)\b/i;
const CORPORATE_EARNINGS = /^.{1,80}?\s+(?:(?:FY\s*\d{2,4}\s+)?Q[1-4]|[1-4](?:st|nd|rd|th)\s+quarter|quarterly|full[- ]year|annual|FY\s*\d{2,4})\s+(?:adjusted\s+|reported\s+|diluted\s+|net\s+)?(?:earnings|results|EPS|revenue|sales|profit)(?:\s*[.!]?$|\s*[:：]|\s+(?:of\b|at\b|was\b|is\b|actual\b|[$€£]|\d|beat[sn]?\b|miss(?:es|ed)?\b|rose\b|fell\b|up\b|down\b|vs\b|report(?:ed|s)?\b|release[sd]?\b|announcement\b))|^.{1,80}?\s+(?:reports?|reported|posts?|posted|announces?|announced|releases?|released|publishes?|published|to report|to release|to announce)\s+(?:(?:its|the)\s+)?(?:(?:fiscal\s+)?(?:Q[1-4]|[1-4](?:st|nd|rd|th)\s+quarter|quarterly|full[- ]year|annual|FY\s*\d{2,4})\s+)?(?:quarterly\s+)?(?:earnings|results|EPS|revenue|sales|net profit|net income)\b|^.{1,80}?\s+(?:adjusted\s+|diluted\s+|reported\s+)?(?:EPS|earnings per share|revenue|net income|net profit)\s*(?:[:：]\s*|\s+)(?:[$€£]|\d|actual\b|of\s+[$€£]|\bbeat[sn]?\b|\bmiss(?:es|ed)?\b)|^.{1,80}?\s*(?:[1-4]\s*분기|분기|연간|회계연도\s*\d{2,4}년?)\s*(?:조정\s*)?(?:실적|EPS|주당순이익|매출(?:액)?|순이익|영업이익)(?:\s*[.!]?$|\s*[:：]|\s*(?:발표|공개|공시|예정|실제|[0-9₩$]|상회|하회|증가|감소))|^.{1,80}?\s+(?:실적\s*발표|실적\s*공시)(?:\s*[.!]?$|\s*[:：]|\s*예정)/i;

function isCorporateEarnings(raw) {
  const title = String(raw.title_en || raw.title || '').replace(/^\s*FinancialJuice:\s*/i, '').replace(/\s+/g, ' ').trim();
  return !EARNINGS_CONTEXT.test(title) && CORPORATE_EARNINGS.test(title);
}

function isExcludedTitle(value) {
  const title = String(value || '').replace(/^\s*FinancialJuice:\s*/i, '').replace(/\s+/g, ' ').trim();
  return ANALYST.test(title) || SENTIMENT_PRINT.test(title) || RATE_BETS.test(title)
    || EMPTY_ALERT.test(title) || INCOMPLETE_QUOTE.test(title)
    || OPTIONS_EXPIRY.test(title) || CFTC_POSITION_REPORT.test(title)
    || MAJOR_STOCK_IMPLIED_VOLATILITY.test(title)
    || (RIG_COUNT.test(title) && NUMBER.test(title) && (ACTUAL.test(title) || COMPARISON.test(title)))
    || (COMPANY_NEWS.test(title) && !POLICY.test(title));
}

export function isExcludedFinancialJuiceNews(raw) {
  if (raw?.source !== 'FinancialJuice') return false;
  return isFinancialJuiceIndicatorRelease(raw) || raw.rule_category === '투자의견'
    || isCorporateEarnings(raw) || isExcludedTitle(raw.title_en) || isExcludedTitle(raw.title);
}
