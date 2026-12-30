"""Read-only December 29 Reuters review data; no requests or changes."""
import sqlite3,json,datetime as dt,re,html
from pathlib import Path
db=sqlite3.connect(Path("/var/lib/gaemigtp-news/alpaca-private/reuters.sqlite3").as_uri()+"?mode=ro",uri=True)
db.execute("PRAGMA query_only=ON")
kst=dt.timezone(dt.timedelta(hours=9))
start=dt.datetime(2026,12,29,tzinfo=kst).timestamp()
end=dt.datetime(2026,12,30,tzinfo=kst).timestamp()
market=set("지수 가상자산 지표 금리 정책 국제 원자재".split())
stock=set("일정 투자의견 실적 수급 계약 제품 재무 인수합병 경영 법률".split())
mains={"시장","종목","업종","테마"}
def iso(ts):return dt.datetime.fromtimestamp(ts,kst).isoformat() if ts else ""
def clean(text):return re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>"," ",str(text or "")))).strip()
rows=[]
for ident,created,recorded,analyzed,status,title,inp,out,url in db.execute("SELECT id,created,recorded,analyzed_at,status,title,input,result,source_url FROM news WHERE recorded >= ? AND recorded < ? ORDER BY recorded",(start,end)):
    x=json.loads(out or "{}");r=json.loads(inp or "{}");main=x.get("main_category");cat=x.get("category");lines=x.get("lines")
    missing=[]
    if status=="rejected":
        if x.get("publish") is not True:missing.append("미발행 응답")
        if main not in mains or not (cat in market if main=="시장" else cat in stock if main=="종목" else cat==main):missing.append("분류 오류")
        if not clean(x.get("title")):missing.append("제목 없음")
        if not clean(x.get("keyword")):missing.append("키워드 없음")
        if not isinstance(lines,list) or not lines or not all(isinstance(v,str) and clean(v) for v in lines):missing.append("본문 형식 오류")
    elif status=="no_body":missing.append("수집된 원문 본문 없음")
    rows.append({"id":ident,"원문제목":title,"AI제목":x.get("title") or "","키워드":x.get("keyword") or "","대분류":main or "","소분류":cat or "","상태":status,"검수사유":" / ".join(missing),"원문발행":iso(created),"수집시각":iso(recorded),"분석시각":iso(analyzed),"원문URL":url or "","원문관련티커":r.get("tickers",[]),"AI본문":"\n".join(str(v) for v in lines) if isinstance(lines,list) else str(x.get("summary") or "")})
print("RESULT="+json.dumps(rows,ensure_ascii=False),flush=True)
