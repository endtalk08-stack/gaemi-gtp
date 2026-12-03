#!/usr/bin/env python3
"""Read-only diagnostics for US macro-news translation budget. Never prints secrets."""
import datetime as dt
import json
from pathlib import Path
import sys

sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_macro_news as job

path = Path("/var/lib/gaemigtp-news/us-macro-news-state.json")
now = dt.datetime.now(dt.timezone.utc)
print("NOW_UTC=" + now.isoformat())
print("NOW_KST=" + now.astimezone(job.KST).isoformat())
print("STATE_EXISTS=" + str(path.exists()))
if path.exists():
    st = path.stat()
    print("STATE_MTIME_UTC=" + dt.datetime.fromtimestamp(st.st_mtime, dt.timezone.utc).isoformat())
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        budget = state.get("translate_budget") or {}
        print("BUDGET_DAY=" + str(budget.get("day")))
        print("BUDGET_CHARS=" + str(budget.get("chars")))
        print("BUDGET_LIMIT=" + str(budget.get("limit")))
        items = [x for x in state.get("items", []) if isinstance(x, dict)]
        print("SAVED_ITEMS=" + str(len(items)))
        print("ITEMS_WITH_SUMMARY=" + str(sum(bool(x.get("summary")) for x in items)))
        print("ITEMS_WITH_SUMMARY_EN=" + str(sum(bool(x.get("summary_en")) for x in items)))
        print("ITEMS_WANT_SUMMARY=" + str(sum(bool(x.get("want_summary")) for x in items)))
        print("LATEST_ITEM_UTC=" + str(max((x.get("published_at", "") for x in items), default="")))
    except Exception as exc:
        print("STATE_READ_ERROR=" + type(exc).__name__)
try:
    used, limit = job.deepl_usage()
    print("DEEPL_API_USED=" + str(used))
    print("DEEPL_API_LIMIT=" + str(limit))
    print("DEEPL_API_REMAINING=" + (str(max(0, limit-used)) if limit > 0 else "unlimited_or_unreported"))
except Exception as exc:
    print("DEEPL_USAGE_CHECK_ERROR=" + type(exc).__name__ + ":" + str(exc)[:240])
