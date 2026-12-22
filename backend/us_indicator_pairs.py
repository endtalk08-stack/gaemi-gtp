"""Display-only pairing of the same economic release's monthly and annual readings.
Raw API rows and polling IDs are never changed. Ambiguous releases remain separate.
"""
import datetime as dt
import re
from collections import defaultdict

PERIOD_RE=re.compile(r"^(.*?)\s+(MoM|YoY)(?:\s+(Adv|Flash|Prel|2nd Est|3rd Est|Final))?$")
LABELS={"MoM":"전월비","YoY":"전년비"}

def pair_economic_items(items):
    items=list(items or [])
    buckets=defaultdict(list)
    for item in items:
        if not isinstance(item,dict) or item.get("kind") or not item.get("id"):
            continue
        match=PERIOD_RE.fullmatch(str(item.get("en") or ""))
        if not match:continue
        try:
            when=dt.datetime.fromisoformat(str(item["time"]).replace("Z","+00:00"))
            if not when.tzinfo:continue
        except (KeyError,TypeError,ValueError):continue
        base,period,edition=match.groups()
        title=str(item.get("title") or "")
        if "("+LABELS[period]+")" not in title:continue
        name=re.sub(r"\s*\((전월비|전년비)\)","",title).strip()
        buckets[(base,edition,when,name)].append((period,item))
    paired={}
    for (_,_,_,name), members in buckets.items():
        if len(members)!=2 or {p for p,_ in members}!={"MoM","YoY"}:continue
        rowmap=dict(members)
        monthly,annual=rowmap["MoM"],rowmap["YoY"]
        if monthly["id"]==annual["id"]:continue
        readings=[{**monthly,"period":"전월비"},{**annual,"period":"전년비"}]
        group={**monthly,"title":name,"importance":max(monthly.get("importance",2),annual.get("importance",2)),
               "periods":readings,"event_ids":[monthly["id"],annual["id"]]}
        # Retain the monthly identity, solely for the public card and the grouped news ID.
        # Do not signal completion until all supplied actual values exist.
        group["actual"]=monthly.get("actual") if all(r.get("actual") is not None for r in readings) else None
        paired[monthly["id"]]=group
        paired[annual["id"]]=None
    out=[]
    for item in items:
        if not isinstance(item,dict):continue
        key=item.get("id")
        if key in paired:
            group=paired.pop(key)
            if group is not None:out.append(group)
        else:out.append(item)
    return out
