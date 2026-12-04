"""Read-only: hash and mtime of deployed news filter files."""
import hashlib, os, time
for p in ("backend/services/news_feed.py", "backend/us_news_ai_daily.py"):
    f = os.path.join("/opt/gaemigtp-news/app", p)
    print(p, hashlib.sha256(open(f, "rb").read()).hexdigest(), time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(os.path.getmtime(f))))
