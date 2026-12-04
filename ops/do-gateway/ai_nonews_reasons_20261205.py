"""Read-only: today's stock AI results — why each no_news happened (fetched/articles/attempts)."""
import json
from pathlib import Path
s = json.loads(Path("/var/lib/gaemigtp-news/us-news-ai-state.json").read_text(encoding="utf-8"))
print("keys", list(s.keys()))
def walk(x, depth=0):
    if isinstance(x, dict):
        if "status" in x and "symbol" in x:
            yield x
        for v in x.values():
            yield from walk(v, depth + 1)
    elif isinstance(x, list):
        for v in x:
            yield from walk(v, depth + 1)
rows = [r for r in walk(s) if str(r.get("generated_at", "")) >= "2026-12-04T15"]
print("today rows", len(rows))
for r in rows:
    print(r.get("symbol"), r.get("status"), json.dumps(r.get("diagnostics"), ensure_ascii=False), "src=", len(r.get("sources") or r.get("articles") or []))
