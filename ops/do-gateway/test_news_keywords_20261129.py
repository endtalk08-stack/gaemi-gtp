"""TEST ONLY (nothing stored or published): 15 real Friday TradingView US stock articles (Korean) ->
AI keywords (3) + 1-2 sentence summary, then code checks: keyword really in the article, summary numbers
in the article, no investment-advice words. Prints a table for the owner to judge."""
import datetime as dt, json, os, pathlib, re, time, urllib.parse, urllib.request
KST = dt.timezone(dt.timedelta(hours=9))
key = next(m.group(1).strip() for m in (re.match(r"^TRADINGVIEW_API_KEY=(.*)$", l.strip())
           for l in pathlib.Path("/var/lib/gaemigtp-news/tradingview.env").read_text().splitlines()) if m)
def tv(path, **q):
    req = urllib.request.Request("https://api.tradingviewapi.com" + path + "?" + urllib.parse.urlencode(q),
                                 headers={"Authorization": "Bearer " + key, "User-Agent": "gaemiGTP-news/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)
items = (tv("/api/news/stock", lang="ko", market_country="US").get("data") or {}).get("items") or []
picked = [i for i in items if (i.get("provider") or {}).get("id") == "reuters" and i.get("relatedSymbols")
          and dt.datetime.fromtimestamp(i["published"], KST).date() in (dt.date(2026, 11, 27), dt.date(2026, 11, 28))][:15]
DISCLAIMER = re.compile(r"\(로이터는 영어 원어민이 아닌.*$", re.S)
SYM = re.compile(r"\b(?:NYSE|NASDAQ|AMEX|NYSEARCA|OTC):[A-Z.]+\b")
PROMPT = """너는 증권 방송 뉴스 편집자야. 주어진 기사(제목, 본문)에 있는 내용만 쓴다.
- keywords: 시세판에 띄울 핵심 키워드 정확히 3개. 각 2~10글자. 기사에 나온 표현을 그대로 쓴 짧은 명사구. 회사 이름만 단독으로 쓰지 않는다.
- summary: 방송에서 읽을 요약 1~2문장. 해요체("~했어요"). 기사에 있는 사실만. 숫자는 원문 그대로. 추측, 전망, 투자 판단(매수, 기회, 유망 등) 금지.
JSON으로만 답한다."""
SCHEMA = {"name": "news_keywords", "strict": True, "schema": {"type": "object", "additionalProperties": False,
          "required": ["keywords", "summary"], "properties": {"keywords": {"type": "array", "items": {"type": "string"}},
          "summary": {"type": "string"}}}}
BANNED = re.compile(r"매수|매도|기회|유망|추천|전망이 밝|저평가|고평가|목표가에 도달|투자하")
def groq(title, body):
    data = {"model": "openai/gpt-oss-120b", "temperature": 0.2, "max_completion_tokens": 600, "reasoning_effort": "low",
            "response_format": {"type": "json_schema", "json_schema": SCHEMA},
            "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": "제목: %s\n본문: %s" % (title, body[:1500])}]}
    req = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions", data=json.dumps(data, ensure_ascii=False).encode(),
                                 headers={"Authorization": "Bearer " + os.environ["GROQ_API_KEY"].strip(), "Content-Type": "application/json",
                                          "User-Agent": "gaemiGTP-test/1.0"}, method="POST")
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                d = json.load(r)
            return json.loads(d["choices"][0]["message"]["content"]), d.get("usage", {}).get("total_tokens")
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt == 0:
                time.sleep(20); continue
            raise
squash = lambda s: re.sub(r"\s+", "", s)
total_tokens = 0
for n, it in enumerate(picked, 1):
    d = tv("/api/news/" + urllib.parse.quote(it["id"], safe=""), lang="ko").get("data") or {}
    body = SYM.sub("", DISCLAIMER.sub("", d.get("shortDescription") or "")).strip()
    paras = []
    for p in (d.get("astDescription") or {}).get("children") or []:
        txt = "".join(c if isinstance(c, str) else "" for c in p.get("children") or [])
        if txt.strip():
            paras.append(txt.strip())
    full = SYM.sub("", DISCLAIMER.sub("", " ".join(paras) or body))
    title = it["title"]
    try:
        out, tok = groq(title, full)
        total_tokens += tok or 0
    except Exception as exc:
        print("ROW %d | AI_ERROR %s" % (n, exc)); continue
    hay = squash(title + full)
    kw_checks = ["%s%s" % (k, "" if squash(k) in hay else "(기사에없음)") for k in out.get("keywords", [])]
    nums_bad = [x for x in re.findall(r"\d[\d,.]*", out.get("summary", "")) if x.replace(",", "") not in (title + full).replace(",", "")]
    flags = []
    if nums_bad: flags.append("숫자불일치:" + ",".join(nums_bad))
    if BANNED.search(out.get("summary", "")): flags.append("금지어")
    if len(out.get("keywords", [])) != 3: flags.append("키워드%d개" % len(out.get("keywords", [])))
    syms = ",".join(s["symbol"].split(":")[-1] for s in it["relatedSymbols"][:3])
    print("ROW %d | %s | %s | %s" % (n, dt.datetime.fromtimestamp(it["published"], KST).strftime("%m-%d %H:%M"), syms, title), flush=True)
    print("   KW  " + " / ".join(kw_checks), flush=True)
    print("   SUM " + out.get("summary", ""), flush=True)
    print("   CHK " + (", ".join(flags) if flags else "OK"), flush=True)
    time.sleep(3)
print("DONE articles=%d groq_tokens=%d" % (len(picked), total_tokens), flush=True)
