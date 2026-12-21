"""User-requested frozen-date 11:00 and 13:00 replay of all ten saved domestic ranks."""
import datetime as dt,json,sys,time,urllib.error
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import kr_popular_full10_test as m
from backend.services.news_feed import fetch_stock_news
from backend.us_news_shared import merge_news,news_item,read_r2_json
from backend.services.news_detail import read_selected_article_details

m.storage_environment()
actual=dt.datetime.now(m.KST)
assert actual.date().isoformat()=="2026-12-21"
data=read_r2_json(m.RANK_KEY)
pin=m.rank10(data,actual.replace(hour=15,minute=30,second=0,microsecond=0))
assert pin[0].isoformat()=="2026-12-21T15:29:00+09:00"
root="private/broadcast-popular/kr-popular-intraday-replay-20261221-"
cache={}
def emit(tag,value):print(tag+"="+json.dumps(value,ensure_ascii=False),flush=True)
def key_for(slot):return root+slot+".json"
def already(key):
    try:return read_r2_json(key)
    except urllib.error.HTTPError as exc:
        if exc.code==404:return None
        raise
def enrich(papers):
    details=read_selected_article_details(papers,limit=len(papers),with_sources=True,skip_links=True)
    for p,detail in zip(papers,details):
        excerpt=m.clean(detail.get("text")) if isinstance(detail,dict) else ""
        if len(excerpt)>=300:
            p["body"]=excerpt[:1200]
            p["body_enriched"]=True
    return papers
def go(slot,earlier):
    key=key_for(slot)
    existing=already(key)
    if existing is not None:
        emit("KR_REPLAY_EXISTING",{"slot":slot,"completed":existing.get("completed")})
        return existing
    cutoff=actual.replace(hour=int(slot),minute=0,second=0,microsecond=0)
    def collect(stock,mark):
        n=stock["name"]
        if n not in cache:
            cache[n]=m.collect_existing(n,actual,fetch_stock_news,news_item,merge_news)
        return [r for r in cache[n] if (m.stamp(r.get("published_at") or r.get("pubDate")) or actual)<=cutoff]
    def safe_enrich(papers):
        try:return enrich(papers)
        except Exception:return papers
    done=set()
    def save(report):
        m.private_upload({**report,"simulated_cutoff":cutoff.isoformat(),"rank_snapshot":pin[0].isoformat()},key)
        for row in report["rows"]:
            status=row["status"]
            if status in {"waiting","waiting_for_test_spacing","request_started_do_not_repeat"} or row["rank"] in done:continue
            emit("KR_REPLAY_ROW",{"slot":slot,"rank":row["rank"],"name":row["name"],"status":status,
                                  "reply":row.get("reply"),"sources":row.get("selected_sources",[]),
                                  "usage":row.get("usage")})
            done.add(row["rank"])
    result=m.run(data,cutoff,collect,enrich=safe_enrich,save=save,pinned=pin,summary_slot=slot,earlier=earlier)
    emit("KR_REPLAY_SLOT_DONE",{"slot":slot,"calls":result["calls"],"stopped":result["stopped"],"completed":result["completed"]})
    return result
emit("KR_REPLAY_RANK",{"snapshot":pin[0].isoformat(),"names":[row["name"] for row in pin[1]]})
first=go("11",None)
if first.get("stopped") or first.get("completed") is not True:
    emit("KR_REPLAY_STOP",{"after":"11","reason":first.get("stopped") or "incomplete"})
else:
    if first.get("calls"):time.sleep(45)
    second=go("13",first)
    one={m.source_identity(p["url"]) for r in first["rows"] if r.get("status")=="raw_response" for p in r.get("selected_sources",[])}
    two={m.source_identity(p["url"]) for r in second["rows"] if r.get("status")=="raw_response" for p in r.get("selected_sources",[])}
    emit("KR_REPLAY_DONE",{"shared_sources":len(one&two),"calls":first.get("calls",0)+second.get("calls",0),
                           "completed":second.get("completed"),"stopped":second.get("stopped")})
