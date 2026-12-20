"""Read-only: is the test 기술적 row in the published own-news file (one signed R2 GET)? No writes."""
import json, os, sys
from pathlib import Path
sys.path.insert(0, "/opt/gaemigtp-news/app")
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip().removeprefix("export ").strip(), v.strip().strip("'\""))
from backend.us_news_shared import read_r2_json

data = read_r2_json("news/stocks/us/OWNNEWS.json")
items = [r for r in (data.get("items") or []) if isinstance(r, dict)]
print("OUT total", len(items), "generated", data.get("generated_at"))
for r in items:
    if r.get("article_format") == "ta_premarket":
        print("ROW", r.get("id"), r.get("category"), r.get("source"), r.get("published_at"))
        print("TEXT", r.get("title"))
