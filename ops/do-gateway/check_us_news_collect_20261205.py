"""Read-only check: next timer run, and one-stock collection without uploading."""
import subprocess, sys
sys.path.insert(0, "/opt/gaemigtp-news/app")
print(subprocess.run(["systemctl", "list-timers", "--no-pager", "gaemigtp-us-news-ai.timer"],
                     capture_output=True, text=True).stdout)
from backend import us_news_ai_daily as job
stocks = job.read_top20()
print("stocks", len(stocks), [s["symbol"] for s in stocks[:3]], stocks[-1]["symbol"] if stocks else None)
stored = job.read_stored_news("NVDA")
print("stored_now", len(stored))
seen = []
n = job.collect_stock(stocks[0], upload=lambda p, k: seen.append((k, p["count"])))
print("would_upload", seen, "kept", n)
