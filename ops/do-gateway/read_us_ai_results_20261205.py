#!/usr/bin/env python3
"""Read-only: print the stored stock AI results (text the AI wrote). Reads r2.env without printing it."""
import json, os, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_news_ai_daily as job
data = job.read_r2_json("news/ai/us/TOP20.json")
items = data.get("items") or []
print("GENERATED_AT=%s ITEMS=%d" % (data.get("generated_at"), len(items)))
for i in items:
    if i.get("status") != "ok":
        continue
    print("---- %s %s model=%s change=%s" % (i.get("symbol"), i.get("name"), i.get("model"), i.get("change_pct")))
    print("KEYWORDS=" + json.dumps(i.get("keywords"), ensure_ascii=False))
    for s in i.get("stories") or []:
        print("TAG=" + str(s.get("tag")))
        for l in s.get("lines") or []:
            print("  LINE(%d)=%s" % (len(l), l))
