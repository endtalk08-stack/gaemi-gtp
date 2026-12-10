// Shared FinancialJuice filter: remove structured economic indicator releases
// before translation and from every public news surface. Narrative reporting and
// central-bank commentary remain eligible.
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

export function isFinancialJuiceIndicatorRelease(raw) {
  if (!raw || typeof raw !== 'object' || raw.source !== 'FinancialJuice') return false;
  return isReleaseTitle(raw.title_en) || isReleaseTitle(raw.title);
}
