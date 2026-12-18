"""Read-only: titles and keywords of today's option-flow news rows. No requests, no key values."""
import sys
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend import us_option_flow_news as job
for r in job.read_state().get("rows") or []:
    if (r.get("option") or {}).get("trade_date") == "2026-12-18":
        print("ROW", r["published_at"][11:16], r["tickers"][0], "|", r["title"], "|", r["keyword"], "|", r["issues"])
