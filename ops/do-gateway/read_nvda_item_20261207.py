#!/usr/bin/env python3
"""Read-only: print the published NVDA item (raw) and the saved/hand-written intro, plus the list counts."""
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
items = d.get("items") or []
print("N| list generated_at=%s items=%d complete=%s counts=%s" % (d.get("generated_at"), len(items), d.get("complete"), d.get("counts")))
for i in items:
    if i.get("symbol") == "NVDA":
        print("N| NVDA " + json.dumps({k: v for k, v in i.items() if k not in ("diagnostics",)}, ensure_ascii=False)[:2500])
profiles = (job.read_state().get("profiles") or {})
print("N| profile NVDA=%s" % profiles.get("NVDA"))
print("N| saved profiles=%d" % len(profiles))
pub = job.read_r2_json("news/ai/us/PROFILES.json") or {}
print("N| published profiles NVDA=%s" % json.dumps(pub, ensure_ascii=False)[:300])
