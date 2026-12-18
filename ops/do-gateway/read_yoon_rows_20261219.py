"""Read-only: rows that mention 윤석열/Yoon in saved news (local macro state + R2 news files). R2 GET only."""
import json, os, re, sys
sys.path.insert(0, "/opt/gaemigtp-news/app")
for line in open("/var/lib/gaemigtp-news/r2.env", encoding="utf-8"):
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip().removeprefix("export "), v.strip().strip('"').strip("'"))
from backend.us_news_shared import read_r2_json
from backend import us_macro_news as job
PAT = re.compile(r"윤석열|윤\s*대통령|\bYoon\b", re.I)
KR = re.compile(r"Korea|Korean|\bLee\b|Seoul", re.I)
FIELDS = ("id", "published_at", "source", "category", "translation_provider", "translated_at",
          "headline_keyword_generated_at", "title_en", "title", "headline_keyword", "summary")
def hit(r):
    return any(PAT.search(str(r.get(k) or "")) for k in ("title", "headline_keyword", "summary", "title_en"))
state = job.read_state()
rows = [r for r in state.get("items") or [] if isinstance(r, dict)]
print("STATE_ROWS", len(rows), "FJ", sum(1 for r in rows if r.get("source") == "FinancialJuice"))
for r in rows:
    if hit(r):
        print("STATE_HIT", json.dumps({k: r.get(k) for k in FIELDS}, ensure_ascii=False))
for r in rows:
    if r.get("source") == "FinancialJuice" and KR.search(str(r.get("title_en") or "")) and not hit(r):
        print("STATE_KOREA_OK", json.dumps({k: r.get(k) for k in ("published_at", "translation_provider", "title_en", "title", "headline_keyword")}, ensure_ascii=False))
for key in ("news/stocks/us/MACROFEED.json", "news/stocks/us/OWNNEWS.json", "news/stocks/us/ALPACAOWN.json",
            "news/stocks/us/BITCOINOWN.json", "news/stocks/us/REUTERSOWN.json", "news/stocks/us/HEADLINES.json"):
    try:
        data = read_r2_json(key) or {}
    except Exception as exc:
        print("R2_ERR", key, type(exc).__name__); continue
    items = [r for r in (data.get("items") or []) if isinstance(r, dict)]
    hits = [r for r in items if hit(r)]
    print("R2", key, "rows", len(items), "hits", len(hits))
    for r in hits:
        print("R2_HIT", key, json.dumps({k: r.get(k) for k in FIELDS}, ensure_ascii=False))
