"""One-off test: Edaily stock RSS (name in title or summary) -> up to 10 articles -> market own-news prompt on gpt-oss-120b, one call.
Read-only. No publication, state, DB, R2, timer or config writes."""
import os, re, json, html, subprocess, urllib.request, urllib.error, xml.etree.ElementTree as ET

UA = "Mozilla/5.0 (compatible; gaemiGTP-news/1.0; test)"
MODEL = "openai/gpt-oss-120b"
# Copied verbatim from backend/us_bitcoin_own_news.py (shared by Bitcoin/Reuters own news via ask_groq)
PROMPT = """원문에 있는 핵심 사실을 유지하여 자연스러운 한국어 뉴스 기사체로 두 문장으로 요약해.
keyword는 헤드라인에 쓸 수 있도록 핵심 주체와 핵심 사실을 포함한 한국어 문구 하나로 요약해."""
STATIC_KR = ("삼성전자 SK하이닉스 LG에너지솔루션 삼성바이오로직스 현대차 기아 셀트리온 KB금융 신한지주 하나금융지주 "
    "우리금융지주 NAVER 카카오 카카오뱅크 카카오페이 POSCO홀딩스 포스코퓨처엠 LG화학 삼성SDI 에코프로 에코프로비엠 "
    "알테오젠 HLB 리가켐바이오 삼천당제약 한미반도체 한화에어로스페이스 한화오션 한화시스템 현대로템 LIG넥스원 "
    "HD현대중공업 HD한국조선해양 삼성중공업 HD현대일렉트릭 LS일렉트릭 효성중공업 두산에너빌리티 두산로보틱스 "
    "레인보우로보틱스 삼성전기 LG전자 LG이노텍 SK스퀘어 SK이노베이션 SK텔레콤 KT 삼성물산 삼성생명 삼성화재 "
    "삼성SDS 삼성에스디에스 고려아연 크래프톤 엔씨소프트 넷마블 하이브 JYP Ent. 에스엠 와이지엔터테인먼트 "
    "현대모비스 한국전력 대한항공 HMM 한국항공우주 이수페타시스 ISC 리노공업 원익IPS 주성엔지니어링 "
    "테크윙 HPSP 펩트론 파마리서치 클래시스 휴젤 실리콘투 에이피알 아모레퍼시픽 코스맥스 삼양식품 "
    "농심 오리온 CJ제일제당 한미약품 유한양행 SK바이오팜 보로노이 에이비엘바이오 "
    "포스코인터내셔널 미래에셋증권 키움증권 한국금융지주 NH투자증권 삼성증권 메리츠금융지주 "
    "LS 대한전선 가온전선 산일전기 제룡전기 씨에스윈드 SK오션플랜트 현대건설 GS건설").split()
ETF = re.compile(r"(KODEX|TIGER|KBSTAR|RISE|ACE|SOL |HANARO|KOSEF|PLUS|ARIRANG|레버리지|인버스|ETN|선물)")

def fetch(url, timeout=20, data=None, headers=None):
    h = {"User-Agent": UA, "Accept": "*/*"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h, method="POST" if data else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.geturl(), r.read(4_000_000)

def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()

def sh(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception as e:
        return "err:" + type(e).__name__

dep = ""
try:
    dep = open("/opt/gaemigtp-news/app/backend/us_bitcoin_own_news.py", encoding="utf-8").read()
except Exception as ex:
    dep = "err:" + type(ex).__name__
print("PROMPT_CHECK=" + json.dumps({"same_as_deployed_bitcoin": ('PROMPT = """' + PROMPT + '"""') in dep,
      "reuters_uses_bitcoin_ask_groq": "from backend.us_bitcoin_own_news import ask_groq" in open("/opt/gaemigtp-news/app/backend/us_reuters_own_news.py", encoding="utf-8").read()}), flush=True)
key = os.environ.get("GROQ_API_KEY", "").strip()
if not key:
    raise SystemExit("groq_key_missing")
# 2) KR trading-value TOP100 (Naver mobile JSON; else fixed list)
top, src = STATIC_KR, "fixed_list_107"
print("KR_TOP100=" + json.dumps({"source": src, "count": len(top), "first20": top[:20]}, ensure_ascii=False), flush=True)

# 3) Edaily stock RSS -> newest 10 articles whose title names a TOP100 stock
st, final, raw = fetch("http://rss.edaily.co.kr/stock_news.xml")
root = ET.fromstring(raw)
items = [e for e in root.iter() if e.tag.rsplit("}", 1)[-1].lower() == "item"]
def f(e, n):
    return next((clean(x.text) for x in e if x.tag.rsplit("}", 1)[-1].lower() == n), "")
names = sorted(set(top), key=len, reverse=True)
picked = []
for e in items:
    t = f(e, "title")
    d = f(e, "description")
    hit = next((n for n in names if n in t), None) or next((n for n in names if n in d), None)
    if not hit:
        continue
    picked.append({"id": len(picked) + 1, "stock": hit, "title": t, "summary": d[:600], "matched_in": "title" if hit in t else "summary",
                   "published": f(e, "pubdate"), "url": f(e, "link")})
    if len(picked) == 10:
        break
print("EDAILY_INPUT=" + json.dumps({"status": st, "feed_items": len(items), "matched": len(picked), "articles": picked}, ensure_ascii=False), flush=True)
if not picked:
    raise SystemExit("no_matching_articles")

# 4) One Groq call for all picked articles
schema = {"name": "bitcoin_news_test", "strict": True, "schema": {"type": "object", "additionalProperties": False,
  "required": ["items"], "properties": {"items": {"type": "array", "items": {"type": "object", "additionalProperties": False,
  "required": ["id", "lines", "keyword"], "properties": {"id": {"type": "integer"},
  "lines": {"type": "array", "items": {"type": "string"}}, "keyword": {"type": "string"}}}}}}}
user = {"items": [{"id": a["id"], "title": a["title"], "body": a["summary"]} for a in picked]}
payload = {"model": MODEL, "temperature": 0.2, "reasoning_effort": "low", "max_completion_tokens": 4000,
           "response_format": {"type": "json_schema", "json_schema": schema},
           "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": json.dumps(user, ensure_ascii=False)}]}
try:
    st, _, raw = fetch("https://api.groq.com/openai/v1/chat/completions", timeout=90,
                       data=json.dumps(payload, ensure_ascii=False).encode(),
                       headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    res = json.loads(raw)
    ch = res["choices"][0]
    print("AI_RESULT=" + json.dumps({"model": res.get("model"), "finish": ch.get("finish_reason"),
          "output": json.loads(ch["message"]["content"]), "usage": res.get("usage")}, ensure_ascii=False), flush=True)
except urllib.error.HTTPError as e:
    print("GROQ_HTTP=" + str(e.code) + " " + e.read(300).decode("utf-8", "replace"), flush=True)
print("PRODUCTION_WRITE=NONE R2_WRITE=NONE DB_WRITE=NONE TIMER_CHANGE=NONE", flush=True)
