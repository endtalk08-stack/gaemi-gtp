"""Private paired tests, three workflows. Only sentence-limit wording changes."""
import datetime as dt,sys,time,json,io,urllib.request
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import kr_popular_full10_test as kr
from backend import us_market_ai as m
from backend import us_bitcoin_own_news as btc
from backend import us_fed_own_news as fed
from backend.us_news_shared import read_r2_json
from backend.services.news_detail import read_selected_article_details

KEY="private/broadcast-popular/kr-btc-fed-sentence-test-20261226.json"
report={"mode":"private_three_workflows","completed":False,"results":[]}
last=None
def save():kr.private_upload(report,KEY)
def pair(row,call):
    global last
    row["results"]=[]
    for kind in ("기존","자유문장"):
        if last is not None:time.sleep(max(0,65-(time.monotonic()-last)))
        sub={"mode":kind,"status":"calling"}
        row["results"].append(sub);save();last=time.monotonic()
        try:result,usage=call(kind);sub.update(status="complete",answer=result,usage=usage)
        except Exception as e:sub.update(status="error",error=type(e).__name__+":"+str(e)[:180])
        save()
        print("THREE_TEST="+json.dumps({"workflow":row["workflow"],"mode":kind,"status":sub["status"],"tokens":(sub.get("usage") or {}).get("total_tokens")},ensure_ascii=False),flush=True)
        if sub.get("error","").startswith("HTTPError:HTTP Error 429") or "groq_http_429" in sub.get("error",""):break
    row["status"]="done";save()

def korea(row):
    old=read_r2_json("news/ai/us/KRMARKET.json")
    snapshot={x["asset"]:x for x in old["items"]}
    row["historical_answers"]=[{"name":snapshot[a]["name"],"lines":snapshot[a]["lines"],"keywords":snapshot[a]["keywords"],"change_pct":snapshot[a]["change_pct"]} for a in ("kospi","kosdaq")]
    candidate=[]
    # Use exactly three already cited sources from the latest actual Korean close.
    for a in ("kosdaq","kospi"):
        for s in snapshot[a]["sources"]:
            if not any(x["url"]==s["url"] for x in candidate):candidate.append(dict(s))
    source=candidate[:3]
    raw=[]
    for a in ("kospi","kosdaq"):raw.extend(read_r2_json(m.market_news_key(a)).get("items",[]))
    byurl={r.get("url"):r for r in raw}
    details=read_selected_article_details(source,limit=len(source),with_sources=True,skip_links=True)
    rows=[]
    for s,d in zip(source,details or []):
        s["body"]=str(d.get("text","")).strip()[:m.BODY_CHARS] if isinstance(d,dict) else ""
        s["description"]=byurl.get(s["url"],{}).get("description","")
        rows.append(s)
    row["sources"]=[{"title":r["title"],"url":r["url"],"body_chars":len(r["body"]),"description_chars":len(r["description"])} for r in rows]
    if not rows or not any(r["body"] for r in rows):row["status"]="no_body";save();return
    msg="대상: 국내증시 마감 (코스피, 코스닥)\n실제 거래일: 2026-12-24\n오늘 움직임: 혼조 (코스피 상승, 코스닥 하락)\n\n기사:\n"
    msg+="\n".join(f"[{i}] ({r['published_at']}) {r['title']} / {r['body'] or r['description']}" for i,r in enumerate(rows,1))
    row["input_chars"]=len(msg);save()
    def call(kind):
        usage={}
        def opener(req,timeout=60):
            with urllib.request.urlopen(req,timeout=timeout) as f:raw=f.read()
            usage.update(json.loads(raw).get("usage") or {})
            return io.BytesIO(raw)
        x,t=m.call_groq(msg,system_prompt=m.SYSTEM_PROMPT if kind=="기존" else m.US_FREE_PROMPT,opener=opener)
        return x,usage or {"total_tokens":t}
    pair(row,call)

def bitcoin(row):
    old=read_r2_json(btc.OBJECT_KEY)
    history=(old.get("items") or [None])[0]
    candidates=btc.parse_feed(btc.fetch_feed(),dt.datetime.now(dt.timezone.utc))
    row["candidate_count"]=len(candidates)
    article=next((r for r in candidates if history and r["url"]==history.get("source_url")),None) or (candidates[0] if candidates else None)
    if article is None or not article.get("body"):row["status"]="no_source";save();return
    row["source"]={"title":article["title"],"url":article["url"],"body_chars":len(article["body"]),"published_at":article["published_at"]}
    if history and article["url"]==history.get("source_url"):row["historical_answer"]={"summary":history["summary"],"keyword":history["keyword"]}
    original=btc.PROMPT
    changed=original.replace("두 문장으로","문장 수 제한 없이")
    assert changed!=original
    def call(kind):
        btc.PROMPT=original if kind=="기존" else changed
        try:return btc.ask_groq([article])
        finally:btc.PROMPT=original
    pair(row,call)

def fed_news(row):
    state=fed.read_state()
    records=[x for x in state.get("events",{}).values() if isinstance(x,dict) and "/newsevents/speech/" in str(x.get("source_url","")) and x.get("processed_at")]
    records.sort(key=lambda x:x["processed_at"],reverse=True)
    url=records[0]["source_url"] if records else fed.TEST_URL
    article=fed.fetch_article(url)
    row["source"]={"title":article["title"],"url":article["url"],"body_chars":len(article["body"]),"historical":True}
    original=fed.SYSTEM_PROMPT
    changed=original.replace("요약 문장 두 개만 넣어라","요약 문장을 문장 수 제한 없이 넣어라").replace("lines 배열은 반드시 문자열 원소 두 개만 포함해야 한다.","lines 배열은 반드시 문자열 원소를 포함해야 한다.").replace("완결된 서술형 문장 두 개로 요약하라","완결된 서술형 문장으로 요약하라").replace("두 번째 문장에는","이후 문장에는").replace("lines는 두 문자열만 담는 배열이고","lines는 문장 문자열을 담는 배열이고").replace("두 문장 요약은 반드시 작성하라","요약은 반드시 작성하라")
    assert changed!=original
    old_normalizer=fed.normalize
    def call(kind):
        fed.SYSTEM_PROMPT=original if kind=="기존" else changed
        # Only inspect raw JSON; production's exactly-two-sentence normalizer is unchanged.
        fed.normalize=lambda raw:{"lines":raw.get("lines"),"keyword":raw.get("keyword")}
        try:
            x=fed.summarize(article)
            return {"lines":x["lines"],"keyword":x["keyword"]},x.get("usage") or {}
        finally:fed.SYSTEM_PROMPT=original;fed.normalize=old_normalizer
    pair(row,call)

def main():
    kr.storage_environment();save()
    for workflow,runner in (("국내증시 통합 마감",korea),("비트코인 별도 뉴스",bitcoin),("연준 발언",fed_news)):
        row={"workflow":workflow,"status":"preparing"}
        report["results"].append(row);save()
        try:runner(row)
        except Exception as e:row.update(status="error",error=type(e).__name__+":"+str(e)[:200]);save()
    report["completed"]=True;save()
if __name__=="__main__":main()
