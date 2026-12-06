#!/usr/bin/env python3
"""One-off: rebuild the saved 지표 own news with today's rules (뉴스체 text + 관련 이슈 with numbers).
Only items that already exist in the news list are rebuilt; their publication time stays."""
import datetime as dt, json, os, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_econ_calendar as ec
from backend.us_macro_news import upload_json
now = dt.datetime.now(dt.timezone.utc)
state = ec.read_state()
news = state.get("news") if isinstance(state.get("news"), list) else []
have = {n.get("id") for n in news if n.get("category") == "지표"}
fresh = []
for item in state.get("items") or []:
    n = ec.release_news(item, now) if (item.get("raw") or {}).get("actual") is not None else None
    if n and n["id"] in have:
        fresh.append(n)
print("INDICATORS_STORED=%d REBUILT=%d" % (len(have), len(fresh)))
ec.add_news(state, fresh, now, upload_json)
ec.write_state(state)
for n in sorted((x for x in state["news"] if x.get("category") == "지표"), key=lambda x: x["published_at"], reverse=True)[:12]:
    print("  issues=%s | %s" % (n["issues"], n["title"][:50]))
print("REBUILD_DONE")
