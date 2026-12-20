"""Read-only: the latest 투자의견 own-news rows the server published (state file only, no requests).
Prefers Anthropic (ANT). Prints title, summary and time of up to 2 rows."""
import json
from pathlib import Path

state = json.loads(Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json").read_text(encoding="utf-8"))
rows = [r for r in state.get("news") or [] if isinstance(r, dict) and r.get("category") == "투자의견"]
rows.sort(key=lambda r: str(r.get("published_at")), reverse=True)
print("COUNT", len(rows))
ant = [r for r in rows if "ANT" in (r.get("tickers") or [])]
print("ANT", len(ant))
for r in (ant[:1] + rows[:1]):
    print("ROW", json.dumps({k: r.get(k) for k in ("published_at", "tickers", "title", "summary", "keyword", "issues", "data_source")}, ensure_ascii=False))
