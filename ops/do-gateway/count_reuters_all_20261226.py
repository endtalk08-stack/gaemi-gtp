"""Read-only total Reuters news list counts, two language requests, no articles/AI/writes."""
import datetime as dt,json,sys,urllib.parse,urllib.request,collections
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.tv_news_collect import api_key
now=dt.datetime.now(dt.timezone.utc); KST=dt.timezone(dt.timedelta(hours=9))
all_ids={}
for lang in ("en","ko"):
    q={"provider":"reuters","lang":lang,"paginate":"true","limit":200,"offset":0}
    req=urllib.request.Request("https://api.tradingviewapi.com/api/news?"+urllib.parse.urlencode(q),headers={"Authorization":"Bearer "+api_key(),"User-Agent":"gaemiGTP-news/1.0"})
    with urllib.request.urlopen(req,timeout=25) as response:data=json.load(response).get("data") or {}
    items=data.get("items")
    if not isinstance(items,list):raise RuntimeError("invalid_news_list")
    rows={}
    for r in items:
        if (r.get("provider") or {}).get("id")!="reuters":continue
        ident=str(r.get("id") or "")
        if not ident:continue
        try:t=dt.datetime.fromtimestamp(r["published"],dt.timezone.utc)
        except (KeyError,TypeError,ValueError):continue
        rows[ident]=(t,str(r.get("title") or ""),[s.get("symbol") for s in r.get("relatedSymbols",[]) if isinstance(s,dict)])
    recent={i:x for i,x in rows.items() if now-dt.timedelta(hours=24)<=x[0]<=now}
    counts=collections.Counter(x[0].astimezone(KST).date().isoformat() for x in rows.values())
    earliest=min((x[0] for x in rows.values()),default=None)
    latest=max((x[0] for x in rows.values()),default=None)
    emit={"lang":lang,"raw":len(items),"unique":len(rows),"recent24":len(recent),"by_day_kst":dict(counts),"earliest_kst":earliest.astimezone(KST).isoformat() if earliest else None,"latest_kst":latest.astimezone(KST).isoformat() if latest else None,"has_more":data.get("has_more"),"total_available":data.get("total_available"),"covers24h":earliest is not None and earliest<=now-dt.timedelta(hours=24),"sample":[{"title":x[1],"symbols":x[2],"time":x[0].astimezone(KST).isoformat()} for x in list(recent.values())[:12]]}
    print("RESULT="+json.dumps(emit,ensure_ascii=False),flush=True)
    all_ids[lang]=set(recent)
print("LANG_OVERLAP="+json.dumps({"same_article_ids":len(all_ids["en"]&all_ids["ko"]),"distinct_combined_ids":len(all_ids["en"]|all_ids["ko"])}) ,flush=True)
