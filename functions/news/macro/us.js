import { attachStockClassifications } from '../../_lib/news-stock-classification.js';
import { readUsThemeClose } from '../../_lib/us-theme-close.js';
import { readUsSectorWhyUp } from '../../_lib/us-sector-why-up.js';
import { readKrSectorWhyUp } from '../../_lib/kr-sector-why-up.js';
import { readKrIpoNews } from '../../_lib/kr-ipo-public.js';
import { krPopularPublished, readKrPopularIntraday, readKrPopularSurges } from '../../_lib/kr-popular-public.js';
import { readUsPopularClose } from '../../_lib/us-popular-close.js';
import { readUsPopularSurges } from '../../_lib/us-popular-surge.js';
import { applyMacroEditorial, readPublicDesk } from '../../_lib/editorial-store.js';
import { financialJuiceDisplayKeyword } from '../../_lib/financialjuice-keyword.js';
import { isExcludedFinancialJuiceNews } from '../../_lib/financialjuice-filter.js';
import { STOCK_TAXONOMY, STOCK_TAXONOMY_VERSION } from '../../_lib/stock-taxonomy.js';
// Cloudflare Pages: US macro and FinancialJuice news, with the wire's translated title
// and separately generated headline keyword read from R2.
// written to R2 by the DigitalOcean job backend/us_macro_news.py. Read-only.
const OBJECT_KEY = 'news/stocks/us/MACROFEED.json';
// 개미지티피 own news (경제지표 발표 ...), written by backend/us_econ_calendar.py. No source link.
const OWN_KEY = 'news/stocks/us/OWNNEWS.json';
const BITCOIN_KEY = 'news/stocks/us/BITCOINOWN.json';
// Reuters market summaries (news/stocks/us/REUTERSOWN.json) were removed on 2026-12-16 and
// are no longer read, so articles already written there are not shown.
// Hourly sector news (news/stocks/us/SECTOROWN.json) is switched off for now (2026-12-15) and
// is no longer read, so articles already written there are not shown.
// Independent operator-enabled corporate-news feed; never reads the private database.
const ALPACA_KEY = 'news/stocks/us/ALPACAOWN.json';
const ARTICLE_MIDDLE_CATEGORIES = new Set(["일정","투자의견","실적","어닝콜","기술적","왜 올랐어?","왜 하락했어?","움직임","수급","계약","제품","재무","인수합병","경영","법률","지수","가상자산","지표","금리","정책","국제","원자재","경제","ETF"]);
const OWN_SOURCE = '개미지티피';
// TradingView category-title feed is intentionally excluded. Official-source and own news remain.
// 소분류 names written by backend/news_rules.py (and the older long names, mapped in the widget).
const CATEGORIES = new Set(['연준·금리', '정책·규제', '경제지표', '실적', '어닝콜', '투자의견', '계약', '제품', '재무', '인수합병',
  '법률', '수급', '지수', '지표', '일정', '연준', '정책', '국제', '채권', '원자재', 'ETF', '종목', '시장', '속보',
  // 장전 개미 인기종목 기술적 신호 (backend/us_ta_premarket_news.py) -> 종목 > 기술적.
  '기술적']);
const list = (value, max, size) => (Array.isArray(value) ? value : [])
  .filter(v => typeof v === 'string' && v.trim()).map(v => v.trim().slice(0, size)).slice(0, max);
const text = (value, max) => (typeof value === 'string' ? value.trim().slice(0, max) : '');
const CACHE = { 'Cache-Control': 'public, max-age=15, s-maxage=15' };

function wireFactIssue(rawTitle) {
  const title = String(rawTitle || '').trim().replace(/\s+/g, ' ');
  if (!title || title.length >= 300) return '';
  const names = {nvidia:'엔비디아',apple:'애플',microsoft:'마이크로소프트',amazon:'아마존',meta:'메타',tesla:'테슬라',oracle:'오라클',tsmc:'TSMC',citigroup:'씨티그룹',asml:'ASML',google:'구글',broadcom:'브로드컴',amd:'AMD',qualcomm:'퀄컴',intel:'인텔'};
  const name = s => names[String(s).toLowerCase()] || '';
  const n = s => Number(String(s).replace(/,/g, ''));
  const format = x => x.toLocaleString('en-US', {maximumFractionDigits: 3});
  const company = '(Nvidia|Apple|Microsoft|Amazon|Meta|Tesla|Oracle|TSMC|Citigroup|ASML|Google|Broadcom|AMD|Qualcomm|Intel)';
  // Require a complete event pattern. Never fall back to a word/hashtag match.
  const rules = [
    [/^US (Average Earnings YoY|Average Earnings MoM|Average Workweek Hrs|Labor Force Participation|Private Payrolls|Government Payrolls|Manufacturing Payrolls|Initial Jobless Claims|Continuing Jobless Claims|CPI(?: YoY| MoM)?|Core CPI(?: YoY| MoM)?|PPI(?: YoY| MoM)?|Core PCE Price Index(?: YoY| MoM)?|Retail Sales(?: MoM)?|ISM Services PMI|ISM Manufacturing PMI|Unemployment Rate) Actual (-?[\d.,]+)(%|k)? \(Forecast (-?[\d.,]+|-)(%|k)?, Previous (-?[\d.,]+)(%|k)?(?:\s*,[^)]*)?\)\.?$/i, m => {
      const labels = {'average earnings yoy':'평균임금 전년비','average earnings mom':'평균임금 전월비','average workweek hrs':'주당 평균 근로시간','labor force participation':'경제활동참가율','private payrolls':'민간고용','government payrolls':'정부고용','manufacturing payrolls':'제조업 고용','initial jobless claims':'신규 실업수당 청구','continuing jobless claims':'계속 실업수당 청구','cpi':'CPI','cpi yoy':'CPI 전년비','cpi mom':'CPI 전월비','core cpi':'근원 CPI','core cpi yoy':'근원 CPI 전년비','core cpi mom':'근원 CPI 전월비','ppi':'PPI','ppi yoy':'PPI 전년비','ppi mom':'PPI 전월비','core pce price index':'근원 PCE 물가','core pce price index yoy':'근원 PCE 물가 전년비','core pce price index mom':'근원 PCE 물가 전월비','retail sales':'소매판매','retail sales mom':'소매판매 전월비','ism services pmi':'ISM 서비스업 PMI','ism manufacturing pmi':'ISM 제조업 PMI','unemployment rate':'실업률'};
      const label=labels[m[1].toLowerCase()], unit=(m[3]||'').toLowerCase();
      const v=n(m[2]), forecast=m[4]!=='-', base=n(forecast?m[4]:m[6]), baseUnit=(forecast?m[5]:m[7])||'';
      if (!label || !Number.isFinite(v) || !Number.isFinite(base) || unit!==baseUnit.toLowerCase()) return '';
      if (!forecast && /\b(?:Revised|Revision)\b/i.test(m[0])) return '';
      const value=unit==='k'?format(v*1000)+(m[1].toLowerCase().includes('claims')?'건':'명'):format(v)+(unit||(/workweek/i.test(m[1])?'시간':''));
      const cmp=v>base?'상회':v<base?'하회':'일치';
      return '미 '+label+' '+value+' '+(forecast?'예상치 '+cmp:'이전치 '+cmp);
    }],
    [new RegExp('^'+company+' says its confirmed (Arizona) investment remains \\$([\\d.]+) billion\\.?$','i'), m=>name(m[1])+', 애리조나 투자 '+format(n(m[3])*10)+'억달러 유지 확인'],
    [/^([\w.-]+) enters AWS private pricing addendum with Amazon Web Services: SEC filing\.?$/i,m=>m[1]+'·AWS 가격 약정 체결 공시'],
    [new RegExp('^'+company+' board probes CEO ([\\w.-]+) over conflict of interest\\.?$','i'),m=>name(m[1])+' 이사회, CEO 이해충돌 조사'],
    [new RegExp('^'+company+' delays 10-Q filing, cites material weaknesses in internal control over financial reporting\\.?$','i'),m=>name(m[1])+' 분기보고서 제출 연기·내부통제 취약'],
    [new RegExp('^'+company+"(?: Corporation)?: Material weaknesses did not result in a misstatement of "+company+"'s previously issued historical consolidated financial statements\\.?$",'i'),m=>name(m[1])===name(m[2])?name(m[1])+', 기존 재무제표 오류 없었다고 발표':''],
    [new RegExp('^'+company+': Material weaknesses could result in material misstatement to co\\x27s financial statements not prevented/detected on timely basis\\.?$','i'),m=>name(m[1])+', 재무제표 오류 발생 위험 경고'],
    [new RegExp('^'+company+' reviews Taiwan shipments for export rule compliance\\.?$','i'),m=>name(m[1])+' 대만 출하 수출규정 준수 검토'],
    [new RegExp('^'+company+': Re-evaluating and reviewing its disclosures following recent hearings before US congressional committees\\.?$','i'),m=>name(m[1])+', 미 의회 청문회 후 공시 재검토'],
    [/^Nvidia's Huang to testify before US House Intel panel on December (\d+): statement\.?$/i,m=>'엔비디아 황 CEO 12월 '+m[1]+'일 미 하원 증언 예정'],
    [/^US lawmakers publish transcript of Nvidia CEO Jensen Huang's closed-door testimony from December (\d+)\.?$/i,m=>'미 의회, 엔비디아 CEO 비공개 증언록 공개'],
    [new RegExp('^'+company+': Former exec (\\w+) part of board investigation\\.?$','i'),m=>name(m[1])+', 전 임원 '+(m[2]==='Puri'?'푸리':m[2])+' 이사회 조사 대상 발표'],
    [/^Nvidia: probe includes violations of company policies by .+? linked to relationship with ex-sales leader at Super Micro Computer\.?$/i,m=>'엔비디아, 슈퍼마이크로 전 임원 관련 사규 위반 조사'],
    [/^Exxon Mobil executives inspected key heavy oil project in Venezuela in which China's CNPC has a stake - sources\.?$/i,m=>'엑손모빌 임원 베네수엘라 중질유 사업 시찰 보도'],
    [new RegExp('^Yield on '+company+"'s (\\d{4}) maturity dollar bond rises to record high of ([\\d.]+)% - Tradeweb\\.?$",'i'),m=>name(m[1])+' '+m[2]+'년 만기 달러채 금리 '+m[3]+'% 최고치'],
    [new RegExp('^'+company+"'s (\\d+)-year credit default swaps widen to new peak, up ([\\d.]+) bps at ([\\d.]+) - Markit Data\\.?$",'i'),m=>name(m[1])+' '+m[2]+'년 CDS '+m[4]+'bp 최고치'],
    [new RegExp('^'+company+' declares quarterly cash dividend of \\$([\\d.]+) a share payable .+$','i'),m=>name(m[1])+' 분기 현금배당 주당 '+m[2]+'달러 발표'],
    [/^Tesla shareholders vote in favor of stock awards for Musk as part of (\d{4}) executive compensation plan\.?$/i,m=>'테슬라 주주, 머스크 '+m[1]+'년 주식보상안 찬성'],
    [new RegExp('^'+company+' offering one-time stock awards to some employees after market slump\\.?$','i'),m=>name(m[1])+' 일부 직원에 일회성 주식보상 제공'],
    [new RegExp('^'+company+": Company created 'fleet intelligence' technology to verify identity and location of chips\\.?$",'i'),m=>name(m[1])+' 칩 식별·위치 확인 기술 개발 발표'],
    [new RegExp('^'+company+': Established global intelligence organization monitoring global supply chain\\.?$','i'),m=>name(m[1])+' 글로벌 공급망 감시 조직 신설 발표'],
    [/^YouTube TV raises base plan to \$([\d.]+)\/mo from \$([\d.]+) - TechCrunch\.?$/i,m=>n(m[1])>n(m[2])?'유튜브 TV 월요금 '+m[2]+'→'+m[1]+'달러 인상 보도':''],
    [new RegExp('^(Morgan Stanley|Deutsche Bank|Goldman Sachs|JPMorgan|Barclays|UBS|Citigroup) (cuts|raises) '+company+' target price to ([$€])([\\d.,]+) from \\4([\\d.,]+)\\.?$','i'),m=>{
      const brokers={'morgan stanley':'모건스탠리','deutsche bank':'도이체방크','goldman sachs':'골드만삭스',jpmorgan:'JP모건',barclays:'바클레이스',ubs:'UBS',citigroup:'씨티그룹'};
      const down=m[2].toLowerCase()==='cuts';if(down?n(m[5])>=n(m[6]):n(m[5])<=n(m[6]))return '';
      return brokers[m[1].toLowerCase()]+' '+name(m[3])+' 목표가 '+m[6]+'→'+m[5]+(m[4]==='€'?'유로':'달러')+(down?' 하향':' 상향');
    }],
    [/^Tesla and SpaceX aiming to announce merger by Christmas - CNBC\.?$/i,m=>'테슬라·스페이스X 성탄절 전 합병 발표 목표 보도'],
    [/^French transport minister: France to support approval of Tesla's self-driving technology at EU meeting December (\d+)(?:th)?\.?$/i,m=>'프랑스, 테슬라 자율주행 EU 승인 지지 방침'],
    [/^Tesla CEO Elon Musk: Will probably get approval for FSD in EU, China this month\.?$/i,m=>'머스크, 이달 EU·중국 FSD 승인 전망'],
    [/^Nasdaq: (Anthropic), pbc to enter Nasdaq-100 index effective December (\d+), (\d{4})\.?$/i,m=>'앤트로픽 '+m[3]+'년 12월 '+m[2]+'일 나스닥100 편입 발표'],
    [/^Traders (maintain|pare|trim) bets on (additional )?Fed rate (hikes?|cuts?) (next week|in \d{4}|after Jobs data)\.?$/i,m=>{
      const time=m[4].toLowerCase()==='next week'?'다음 주':m[4].toLowerCase()==='after jobs data'?'고용지표 후':m[4].slice(3)+'년';
      return time+' 연준 '+(m[2]?'추가 ':'')+'금리'+(m[3].toLowerCase().startsWith('hike')?'인상':'인하')+' 베팅 '+(m[1].toLowerCase()==='maintain'?'유지':'축소');
    }],
    [/^OECD forecasts US GDP growth of ([\d.]+)% in (\d{4}) \(vs ([\d.]+)% in September\), ([\d.]+)% in (\d{4}) \(vs ([\d.]+)%\), ([\d.]+)% in (\d{4})\.?$/i,m=>'OECD '+m[2]+'년 미 성장률 전망 '+m[3]+'→'+m[1]+'%'+(n(m[1])>n(m[3])?' 상향':n(m[1])<n(m[3])?' 하향':' 유지')],
    [/^Outlook \d{4}: Barclays forecasts US real GDP growth to slow from ([\d.]+)% on a Q4\/Q4 basis in (\d{4}) to ([\d.]+)% in (\d{4}) and ([\d.]+)% in (\d{4})\.?$/i,m=>'바클레이스 '+m[4]+'년 미 실질 GDP 성장률 '+m[3]+'% 전망'],
    [/^Trump signs Permitting bill to hasten energy project approvals\.?$/i,m=>'트럼프 에너지사업 인허가 단축 법안 서명'],
    [/^Qatar energy minister Kaabi: North Field West project to be delayed as equipment imports blocked by Hormuz disruption\.?$/i,m=>'카타르 에너지장관, 호르무즈 차질로 사업 지연 전망'],
    [/^Qatar Energy Minister Kaabi: Qatarenergy to extend force majeure periodically depending on navigation through Strait of Hormuz\.?$/i,m=>'카타르에너지 불가항력 선언 조건부 연장 방침'],
    [/^UKMTO: tanker hit by unidentified projectile causing fire, now extinguished\.?$/i,m=>'UKMTO, 유조선 화재 진화 발표'],
    [/^Iran's IRGC claims (\d+) tankers hit mines since last night - Tasnim\.?$/i,m=>'이란 혁명수비대, 유조선 '+m[1]+'척 피해 주장'],
    [/^Iran's Revolutionary Guards: five tankers explode after illicit oil transfers via unauthorized routes near Strait of Hormuz - Mehr\.?$/i,m=>'이란 혁명수비대, 호르무즈 유조선 5척 폭발 주장'],
    [/^Ukraine foreign minister: Russian companies have been forced to shut ([\d,]+) oil wells this year\.?$/i,m=>'우크라이나 외무장관, 러시아 유정 '+m[1]+'곳 폐쇄 주장'],
    [/^US to allow China critical minerals and magnets despite Trump ban\. Pentagon tells contractors it will offer waivers on Jan\. 1 ban\.$/i,m=>'미 국방부, 중국산 핵심광물·자석 금지 예외 방침'],
    [/^USTR Greer: Backs Commerce Dept move to close chip loophole\.?$/i,m=>'미 무역대표, 상무부 반도체 규제 허점 차단 지지'],
    // Additional conservative complete templates; no prediction or negation is discarded.
    [new RegExp('^'+company+' delays (?:the )?(?:launch|release) of (?:its )?(?:next-generation )?AI chips?\\.?$','i'),m=>name(m[1])+' AI칩 출시 연기'],
    [new RegExp('^'+company+' signs (?:a )?(?:new )?cloud contract with '+company+'\\.?$','i'),m=>name(m[1])+'·'+name(m[2])+' 클라우드 계약 체결'],
    [/^OPEC\+ extends oil production cuts\.?$/i,m=>'OPEC+ 원유 감산 연장'],
    [/^US CPI rises ([\d.]+)%, above the ([\d.]+)% forecast\.?$/i,m=>n(m[1])>n(m[2])?'미 CPI '+m[1]+'%, 예상치 상회':''],
  ];
  for (const [pattern, render] of rules) {
    const match = pattern.exec(title);
    if (match) {
      const issue = render(match);
      return typeof issue === 'string' && issue.length <= 60 ? issue : '';
    }
  }
  return '';
}

// Hide previously collected table posts while the collector rolls out its filter.
function statisticalPost(raw) {
  if (raw?.source !== 'FinancialJuice') return false;
  const pattern = /^(?:.{0,80}\b(?:interest )?rate (?:decision )?probabilit(?:y|ies)|(?:30|60|90|120)[ -]day correlation matri(?:x|ces)|(?:commodit(?:y|ies)|fx|forex|(?:us|u\.s\.) (?:equity )?index futures|s&?p ?500(?: (?:index )?(?:(?:top|major) )?(?:stocks?|constituents?|components?))?) implied volatilit(?:y|ies)|(?:currency\s+strength\s+chart|통화\s*강세\s*차트)(?:\s*[:：]\s*.*)?|.{0,60}금리\s*(?:결정\s*)?확률|(?:30|60|90|120)일\s*상관(?:관계)?\s*행렬|(?:원자재|fx|미국 지수 선물|s&p 500 (?:지수 내 )?주요 종목의)\s*내재\s*변동성)[. :–—-]*$/i;
  const imbalance = /^(?:(?:FJ(?:['’]s)?|MOC|MOO|NYSE|Nasdaq|market[ -]on[ -](?:close|open)|(?:buy|sell|order))\s*[-:：]?\s*(?:(?:market|order|매수|매도|주문)\s+)?(?:imbalances?|불\s*균\s*형)|(?:매수|매도|주문|장\s*마감|장\s*시작|시장\s*마감)\s*(?:주문\s*)?불\s*균\s*형|imbalances?\s*[:：]|불\s*균\s*형\s*[:：])/i;
  return [raw.title_en, raw.title].some(value => {
    if (typeof value !== 'string') return false;
    const title = value.replace(/^\s*FinancialJuice:\s*/i, '').trim();
    return /\bFJ\s*Elite\b/i.test(title) || pattern.test(title) || imbalance.test(title);
  });
}

// Display only: use the existing Kiwoom TOP100 Korean company name in own analyst scripts.
// Already-Korean company names, other news, and all metadata stay unchanged.
function koreanAnalystTitle(raw, title, names) {
  if (raw?.source !== OWN_SOURCE || raw.category !== '투자의견' || !Array.isArray(raw.tickers) || raw.tickers.length !== 1) return title;
  const name = names.get(String(raw.tickers[0]).toUpperCase());
  if (!name) return title;
  return title.replace(/^(.+?증권사가 )([A-Za-z0-9][A-Za-z0-9 .,&'’()\-]*?)(의 목표주가|에 대한 투자의견)/u, (_, prefix, company, suffix) => prefix + name + suffix)
    .replace(/^([A-Za-z0-9][A-Za-z0-9 .,&'’()\-]*?)( 애널리스트 평균 목표주가)/u, (_, company, suffix) => name + suffix);
}

async function analystKoreanNames(env, items) {
  const names = new Map();
  if (!items.some(row => row?.source === OWN_SOURCE && row.category === '투자의견')) return names;
  try {
    const object = await env.DATA_R2.get('news/stocks/us/TOP100.json');
    if (!object) return names;
    const data = await object.json();
    if (data?.source !== 'kiwoom' || data.market !== 'US' || data.rank_type !== 'trading_value' || !Array.isArray(data.items)) return names;
    for (const row of data.items) {
      const symbol = typeof row?.symbol === 'string' ? row.symbol.toUpperCase() : '';
      const name = typeof row?.name === 'string' ? row.name.trim() : '';
      if (/^[A-Z][A-Z0-9.-]{0,14}$/.test(symbol) && /[가-힣]/.test(name)) names.set(symbol, name);
    }
  } catch (_) { /* An unavailable ranking must never interrupt news. */ }
  return names;
}

// Own calendar releases only: shorten the existing fact, not the headline or raw data.
function shortIndicatorIssueName(name) {
  const aliases = {
    '연준 기준금리 결정': '금리 결정',
    '시간당 평균임금': '평균임금',
    '경제활동참가율': '경제활동률',
    'JOLTs 구인건수': 'JOLTs 구인',
    '소비자물가': 'CPI',
    '생산자물가': 'PPI',
    'PCE 물가': 'PCE',
    '필라델피아 연은 제조업지수': '필라델피아 제조업',
    '뉴욕 엠파이어 제조업지수': '뉴욕 제조업',
    '댈러스 연은 제조업지수': '댈러스 제조업',
    '미시간대 소비자심리': '미시간 소비심리',
    '미시간대 1년 기대인플레이션': '1년 기대물가',
    '월간 재정수지': '재정수지',
    'EIA 원유재고': '원유 재고',
    'EIA 원유 재고': '원유 재고',
    '원유재고': '원유 재고',
    '2년물 국채 입찰': '2년물 입찰',
    '10년물 국채 입찰': '10년물 입찰',
    '30년물 국채 입찰': '30년물 입찰',
  };
  const period = name.match(/ (전월비|전년비)$/u);
  const base = period ? name.slice(0, -period[0].length) : name;
  return (Object.hasOwn(aliases, base) ? aliases[base] : base) + (period ? period[0] : '');
}

function indicatorIssues(raw, title) {
  const original = list(raw.issues, 5, 40);
  if (raw.source !== OWN_SOURCE || raw.category !== '지표') return original;
  // Generated release headlines state the forecast first; the previous value is the fallback.
  const forecast = title.match(/예상(?:\s*\([^)]*\))?보다[^。]{0,100}?(높았다|낮았다)/u);
  const previous = title.match(/이전\s*\([^)]*\)보다[^。]{0,100}?(높아졌다|낮아졌다)/u);
  let result = '';
  if (/예상과\s*같았다/u.test(title)) result = '예상 부합';
  else if (forecast) result = forecast[1] === '높았다' ? '예상 상회' : '예상 하회';
  else if (previous) result = previous[1] === '높아졌다' ? '이전치 상회' : '이전치 하회';
  else if (/이전\s*\([^)]*\)(?:과|와)\s*같았다/u.test(title)) result = '이전치 부합';
  // Never derive a comparison from an unrelated headline or from an absent forecast.
  const match = title.match(/^미국\s+(.+?)(?:은|는)\s+(?=[+\-−]?\d)/u);
  if (!match) return original;
  let name = match[1].replace(/\s*\((전월비|전년비)\)/g, ' $1').replace(/\s*\([^)]*\)/g, '').trim();
  name = name.replace(/^신규 실업수당 청구$/, '신규 실업수당')
    .replace(/^(?:연속|계속) 실업수당 청구$/, '계속 실업수당');
  name = shortIndicatorIssueName(name);
  if (!name) return original;
  if (!result && /발표됐다\./u.test(title)) result = '발표';
  return result ? [name + ' ' + result] : original;
}

// Normalize generated and legacy own-earnings rows to one EPS-first display keyword.
// Existing R2 objects stay untouched; only the Pages API response is normalized.
function earningsIssues(raw) {
  const original = list(raw.issues, 5, 40);
  if (raw.source !== OWN_SOURCE || raw.category !== '실적') return original;
  const title = text(raw.title, 500);
  // Older R2 rows already contain the actual-vs-forecast percentage in their generated sentence.
  // Recover it for display without rewriting the stored R2 object.
  for (const [label, metric] of [['EPS', 'EPS'], ['매출', '매출']]) {
    const offset = title.indexOf(metric);
    const rest = offset >= 0 ? title.slice(offset, offset + 180) : '';
    const sentenceEnd = rest.search(/[.!?]\s/u);
    const sentence = sentenceEnd >= 0 ? rest.slice(0, sentenceEnd) : rest;
    const percentage = /([\d]+(?:\.[\d]+)?)%\s*(높았다|낮았다)/u.exec(sentence);
    if (percentage) {
      return [label + ' 예상치 ' + percentage[1] + '% ' + (percentage[2] === '높았다' ? '상회' : '하회')];
    }
    if (/예상과\s*같았다/u.test(sentence)) return [label + ' 예상치 부합'];
    const direction = /예상\([^)]*\)보다\s*(높았다|낮았다)/u.exec(sentence);
    if (direction) return [label + ' 예상치 ' + (direction[1] === '높았다' ? '상회' : '하회')];
  }

  const tags = original.map(value => value.replace(/^#+/, '').replace(/\s+/g, '').trim());
  const priorities = [
    ['EPS', /^EPS예상치(?:(\d+(?:\.\d+)?%)?)?(상회|하회|부합)$/u],
    ['매출', /^매출예상치(?:(\d+(?:\.\d+)?%)?)?(상회|하회|부합)$/u],
    ['실적', /^실적예상치(상회|하회|부합)$/u]
  ];
  for (const [label, pattern] of priorities) {
    const match = tags.map(tag => pattern.exec(tag)).find(Boolean);
    if (match) {
      const outcome = label === '실적' ? match[1] : match[2];
      const percent = label !== '실적' && match[1] ? ' ' + match[1] : '';
      return [label + ' 예상치' + percent + ' ' + outcome];
    }
  }
  if (tags.includes('실적')) return ['실적 발표'];
  return original.slice(0, 1);
}

function dividendKeyword(raw, title) {
  if (raw.source !== OWN_SOURCE || raw.category !== '재무') return '';
  const action = /^배당(?:금)?\s+(인상|인하)$/u.exec(text(raw.keyword, 20))?.[1];
  if (action) return '배당금 ' + action;
  if (!list(raw.issues, 5, 40).includes('배당')) return '';
  const verb = /주당 배당금을 .{0,100}?(올렸다|내렸다)/u.exec(title)?.[1];
  return verb ? '배당금 ' + (verb === '올렸다' ? '인상' : '인하') : '';
}

function cleanMarkets(raw, title, issues) {
  const markets = list(raw.markets, 5, 20);
  if (raw.source !== OWN_SOURCE || raw.category !== '지표') return markets;
  const inventory = /^(?:미국\s+)?(?:(?:EIA|API)\s+)?원유\s*재고/u;
  return [title, ...issues, text(raw.keyword, 40)].some(value => inventory.test(value))
    ? [...new Set([...markets, 'WTI 유가'])] : markets;
}

// Own analyst/earnings news carries one ticker; its sector and themes come from the
// per-ticker table (backend/data/stock_sector_theme.json), not from AI.
const STOCK_TAGGED_CATEGORIES = new Set(['실적', '투자의견', '어닝콜']);
function stockTaxonomyTags(raw) {
  if (raw?.source !== OWN_SOURCE || !STOCK_TAGGED_CATEGORIES.has(raw?.category)) return null;
  const ticker = list(raw.tickers, 5, 12).map(t => t.replace(/^\$/, '').toUpperCase())
    .find(t => Object.hasOwn(STOCK_TAXONOMY, t));
  if (!ticker) return null;
  const entry = STOCK_TAXONOMY[ticker];
  return {
    related_sectors: [entry.s[1]], related_sector_ids: [entry.s[0]],
    ...(entry.t.length ? { related_themes: entry.t.map(t => t[1]), related_theme_ids: entry.t.map(t => t[0]) } : {}),
    taxonomy_version: STOCK_TAXONOMY_VERSION
  };
}

function cleanItem(raw, names, alpaca = false) {
  if (statisticalPost(raw) || isExcludedFinancialJuiceNews(raw)) return null;
  const own = raw?.source === OWN_SOURCE;
  const indicatorPair = own && ['indicator_release_pair','indicator_schedule_pair'].includes(raw?.article_format) && ['지표','일정'].includes(raw.category);
  const indicatorIntro = own && ['지표','일정'].includes(raw.category) ? text(raw.indicator_intro,300) : '';
  // Owner also stopped the stock-popularity premarket technical-signal articles.
  if (own && (raw?.article_format === 'ta_premarket' || (raw?.category === '기술적' && /^장전 개미 인기종목\s/.test(raw?.title || '')))) return null;
  // Fed's title-free two-sentence summary is passed through the existing title field
  // only for compatibility with the current news widget; the UI renders it body-only.
  const fedBodyOnly = own && raw?.category === '연준'
    && raw?.article_format === 'fed_two_sentence_summary';
  const rawSummary = text(raw?.summary, 900);
  const title = fedBodyOnly ? rawSummary : koreanAnalystTitle(raw, text(raw?.title, 500), names);
  const url = text(raw?.url, 500);
  const published = text(raw?.published_at, 40);
  const translatedAt = text(raw?.translated_at, 40);
  const aiAnalyzed = text(raw?.ai_analyzed_at, 40);
  const wire = raw?.source === 'FinancialJuice';
  const factIssue = wire ? wireFactIssue(raw.title_en) : '';
  const headlineKeyword = wire ? text(raw.headline_keyword, 60) : '';
  if (!title || (!own && !/^https:\/\//.test(url)) || Number.isNaN(Date.parse(published))) return null;
  if (!/^[a-f0-9]{16}$/.test(String(raw.id || ''))) return null;
  const dividend = dividendKeyword(raw, title);
  const displayKeyword = wire ? financialJuiceDisplayKeyword(raw, headlineKeyword) : '';
  const issues = wire ? (displayKeyword ? [displayKeyword] : factIssue ? [factIssue] : [])
    : dividend ? [dividend] : indicatorPair ? list(raw.issues, 5, 100) : own && raw.category === '실적' ? earningsIssues(raw) : indicatorIssues(raw, title);
  const explicit=raw.taxonomy_version==='tv-20270102-11-sector' && Array.isArray(raw.article_related_labels);
  const relatedSectors = wire || alpaca || explicit ? list(raw.related_sectors, 20, 80) : [];
  const relatedThemes = wire || alpaca || explicit ? list(raw.related_themes, 20, 80) : [];
  const stockTags = stockTaxonomyTags(raw);
  // Published deterministic release/opinion narratives retain all existing facts and labels.
  const impact = own && ['지표','실적','투자의견'].includes(raw.category) ? text(raw.market_impact, 300) : '';
  const articleTitle = impact && !title.endsWith(impact) ? `${title} ${impact}` : title;
  return {
    ...(relatedSectors.length ? { related_sectors: relatedSectors, related_sector_ids: list(raw.related_sector_ids, 20, 80) } : {}),
    ...(relatedThemes.length ? { related_themes: relatedThemes, related_theme_ids: list(raw.related_theme_ids, 20, 80) } : {}),
    ...((wire || alpaca || explicit) && (relatedSectors.length || relatedThemes.length) ? { taxonomy_version: text(raw.taxonomy_version, 40) } : {}),
    ...(stockTags || {}),
    article_related_labels:explicit?list(raw.article_related_labels,40,80):[...relatedSectors,...relatedThemes],
    id: 'macro:' + raw.id, title: articleTitle, title_en: text(raw.title_en, 300),
    summary: fedBodyOnly ? '' : rawSummary,
    ...(fedBodyOnly ? { body: rawSummary, body_only: true } : {}),
    ...(indicatorPair ? {article_format:raw.article_format} : {}),
    ...(indicatorIntro ? {indicator_intro:indicatorIntro} : {}),
    url: own ? '' : url, published_at: published,
    ...(wire && Number.isFinite(Date.parse(translatedAt)) ? { translated_at: translatedAt } : {}),
    ai_analyzed_at: Number.isFinite(Date.parse(aiAnalyzed)) ? aiAnalyzed : '',
    source: text(raw.source, 20) || '미국 정부',
    category: CATEGORIES.has(raw.category) ? raw.category : '정책·규제',
    // 외신 소분류 from the collector's fixed rules; the widget lists it under that tab as well.
    ...(wire ? { rule_category: text(raw.rule_category, 20) } : {}),
    // FinancialJuice stays in the 속보 main category; its AI headline keyword is not a market mapping.
    tickers: list(raw.tickers, 5, 12),
    issues,
    markets: cleanMarkets(raw, title, issues),
    keyword: wire ? (headlineKeyword || factIssue) : dividend || text(raw.keyword, indicatorPair ? 100 : 20),
    headline_keyword: headlineKeyword
  };
}

async function readItems(env, key) {
  const object = await env.DATA_R2.get(key);
  if (!object) return { items: [], generated_at: null };
  const data = await object.json();
  if (data?.ok !== true || !Array.isArray(data.items)) throw new Error('invalid');
  return { items: data.items, generated_at: text(data.generated_at, 40) || null };
}

async function enabledAlpacaItems(env) {
  // An explicit false provides an emergency display switch. The exporter opts in via its feed flag.
  if (env.ALPACA_PUBLIC_NEWS_ENABLED === 'false') return [];
  try {
    const object = await env.DATA_R2.get(ALPACA_KEY);
    if (!object) return [];
    const data = await object.json();
    if (data?.ok !== true || data.publication_enabled !== true || !Array.isArray(data.items)) return [];
    const now = Date.now();
    return data.items.slice(0, 200).filter(row =>
      row && row.source === OWN_SOURCE && ARTICLE_MIDDLE_CATEGORIES.has(row.category) &&
      Array.isArray(row.tickers) && (row.main_category === '종목' || row.category === '정책' || row.category === '원자재' || row.tickers.length > 0) &&
      Date.parse(row.published_at) <= now + 300000 && Date.parse(row.published_at) >= now - 86400000
    ).map(row => ({
      id: row.id, source: OWN_SOURCE, main_category:'종목', category: row.category,
      title: row.title, summary: row.summary, body: row.body, article_format: row.article_format, company_profiles: row.company_profiles, url: '', published_at: row.published_at,
      ai_analyzed_at: row.ai_analyzed_at,
      tickers: row.tickers, issues: row.issues, keyword: row.keyword, markets: [],
      related_sectors: row.related_sectors, related_sector_ids: row.related_sector_ids,
      related_themes: row.related_themes, related_theme_ids: row.related_theme_ids,
      taxonomy_version: row.taxonomy_version
    }));
  } catch (_) { return []; }
}
// Reuters has one approved whole-provider feed with a separately recorded article-source timestamp.
async function enabledReutersItems(env) {
  try {
    const object = await env.DATA_R2.get('news/stocks/us/REUTERSWEEKEND.json');
    if (!object) return [];
    const data = await object.json();
    if (data?.ok !== true || data.publication_enabled !== true || data.provider !== 'Reuters' || !Array.isArray(data.items)) return [];
    const now = Date.now();
    const mainCategories=new Set(['시장','종목','업종','테마']);
    return data.items.slice(0,200).filter(row => row?.provider === 'Reuters' && row.source === OWN_SOURCE &&
      mainCategories.has(row.main_category) && (ARTICLE_MIDDLE_CATEGORIES.has(row.category) || ['업종','테마'].includes(row.category)) && row.article_format === 'ai_body' &&
      text(row.body,6000) && (row.main_category === '시장' || text(row.keyword,100)) && Number.isFinite(Date.parse(row.source_published_at)) &&
      Date.parse(row.published_at) <= now + 300000 && Date.parse(row.published_at) >= now - 86400000);
  } catch (_) { return []; }
}
async function enabledBeinCryptoItems(env) {
  try {
    const object=await env.DATA_R2.get('news/stocks/us/BICOWN.json');
    if (!object) return [];
    const data=await object.json();
    if(data?.ok!==true || data.provider!=='BeInCrypto' || data.publication_enabled!==true || !Array.isArray(data.items))return [];
    const now=Date.now();
    return data.items.slice(0,200).filter(row=> {
      const at=Date.parse(row?.source_published_at);
      return row?.provider==='BeInCrypto' && row.source===OWN_SOURCE &&
        ['시장','종목','섹터','업종'].includes(row.main_category) &&
        (ARTICLE_MIDDLE_CATEGORIES.has(row.category)||['섹터','업종'].includes(row.category)) &&
        row.article_format==='ai_body' && text(row.title,500) && text(row.body,6000) &&
        /^https:\/\/kr\.tradingview\.com\/news\//.test(row.url||'') &&
        Number.isFinite(at) && at>=now-86400000 && at<=now+300000;
    }).map(row=>row.main_category==='섹터'?{...row,main_category:'업종',category:'업종'}:row);
  }catch(_){return [];}
}
async function enabledEarningsCallItems(env) {
  try {
    const object = await env.DATA_R2.get('news/stocks/us/EARNINGSCALLS.json');
    if (!object) return [];
    const data = await object.json();
    if (data?.ok !== true || data.provider !== 'Quartr' || data.publication_enabled !== true || !Array.isArray(data.items)) return [];
    const now = Date.now();
    return data.items.slice(0,200).filter(row => row?.provider === 'Quartr' && row.source === OWN_SOURCE &&
      row.main_category === '종목' && row.category === '어닝콜' && row.article_format === 'ai_body' &&
      text(row.body,6000) && text(row.keyword,100) && Array.isArray(row.tickers) && row.tickers.length === 1 &&
      Number.isFinite(Date.parse(row.source_published_at)) &&
      Date.parse(row.published_at) <= now+300000 && Date.parse(row.published_at) >= now-86400000);
  } catch (_) { return []; }
}

const RELATED_INDUSTRY_MARKETS=Object.freeze({'반도체':'필라델피아 반도체'});
const SECTOR_NEWS_CATEGORIES=new Set(['섹터','업종','테마']);
// Article classification and the related market widget are independent.
export function withRelatedIndustryMarket(row) {
  if (row?.source!==OWN_SOURCE || row.market==='kr') return row;
  const sector=SECTOR_NEWS_CATEGORIES.has(row.main_category)||SECTOR_NEWS_CATEGORIES.has(row.category);
  // A real copper commodity event is separate from a mining company's stock classification.
  // Require both its specific commodity-event headline and matching article body evidence.
  const copper = row.category==='원자재' && row.article_format==='ai_body'
    && /(?:정제동|구리)\s*(?:수입|수출|가격|선물|관세|공급|수요|재고)/u.test(text(row.title,500))
    && /정제동|구리/u.test(text(row.body||row.summary,6000));
  // US policy-rate news belongs alongside Treasury news as a related issue, not
  // as a claim that a Treasury yield moved. Do not map foreign-rate reports
  // or stories that only mention the Fed in passing.
  const rateHeadline=text(row.title,500), rateBody=text(row.body||row.summary,6000);
  const usRateExplicit=/(?:미국|미)\s*(?:기준|정책)\s*금리/u;
  const fedRateHeadline=/^(?:(?:미국|미)\s*)?(?:연준|연방준비제도|FOMC|Fed|Federal Reserve|파월(?:\s*연준)?(?:\s*의장)?)[^.!?]{0,26}금리\s*(?:동결|인상|인하|유지|전망|정책|결정|조정|경로)/iu;
  const foreignRate=/(?:한국|일본|중국|영국|유럽|캐나다|호주|인도|스위스|브라질|러시아|대만|뉴질랜드|ECB|BOJ|BOE|한은|일본은행|인민은행)\s*(?:의\s*)?(?:기준|정책)?\s*금리/iu;
  const usRateNews=row.main_category==='시장' && row.category==='금리' && row.article_format==='ai_body'
    && (usRateExplicit.test(rateHeadline) || (fedRateHeadline.test(rateHeadline) && !foreignRate.test(rateHeadline)))
    && (usRateExplicit.test(rateBody) || /(?:연준|연방준비제도|FOMC|Fed|Federal Reserve|파월)[^.!?]{0,80}금리/iu.test(rateBody));
  if (!sector && row.main_category!=='시장' && row.category!=='정책' && !copper) return row;
  const labels=[...list(row.related_themes,20,80),...list(row.related_sectors,20,80),...list(row.article_related_labels,40,80)];
  if (sector && row.sector_name) labels.push(row.sector_name);
  const related=labels.filter(v=>Object.hasOwn(RELATED_INDUSTRY_MARKETS,v)).map(v=>RELATED_INDUSTRY_MARKETS[v]);
  if (copper) related.push('구리');
  if (usRateNews) related.push('미 국채');
  return related.length ? {...row,market_relation:copper?'commodity':usRateNews?'rate':'industry',markets:[...new Set([...list(row.markets,10,30),...related])]} : row;
}

export async function macroFeed({ env }, original = false, withKrPopular = false) {
  if (!env.DATA_R2 || typeof env.DATA_R2.get !== 'function') {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  let macro;
  try {
    macro = await readItems(env, OBJECT_KEY);
  } catch (_) {
    return Response.json({ ok: false, error: 'macro_news_unavailable', items: [] }, { status: 503 });
  }
  // Our own news is optional: a missing or broken object never hides the macro headlines.
  let own = { items: [] };
  try { own = await readItems(env, OWN_KEY); } catch (_) {}
  const names = await analystKoreanNames(env, own.items);
  const cutoff = Date.now() - 86400000;
  const existing = [...macro.items, ...own.items].map(raw => cleanItem(raw, names)).filter(row => row && Date.parse(row.published_at) >= cutoff);
  // Isolated Bitcoin own-news object: errors never affect existing feeds.
  try {
    const bitcoin = await readItems(env, BITCOIN_KEY);
    const now = Date.now();
    for (const raw of bitcoin.items) {
      if (raw?.source !== OWN_SOURCE || raw.provider !== 'The Block' || raw.category !== '시장' || raw.article_format !== 'bitcoin_two_sentence_summary' || !/^https:\/\/www\.theblock\.co\//.test(raw.source_url || '') || !(Date.parse(raw.published_at) >= now - 86400000 && Date.parse(raw.published_at) <= now + 300000)) continue;
      const body = text(raw.summary, 900);
      const keyword = text(raw.keyword, 80);
      if (!body || !keyword) continue;
      const row = cleanItem({ ...raw, title: body }, names);
      if (row) existing.push({ ...row, summary: '', body, body_only: true, article_format: raw.article_format, keyword, issues: [keyword], markets: ['비트코인'], url: raw.source_url, provider: raw.provider });
    }
  } catch (_) {}
  const seen = new Set(existing.map(row => row.id));
  const extra = [...await enabledAlpacaItems(env), ...await enabledReutersItems(env), ...await enabledBeinCryptoItems(env), ...await enabledEarningsCallItems(env)].map(raw => {
    const item = cleanItem(raw, names, true);
    // Only the new feed may use the existing widget's company-movement category.
    if (!item) return null;
    const body = text(raw.body || raw.summary, 6000);
    const company_profiles = Object.fromEntries(item.tickers.flatMap(symbol => {
      const intro = text(raw.company_profiles?.[symbol], 160);
      return intro ? [[symbol, intro]] : [];
    }));
    return { ...item, category: raw.category, keyword: text(raw.keyword, 60), summary: body,
      body, article_format: 'ai_body', company_profiles,
      ...(raw.main_category ? {main_category:raw.main_category} : {}),
      ...(raw.provider === 'Reuters' ? { provider: 'Reuters', main_category: raw.main_category,
        source_published_at: raw.source_published_at, markets: list(raw.markets,10,30),
        ...(raw.main_category === '시장' && !text(raw.keyword,60) ? { issues: [] } : {}),
        tickers: raw.main_category === '시장' ? [] : list(raw.tickers,20,12), url: /^https:\/\/kr\.tradingview\.com\/news\//.test(raw.url || '') ? raw.url : '' } : {}),
      ...(raw.provider === 'BeInCrypto' ? {provider:'BeInCrypto',main_category:raw.main_category,source_published_at:raw.source_published_at,markets:list(raw.markets,10,30),issues:text(raw.keyword,60)?[text(raw.keyword,60)]:[],url:raw.url} : {}),
      ...(raw.provider === 'Quartr' ? {provider:'Quartr', main_category:'종목',source_published_at:raw.source_published_at,
        issues:[text(raw.keyword,60)],url:/^https:\/\/www\.tradingview\.com\/news\//.test(raw.url || '')?raw.url:''} : {}) };
  }).filter(row => row && !seen.has(row.id) && seen.add(row.id));
  // New one-time domestic surge alerts are independent of AI summaries and US premarket news.
  const intraday = withKrPopular ? await readKrPopularIntraday(env) : [];
  const surges = withKrPopular ? await readKrPopularSurges(env) : [];
  const usSurges = await readUsPopularSurges(env);
  const usClose = await readUsPopularClose(env);
  const krIpos = await readKrIpoNews(env);
  const themeClose = await readUsThemeClose(env);
  const sectorWhyUp = await readUsSectorWhyUp(env);
  const krSectorWhyUp = await readKrSectorWhyUp(env);
  const rows = [...existing, ...extra, ...(withKrPopular ? krPopularPublished() : []), ...intraday, ...surges, ...usSurges, ...usClose, ...krIpos, ...themeClose, ...sectorWhyUp, ...krSectorWhyUp].map(withRelatedIndustryMarket).sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at));
  const items = (original ? rows : applyMacroEditorial(rows, await readPublicDesk(env))).slice(0, 500);
  return Response.json({ ok: true, generated_at: macro.generated_at, items: original ? items : await attachStockClassifications(env,items) }, { headers: CACHE });
}
export async function onRequestGet(context) {
  const withKrPopular = context.request ? new URL(context.request.url).searchParams.get('include') === 'kr-popular' : false;
  return macroFeed(context, false, withKrPopular);
}
