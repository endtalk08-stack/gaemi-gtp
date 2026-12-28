"""Read-only two-case keyword prompt smoke test. No publishing or worker restart."""
import sys, json, time
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import kr_popular_full10_test as kr, us_popular_close as us
from backend.us_news_shared import read_r2_json
from backend.services.news_detail import read_selected_article_details
kr.storage_environment()
assert kr.MODEL == us.MODEL == "openai/gpt-oss-120b"
old="키워드에서는 원인을 한 단계만 쓰고, 계약명·기술명 전체를 나열하지 말고 각 원인의 핵심 재료만 투자자가 한눈에 이해할 수 있는 말로 압축해."
new="키워드는 상승·하락 방향을 포함해 2~4어절을 목표로, 각 원인의 핵심 재료만 한눈에 이해할 수 있게 압축해. 여러 원인이 있으면 의미를 보존하면서 짧게 묶어."
assert kr.PROMPT.count(old)==1 and us.PROMPT==kr.PROMPT
kr.PROMPT=kr.PROMPT.replace(old,new)
us.PROMPT=kr.PROMPT
def sources(row):
    papers=[dict(p) for p in row["input_sources"]]
    try:
        details=read_selected_article_details(papers,limit=len(papers),with_sources=True,skip_links=True)
        for paper,detail in zip(papers,details or []):
            body=kr.clean(detail.get("text")) if isinstance(detail,dict) else ""
            if len(body)>=300: paper["body"]=body[:1200]
    except Exception: pass
    return papers
def show(name,row,reply,tokens,source):
    k=reply.get("headline_keyword","") if isinstance(reply,dict) else ""
    before=row["reply"]["headline_keyword"]
    print("KEYWORD_SMOKE="+json.dumps({"name":name,"before":before,"after":k,"before_words":len(before.split()),"after_words":len(k.split()),"tokens":tokens,"source_count":len(source),"body_count":sum(bool(x.get("body")) for x in source),"kind":reply.get("kind") if isinstance(reply,dict) else None,"lines":reply.get("lines") if isinstance(reply,dict) else None},ensure_ascii=False),flush=True)
kr_report=read_r2_json("private/broadcast-popular/kr-popular-summary-2026-12-28-11.json")
row=next(x for x in kr_report["rows"] if x["name"]=="LS에코에너지" and x["status"]=="raw_response")
papers=sources(row)
reply,usage=kr.call_groq(row,papers)
show(row["name"],row,reply,usage.get("tokens"),papers)
time.sleep(8)
us_report=read_r2_json("private/broadcast-popular/us-popular-close-2026-12-23.json")
row=next(x for x in us_report["rows"] if x["name"]=="마이크론" and x["status"]=="raw_response")
papers=sources(row)
context={"name":row["name"],"ticker":row["ticker"],"direction":"상승" if row["change_pct"]>0 else "하락","observed_at":us_report["rank_as_of"],"sources":[{k:v for k,v in p.items() if k!="url"} for p in papers]}
reply,tokens=us.call(context,us_report["session_date"],None)
show(row["name"],row,reply,tokens,papers)
