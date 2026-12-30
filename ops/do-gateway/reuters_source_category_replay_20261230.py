"""Read-only source classification replay, isolated from the deployed worker."""
import sqlite3,json,datetime as dt,re,sys
from pathlib import Path
from collections import Counter
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_alpaca_private as p
MARKET=set("지수 가상자산 지표 금리 정책 국제 원자재".split())
STOCK=set("일정 투자의견 실적 수급 계약 제품 재무 인수합병 경영 법률".split())
MAINS={"시장","종목","업종","테마"}
# Reuters arrives in Korean. The source headline is the subject, not AI tags
# or TradingView's related tickers (which can name unrelated companies).
# Narrow, ordered event rules; unresolved items remain saved for review.
_REUTERS_CATEGORY_RULES = [
    ("종목","투자의견",r"투자\s*의견|목표\s*(?:주가|가)|증권사\s*등급|애널리스트.{0,24}(?:등급|목표가)"),
    ("종목","재무",r"회계\s*(?:오류|부정|조작)|재무\s*제표\s*(?:수정|재작성)|감사\s*의견"),
    ("종목","수급",r"지수\s*(?:신규\s*)?편입|지수\s*편출|(?:주식|지분|수백만\s*주|\d[\d,만천백억.\s]*주).{0,18}(?:매입|매수|매도)|자사주\s*(?:매입|소각)|주식\s*(?:분할|병합)"),
    ("종목","제품",r"제품\s*리콜|차량.{0,32}리콜|카메라.{0,32}리콜|리콜.{0,32}(?:차량|제품)|신제품\s*(?:출시|공개)|(?:생산|출시)\s*착수"),
    ("종목","법률",r"(?:판사|법원).{0,35}(?:SEC|증권거래위원회|합의|소송|판결)|(?:차량|도어\s*핸들).{0,24}조사|조사.{0,24}(?:차량|도어\s*핸들)|반독점\s*(?:소송|조사)|기업\s*소송"),
    ("종목","실적",r"(?:분기|연간)\s*(?:실적|매출|순이익|영업이익).{0,25}(?:발표|예상|증가|감소|상회|하회)|실적\s*(?:발표|전망)|가이던스\s*(?:상향|하향)"),
    ("종목","인수합병",r"(?:기업|회사|사업부|경쟁사).{0,25}(?:인수\s*합병|인수\s*제안)|합병\s*(?:합의|계약|완료|발표)"),
    ("종목","경영",r"최고경영자\s*(?:사임|교체|선임)|CEO\s*(?:사임|교체|선임)|감원\s*(?:계획|발표)"),
    ("종목","계약",r"공급\s*계약|수주\s*(?:성공|발표|계약)|납품\s*계약"),
    ("시장","지수",r"(?:월가|뉴욕\s*증시|미국\s*증시|나스닥|S\s*&\s*P\s*500|다우(?:존스)?|코스피|코스닥).{0,34}(?:상승|하락|마감|약세|강세|급등|급락|혼조|반등)|(?:상승|하락|마감|급등|급락).{0,16}(?:뉴욕\s*증시|월가)|달러\s*인덱스"),
    ("시장","가상자산",r"(?:비트코인|이더리움|암호화폐|가상자산).{0,30}(?:가격|고점|하락|상승|반등|약세|강세|급락|급등)"),
    ("시장","지표",r"무역\s*(?:적자|흑자|수지)|소비자물가\s*지수|생산자물가\s*지수|비농업\s*고용|실업\s*수당|국내총생산|GDP\s*성장"),
    ("시장","원자재",r"(?:대두|원유|천연가스|알루미늄|구리|옥수수).{0,24}(?:대량\s*매입|수입량|공급량|선물|가격|프리미엄)|국제\s*유가|유가\s*(?:상승|하락|급등|급락)|금값"),
    ("업종","업종",r"크루즈\s*선사들|금융\s*업계|(?:반도체|희토류|보안|항공|해운|제약|바이오|금광|기술)\s*관련주.{0,20}(?:강세|약세|상승|하락)"),
    ("시장","금리",r"연준\s*(?:회의록|의사록|금리|독립성)|FOMC|국채\s*(?:금리|수익률)|기준\s*금리\s*(?:인상|인하|동결)"),
    ("시장","정책",r"긴급\s*사용\s*승인\s*종료|수출\s*통제|반도체\s*규제\s*법안|AI\s*칩\s*법안|무역\s*장벽\s*조사|관세\s*(?:부과|면제|인상|인하)|법안.{0,25}(?:서명|발효|제정)"),
    ("시장","국제",r"달러\s*(?:강세|약세)|엔화\s*(?:강세|약세)|외환\s*개입|외교\s*(?:갈등|협상)|정상\s*회담"),
]
_REUTERS_CATEGORY_RULES = [(main,cat,re.compile(pattern,re.I)) for main,cat,pattern in _REUTERS_CATEGORY_RULES]


def classify_reuters(inp):
    """Classify source evidence only, deterministically, without a model call."""
    headline=p.clean(inp.get("headline"))
    for main,cat,rule in _REUTERS_CATEGORY_RULES:
        if rule.search(headline):
            return main,cat
    # A short list of company names sometimes has no event in the headline.
    # Only use the actual source lead for this specific analyst-report case.
    lead=p.clean((inp.get("body") or "")[:650])
    if re.search(r"애널리스트|증권사|투자은행",lead) and re.search(r"목표\s*(?:주가|가)|투자\s*의견",lead):
        return "종목","투자의견"
    # Existing external news rules can classify a verified English source title,
    # but do not reuse their drop filters or ticker suggestions for Reuters.
    if headline and not re.search(r"[가-힣]",headline):
        try:
            from backend import news_rules
            cat=(news_rules.classify(headline) or {}).get("category")
            if cat in STOCK:return "종목",cat
            if cat in MARKET:return "시장",cat
            if cat in {"연준","채권"}:return "시장","금리"
        except (ValueError,StopIteration,TypeError):
            pass
    return None


def valid_content(x):
    lines=x.get("lines")
    return x.get("publish") is True and bool(p.clean(x.get("title"))) and bool(p.clean(x.get("keyword"))) and isinstance(lines,list) and bool(lines) and all(isinstance(v,str) and p.clean(v) for v in lines)


def valid(x):
    main=x.get("main_category");cat=x.get("category")
    if main not in MAINS or not (cat in MARKET if main=="시장" else cat in STOCK if main=="종목" else cat==main):return False
    return valid_content(x)


def classify_generated(x, inp):
    """Keep existing article text unchanged; never trust model category values."""
    x.pop("main_category",None);x.pop("category",None)
    pair=classify_reuters(inp)
    if pair:
        x["main_category"],x["category"]=pair
    if x.get("publish") is not True:return "rejected"
    if not valid_content(x):return "needs_editorial_review"
    if not pair:return "needs_classification"
    return "private_ready"

db=sqlite3.connect(Path("/var/lib/gaemigtp-news/alpaca-private/reuters.sqlite3").as_uri()+"?mode=ro",uri=True)
db.execute("PRAGMA query_only=ON")
kst=dt.timezone(dt.timedelta(hours=9))
start=dt.datetime(2026,12,29,tzinfo=kst).timestamp()
end=dt.datetime(2026,12,30,tzinfo=kst).timestamp()
rows=[]
for title,raw,out,status in db.execute("SELECT title,input,result,status FROM news WHERE recorded>=? AND recorded<?",(start,end)):
    if not out:continue
    inp,x=json.loads(raw or "{}"),json.loads(out)
    old=[x.get("main_category"),x.get("category")]
    before=[x.get("title"),x.get("keyword"),x.get("lines")]
    new=classify_generated(x,inp)
    after=[x.get("title"),x.get("keyword"),x.get("lines")]
    rows.append({"title":title,"old_status":status,"old":old,"new_status":new,"new":[x.get("main_category"),x.get("category")],"unchanged":before==after,"complete":valid_content(x)})
print("RESULT="+json.dumps({"rows":rows,"total":len(rows)},ensure_ascii=False),flush=True)
