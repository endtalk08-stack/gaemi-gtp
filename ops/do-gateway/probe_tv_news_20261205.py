#!/usr/bin/env python3
"""Read-only: what the stored TradingView news (tv-news-raw.json) has for our 10 market assets,
matched by the symbols TradingView attaches to each article. Writes nothing."""
import collections, datetime as dt, json, re, sys, time
from pathlib import Path
p = Path("/var/lib/gaemigtp-news/tv-news-raw.json")
state = json.loads(p.read_text(encoding="utf-8"))
rows = state.get("rows") if isinstance(state, dict) and "rows" in state else state
rows = list(rows.values()) if isinstance(rows, dict) else rows
print("TOTAL_ROWS", len(rows), "KEYS", sorted(state.keys())[:8] if isinstance(state, dict) else "list")
sample = rows[0]
print("SAMPLE", json.dumps(sample, ensure_ascii=False)[:600])
now = time.time()
day = [r for r in rows if isinstance(r.get("published"), (int, float)) and now - r["published"] < 86400]
print("LAST24H", len(day))
ASSET_SYMBOLS = {
 "nasdaq": r"IXIC|NDX|:QQQ|NQ1", "sp500": r"SP:SPX|:SPY|ES1|:SPX", "dow": r"DJI|:DIA|YM1", "sox": r"SOX|:SOXX|:SMH",
 "btc": r"BTC", "us10y": r"US10Y|ZN1|TNX", "dxy": r"DXY|:UUP|DX1", "gold": r"GOLD|GC1|XAUUSD|:GLD",
 "wti": r"USOIL|CL1|:USO|WTI", "usdkrw": r"USDKRW|KRW"}
for a, pat in ASSET_SYMBOLS.items():
    hit = [r for r in day if any(re.search(pat, s or "") for s in (r.get("symbols") or []))]
    prov = collections.Counter(r.get("provider") for r in hit)
    cats = collections.Counter(c for r in hit for c in (r.get("categories") or []))
    print("######## %s last24h=%d providers=%s cats=%s" % (a, len(hit), dict(prov.most_common(5)), dict(cats.most_common(4))))
    for r in sorted(hit, key=lambda r: r["published"], reverse=True)[:8]:
        t = dt.datetime.fromtimestamp(r["published"], dt.timezone(dt.timedelta(hours=9))).strftime("%m-%d %H:%M")
        print("  %s | %s | %s | sym=%s | %s" % (t, r.get("provider"), r.get("urgency"), ",".join((r.get("symbols") or [])[:4]), r.get("title_ko") or r.get("title_en")))
