"""Read-only: which articles the stock AI would pick for BE (no Groq call)."""
import subprocess
CODE = r'''
import datetime as dt
from backend import us_news_ai_daily as m
from backend.services.news_feed import fetch_stock_news
stock = {"symbol": "BE", "name": "블룸 에너지"}
for label, now in (("run_0030KST", dt.datetime(2026, 12, 4, 16, 0, tzinfo=dt.timezone.utc)), ("now", dt.datetime.now(dt.timezone.utc))):
    raw = fetch_stock_news(stock["name"], market="미국", limit=50, raise_on_error=True) or []
    print("==", label, "since", m.previous_close(now).isoformat(), "fetched", len(raw), "terms", sorted(m.title_terms(stock)))
    for a in m.select_articles(stock, raw, now=now):
        print("  PICK", a["_published"].astimezone(m.KST).strftime("%m-%d %H:%M"), a["title"][:90])
    for a in raw:
        t = str(a.get("title") or "")
        if "젠슨" in t or "황" in t or "엔비디아" in t:
            print("  JENSEN", a.get("published_at") or a.get("pubDate"), t[:90])
'''
r = subprocess.run(["/opt/gaemigtp-news/venv/bin/python", "-c", CODE], cwd="/opt/gaemigtp-news/app", capture_output=True, text=True, timeout=120)
print(r.stdout[-6000:]); print(r.stderr[-1500:])
