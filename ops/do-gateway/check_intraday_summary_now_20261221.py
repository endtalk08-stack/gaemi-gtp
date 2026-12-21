"""Approved one-off intraday summary smoke with saved Dec 21 ranks. No writes."""
import datetime as dt,json,sys,time
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import kr_popular_full10_test as worker
from backend.services.news_feed import fetch_stock_news
from backend.us_news_shared import merge_news,news_item,read_r2_json

def out(k,v):print(k+"="+json.dumps(v,ensure_ascii=False),flush=True)
worker.storage_environment()
now=dt.datetime.now(worker.KST)
if now.date().isoformat()!="2026-12-21":
    raise SystemExit("outside authorized test date")
data=read_r2_json(worker.RANK_KEY)
snapshot,stocks=worker.rank10(data,now.replace(hour=15,minute=30,second=0,microsecond=0))
pool={}
for name in ("안랩","SK하이닉스","삼성전자","현대차"):
    stock=next((s for s in stocks if s["name"]==name),None)
    if stock:
        try:
            rows=worker.collect_existing(name,now,fetch_stock_news,news_item,merge_news)
            pool[name]=(stock,worker.sources(rows,now,limit=50))
        except Exception as exc:
            out("INTRADAY_SMOKE_COLLECTION",{"name":name,"status":type(exc).__name__})
base=now.replace(hour=11,minute=0,second=0,microsecond=0)
early={"rows":[]}
calls=0
when_last=None
stop=False
def test_round(mark,slot,prefer,earlier):
    global calls,when_last,stop
    picks=[]
    for name in prefer:
        if name not in pool: continue
        stock,papers=pool[name]
        # Reconstruct the as-of article pool; saved rank is for smoke only.
        eligible=[p for p in papers if worker.stamp(p["at"])<=mark]
        selected,previous=worker.choose_summary_sources(eligible,stock,mark,slot,earlier)
        if not selected:continue
        if when_last is not None:
            time.sleep(max(0,45-(time.monotonic()-when_last)))
        calls+=1
        when_last=time.monotonic()
        try:
            reply,usage=worker.call_groq(stock,selected,summary_previous=previous)
        except Exception as exc:
            out("INTRADAY_SMOKE_ERROR",{"slot":slot,"name":name,"error":str(exc) if str(exc) in {"groq_http_429","groq_http_401","groq_http_403","groq_key_missing","groq_incomplete"} else type(exc).__name__})
            stop=True
            return None
        refs=[p for p in selected if p["id"] in (reply.get("source_ids") or [])]
        public_refs=lambda a:[{k:p[k] for k in ("id","title","url","at")} for p in a]
        out("INTRADAY_SMOKE_REPLY",{"slot":slot,"name":name,"input":public_refs(selected),"used":public_refs(refs),"reply":reply,"tokens":usage.get("tokens")})
        if reply.get("kind")=="news" and refs and len(reply.get("lines") or [])==2:
            return {"name":name,"status":"raw_response","reply":reply,"selected_sources":refs}
        if calls>=2: break
    return None
out("INTRADAY_SMOKE_SNAPSHOT",{"rank_as_of":snapshot.isoformat(),"tested_as_of":[base.isoformat(),base.replace(hour=13).isoformat()],"candidates":{name:[len([p for p in papers if worker.stamp(p["at"])<=base]),len([p for p in papers if worker.stamp(p["at"])<=base.replace(hour=13)])] for name,(stock,papers) in pool.items()}})
morning=test_round(base,"11",pool.keys(),{})
if morning:
    early["rows"].append(morning)
    stock=pool[morning["name"]][0]
    kept,_=worker.choose_summary_sources(morning["selected_sources"],stock,base.replace(hour=13),"13",early)
    assert not kept
    out("INTRADAY_SMOKE_DEDUP",{"generated_sources_replayed":len(morning["selected_sources"]),"kept":len(kept)})
    if not stop and calls<3:
        afternoon=test_round(base.replace(hour=13),"13",[morning["name"],*[k for k in pool if k!=morning["name"]]],early)
        if afternoon:
            one={worker.source_identity(p["url"]) for p in morning["selected_sources"]}
            two={worker.source_identity(p["url"]) for p in afternoon["selected_sources"]}
            assert not (one&two)
            out("INTRADAY_SMOKE_DISJOINT",{"shared_sources":0,"same_stock":morning["name"]==afternoon["name"]})
out("INTRADAY_SMOKE_DONE",{"calls":calls,"stopped":stop,"public_writes":0})
