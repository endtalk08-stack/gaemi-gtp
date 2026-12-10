// Shared FinancialJuice filter: remove structured economic indicator releases
// before translation and from every public news surface. Narrative reporting and
// central-bank commentary remain eligible.
const INDICATOR = /\\b(?:consumer price(?:s)?(?: index)?|cpi|hicp|producer price(?:s)?(?: index)?|ppi|pce|gdp|pmi|ism|inflation|retail sales|trade balance|balance of trade|exports?|imports?|industrial production|industrial output|manufacturing production|factory orders|durable goods|jobless claims|unemployment(?: rate)?|payrolls?|employment (?:change|rate)|wage growth|average earnings|hourly earnings|average weekly earnings|labor force|labour force|job openings|vacancies|adp|jolts|challenger layoffs|consumer confidence|consumer sentiment|business confidence|economic sentiment|housing starts|building permits|home sales|house prices?|house price index|current account|budget balance|fiscal balance|budget deficit|government borrowing|public sector net borrowing|interest rates?|policy rates?|cash rates?|repo rates?|bank rates?|refinancing rates?|deposit rates?|lending rates?|bid[- ]to[- ]cover|bond yields?|gilt yields?|treasury yields?|auction yields?|government bond yields?|retail price index|rpi|industrial orders|capacity utilization|capacity utilisation|business inventories|wholesale inventories|vehicle sales|auto sales|car sales|construction output|construction pmi|services pmi|manufacturing pmi|purchasing managers(?:'|’) index|zew|ifo|gfk|sentix|empire state|philadelphia fed|philly fed|chicago pmi|effective fed funds rate|secured overnight financing rate|sofr|sonia|euribor|tonar)\\b|소비자물가(?:지수)?|생산자물가(?:지수)?|국내총생산|경제성장률|구매관리자지수|실업수당|실업률|비농업고용|고용지표|고용변화|평균임금|시간당임금|임금상승률|소매판매|무역수지|수출|수입|산업생산|공장주문|내구재|소비자신뢰|소비자심리|기업신뢰|경기심리|주택착공|건축허가|주택판매|경상수지|재정수지|재정적자|기준금리|정책금리|현금금리|레포금리|국채입찰|국채수익률|국채금리|낙찰금리|입찰수요|채권수익률|산업주문|설비가동률|자동차판매|건설생산/i;
const NUMBER = /[-+]?\\d[\\d,]*(?:\\.\\d+)?\\s*(?:%|[kmb]|bn|mn|billion|million|thousand)?/i;
const ACTUAL = /\\bactual(?:\\s+(?:value|result))?\\b|실제(?:치)?|발표치|확정치/i;
const COMPARISON = /\\b(?:vs\\.?|versus)\\b.{0,100}\\b(?:forecast|previous|prior|expected|consensus)\\b|\\b(?:forecast|previous|prior|expected|consensus)\\b.{0,100}\\b(?:vs\\.?|versus)\\b|\\b(?:vs\\.?|versus)\\b.{0,50}[-+]?\\d|(?:예상치|이전치|직전치|예상|이전)\\s*[:：]?\\s*[-+]?\\d/i;
const PERIOD = /\\b(?:yoy|mom|qoq|y\\/y|m\\/m|q\\/q|year[- ]on[- ]year|month[- ]on[- ]month|quarter[- ]on[- ]quarter)\\b|전년비|전월비|전분기비|전년동기|전월대비|전분기대비/i;
const EDITION = /\\b(?:final|flash|preliminary|prelim|advance|seasonally adjusted)\\b|최종|잠정|예비|속보치/i;
const DAILY_FIXING = /\\b(?:effective fed funds rate|secured overnight financing rate|sofr|sonia|euribor|tonar)\\b.*\\bvs\\.?\\b.*\\d/i;

function isReleaseTitle(value) {
  const title = String(value || '').replace(/^\\s*FinancialJuice:\\s*/i, '').replace(/\\s+/g, ' ').trim();
  if (!title || !INDICATOR.test(title) || !NUMBER.test(title)) return false;
  return DAILY_FIXING.test(title) || ACTUAL.test(title) || COMPARISON.test(title)
    || PERIOD.test(title) || EDITION.test(title);
}

export function isFinancialJuiceIndicatorRelease(raw) {
  if (!raw || typeof raw !== 'object' || raw.source !== 'FinancialJuice') return false;
  return isReleaseTitle(raw.title_en) || isReleaseTitle(raw.title);
}
