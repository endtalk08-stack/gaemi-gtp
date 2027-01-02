"""Fixed rules (no AI) that decide which wire headlines we keep and how we label them.

classify(title) -> None (dropped) or {"category", "issues", "tickers", "markets"}

* category: one 소분류 of the news widget (종목: 실적 투자의견 계약 제품 재무 인수합병 법률 수급,
  시장: 지수 지표 연준 정책 국제 채권 원자재; 대분류 ETF = ETF + 비트코인). A headline that matches no rule is dropped —
  that is the filter.
* issues: up to three Korean tags for 관련 이슈 (#관세, #유가 ...).
* tickers: US tickers for 관련 종목 ($AAPL in the text or a known company name).
* markets: index / rate / commodity names for 관련 시장.
* A headline with neither a ticker nor a market is dropped (nothing to measure a move on).

Rules are checked top to bottom; the first match wins.
"""
from __future__ import annotations

import re
from backend.us_alpaca_public_export import FLOW_EVENT, OWNERSHIP_DISCLOSURE, financial_flow

# Noise that never becomes news: paid analysis, order imbalances, option expiries, routine fixings,
# sentiment gauges, and repeated civil-defence alerts.
DROP = re.compile(
    r"FJElite|\bImbalance\b|Options? Expir|Week Ahead|(?<!Crypto )Fear & Greed|"
    r"Effective Fed funds rate|Secured overnight financing rate|"
    r"civil defen[cs]e (issues warning|: danger)|danger (has passed|over)|falling shrapnel|"
    r"^(Watch|Listen|Live|Podcast|Join|Subscribe)\b", re.I)

# Economic releases of other countries ("Canadian Current Account Actual ...").
FOREIGN_DATA = re.compile(r"^(?!US\b|U\.S\.)[A-Z][A-Za-z.\- ]+ (Actual|Forecast)\b|"
                          r"^(Canadian|Italian|German|French|UK|British|Japanese|Chinese|Australian|"
                          r"Swiss|Spanish|Eurozone|EU|New Zealand|Korean|Indian)\b.*\bActual\b")
# Other countries' domestic politics / ratings / central banks (kept out unless they also hit a
# market rule below that names the US, oil, or a war zone).
FOREIGN_ONLY = re.compile(
    r"\b(France|French|Germany|German|Italy|Italian|Canada|Canadian|Spain|Spanish|Netherlands|Dutch|"
    r"Japan|Japanese|BoJ|ECB|BoE|SNB|RBA|RBNZ|PBOC|Australia|Latvia|Turkish|Turkey|Poland|Brazil|Mexico|"
    r"India|Indian|Korea|Korean|Swiss|EU|European Union|Eurozone|S&P on|S&P:)(?=\W|$)")

# 지표 is for US data only. Other countries' releases (India's RBI forecasts, foreign S&P Global
# PMIs) and their follow-up lines without a country name are dropped unless the US is named.
US_DATA = re.compile(r"^(US|U\.S\.)\b|\bUS\b|\bU\.S\.|\bAmerican\b|\bFed\b|\bISM\b|\bnonfarm payrolls\b|"
                     r"\bjobless claims\b|\bChallenger\b|\bADP\b|\bJOLTS?\b|\bPCE\b|\bBeige Book\b|"
                     r"\bMichigan\b|\bConference Board\b|\bGDPNow\b|\bChicago PMI\b|\bPhilly\b|\bEmpire State\b|"
                     r"\bTreasury\b|\bBLS\b|\bBEA\b", re.I)
FOREIGN_DATA_SOURCE = re.compile(r"\bS&P Global\b(?!.*\bUS\b)|\bRatingdog\b|\bCaixin\b|\bRBI\b|\bFY ?\d{2}\b", re.I)

TICKER = re.compile(r"\$([A-Z]{1,5}(?:\.[A-Z])?)\b")
COMPANIES = [
    # 민재 2026-12-19: 앤트로픽·스페이스X를 맨 앞에(제목에 같이 나온 애플 등보다 먼저 관련 종목 1번).
    (r"\bAnthropic\b", "ANT"), (r"\bSpaceX\b", "SPCX"),
    (r"\bNvidia\b|\bNVIDIA\b", "NVDA"), (r"\bApple\b", "AAPL"), (r"\bMicrosoft\b", "MSFT"),
    (r"\bAmazon\b", "AMZN"), (r"\bAlphabet\b|\bGoogle\b", "GOOGL"), (r"\bMeta\b|\bFacebook\b", "META"),
    (r"\bTesla\b", "TSLA"), (r"\bAMD\b", "AMD"), (r"\bBroadcom\b", "AVGO"), (r"\bTSMC\b", "TSM"),
    (r"\bMicron\b", "MU"), (r"\bIntel\b", "INTC"), (r"\bNetflix\b", "NFLX"), (r"\bPalantir\b", "PLTR"),
    (r"\bOracle\b", "ORCL"), (r"\bQualcomm\b", "QCOM"), (r"\bBoeing\b", "BA"), (r"\bJPMorgan\b", "JPM"),
    (r"\bGoldman Sachs\b", "GS"), (r"\bBerkshire\b", "BRK.B"), (r"\bExxon\b", "XOM"), (r"\bChevron\b", "CVX"),
    (r"\bCoinbase\b", "COIN"), (r"\bMicroStrategy\b|\bStrategy Inc\b", "MSTR"), (r"\bSalesforce\b", "CRM"),
    (r"\bAdobe\b", "ADBE"), (r"\bWalmart\b", "WMT"), (r"\bCostco\b", "COST"), (r"\bEli Lilly\b", "LLY"),
    (r"\bNovo Nordisk\b", "NVO"), (r"\bPfizer\b", "PFE"), (r"\bUnitedHealth\b", "UNH"), (r"\bDisney\b", "DIS"),
    (r"\bUber\b", "UBER"), (r"\bSuper Micro\b", "SMCI"), (r"\bArm Holdings\b", "ARM"), (r"\bSnowflake\b", "SNOW"),
    (r"\bBank of America\b", "BAC"), (r"\bCitigroup\b", "C"), (r"\bWells Fargo\b", "WFC"),
]
COMPANIES = [(re.compile(p), t) for p, t in COMPANIES]

# 종목 소분류, checked in order when a headline names a company.
STOCK_RULES = [
    ("실적", r"\bearnings\b|\bEPS\b|\brevenue\b|\bquarterly results\b|\bguidance\b|\bQ[1-4]\b|\bprofit\b|\bsales (rose|fell|beat|miss)"),
    ("투자의견", r"\bupgrade|\bdowngrade|price target|\bPT\b|\boverweight\b|\bunderweight\b|\boutperform|\bunderperform|\binitiat\w* (coverage|at)"),
    ("인수합병", r"\bacquir|\bacquisition\b|\bmerger\b|\bmerge\b|\btakeover\b|\bbuyout\b|\bCEO\b|\bresign|\bsteps? down\b|\blayoff|\bjob cuts?\b|\brestructur"),
    ("재무", r"\bbuyback\b|\brepurchase\b|\bdividend\b|\boffering\b|\bstock split\b|\bconsolidation\b|\bdebt\b|\bbonds? sale\b|\braises? \$"),
    ("법률", r"\bsues?\b|\bsued\b|\blawsuit\b|\bcountersues?\b|\bprobe\b|\binvestigat|\bantitrust\b|\bfine[ds]?\b|\bsettle(ment|s)?\b|\bSEC\b|\bDOJ\b|\bFTC\b|\brecall\b|\bbreach"),
    ("수급", FLOW_EVENT.pattern),
    ("경영", OWNERSHIP_DISCLOSURE.pattern),
    ("계약", r"\bcontract\b|\bdeal\b|\bagreement\b|\bpartnership\b|\balliance\b|\bpartners? with\b|\bsupply\b|\border\b|\blease|\bleasing\b"),
    ("제품", r"."),          # any other company news: products, technology, operations
]
STOCK_RULES = [(name, re.compile(p, re.I)) for name, p in STOCK_RULES]

# 시장 소분류, checked in order.
MARKET_RULES = [
    ("ETF", r"\bbitcoin\b|\bBTC\b|\bether(eum)?\b|\bETH\b|\bcrypto(currenc(y|ies))?\b|\bstablecoins?\b|\bSolana\b|\bXRP\b|\bdigital assets?\b"),
    ("ETF", r"\bETFs?\b|\bfund (flows?|inflows?|outflows?)\b|\b(inflows?|outflows?) (into|from) .*\bfunds?\b"),
    ("지표", r"^(US|U\.S\.) .*\bActual\b|\b(CPI|PCE|PPI|nonfarm|payrolls|jobless claims|unemployment rate|"
             r"retail sales|GDP|ISM|PMI|durable goods|housing starts|consumer confidence|trade balance)\b"),
    ("연준", r"\bFed\b|\bFOMC\b|\bFederal Reserve\b|\bPowell\b|\bWaller\b|\bWilliams\b|\bBowman\b|\bJefferson\b|"
             r"\bGoolsbee\b|\bDaly\b|\bHammack\b|\bLogan\b|\bMusalem\b|\bKashkari\b|\bBarkin\b|\bBostic\b|\brate cut\b|\brate hike\b"),
    ("채권", r"\bTreasury (yield|auction|bill|note|bond)s?\b|\b(2|5|10|30)-year (yield|note|bond)\b|\byields?\b|\bbond market\b"),
    ("원자재", r"\bcrude\b|\boil\b|\bBrent\b|\bWTI\b|\bOPEC\b|\bnatural gas\b|\bgasoline\b|\bdiesel\b|\bgold\b|\bsilver\b|\bcopper\b|\brefiner(y|ies)\b"),
    ("정책", r"\bTrump\b|\bWhite House\b|\bBessent\b|\bLutnick\b|\bGreer\b|\btariffs?\b|\bexport (curbs|controls)\b|"
             r"\bsanctions?\b|\bCongress\b|\bSenate\b|\bHouse passes\b|\bshutdown\b|\bexecutive order\b|\bUS Treasury\b"),
    ("국제", r"\bIran\b|\bIsrael\b|\bHouthis?\b|\bHormuz\b|\bSaudi\b|\bYemen\b|\bRussia\b|\bUkraine\b|\bPutin\b|"
             r"\bZelensky\b|\bChina\b|\bChinese\b|\bTaiwan\b|\bNorth Korea\b|\bVenezuela\b|\bIraq\b|\bGaza\b|\bHezbollah\b|\bRed Sea\b|\bUKMTO\b"),
    ("지수", r"\bS&P 500\b|\bNasdaq\b|\bDow\b|\bRussell\b|\bUS stocks?\b|\bWall Street\b|\bVIX\b"),
]
MARKET_RULES = [(name, re.compile(p, re.I)) for name, p in MARKET_RULES]

ISSUES = [
    (r"\btariffs?\b", "#관세"), (r"\bexport (curbs|controls)\b", "#수출통제"), (r"\bsanctions?\b", "#제재"),
    (r"\bIran\b", "#이란"), (r"\bHouthis?\b", "#후티반군"), (r"\bHormuz\b", "#호르무즈해협"), (r"\bSaudi\b", "#사우디"),
    (r"\bIsrael\b", "#이스라엘"), (r"\bRussia\b|\bPutin\b", "#러시아"), (r"\bUkraine\b", "#우크라이나"),
    (r"\bChina\b|\bChinese\b", "#중국"), (r"\bOPEC\b", "#OPEC"), (r"\bcrude\b|\boil\b|\bBrent\b|\bWTI\b", "#유가"),
    (r"\bgold\b", "#금"), (r"\bFed\b|\bFOMC\b|\bPowell\b|\brate (cut|hike)s?\b", "#금리"),
    (r"\bCPI\b|\bPCE\b|\binflation\b", "#물가"), (r"\bpayrolls\b|\bjobless\b|\bunemployment\b|\bjobs\b", "#고용"),
    (r"\bGDP\b", "#성장률"), (r"\bAI\b|\bGPUs?\b|\bcompute\b", "#AI"), (r"\bchips?\b|\bsemiconductor", "#반도체"),
    (r"\bBlackwell\b", "#블랙웰"), (r"\bearnings\b|\bEPS\b", "#실적"), (r"\btrade secrets?\b", "#영업비밀"),
    (r"\bcrypto\w*\b|\bbitcoin\b", "#가상자산"), (r"\bshipping\b|\bvessel\b|\btanker\b|\bcargo ship\b", "#해운"),
]
ISSUES = [(re.compile(p, re.I if not p.startswith(r"\bAI") else 0), tag) for p, tag in ISSUES]

# 관련 시장 by 소분류, plus keyword extras.
MARKETS_BY_CATEGORY = {
    "지표": ["나스닥100", "미 국채", "달러"], "연준": ["나스닥100", "미 국채", "달러"],
    "채권": ["미 국채", "달러"], "정책": ["나스닥100", "S&P500"], "지수": ["나스닥100", "S&P500"],
}
MARKET_WORDS = [
    (re.compile(r"\bcrude\b|\boil\b|\bBrent\b|\bWTI\b|\bOPEC\b|\brefiner|\btanker\b|\bHormuz\b|"
                r"\bIran\b|\bIsrael\b|\bHouthis?\b|\bSaudi\b|\bRed Sea\b|\bgasoline\b|\bdiesel\b", re.I), "WTI 유가"),
    (re.compile(r"\bgold\b", re.I), "금"), (re.compile(r"\bnatural gas\b", re.I), "천연가스"),
    (re.compile(r"\bbitcoin\b|\bcrypto", re.I), "비트코인"), (re.compile(r"\bdollar\b|\byuan\b|\byen\b|\bEUR/USD\b", re.I), "달러"),
    (re.compile(r"\bchips?\b|\bsemiconductor|\bGPUs?\b|\bBlackwell\b", re.I), "필라델피아 반도체"),
]


def tickers_in(title):
    found = []
    for symbol in TICKER.findall(title):
        if symbol not in found:
            found.append(symbol)
    for pattern, symbol in COMPANIES:
        if symbol not in found and pattern.search(title):
            found.append(symbol)
    return found[:3]


def issues_in(title):
    out = []
    for pattern, tag in ISSUES:
        if tag not in out and pattern.search(title):
            out.append(tag)
    return out[:3]


def markets_for(category, title):
    out = list(MARKETS_BY_CATEGORY.get(category, []))
    if (category == "ETF" or (category=="수급" and re.search(r"\bETFs?\b",title,re.I))) and not re.search(r"\bbitcoin\b|\bBTC\b|\bether(eum)?\b|\bETH\b|\bcrypto|\bstablecoin|\bSolana\b|\bXRP\b|\bdigital asset", title, re.I):
        out = ["나스닥100", "S&P500"]
    for pattern, name in MARKET_WORDS:
        if name not in out and pattern.search(title):
            out.append(name)
    return out[:3]


def strip_title(title):
    """'FinancialJuice: OpenAI countersues Apple - FT. $AAPL' -> 'OpenAI countersues Apple - FT.'"""
    title = re.sub(r"^\s*FinancialJuice:\s*", "", title or "")
    title = TICKER.sub("", title)
    return re.sub(r"\s+", " ", title).strip(" -")


def repeat_key(title):
    """First words of a headline, used to skip a burst of near-identical alerts
    ("Saudi-led coalition: intercepts and destroys ..." several times an hour)."""
    words = re.findall(r"[a-z0-9]+", strip_title(title).lower())
    return " ".join(words[:5])


# ---- 지표 뜻 태그: what a US release means ('#고용 견조'), from the wire's own numbers ----
# Indicator name (checked in order) -> (tag when above the forecast or previous, tag when below).
DATA_MEANING = [(re.compile(p, re.I), up, down) for p, up, down in [
    (r"jobless claims|unemployment rate", "고용 둔화", "고용 견조"),
    (r"challenger|layoffs", "감원 증가", "감원 감소"),
    (r"prices paid|prices index", "물가 압력 확대", "물가 압력 완화"),
    (r"core (cpi|pce|inflation)", "근원물가 부담", "근원물가 둔화"),
    (r"\bcpi\b|inflation|pce price|\bppi\b", "물가 부담", "물가 둔화"),
    (r"hourly earnings", "임금 상승 부담", "임금 둔화"),
    (r"employment|payrolls|\badp\b|jolts|job openings", "고용 호조", "고용 둔화"),
    (r"new orders", "수요 호조", "수요 부진"),
    (r"bid-to-cover", "입찰 수요 호조", "입찰 수요 부진"),
    (r"(bill|note|bond|tips)\b.*\byield", "입찰 금리 상승", "입찰 금리 하락"),
    (r"crude|\beia\b", "원유 재고 증가", "원유 재고 감소"),
    (r"durable goods|factory orders", "주문 호조", "주문 부진"),
    (r"retail sales|personal spending", "소비 호조", "소비 부진"),
    (r"housing|building permits|home sales", "주택 경기 호조", "주택 경기 부진"),
    (r"consumer confidence|sentiment", "소비심리 개선", "소비심리 악화"),
    (r"services", "서비스업 경기 호조", "서비스업 경기 부진"),
    (r"manufacturing|philly|philadelphia|empire|chicago pmi", "제조업 경기 호조", "제조업 경기 부진"),
    (r"composite", "경기 호조", "경기 부진"),
    (r"\bgdp\b", "성장 호조", "성장 둔화"),
    (r"industrial production", "산업생산 호조", "산업생산 부진"),
    (r"trade balance", "무역적자 축소", "무역적자 확대"),
]]
RELEASE = re.compile(r"^(?:US|U\.S\.)\s+(?P<name>.+?)\s+Actual\s+(?P<a>-?[\d.,]+)\s*[%kKMBT]?\s*"
                     r"\(Forecast\s+(?P<f>[^,)]*),\s*Previous\s+(?P<p>[^,)]*)")
MOVE_UP = re.compile(r"\b(rises?|rose|jumps?|surges?|climbs?|highest|accelerat\w*|hotter|above)\b", re.I)
MOVE_DOWN = re.compile(r"\b(falls?|fell|drops?|declines?|slides?|lowest|slows?|cooler|below)\b", re.I)


def _number(text):
    m = re.match(r"\s*(-?[\d.,]+)", text or "")
    try:
        return float(m.group(1).replace(",", "")) if m else None
    except ValueError:
        return None


def data_meaning(title):
    """'고용 견조' for 'US Initial Jobless Claims Actual 181k (Forecast 191.5k, ...)', else ''."""
    title = title or ""
    release = RELEASE.search(title)
    name = release.group("name") if release else title
    rule = next(((up, down) for pattern, up, down in DATA_MEANING if pattern.search(name)), None)
    if not rule:
        return ""
    if release:
        a = _number(release.group("a"))
        base = _number(release.group("f"))
        if base is None:
            base = _number(release.group("p"))
        if a is None or base is None or a == base:
            return ""
        return rule[0] if a > base else rule[1]
    up, down = MOVE_UP.search(title), MOVE_DOWN.search(title)
    if bool(up) == bool(down):
        return ""
    return rule[0] if up else rule[1]


def classify(raw_title):
    """Return labels for a kept headline, or None when the headline is dropped."""
    title = re.sub(r"\s+", " ", raw_title or "").strip()
    title = re.sub(r"^\s*FinancialJuice:\s*", "", title)
    if not title or DROP.search(title) or FOREIGN_DATA.search(title):
        return None
    tickers = tickers_in(title)
    category = None
    if tickers:
        category = next(name for name, pattern in STOCK_RULES if pattern.search(title) and (name != "수급" or financial_flow(title)))
    else:
        if financial_flow(title):
            category = "수급"
        else:
            for name, pattern in MARKET_RULES:
                if pattern.search(title):
                    category = name
                    break
    if category is None:
        return None
    # Another country's own affairs (ratings, budgets, central banks) are dropped unless the
    # headline is about oil, a war zone or the US.
    if category == "지표" and (FOREIGN_DATA_SOURCE.search(title) or not US_DATA.search(title)):
        return None
    if category in ("정책", "채권", "지수", "지표") and FOREIGN_ONLY.search(title) and not re.search(r"\bUS\b|\bU\.S\.|\bTrump\b", title):
        return None
    if category == "국제" and FOREIGN_ONLY.search(title) and not MARKET_RULES[5][1].search(title):
        return None
    markets = markets_for(category, title)
    # Only news tied to something with a price (a stock or a market) is collected, so the move
    # after the news can be measured later.
    if not tickers and not markets:
        return None
    issues, keyword = issues_in(title), keyword_for(title, category)
    if category == "지표":
        meaning = data_meaning(title)
        if meaning:
            issues = ["#" + meaning] + [t for t in issues if t != "#" + meaning][:2]
            keyword = meaning
    return {"category": category, "issues": issues, "tickers": tickers, "markets": markets,
            "keyword": keyword}


# ---- 키워드: a short Toss-style label for boards where a full title does not fit (no AI) ----
KEYWORDS = [
    (r"\bupgrade", "투자의견 상향"), (r"\bdowngrade", "투자의견 하향"),
    (r"(raises?|lifts?|hikes?|boosts?|increases?)\b.*\b(price target|PT)\b|\b(price target|PT)\b.*\b(raised|to \$)", "목표가 상향"),
    (r"(cuts?|lowers?|reduces?|trims?)\b.*\b(price target|PT)\b|\b(price target|PT)\b.*\b(cut|lowered)", "목표가 하향"),
    (r"\b(beats?|tops?|exceeds?|above) (estimates?|expectations|forecasts?|consensus)", "실적 서프라이즈"),
    (r"\b(miss(es)?|below) (estimates?|expectations|forecasts?|consensus)", "실적 쇼크"),
    (r"\b(raises?|lifts?|boosts?) (its )?(full[- ]year )?(guidance|outlook|forecast)", "가이던스 상향"),
    (r"\b(cuts?|lowers?|slashes?) (its )?(full[- ]year )?(guidance|outlook|forecast)", "가이던스 하향"),
    (r"\b(counter)?sues?\b|\bsued\b|\blawsuit\b", "소송"), (r"\bantitrust\b", "반독점"),
    (r"\bprobe\b|\binvestigat", "당국 조사"), (r"\bfined?\b|\bpenalty\b", "벌금"), (r"\brecall", "리콜"),
    (r"\bhack|\bbreach", "해킹"),
    (r"\bmerger\b|\bmerge\b", "합병"), (r"\bacqui|\btakeover\b|\bbuyout\b", "인수"),
    (r"\bCEO\b|\bresign|\bsteps? down\b", "경영진 교체"), (r"\blayoff|\bjob cuts?\b", "감원"),
    (r"\bbuyback\b|\brepurchase\b", "자사주 매입"), (r"\bdividend\b", "배당"), (r"\boffering\b", "증자"),
    (r"\bstock split\b", "주식 분할"), (r"\bconsolidation\b|\breverse split\b", "주식 병합"),
    (r"\bcontract\b|\border\b", "수주"), (r"\bpartnership\b|\balliance\b|\bpartners? with\b", "제휴"),
    (r"\bFDA\b.*\bapprov|\bapprov\w*\b.*\bFDA\b", "FDA 승인"), (r"\blaunch|\bunveil", "신제품"),
    (r"\bBlackwell\b|\bGPUs?\b|\bAI chips?\b", "AI 칩"),
    (r"\bdeal\b|\bagreement\b|\blease|\bleasing\b", "계약"),
    (r"\btariffs?\b", "관세"), (r"\bexport (curbs|controls)\b", "수출 통제"), (r"\bsanctions?\b", "제재"),
    (r"\bHormuz\b", "호르무즈"), (r"\btanker\b|\bvessel\b|\bcargo ship\b|\bUKMTO\b|\bshipping\b", "해상 리스크"),
    (r"\bmissiles?\b|\bdrones?\b|\bstrikes?\b|\battack|\bintercept", "군사 충돌"),
    (r"\bOPEC\b", "OPEC"), (r"\b(crude|WTI|Brent)\b.*\bsettle", "유가 마감"), (r"\bsettle.*\b(gasoline|diesel|natural gas)\b", "에너지 선물 마감"),
    (r"\bgold\b", "금값"), (r"\brate cut", "금리 인하"), (r"\brate hike", "금리 인상"), (r"\bFOMC\b", "FOMC"),
    (r"\bPowell\b", "파월 발언"), (r"\bCPI\b|\binflation\b", "물가"), (r"\bpayrolls\b|\bjobless\b|\bunemployment\b", "고용"),
    (r"\bGDP\b", "GDP"), (r"\byields?\b", "국채 금리"),
]
KEYWORDS = [(re.compile(p, re.I), k) for p, k in KEYWORDS]
# Company words only label stock news; market words only label market news
# ("missile launched" is not a product launch, a "ceasefire deal" is not a contract).
STOCK_ONLY = {"투자의견 상향", "투자의견 하향", "목표가 상향", "목표가 하향", "실적 서프라이즈", "실적 쇼크",
              "가이던스 상향", "가이던스 하향", "소송", "반독점", "당국 조사", "벌금", "리콜", "해킹", "합병", "인수",
              "경영진 교체", "감원", "자사주 매입", "배당", "증자", "주식 분할", "주식 병합", "수주", "제휴",
              "FDA 승인", "신제품", "AI 칩", "계약"}
MARKET_CATEGORIES = {"지수", "지표", "연준", "정책", "국제", "채권", "원자재", "ETF"}


def keyword_for(title, category):
    """Short label for a headline, or "" when no listed phrase fits (never forced)."""
    market = category in MARKET_CATEGORIES
    for pattern, word in KEYWORDS:
        if (word in STOCK_ONLY) == market:
            continue
        if pattern.search(title or ""):
            return word
    return ""
