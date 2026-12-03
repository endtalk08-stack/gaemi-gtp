"""Read-only: rank of each industry-map stock in the Kiwoom trading-value TOP100, and what the
TOP100 rows carry (fields), to plan a 50-row list without quotes."""
import json, ssl, urllib.request
from pathlib import Path
top100 = json.loads(Path("/var/lib/gaemigtp-news/kiwoom-us-top100-news.json").read_text(encoding="utf-8"))
rows = top100.get("items") or []
print("TOP100_COUNT", len(rows), "CAPTURED", top100.get("captured_at") or top100.get("generated_at"))
print("TOP100_FIELDS", sorted(rows[0].keys()) if rows else [])
rank = {str(r.get("symbol")).upper(): r.get("rank") for r in rows}
top20 = json.loads(Path("/var/lib/gaemigtp-news/kiwoom-us-top20-news.json").read_text(encoding="utf-8"))
print("TOP20_FIELDS", sorted((top20.get("items") or [{}])[0].keys()))
ctx = ssl._create_unverified_context()
req = urllib.request.Request("https://127.0.0.1/market/us-industries?include_stocks=1&view=heatmap",
                             headers={"Origin": "https://gaemigtp-main.pages.dev"})
data = json.load(urllib.request.urlopen(req, timeout=30, context=ctx))
total = inside = 0
for sector in data.get("items") or []:
    stocks = (sector.get("stocks") or []) + (sector.get("featured_stocks") or [])
    out = []
    for s in stocks:
        sym = str(s.get("symbol") or "").upper()
        r = rank.get(sym)
        total += 1
        inside += 1 if (r and r <= 50) else 0
        out.append("%s:%s" % (sym, r if r else "-"))
    print("SECTOR", sector.get("name") or sector.get("key"), " ".join(out))
print("INDUSTRY_STOCKS", total, "IN_TOP50", inside)
print("TOP50", " ".join(str(r.get("symbol")) for r in rows[:50]))
