"""Read-only: the newest 투자의견 rows in the published own-news file (one signed R2 GET).
Prefers Anthropic (ANT). No writes."""
import collections, json, os, sys
from pathlib import Path
sys.path.insert(0, "/opt/gaemigtp-news/app")
# Same R2 settings file the calendar service reads (EnvironmentFile); values are never printed.
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip().removeprefix("export ").strip(), v.strip().strip("'\""))
from backend.us_news_shared import read_r2_json

data = read_r2_json("news/stocks/us/OWNNEWS.json")
items = data.get("items") if isinstance(data, dict) else data
items = [r for r in items or [] if isinstance(r, dict)]
print("TOTAL", len(items), "CATS", dict(collections.Counter(str(r.get("category")) for r in items)))
rows = sorted((r for r in items if r.get("category") == "투자의견"), key=lambda r: str(r.get("published_at")), reverse=True)
ant = [r for r in rows if "ANT" in (r.get("tickers") or [])]
print("ANT", len(ant))
for r in ant[:1] + rows[:2]:
    print("ROW", json.dumps({k: r.get(k) for k in ("published_at", "tickers", "title", "summary", "keyword", "data_source")}, ensure_ascii=False))
