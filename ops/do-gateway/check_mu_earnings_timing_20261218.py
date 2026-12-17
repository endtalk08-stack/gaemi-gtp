"""Read-only: Micron (MU) earnings timing on 2026-12-18 KST — schedule row, poll state, news times. No writes."""
import json
from pathlib import Path

state = json.loads(Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json").read_text(encoding="utf-8"))
print("EARNINGS_FETCHED_AT=%s" % state.get("earnings_fetched_at"), flush=True)
print("REQUESTS=%s" % state.get("requests"), flush=True)
ids = []
for item in state.get("earnings") or []:
    if item.get("ticker") in ("MU", "FDX", "NKE", "GIS", "ACN", "CCL", "PAYX", "KMX", "LEN", "ORCL", "ADBE", "CTAS", "DRI"):
        ids.append(item.get("id"))
        print("ITEM=" + json.dumps({k: item.get(k) for k in ("id", "time", "session", "time_tbd", "eps_actual",
                                    "eps_forecast", "revenue", "revenue_forecast")}, ensure_ascii=False), flush=True)
poll = state.get("earnings_poll") or {}
for key in ids:
    if key in poll:
        print("POLL=%s %s" % (key, json.dumps(poll[key])), flush=True)
for row in state.get("news") or []:
    if row.get("category") in ("실적", "일정") and row.get("tickers"):
        print("NEWS=%s | %s | event=%s | published=%s | updated=%s | %s" % (
            ",".join(row.get("tickers")), row.get("category"), row.get("event_time"), row.get("published_at"),
            row.get("updated_at"), str(row.get("title"))[:90]), flush=True)
print("PRODUCTION_WRITE=NONE", flush=True)
