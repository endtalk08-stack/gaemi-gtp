#!/usr/bin/env python3
"""Read-only: which model the deployed stock AI uses and which model made the stored results."""
import collections
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

APP = Path("/opt/gaemigtp-news/app")
sys.path.insert(0, str(APP))
src = APP / "backend/us_news_ai_daily.py"
for n, line in enumerate(src.read_text(encoding="utf-8").splitlines(), 1):
    if line.startswith("MODEL"):
        print("DEPLOYED_MODEL_LINE=%d:%s" % (n, line.strip()))
print("DEPLOYED_FILE_MTIME_UTC=" + dt.datetime.fromtimestamp(src.stat().st_mtime, dt.timezone.utc).isoformat())
from backend import us_news_ai_daily as job
data = job.read_r2_json("news/ai/us/TOP20.json")
items = data.get("items") or []
print("TOP20_GENERATED_AT=" + str(data.get("generated_at")))
print("TOP20_ITEMS=%d" % len(items))
print("MODEL_COUNTS=" + json.dumps(collections.Counter(str(i.get("model")) for i in items), ensure_ascii=False))
print("STATUS_COUNTS=" + json.dumps(collections.Counter(str(i.get("status")) for i in items), ensure_ascii=False))
for i in items[:50]:
    print("ITEM %s status=%s model=%s generated_at=%s" % (i.get("symbol"), i.get("status"), i.get("model"), i.get("generated_at")))
