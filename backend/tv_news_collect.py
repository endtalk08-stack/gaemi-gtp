"""Collect every TradingView news headline (no filtering) for review.

Every hour (called from the econ-calendar job, which runs every 5 minutes) read the news
list of each TradingView category in Korean and English: 8 categories x 2 languages = 16
requests. Headlines are merged by article id (the same Reuters story comes in both languages)
and kept for 7 days in /var/lib/gaemigtp-news/tv-news-raw.json. Nothing is filtered; the news
widget feed (titles, translated when English only) is built by backend/tv_news_feed.py.

Row: {id, provider, title_ko, title_en, published, symbols, categories, urgency, first_seen}
"""
from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.tradingviewapi.com/api/news/"
CATEGORIES = ("stock", "etf", "crypto", "economic", "bond", "futures", "forex", "index")
LANGS = ("ko", "en")
US_ONLY = {"stock"}                         # every other category: all countries
EVERY = dt.timedelta(minutes=60)
KEEP = dt.timedelta(days=7)
STATE_PATH = Path("/var/lib/gaemigtp-news/tv-news-raw.json")
KEY_PATH = Path("/var/lib/gaemigtp-news/tradingview.env")


def api_key():
    # The key file is the one the owner re-issues; it wins over an older value in the environment.
    if KEY_PATH.exists():
        for line in KEY_PATH.read_text().splitlines():
            if line.strip().startswith("TRADINGVIEW_API_KEY="):
                return line.split("=", 1)[1].strip()
    return os.environ.get("TRADINGVIEW_API_KEY", "").strip()


def fetch(category, lang, *, key=None, opener=urllib.request.urlopen):
    key = key or api_key()
    if not key:
        raise RuntimeError("tradingview_key_missing")
    params = {"lang": lang}
    if category in US_ONLY:
        params["market_country"] = "US"      # stock news: US companies only (no ASX / NSE small caps)
    url = API + category + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + key, "User-Agent": "gaemiGTP-news/1.0"})
    with opener(request, timeout=30) as response:
        data = json.load(response)
    items = (data.get("data") or {}).get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise RuntimeError("tradingview_bad_response")
    return items


def read_state(path=STATE_PATH):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_state(state, path=STATE_PATH):
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tv-news-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(state, handle, ensure_ascii=False)
    os.replace(tmp, path)


def merge(rows, items, category, lang, now):
    """Add one category list to rows (dict by id). Returns how many ids were new."""
    new = 0
    for item in items:
        nid = str(item.get("id") or "")
        title = " ".join(str(item.get("title") or "").split())
        published = item.get("published")
        if not nid or not title or not isinstance(published, (int, float)):
            continue
        row = rows.get(nid)
        if row is None:
            new += 1
            row = rows[nid] = {"id": nid, "provider": (item.get("provider") or {}).get("name") or "",
                               "title_ko": "", "title_en": "", "categories": [], "symbols": [],
                               "published": dt.datetime.fromtimestamp(published, dt.timezone.utc).isoformat(),
                               "urgency": item.get("urgency"), "first_seen": now.isoformat(),
                               "story_path": str(item.get("storyPath") or "")[:300]}
        row["title_" + lang] = row["title_" + lang] or title
        if not row.get("story_path") and item.get("storyPath"):
            row["story_path"] = str(item["storyPath"])[:300]
        if category not in row["categories"]:
            row["categories"].append(category)
        for s in item.get("relatedSymbols") or []:
            symbol = s.get("symbol") if isinstance(s, dict) else None
            if symbol and symbol not in row["symbols"]:
                row["symbols"].append(symbol)
    return new


def run(now=None, *, fetcher=fetch, state_path=STATE_PATH, force=False, publisher=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    state = read_state(state_path)
    last = state.get("fetched_at")
    if not force and last and now - dt.datetime.fromisoformat(last) < EVERY:
        return {"status": "not_due"}
    rows = {r["id"]: r for r in state.get("items", []) if isinstance(r, dict) and r.get("id")}
    day = now.date().isoformat()
    if state.get("requests_day") != day:
        state["requests_day"], state["requests"] = day, 0
    new, errors = 0, []
    for category in CATEGORIES:
        for lang in LANGS:
            state["requests"] += 1
            try:
                new += merge(rows, fetcher(category, lang), category, lang, now)
            except Exception as exc:
                errors.append("%s/%s:%s" % (category, lang, str(exc) or type(exc).__name__))
    cutoff = now - KEEP
    kept = [r for r in rows.values() if dt.datetime.fromisoformat(r["published"]) >= cutoff]
    kept.sort(key=lambda r: r["published"], reverse=True)
    state.update(items=kept, fetched_at=now.isoformat())
    # News widget: Korean / translated titles with labels (backend/tv_news_feed.py).
    try:
        if publisher is None:
            from backend.tv_news_feed import publish as publisher
        publisher(kept, state, now)
    except Exception as exc:
        print("[tv-news-collect] publish_error=%s" % (str(exc) or type(exc).__name__), flush=True)
    write_state(state, state_path)
    print("[tv-news-collect] new=%d total=%d requests_today=%d errors=%s" % (
        new, len(kept), state["requests"], ",".join(errors) or "-"), flush=True)
    return {"status": "collected", "new": new, "total": len(kept), "errors": errors}
