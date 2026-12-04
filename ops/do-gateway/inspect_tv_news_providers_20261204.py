"""Read-only: providers and market-wrap style titles in the stored TradingView news file (no API call)."""
import json, collections, re, os, datetime as dt
p = "/var/lib/gaemigtp-news/tv-news-raw.json"
try:
    d = json.load(open(p, encoding="utf-8"))
except Exception as exc:
    print("NO_FILE", type(exc).__name__, exc); raise SystemExit
rows = d.get("items") if isinstance(d, dict) else d
if isinstance(rows, dict): rows = list(rows.values())
print("ROWS", len(rows or []), "MTIME", dt.datetime.fromtimestamp(os.path.getmtime(p)).isoformat())
c = collections.Counter(r.get("provider") for r in rows)
print("PROVIDERS", c.most_common(40))
pat = re.compile(r"on the move|stock market today|stocks? (making|moving)|midday|movers|market (wrap|close|update|briefing)|wall street|s&p 500|nasdaq|dow", re.I)
hits = [r for r in rows if pat.search(str(r.get("title_en") or ""))]
print("WRAP_HITS", len(hits))
for r in sorted(hits, key=lambda r: str(r.get("published")))[-80:]:
    print(r.get("published"), "|", r.get("provider"), "|", str(r.get("title_en"))[:110], "|", str(r.get("title_ko") or "")[:60])
