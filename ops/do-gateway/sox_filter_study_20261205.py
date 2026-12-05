#!/usr/bin/env python3
"""Read-only SOX study: are the 7 articles another AI cited for the SOX drop in our stored SOX news,
and would our Naver queries find them / our title filter pass them? Writes nothing."""
import datetime as dt, os, sys, time
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_market_ai as m
from backend.providers.naver_news import search_news
IDS = {"chosun": "6VQ577UNURCFLO53PQIETXSTCU", "eanews": "1069789", "mt": "2026120506502665085",
       "greened": "356548", "investing": "93CH-2199233", "sankyung": "64607", "mkstock": "1211975"}
stored = m.read_stored_market_news("sox") or []
print("STORED_SOX", len(stored))
for name, i in IDS.items():
    hit = [x for x in stored if i in str(x.get("url"))]
    print("STORED?", name, bool(hit), (hit[0]["title"] if hit else ""))
QUERIES = list(m.ASSETS["sox"]["naver_queries"]) + ["반도체 급락 엔비디아", "필라델피아 반도체지수 급락", "엔비디아 10-Q 지연", "오픈AI 매출 목표 미달", "뉴욕증시 급락 엔비디아 오픈AI", "AI 수익성 우려 반도체"]
found = {}
for q in QUERIES:
    try:
        rows = search_news(q, display=50, raise_on_error=True) or []
    except Exception as exc:
        print("QUERYFAIL", q, type(exc).__name__); continue
    for r in rows:
        url = str(r.get("originallink") or r.get("link") or "")
        for name, i in IDS.items():
            if i in url:
                found.setdefault(name, []).append((q, m._clean(r.get("title"))))
    time.sleep(0.4)
for name in IDS:
    f = found.get(name)
    print("NAVER?", name, ("YES via " + "; ".join(sorted({q for q, _ in f})) + " | title=" + f[0][1]) if f else "NO")
    if f:
        print("   title_ok_now=", m.title_ok("sox", f[0][1]))
