"""Export explicitly licensed, reviewed private Alpaca news into a separate R2 feed.

No public export without both the explicit deployment setting and operator-reviewed
article status. This module never mutates the private database or existing news.
"""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import sqlite3

DB = Path("/var/lib/gaemigtp-news/alpaca-private/pilot.sqlite3")
KEY = "news/stocks/us/ALPACAOWN.json"
CATEGORIES = {"계약", "제품", "재무", "인수합병", "법률", "수급", "움직임", "일정"}

def build_feed(db_path=DB, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    with sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True) as db:
        rows = db.execute(
            "SELECT id, created, ticker, input, result FROM news "
            "WHERE status='publication_reviewed' AND created>=? AND created<=? "
            "ORDER BY created DESC LIMIT 200",
            (now.timestamp()-86400, now.timestamp()+300),
        ).fetchall()
    items = []
    for ident, created, ticker, inp, out in rows:
        try:
            raw, result = json.loads(inp), json.loads(out)
            title, summary, keyword = (str(result.get(k) or "").strip() for k in ("title", "summary", "keyword"))
            category = result.get("category")
            if result.get("publish") is not True or not all((title, summary, keyword)) or category not in CATEGORIES:
                continue
            tickers = raw.get("tickers") or [ticker]
            tickers = list(dict.fromkeys(s for s in tickers if isinstance(s,str) and s))[:5]
            if not tickers:
                continue
            items.append({"id": hashlib.sha256(("alpaca:"+str(ident)).encode()).hexdigest()[:16],
                          "source": "개미지티피", "category": category, "title": title,
                          "summary": summary, "keyword": keyword[:60], "issues": [keyword[:40]],
                          "tickers": tickers, "url": "", "markets": [],
                          "published_at": dt.datetime.fromtimestamp(created, dt.timezone.utc).isoformat()})
        except (ValueError, TypeError, AttributeError):
            continue
    return {"ok": True, "publication_authorized": True, "generated_at": now.isoformat(), "items": items}

def main():
    if os.environ.get("ALPACA_PUBLIC_NEWS_ENABLED") != "true":
        print("ALPACA_EXPORT_DISABLED", flush=True)
        return 0
    from backend.us_macro_news import upload_json
    feed = build_feed()
    upload_json(feed, KEY)
    print("ALPACA_EXPORT_COUNT="+str(len(feed["items"])), flush=True)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
