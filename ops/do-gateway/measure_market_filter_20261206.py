#!/usr/bin/env python3
"""Read-only: search Naver now for each market asset and count which rule drops each article
(the three rules the owner did not ask for are re-declared here as they were). Nothing is written."""
import collections, os, re, sys
from pathlib import Path
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip("'\""))
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_market_ai as m
from backend.providers.naver_news import search_news
MOVE = re.compile("마감|하락|상승|급락|급등|혼조|출렁|약세|강세|반등|보합|폭락|폭등|랠리|쇼크|충격|내려|올라|떨어|뛰|밀려|꺾|사상", re.I)
SKIP_ALL = re.compile("야간\\s?거래|23시간|서학개미|무료\\s?(?:세미나|강의)|광고", re.I)
clean = m._clean
for a in m.DEFAULT_ASSETS:
    seen, rows = set(), []
    for q in m.ASSETS[a]["naver_queries"]:
        try:
            res = search_news(q, display=50, raise_on_error=True) or []
        except Exception as exc:
            print("SEARCH_ERROR %s %s %s" % (a, q, type(exc).__name__)); continue
        for r in res:
            url = str(r.get("originallink") or r.get("link") or "")
            title = clean(r.get("title"))
            if url in seen or not title:
                continue
            seen.add(url); rows.append(title)
    count, dropped = collections.Counter(), collections.defaultdict(list)
    for t in rows:
        if not m.ASSETS[a]["naver_words"].search(t):
            count["no_asset_word"] += 1
        elif SKIP_ALL.search(t):
            count["skip_words"] += 1; dropped["skip_words"].append(t)
        elif not MOVE.search(t):
            count["no_move_word"] += 1; dropped["no_move_word"].append(t)
        else:
            count["pass"] += 1
    print("#### %s searched=%d %s" % (a, len(rows), dict(count)))
    for rule in ("skip_words", "no_move_word"):
        for t in dropped[rule][:12]:
            print("  DROPPED_BY_%s | %s" % (rule, t[:80]))
