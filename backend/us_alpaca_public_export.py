"""Export operator-enabled AI-written news to a separate R2 feed. Provider licensing is not asserted by this setting."""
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
            "WHERE status='private_ready' AND created>=? AND created<=? "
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
    return {"ok": True, "publication_enabled": True, "generated_at": now.isoformat(), "items": items}

_last_signature = None

def publish_if_changed(db_path=DB, uploader=None):
    global _last_signature
    if os.environ.get("ALPACA_PUBLIC_NEWS_ENABLED") != "true":
        return False
    feed = build_feed(db_path)
    signature = hashlib.sha256(json.dumps(feed["items"], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    if signature == _last_signature:
        return False
    if uploader is None:
        from backend.us_macro_news import upload_json as uploader
    uploader(feed, KEY)
    _last_signature = signature
    print("ALPACA_EXPORT_COUNT="+str(len(feed["items"])), flush=True)
    return True

def main():
    if os.environ.get("ALPACA_PUBLIC_NEWS_ENABLED") != "true":
        print("ALPACA_EXPORT_DISABLED", flush=True)
        return 0
    publish_if_changed()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
