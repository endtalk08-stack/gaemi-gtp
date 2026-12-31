import json
from pathlib import Path
p=Path("/var/lib/gaemigtp-news/broadcast-etf-ranks-us.json")
d=json.loads(p.read_text())
def rows(xs):
    return [{k:x.get(k) for k in ("code","name","change_pct","rank")} for x in xs]
print("US_SECTOR_RANK="+json.dumps({k:d.get(k) for k in ("ok","market","source","mode","session_date","as_of","fetched_at","stale","sector_count","valid_count")}|{"top":rows(d.get("items",[])[:3]),"weak":rows(d.get("weak_items",[]))},ensure_ascii=False))
print("READ_ONLY_NO_QUOTE_CALLS=1")
