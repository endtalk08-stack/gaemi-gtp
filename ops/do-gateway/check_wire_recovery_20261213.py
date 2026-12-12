import datetime as dt
import json
import sys
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_macro_news as job

now=dt.datetime.now(dt.timezone.utc)
start=dt.datetime.fromisoformat("2026-12-13T05:00:00+09:00")
end=dt.datetime.fromisoformat("2026-12-13T08:33:23+09:00")
state=job.read_state()
items=[r for r in state.get("items",[]) if isinstance(r,dict)]
known={r.get("id") for r in items}
recent={r.get("repeat_key") for r in items if r.get("repeat_key") and now-dt.datetime.fromisoformat(r["published_at"])<=job.REPEAT_WINDOW}
releases=job.own_releases()
feed=next(f for f in job.FEEDS if f[0]=="FinancialJuice")
source,category,url,rule,summary=feed
raw=job.fetch(url)
rows=job.parse_feed(raw,source,category,rule,now,summary)
window=[r for r in rows if start<=dt.datetime.fromisoformat(r["published_at"])<=end]
candidates=[]
seen=set()
for r in sorted(window,key=lambda r:r["published_at"]):
    key=r.get("repeat_key")
    if r["id"] in known or r["id"] in seen or (key and key in recent) or job.duplicate_of_own(r,releases):
        continue
    seen.add(r["id"])
    if key: recent.add(key)
    candidates.append({k:r[k] for k in ("id","published_at","title_en")})
print("WIRE_RECOVERY_CHECK="+json.dumps({"rss_eligible_total":len(rows),"in_window":len(window),"stored_in_window":sum(r["id"] in known for r in window),"candidates":candidates,"read_only":True},ensure_ascii=False),flush=True)
