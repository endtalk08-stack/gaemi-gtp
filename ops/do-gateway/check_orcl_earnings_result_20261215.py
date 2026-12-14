"""Read-only: why Oracle (ORCL) earnings result news did not appear on 2026-12-15 KST. No writes."""
import json
from pathlib import Path

state = json.loads(Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json").read_text(encoding="utf-8"))
print("EARNINGS_FETCHED_AT=%s" % state.get("earnings_fetched_at"), flush=True)
print("EARNINGS_REFRESH_ATTEMPTED_AT=%s" % state.get("earnings_refresh_attempted_at"), flush=True)
ids = []
for item in state.get("earnings") or []:
    if item.get("ticker") == "ORCL":
        ids.append(item.get("id"))
        print("ORCL_ITEM=" + json.dumps(item, ensure_ascii=False)[:1500], flush=True)
poll = state.get("earnings_poll") or {}
for key in ids:
    print("ORCL_POLL=%s %s" % (key, json.dumps(poll.get(key), ensure_ascii=False)), flush=True)
for row in state.get("news") or []:
    text = json.dumps(row, ensure_ascii=False)
    if "ORCL" in text or "오라클" in text:
        print("ORCL_NEWS=" + text[:600], flush=True)
print("PRODUCTION_WRITE=NONE", flush=True)
