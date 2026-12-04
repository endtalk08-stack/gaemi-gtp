"""Read-only: which news sources the deployed stock AI uses, and today's run summary."""
import os, re, subprocess
root = "/opt/gaemigtp-news/app"
for rel in ["backend/services/news_feed.py", "backend/us_news_ai_daily.py"]:
    p = os.path.join(root, rel)
    src = open(p, encoding="utf-8").read()
    print("==", rel, "mtime", subprocess.run(["stat", "-c", "%y", p], capture_output=True, text=True).stdout.strip())
    for i, line in enumerate(src.splitlines(), 1):
        if re.search(r"tradingview|TradingView|tv_news|naver|NAVER|fetch_stock_news|official_company|sec_filings", line):
            print(i, line.strip()[:160])
print("== units")
print(subprocess.run(["systemctl", "cat", "gaemigtp-us-news-ai.service"], capture_output=True, text=True).stdout[-1500:])
print(subprocess.run(["systemctl", "list-timers", "--all", "--no-pager"], capture_output=True, text=True).stdout[-1500:])
