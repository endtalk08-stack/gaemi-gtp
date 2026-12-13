"""Read-only verification of approved news retention; no AI or writes."""
import datetime as dt
import json
import os
from pathlib import Path
import sqlite3
import sys
import time
import urllib.error
sys.path.insert(0, "/opt/gaemigtp-news/app")
for line in Path("/var/lib/gaemigtp-news/r2.env").read_text().splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        key, value = line.removeprefix("export ").split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))
from backend.us_macro_news import RETENTION_KEYS, within_news_retention
from backend.us_news_ai_daily import read_r2_json
def check():
    now = dt.datetime.now(dt.timezone.utc)
    result = {}
    for key, field in RETENTION_KEYS.items():
        try:
            rows = read_r2_json(key)["items"]
            result[key] = {"total": len(rows), "expired": sum(not within_news_retention(row, now, field) for row in rows)}
        except urllib.error.HTTPError as exc:
            result[key] = {"missing": True} if exc.code == 404 else {"error": exc.code}
        except Exception as exc:
            result[key] = {"error": type(exc).__name__}
    for name, field in [("us-macro-news-state.json", "items"), ("us-econ-calendar-state.json", "news")]:
        try:
            rows = json.loads((Path("/var/lib/gaemigtp-news") / name).read_text()).get(field, [])
            result[name] = {"total": len(rows), "expired": sum(not within_news_retention(row, now) for row in rows)}
        except Exception as exc:
            result[name] = {"error": type(exc).__name__}
    try:
        with sqlite3.connect("file:/var/lib/gaemigtp-news/alpaca-private/pilot.sqlite3?mode=ro", uri=True, timeout=5) as db:
            total, expired = db.execute("SELECT count(*), coalesce(sum(created < ?),0) FROM news", (now.timestamp()-86400,)).fetchone()
        result["alpaca.sqlite3"] = {"total": total, "expired": expired}
    except Exception as exc:
        result["alpaca.sqlite3"] = {"error": type(exc).__name__}
    print("RETENTION_VERIFY=" + json.dumps(result, ensure_ascii=False), flush=True)
    return all(not v.get("error") and not v.get("expired") for v in result.values())
for attempt in range(14):
    if check():
        print("RETENTION_VERIFIED=1", flush=True)
        sys.exit(0)
    if attempt < 13:
        time.sleep(30)
sys.exit("RETENTION_NOT_YET_VERIFIED")
