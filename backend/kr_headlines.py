"""Korean top stories for the 헤드라인 caption widget (Google News RSS, all sections).

Every 10 minutes (gaemigtp-kr-headlines.timer): read the feed, keep up to 30 titles with their
source and link, and write R2 news/stocks/us/HEADLINES.json. Google refuses the same feed when it
is fetched from Cloudflare, so the DigitalOcean server reads it and the site only reads R2.
Nothing is translated or rewritten. If the feed fails, the last good list stays in R2.
"""
from __future__ import annotations

import datetime as dt
import html
import re
import sys
import urllib.request
from email.utils import parsedate_to_datetime
from pathlib import Path

FEED = "https://news.google.com/rss?hl=ko&gl=KR&ceid=KR:ko"
OBJECT_KEY = "news/stocks/us/HEADLINES.json"
MAX = 30


def text(value):
    value = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", value or "", flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value))).strip()


def tag(block, name):
    m = re.search(r"<%s[^>]*>(.*?)</%s>" % (name, name), block, re.S)
    return text(m.group(1)) if m else ""


def parse(xml):
    items = []
    for block in re.findall(r"<item>(.*?)</item>", xml, re.S):
        source = tag(block, "source")[:40]
        title = tag(block, "title")
        # Google ends the title with " - 언론사"; the source is shown separately.
        if source and title.endswith(" - " + source):
            title = title[: -(len(source) + 3)].strip()
        url = tag(block, "link")
        if not title or not url.startswith("https://"):
            continue
        try:
            published = parsedate_to_datetime(tag(block, "pubDate")).astimezone(dt.timezone.utc).isoformat()
        except (TypeError, ValueError):
            published = None
        items.append({"title": title[:160], "source": source, "url": url[:600], "published_at": published})
        if len(items) >= MAX:
            break
    return items


def fetch(url=FEED, opener=urllib.request.urlopen):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; gaemiGTP-news/1.0)"})
    with opener(request, timeout=20) as response:
        return response.read().decode("utf-8", "replace")


def run(now=None, *, fetcher=fetch, upload=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    if upload is None:
        from backend.us_macro_news import upload_json as upload
    try:
        items = parse(fetcher())
    except Exception as exc:
        print("[kr-headlines] fetch_error=%s" % (str(exc) or type(exc).__name__), flush=True)
        return {"status": "fetch_failed"}
    if not items:
        print("[kr-headlines] empty_feed", flush=True)
        return {"status": "empty"}
    upload({"ok": True, "generated_at": now.isoformat(), "items": items}, OBJECT_KEY)
    print("[kr-headlines] published=%d" % len(items), flush=True)
    return {"status": "published", "items": len(items)}


def main():
    app_root = str(Path(__file__).resolve().parents[1])
    if app_root not in sys.path:
        sys.path.insert(0, app_root)
    try:
        run()
    except Exception as exc:
        print("[kr-headlines] failed=" + type(exc).__name__, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
