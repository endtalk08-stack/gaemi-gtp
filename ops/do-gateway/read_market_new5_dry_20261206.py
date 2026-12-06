#!/usr/bin/env python3
"""Read-only: print keywords/lines of the dry market AI result file."""
import json
from pathlib import Path
data = json.loads(Path("/var/lib/gaemigtp-news/us-market-ai-dry.json").read_text(encoding="utf-8"))
for r in data.get("results") or []:
    print("---- %s %s status=%s change_pct=%s" % (r.get("asset"), r.get("name"), r.get("status"), (r.get("quote") or {}).get("change_pct")))
    print("KEYWORDS=" + json.dumps(r.get("keywords"), ensure_ascii=False))
    for l in r.get("lines") or []:
        print("  LINE=" + l)
