"""Read-only aggregate rejected Reuters model output reasons; no API calls or DB writes."""
import sqlite3,json,re,html,datetime as dt
from collections import Counter,defaultdict
from pathlib import Path
db=sqlite3.connect(Path("/var/lib/gaemigtp-news/alpaca-private/reuters.sqlite3").as_uri()+"?mode=ro",uri=True)
db.execute("PRAGMA query_only=ON")
KST=dt.timezone(dt.timedelta(hours=9))
market=set("지수 가상자산 지표 금리 정책 국제 원자재".split())
stock=set("일정 투자의견 실적 수급 계약 제품 재무 인수합병 경영 법률".split())
mains={"시장","종목","업종","테마"}
clean=lambda s:re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>"," ",str(s or "")))).strip()
totals=defaultdict(Counter);examples=[]
for status,title,result,analyzed,recorded in db.execute("SELECT status,title,result,analyzed_at,recorded FROM news WHERE status IN ('rejected','no_body')"):
    d=dt.datetime.fromtimestamp(analyzed or recorded,KST).date().isoformat()
    if status=="no_body":totals[d]["no_body"]+=1;continue
    x=json.loads(result or "{}")
    main=x.get("main_category");cat=x.get("category");lines=x.get("lines")
    problems=[]
    if x.get("publish") is not True:problems.append("model_publish_false_or_missing")
    if main not in mains or not (cat in market if main=="시장" else cat in stock if main=="종목" else cat==main):problems.append("invalid_category")
    if not clean(x.get("title")):problems.append("empty_title")
    if not clean(x.get("keyword")):problems.append("empty_keyword")
    if not isinstance(lines,list) or not lines or not all(isinstance(v,str) and clean(v) for v in lines):problems.append("invalid_lines")
    primary=problems[0] if problems else "unknown"
    totals[d][primary]+=1
    if d=="2026-12-29":
        examples.append({"title":title,"reason":primary,"publish":x.get("publish"),"main":main,"category":cat})
print("RESULT="+json.dumps({"counts":{d:dict(c) for d,c in sorted(totals.items())},"examples_29":examples},ensure_ascii=False),flush=True)
