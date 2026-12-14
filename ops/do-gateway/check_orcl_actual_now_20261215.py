"""Read-only: ask TradingView once for ORCL earnings now (1 request) and show saved state. No writes."""
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, "/opt/gaemigtp-news/app")
import os
for env in ("/var/lib/gaemigtp-news/tradingview.env", "/etc/gaemigtp/news-worker.env"):
    try:
        lines = Path(env).read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        print("ENV_UNREADABLE=%s %s" % (env, type(exc).__name__), flush=True)
        lines = []
    if True:
        for line in lines:
            if line.startswith("TRADINGVIEW_API_KEY=") and not os.environ.get("TRADINGVIEW_API_KEY"):
                os.environ["TRADINGVIEW_API_KEY"] = line.split("=", 1)[1].strip().strip('"')
from backend import us_econ_calendar as c

state = json.loads(Path("/var/lib/gaemigtp-news/us-econ-calendar-state.json").read_text(encoding="utf-8"))
print("EARNINGS_FETCHED_AT=%s" % state.get("earnings_fetched_at"), flush=True)
for item in state.get("earnings") or []:
    if item.get("ticker") == "ORCL":
        print("STATE_ORCL=" + json.dumps(item, ensure_ascii=False), flush=True)
now = dt.datetime.now(dt.timezone.utc)
try:
    rows = c.fetch_earnings(now, symbols=["NYSE:ORCL"])
    for row in rows:
        print("TV_ROW=" + json.dumps({k: row.get(k) for k in row if "earning" in k.lower() or "revenue" in k.lower()
                                      or k in ("symbol", "time", "earnings_release_date", "earnings_release_next_date")},
                                     ensure_ascii=False)[:1500], flush=True)
    print("TV_ROWS=%d" % len(rows), flush=True)
except Exception as exc:
    print("TV_ERROR=%s" % (str(exc) or type(exc).__name__), flush=True)
print("KEY_PRESENT=%s" % bool(os.environ.get("TRADINGVIEW_API_KEY")), flush=True)
print("PRODUCTION_WRITE=NONE", flush=True)
