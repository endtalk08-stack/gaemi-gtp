"""Read-only: count the public news rows the 모아 읽기 list reads (R2 objects), by age, and list rows whose
wording names a time (오늘/내일/예정 ...). No writes."""
import collections
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip().removeprefix("export ").strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_macro_news as job

now = dt.datetime.now(dt.timezone.utc)
KST = dt.timezone(dt.timedelta(hours=9))
print("NOW_KST=" + now.astimezone(KST).isoformat(), flush=True)


def get(key):
    try:
        with job.retention_request("GET", key) as r:
            return json.loads(r.read())
    except Exception as exc:
        print("GET_ERROR %s %s" % (key, type(exc).__name__), flush=True)
        return {}


def stamp(value):
    try:
        return dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None



keys=["news/stocks/us/"+x+".json" for x in ("MACROFEED","OWNNEWS","BITCOINOWN","ALPACAOWN","REUTERSWEEKEND","EARNINGSCALLS","GOLONG_THEME_CLOSE","SECTOR_WHY_UP","POPULAROWN","POPULARSURGE")]+["news/stocks/kr/"+x+".json" for x in ("IPO_CALENDAR","SECTOR_WHY_UP","POPULAROWN","POPULARSURGE")]+["news/ai/us/"+x+".json" for x in ("MARKET","KRMARKET","TOP20")]
def clean(x):return re.sub(r"\s+"," ",str(x or "")).strip()
for key in keys:
    data=get(key)
    rr=data.get("items") or []
    if isinstance(rr,dict):rr=list(rr.values())
    count=collections.Counter()
    for r in rr:
        if not isinstance(r,dict):continue
        when=stamp(r.get("published_at") or r.get("generated_at") or r.get("ai_analyzed_at") or r.get("created_at"))
        if not when or when.tzinfo is None or not 0<=(now-when).total_seconds()<86400:continue
        if r.get("status") not in (None,"ok","published"):continue
        title=clean(r.get("title") or r.get("headline") or "")
        body=clean(r.get("body") or r.get("summary") or " ".join(r.get("lines") or []))
        kw=clean(r.get("headline_keyword") or r.get("keyword") or "")
        if not kw and isinstance(r.get("keywords"),list):kw=clean(" ".join(str(x) for x in r["keywords"]))
        refs=r.get("source_articles") or r.get("articles") or r.get("evidence") or []
        urls=[x.get("url") for x in refs if isinstance(x,dict) and x.get("url")] if isinstance(refs,list) else []
        source=clean(r.get("provider") or r.get("source") or key.split("/")[-1])
        url=clean(r.get("source_url") or r.get("url") or "")
        count["total"]+=1
        if not kw:count["no_keyword"]+=1
        if not title:count["no_title"]+=1
        if not body:count["no_body"]+=1
        if not url and not urls:count["no_source_link"]+=1
        if title and kw and title==kw:count["same_title_keyword"]+=1
        if kw and len(kw.split())>6:count["keyword_gt6"]+=1
        print("NEWS_AUDIT="+json.dumps({"feed":key.split("/")[-1],"path":key,"id":r.get("id"),"source":source,"category":r.get("category") or r.get("asset"),"ticker":r.get("ticker") or r.get("tickers") or r.get("symbol"),"title":title[:500],"keyword":kw[:300],"body":body[:750],"title_en":clean(r.get("title_en"))[:500],"source_url":url[:300],"refs":len(urls),"stamp":when.isoformat()},ensure_ascii=False),flush=True)
    print("NEWS_COUNTS="+json.dumps({"feed":key,"raw":len(rr),"fields":dict(count)},ensure_ascii=False),flush=True)
print("PRODUCTION_WRITE=NONE",flush=True)
