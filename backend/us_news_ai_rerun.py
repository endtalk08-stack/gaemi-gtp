"""One-off rerun (owner 2026-12-05): drop the SNDK and MSFT analyses from the site list,
then analyse 10 stocks of the current TOP50 starting at TSLA and publish them
(same path and saved prompt as the daily analysis)."""
import datetime as dt
import sys

from backend import us_news_ai_daily as job

DROP = {"SNDK", "MSFT"}
START = "TSLA"
COUNT = 10


def main():
    data = job.read_r2_json("news/ai/us/TOP20.json")
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise RuntimeError("list_unavailable")
    kept = [i for i in items if not (isinstance(i, dict) and i.get("symbol") in DROP)]
    job.upload_json(dict(data, items=kept), "news/ai/us/TOP20.json")
    print("[rerun] removed=%d left=%d" % (len(items) - len(kept), len(kept)), flush=True)
    stocks = job.read_top20()
    symbols = [s["symbol"] for s in stocks]
    print("[rerun] top=" + ",".join(symbols), flush=True)
    if START not in symbols:
        raise RuntimeError("start_symbol_missing")
    chosen = [s for s in stocks[symbols.index(START):] if s["symbol"] not in DROP][:COUNT]
    print("[rerun] run=" + ",".join(s["symbol"] for s in chosen), flush=True)
    job.run(top20=lambda: chosen, force=True, previous=lambda: kept,
            clock=lambda: dt.datetime.now(dt.timezone.utc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
