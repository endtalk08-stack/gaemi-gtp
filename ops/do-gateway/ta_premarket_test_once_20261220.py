"""One test article (owner 2026-12-20: "듣게 하나만 뉴스에 써줘"): Apple's pre-market technical-signal
row, built with the deployed backend/us_ta_premarket_news.py and added to its own state file, so
us_econ_calendar publishes it on its next minute run. Two TradingView GETs. Key never printed."""
import datetime as dt
import sys
sys.path.insert(0, "/opt/gaemigtp-news/app")
import backend.us_ta_premarket_news as job

now = dt.datetime.now(dt.timezone.utc)
day = now.astimezone(job.NEW_YORK).date()
tv = job.TradingView()
stock = {"rank": 1, "symbol": "AAPL", "name": "애플", "exchange": "ND"}
quote = tv.quote("AAPL")
full = str(quote.get("pro_name") or "NASDAQ:AAPL")
row = job.build_row(stock, "애플", tv.indicators(full), quote, day, now)
row["id"] = job.hashlib.sha1(("tapremarket:test:%s" % now.isoformat()).encode()).hexdigest()[:16]
with open(str(job.STATE_PATH) + ".lock", "a") as lock:
    job.fcntl.flock(lock, job.fcntl.LOCK_EX)
    state = job.read_state()
    state["rows"] = [r for r in state.get("rows") or [] if isinstance(r, dict)] + [row]
    job.write_state(state)
print("ROW", row["id"], row["category"], row["published_at"])
print("TEXT", row["title"])
print("OUT tv_calls", tv.calls)
