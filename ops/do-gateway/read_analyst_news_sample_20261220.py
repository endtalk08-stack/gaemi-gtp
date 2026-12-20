"""Read-only: which own-news rows the calendar state holds now (counts by category), and the
newest 투자의견 row if any. State file only, no requests."""
import collections, json
from pathlib import Path

state = json.loads(Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json").read_text(encoding="utf-8"))
news = [r for r in state.get("news") or [] if isinstance(r, dict)]
print("TOTAL", len(news), "KEYS", sorted(k for k in state if "analyst" in k or "news" in k))
print("CATS", dict(collections.Counter(str(r.get("category")) for r in news)))
rows = sorted((r for r in news if "투자의견" in str(r.get("category")) or str(r.get("id", "")).startswith("analyst")
               or "목표가" in str(r.get("keyword"))), key=lambda r: str(r.get("published_at")), reverse=True)
for r in rows[:2]:
    print("ROW", json.dumps({k: r.get(k) for k in ("published_at", "category", "tickers", "title", "keyword", "data_source")}, ensure_ascii=False))
