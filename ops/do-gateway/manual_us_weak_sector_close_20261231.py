"""One authorized live test of the newly deployed US weak sector analyzer.
Only the actual Dec 30 NY close, no replay of a scheduled slot, no extra quote
provider, no order/HTS changes. Publish only confirmed source-backed stories."""
import datetime as dt
import json, os, sys, time, urllib.error
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend import us_sector_why_up as m

now=dt.datetime.now(dt.timezone.utc)
day="2026-12-30"
assert now.astimezone(m._NY).date().isoformat()==day, "close_session_publication_window_ended"
assert m.slot_at(now) is None, "do_not_overlap_scheduled_run"
assert m.us.us_phase(now)==("close",day), "not_verified_close_phase"
m.common.storage_environment()
data=m.get_rank(now)
assert data and data.get("mode")=="close" and data.get("session_date")==day, "no_cached_close_snapshot"
selected=[s for s in m.select_rank(data,now) if m.down(s)]
assert 0<len(selected)<=3, "no_verified_negative_close_rank"
print("WEAK_TEST_RANKS="+json.dumps(selected,ensure_ascii=False),flush=True)
assert os.environ.get("GROQ_API_KEY"), "groq_key_missing"
key="private/broadcast-popular/us-sector-manual-weak-close-2026-12-30.json"
if m.read_optional(key) is not None:
    raise RuntimeError("manual_test_already_started_no_retry")
report={"version":1,"session_date":day,"mode":"manual_close_test","rank_as_of":data["as_of"],"status":"running","calls":0,"published":0,"rows":[]}
def checkpoint():
    m.common.private_upload(report,key)
checkpoint()
last_call=None
for sector in selected:
    code=sector["code"]
    row={"code":code,"name":sector["name"],"rank":sector["rank"],"change_pct":sector["change_pct"],"status":"collecting"}
    report["rows"].append(row);checkpoint()
    try:
        papers=m.gather(sector,now)
        row["source_count"]=len(papers)
        row["sources"]=[{"title":p["title"],"url":p["url"]} for p in papers]
        if len(papers)<2 or not any(m.market_evidence(sector,p) for p in papers):
            row["status"]="no_actual_article_body";checkpoint();continue
        public=m.read_optional(m.PUBLIC_KEY) or {"ok":True,"version":1,"publication_enabled":True,"items":[]}
        if public.get("ok") is not True or public.get("version")!=1 or public.get("publication_enabled") is not True or not isinstance(public.get("items"),list):
            raise RuntimeError("publication_disabled_or_invalid")
        aid=f"us-sector-why-down-{day}-manual-close-{code}"
        if any(r.get("id")==aid or (r.get("session_date")==day and r.get("sector_code")==code and r.get("change_pct",0)<0) for r in public["items"] if isinstance(r,dict)):
            row["status"]="already_published";checkpoint();continue
        if last_call is not None:
            time.sleep(max(0,65-(time.monotonic()-last_call)))
        if dt.datetime.now(dt.timezone.utc).astimezone(m._NY).date().isoformat()!=day:
            row["status"]="publication_window_ended";checkpoint();break
        row["status"]="request_started_do_not_repeat";report["calls"]+=1;checkpoint()
        try: answer=m.analyze(sector,papers,now)
        finally: last_call=time.monotonic()
        finish=dt.datetime.now(dt.timezone.utc)
        article=m.validated(answer,sector,papers,"manual_close",finish)
        if not article:
            row["status"]="model_skip_or_invalid";checkpoint();continue
        if finish.astimezone(m._NY).date().isoformat()!=day:
            row["status"]="publication_window_ended";checkpoint();break
        # The public reader supports verified historical close-only rows lacking a
        # scheduled slot. This is an actual close-derived, manually tested story;
        # retain observed close metadata and real publication time, never backdate.
        article.pop("slot")
        article["id"]=aid
        article["manual_test"]=True
        latest=m.read_optional(m.PUBLIC_KEY) or public
        if latest.get("ok") is not True or latest.get("publication_enabled") is not True or latest.get("version")!=1 or not isinstance(latest.get("items"),list):
            raise RuntimeError("publication_disabled_or_invalid")
        existing=latest["items"]
        if any(r.get("id")==aid or (r.get("session_date")==day and r.get("sector_code")==code and r.get("change_pct",0)<0) for r in existing if isinstance(r,dict)):
            row["status"]="already_published";checkpoint();continue
        m.write_sector_json({**latest,"items":[*existing,article]},m.PUBLIC_KEY)
        verify=m.read_optional(m.PUBLIC_KEY)
        assert any(r.get("id")==aid and r.get("keyword")==article["keyword"] for r in verify["items"]), "publish_readback_failed"
        row["status"]="published";row["article"]={"id":aid,"keyword":article["keyword"],"title":article["title"],"lines":article["lines"],"sources":article["sources"],"published_at":article["published_at"]}
        report["published"]+=1;checkpoint()
        print("WEAK_TEST_PUBLISHED="+json.dumps(row,ensure_ascii=False),flush=True)
    except urllib.error.HTTPError as exc:
        row["status"]="http_"+str(exc.code);checkpoint()
        if exc.code in (401,403,429):
            report["status"]="provider_stop";checkpoint();break
    except Exception as exc:
        row["status"]="error_"+type(exc).__name__;checkpoint()
        print("WEAK_TEST_ERROR="+str(exc)[:160],flush=True)
        if str(exc) in ("groq_key_missing","publication_disabled_or_invalid","publish_readback_failed"):break
if report["status"]=="running":report["status"]="complete"
checkpoint()
print("WEAK_TEST_RESULT="+json.dumps(report,ensure_ascii=False),flush=True)
