"""One-off test: Edaily stock RSS -> rule filters (KR stock / KR market / report / US / other)
-> KR trading-value TOP100 (Kiwoom ka10032 read-only, else fixed list) -> gpt-oss-120b with the
market own-news prompt, plus an AI classifier comparison. No publication, state, DB, R2, timer or config writes."""
import os, re, json, html, time, urllib.request, urllib.error, xml.etree.ElementTree as ET

UA = "Mozilla/5.0 (compatible; gaemiGTP-news/1.0; test)"
MODEL = "openai/gpt-oss-120b"
# Copied verbatim from backend/us_bitcoin_own_news.py (market own-news prompt)
PROMPT = """원문에 있는 핵심 사실을 유지하여 자연스러운 한국어 뉴스 기사체로 두 문장으로 요약해.
keyword는 헤드라인에 쓸 수 있도록 핵심 주체와 핵심 사실을 포함한 한국어 문구 하나로 요약해."""
SCHEMA = {"name": "bitcoin_news_test", "strict": True, "schema": {"type": "object", "additionalProperties": False,
  "required": ["items"], "properties": {"items": {"type": "array", "items": {"type": "object", "additionalProperties": False,
  "required": ["id", "lines", "keyword"], "properties": {"id": {"type": "integer"},
  "lines": {"type": "array", "items": {"type": "string"}}, "keyword": {"type": "string"}}}}}}}
CLASS_PROMPT = """각 기사를 제목과 요약만 보고 분류해.
category는 국내종목(한국 상장 종목 한 곳의 사건·주가), 국내시황(코스피·코스닥 등 한국 시장 전체), 해외(미국 등 해외 시장·종목), 리포트(증권사 목표가·투자의견), 기타 중 하나.
stock은 국내종목·리포트일 때 기사의 주인공 한국 상장사 이름 하나, 아니면 빈 문자열."""
CLASS_SCHEMA = {"name": "classify_test", "strict": True, "schema": {"type": "object", "additionalProperties": False,
  "required": ["items"], "properties": {"items": {"type": "array", "items": {"type": "object", "additionalProperties": False,
  "required": ["id", "category", "stock"], "properties": {"id": {"type": "integer"},
  "category": {"type": "string", "enum": ["국내종목", "국내시황", "해외", "리포트", "기타"]}, "stock": {"type": "string"}}}}}}}
STATIC_KR = ("삼성전자 SK하이닉스 LG에너지솔루션 삼성바이오로직스 현대차 기아 셀트리온 KB금융 신한지주 하나금융지주 "
    "우리금융지주 NAVER 카카오 카카오뱅크 카카오페이 POSCO홀딩스 포스코퓨처엠 LG화학 삼성SDI 에코프로 에코프로비엠 "
    "알테오젠 HLB 리가켐바이오 삼천당제약 한미반도체 한화에어로스페이스 한화오션 한화시스템 현대로템 LIG넥스원 "
    "HD현대중공업 HD한국조선해양 삼성중공업 HD현대일렉트릭 LS일렉트릭 효성중공업 두산에너빌리티 두산로보틱스 "
    "레인보우로보틱스 삼성전기 LG전자 LG이노텍 SK스퀘어 SK이노베이션 SK텔레콤 KT 삼성물산 삼성생명 삼성화재 "
    "삼성에스디에스 고려아연 크래프톤 엔씨소프트 넷마블 하이브 에스엠 현대모비스 한국전력 대한항공 HMM 한국항공우주 "
    "이수페타시스 리노공업 원익IPS 주성엔지니어링 테크윙 HPSP 펩트론 파마리서치 클래시스 휴젤 실리콘투 에이피알 "
    "아모레퍼시픽 코스맥스 삼양식품 농심 오리온 CJ제일제당 한미약품 유한양행 SK바이오팜 보로노이 에이비엘바이오 "
    "포스코인터내셔널 미래에셋증권 키움증권 한국금융지주 NH투자증권 삼성증권 메리츠금융지주 LS 대한전선 가온전선 "
    "산일전기 제룡전기 씨에스윈드 현대건설 GS건설").split()
TOP = []
ETF = re.compile(r"(KODEX|TIGER|KBSTAR|RISE|ACE|SOL |HANARO|KOSEF|PLUS|ARIRANG|레버리지|인버스|ETN|선물|TIMEFOLIO|WON |KoAct)")

# ---- rule filters (title first) ----
US_TAG = re.compile(r"\[(美특징주|오늘장특징주|실적리뷰|MUSTK KNOW5|마켓무버|뉴스새벽배송|월스트리트in)\]|美|뉴욕증시|나스닥|S&P|다우|서학개미|월가")
ROUNDUP = re.compile(r"\[(뉴스새벽배송|마켓무버|MUSTK KNOW5|오늘장특징주|오늘의 ?일정|표|포토|부고|인사)\]")
REPORT = re.compile(r"[-–]\s?(NH|IBK|하나|대신|DS|SK|KB|신한|키움|미래|삼성|한투|한화|유안타|교보|LS|메리츠|iM|다올|상상인|현대차|BNK|유진|하이|IBK|흥국|DB|NH투자|KB증권|SK증권)\s?$|목표가|목표주가|투자의견")
KR_MARKET = re.compile(r"코스피|코스닥|국내 ?증시|증시 .{0,6}(출발|마감)|외국인.{0,6}(순매도|순매수)|\[마감\]|\[개장\]")
CODE = re.compile(r"([가-힣A-Za-z0-9&·\.\- ]{2,25}?)\((\d{6})\)")

def fetch(url, timeout=20, data=None, headers=None):
    h = {"User-Agent": UA, "Accept": "*/*"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h, method="POST" if data else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, dict(r.headers), r.read(4_000_000)

def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()

def name_hit(name, title):
    if not name:
        return False
    if re.fullmatch(r"[A-Za-z&]+", name):
        return re.search(r"(?<![A-Za-z])" + re.escape(name) + r"(?![A-Za-z])", title) is not None
    if name in title:
        return True
    # SK하이닉스 -> 하이닉스, LG화학 -> 화학 is too short; strip a 2-letter latin group prefix only when 3+ Korean chars remain
    m = re.fullmatch(r"(SK|LG|HD|GS|LS|KB|CJ|HL|DB|OCI|KT)([가-힣]{3,})", name)
    return bool(m) and m.group(2) in title

def main_stock(title, summary):
    """Main KR stock: first 'name(6-digit code)' in the summary whose name is in the title;
    else a TOP list name in the title; else the title head before a comma on a [특징주] title."""
    for m in CODE.finditer(summary):
        pre = summary[:m.start()]
        cands = [m.group(1).strip().split()[-1]]
        if pre.endswith("("):
            outer = re.findall(r"([가-힣A-Za-z0-9&·]+)\($", pre)
            cands += outer
        for name in cands:
            if name_hit(name, title):
                return name, m.group(2)
    for n in sorted(TOP, key=len, reverse=True):
        if name_hit(n, title) and len(n) >= 2:
            return n, None
    if "[특징주]" in title:
        head = re.match(r"^([가-힣A-Za-z0-9&·]{2,15}),", title)
        if head:
            return head.group(1), None
    return None, None

EVENT = re.compile(r"지원금|이벤트|경품|세미나|기념식|창립|캠페인|할인전|브랜드데이")

def classify(t, d):
    if not d:
        return "기타", None, "empty_summary"
    if ROUNDUP.search(t):
        return ("해외" if US_TAG.search(t) else "기타"), None, "roundup"
    if EVENT.search(t):
        return "기타", None, "event_promo"
    if KR_MARKET.search(t):
        return "국내시황", None, "kr_market_title"
    if US_TAG.search(t):
        return "해외", None, "us"
    name, code = main_stock(t, d)
    if REPORT.search(t):
        return "리포트", name, "report"
    if name:
        return "국내종목", name, "code_in_summary+name_in_title"
    if KR_MARKET.search(d[:80]) or re.search(r"증시", t):
        return "국내시황", None, "kr_market_summary"
    return "기타", None, "no_rule"

# ---- 1) KR TOP100 by trading value (Kiwoom ka10032, read-only) ----
def kiwoom_top():
    ak, sk = os.environ.get("GAEMI_KIWOOM_APP_KEY", "").strip(), os.environ.get("GAEMI_KIWOOM_APP_SECRET", "").strip()
    if not ak or not sk:
        print("KR_TOP_SRC=" + json.dumps({"kiwoom": "credentials_missing"}), flush=True)
        return []
    try:
        _, _, raw = fetch("https://api.kiwoom.com/oauth2/token", data=json.dumps({"grant_type": "client_credentials", "appkey": ak, "secretkey": sk}).encode(),
                          headers={"Content-Type": "application/json;charset=UTF-8"})
        token = json.loads(raw).get("token")
        if not token:
            print("KR_TOP_SRC=" + json.dumps({"kiwoom": "no_token"}), flush=True)
            return []
        out, nk = [], None
        for page in range(3):
            h = {"Content-Type": "application/json;charset=UTF-8", "authorization": "Bearer " + token, "api-id": "ka10032"}
            if nk:
                h.update({"cont-yn": "Y", "next-key": nk})
            _, hdr, raw = fetch("https://api.kiwoom.com/api/dostk/rkinfo", data=json.dumps({"mrkt_tp": "000", "mang_stk_incls": "0", "stex_tp": "3"}).encode(), headers=h)
            data = json.loads(raw)
            lst = next((v for v in data.values() if isinstance(v, list)), [])
            print("KR_TOP_SRC=" + json.dumps({"kiwoom_page": page, "return_code": data.get("return_code"), "return_msg": str(data.get("return_msg"))[:80],
                  "rows": len(lst), "keys": sorted(lst[0].keys())[:20] if lst and isinstance(lst[0], dict) else []}, ensure_ascii=False), flush=True)
            for d in lst:
                nm = str(d.get("stk_nm") or "").strip()
                if nm and not ETF.search(nm) and nm not in out:
                    out.append(nm)
            nk = hdr.get("next-key") or hdr.get("Next-Key")
            cont = hdr.get("cont-yn") or hdr.get("Cont-Yn")
            if len(out) >= 100 or cont != "Y" or not nk:
                break
            time.sleep(1)
        return out[:100]
    except Exception as e:
        print("KR_TOP_SRC=" + json.dumps({"kiwoom_err": f"{type(e).__name__}: {str(e)[:120]}"}), flush=True)
        return []

top = kiwoom_top()
src = "kiwoom_ka10032_trading_value"
if len(top) < 50:
    top, src = STATIC_KR, "fixed_list_107"
TOP[:] = top
print("KR_TOP100=" + json.dumps({"source": src, "count": len(top), "list": top}, ensure_ascii=False), flush=True)

# ---- 2) Edaily stock RSS + rule classification ----
st, _, raw = fetch("http://rss.edaily.co.kr/stock_news.xml")
root = ET.fromstring(raw)
items = [e for e in root.iter() if e.tag.rsplit("}", 1)[-1].lower() == "item"]
def g(e, n):
    return next((clean(x.text) for x in e if x.tag.rsplit("}", 1)[-1].lower() == n), "")
arts = []
for i, e in enumerate(items, 1):
    t, d = g(e, "title"), g(e, "description")
    cat, stock, why = classify(t, d)
    intop = bool(stock) and any(stock == n or stock in n or n in stock for n in top)
    arts.append({"id": i, "title": t, "summary": d[:600], "pub": g(e, "pubdate")[17:22], "rule": cat, "stock": stock, "why": why, "in_top100": intop})
print("RULES=" + json.dumps({"status": st, "n": len(arts), "rows": [{k: a[k] for k in ("id", "pub", "rule", "stock", "in_top100", "why", "title")} for a in arts]}, ensure_ascii=False), flush=True)

key = os.environ.get("GROQ_API_KEY", "").strip()
if not key:
    raise SystemExit("groq_key_missing")

def ask(system, schema, items, tag, max_out=4000):
    payload = {"model": MODEL, "temperature": 0.2, "reasoning_effort": "low", "max_completion_tokens": max_out,
               "response_format": {"type": "json_schema", "json_schema": schema},
               "messages": [{"role": "system", "content": system}, {"role": "user", "content": json.dumps({"items": items}, ensure_ascii=False)}]}
    try:
        _, _, r = fetch("https://api.groq.com/openai/v1/chat/completions", timeout=120, data=json.dumps(payload, ensure_ascii=False).encode(),
                        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        res = json.loads(r)
        ch = res["choices"][0]
        out = json.loads(ch["message"]["content"])
        print(tag + "=" + json.dumps({"finish": ch.get("finish_reason"), "tokens": (res.get("usage") or {}).get("total_tokens"), "output": out}, ensure_ascii=False), flush=True)
        return out
    except urllib.error.HTTPError as e:
        print(tag + "_HTTP=" + str(e.code) + " " + e.read(300).decode("utf-8", "replace"), flush=True)
    except Exception as e:
        print(tag + "_ERR=" + type(e).__name__ + " " + str(e)[:200], flush=True)

def body(a):
    return a["summary"].rstrip(".…").rstrip()

# A) KR stock articles (rule), TOP100 first
stock_arts = sorted([a for a in arts if a["rule"] == "국내종목"], key=lambda a: not a["in_top100"])[:12]
print("A_INPUT=" + json.dumps([[a["id"], a["stock"], a["in_top100"], a["title"]] for a in stock_arts], ensure_ascii=False), flush=True)
if stock_arts:
    ask(PROMPT, SCHEMA, [{"id": a["id"], "title": a["title"], "body": body(a)} for a in stock_arts], "A_STOCK")
    time.sleep(65)
# B) KR market articles (rule)
mkt = [a for a in arts if a["rule"] == "국내시황"][:6]
print("B_INPUT=" + json.dumps([[a["id"], a["title"]] for a in mkt], ensure_ascii=False), flush=True)
if mkt:
    ask(PROMPT, SCHEMA, [{"id": a["id"], "title": a["title"], "body": body(a)} for a in mkt], "B_MARKET")
    time.sleep(65)
# C) Report articles (rule)
rep = [a for a in arts if a["rule"] == "리포트"][:6]
print("C_INPUT=" + json.dumps([[a["id"], a["stock"], a["title"]] for a in rep], ensure_ascii=False), flush=True)
if rep:
    ask(PROMPT, SCHEMA, [{"id": a["id"], "title": a["title"], "body": body(a)} for a in rep], "C_REPORT")
    time.sleep(65)
# D) AI classifier on every item, to compare with the rules
ask(CLASS_PROMPT, CLASS_SCHEMA, [{"id": a["id"], "title": a["title"], "summary": a["summary"][:160]} for a in arts], "D_CLASSIFY", max_out=6000)
print("PRODUCTION_WRITE=NONE R2_WRITE=NONE DB_WRITE=NONE TIMER_CHANGE=NONE", flush=True)
