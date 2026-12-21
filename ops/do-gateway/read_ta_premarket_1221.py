"""Read only: print the 2026-12-21 pre-market technical rows and one TradingView check."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, "/opt/gaemigtp-news/app")
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip().removeprefix("export ").strip(), v.strip().strip("'\""))

from backend import us_ta_premarket_news as ta
from backend.us_news_shared import read_r2_json

feed = read_r2_json("news/stocks/us/OWNNEWS.json") or {}
items = feed.get("items", feed if isinstance(feed, list) else [])
rows = [r for r in items if r.get("article_format") == "ta_premarket"]
print("OUT rows", len(rows))
for r in sorted(rows, key=lambda r: (r.get("ta") or {}).get("popular_rank") or 0):
    print("ROW", json.dumps({k: r.get(k) for k in ("published_at", "tickers", "relatedStockName", "keyword", "ta")}, ensure_ascii=False))
    print("TEXT", r.get("title"))
if rows:
    first = min(rows, key=lambda r: (r.get("ta") or {}).get("popular_rank") or 99)
    sym = first["tickers"][0]
    tv = ta.TradingView()
    try:
        q = tv.quote(sym)
        full = str(q.get("pro_name") or "") or "NASDAQ:" + sym
        ind = tv.indicators(full)
        print("OUT tv_now", sym, json.dumps({k: ind.get(k) for k in ("Recommend.All", "RSI", "RSI[1]", "SMA20", "close")}))
    except Exception as exc:
        print("OUT tv_error", type(exc).__name__)
