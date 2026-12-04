"""Read-only: BE articles the stock AI picked, with links and body start (no Groq call)."""
import subprocess
CODE = r'''
import datetime as dt
from backend import us_news_ai_daily as m
from backend.services.news_feed import fetch_stock_news
stock = {"symbol": "BE", "name": "블룸 에너지"}
now = dt.datetime(2026, 12, 4, 16, 0, tzinfo=dt.timezone.utc)
raw = fetch_stock_news(stock["name"], market="미국", limit=50, raise_on_error=True) or []
arts = m.attach_bodies(m.select_articles(stock, raw, now=now))
for a in arts:
    print("TITLE", a["title"])
    print("TIME ", a["_published"].astimezone(m.KST).strftime("%Y-%m-%d %H:%M KST"))
    print("URL  ", a.get("url") or a.get("link"))
    print("BODY ", str(a.get("body") or a.get("content") or "")[:700].replace("\n", " "))
    print("----")
'''
r = subprocess.run(["/opt/gaemigtp-news/venv/bin/python", "-c", CODE], cwd="/opt/gaemigtp-news/app", capture_output=True, text=True, timeout=120)
print(r.stdout[-8000:]); print(r.stderr[-1500:])
