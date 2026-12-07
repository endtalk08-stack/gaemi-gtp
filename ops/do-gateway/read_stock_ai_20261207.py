#!/usr/bin/env python3
"""Read-only: print the published stock AI list (TOP20.json): status, keywords, lines."""
import json, os, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_news_ai_daily as job
d = job.read_r2_json("news/ai/us/TOP20.json") or {}
print("S| generated_at=%s day=%s complete=%s counts=%s items=%d" % (d.get("generated_at"), d.get("exchange_day"), d.get("complete"), d.get("counts"), len(d.get("items") or [])))
for i in d.get("items") or []:
    print("S| ---- %s %s status=%s at=%s" % (i.get("symbol"), i.get("name") or i.get("korean_name"), i.get("status"), i.get("generated_at")))
    if i.get("status") == "ok":
        print("S| KEYS=" + json.dumps(i.get("keywords"), ensure_ascii=False))
        for k in ("lines", "summary", "reason"):
            v = i.get(k)
            if v:
                print("S| %s=%s" % (k, json.dumps(v, ensure_ascii=False)))
        for a in (i.get("articles") or i.get("sources") or [])[:3]:
            print("S|   SRC %s | %s" % (a.get("published_at"), a.get("title")))
