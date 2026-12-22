"""Owner-approved December 23 test articles only, one every five minutes, no AI."""
from __future__ import annotations
import datetime as dt
import time
from backend.us_popular_close import KST, PUBLIC_KEY, project, publish, optional, storage_environment, stamp
from backend.us_news_shared import read_r2_json

DAY="2026-12-22"
PREFIX="us-popular-close-"+DAY+"-"
REPORTS=(
    ("private/broadcast-popular/us-why-top10-20261223-0705-test.json",("SOXL","NVDA","SKHY","MU","ANT","TSLA","IONQ","TQQQ")),
    ("private/broadcast-popular/us-why-etf-supplement-20261223-0722-test.json",("SOXS",)),
    ("private/broadcast-popular/us-why-spy-rating-20261223-test.json",("SPY",)),
)
def main():
    storage_environment()
    if dt.datetime.now(KST).date()!=dt.date(2026,12,23):
        return
    rows=[]
    for key,tickers in REPORTS:
        report=read_r2_json(key)
        if not report.get("completed"):raise ValueError("incomplete_approved_test")
        by={r["ticker"]:r for r in report["rows"] if r.get("status")=="raw_response" and r.get("reply",{}).get("kind")=="news"}
        for ticker in tickers:
            row=dict(by[ticker])
            if row.get("etf"):row["name"]=ticker
            if not project(row,DAY,dt.datetime.now(KST)):raise ValueError("cannot_project_approved_"+ticker)
            rows.append(row)
    if len(rows)!=10:raise ValueError("unexpected_count")
    for row in rows:
        while True:
            now=dt.datetime.now(KST)
            if now.date()!=dt.date(2026,12,23) or now.hour>=10:raise RuntimeError("outside_approved_publication_window")
            book=optional(PUBLIC_KEY) or {}
            if book.get("ok") is not True or book.get("publication_enabled") is not True:raise RuntimeError("public_feed_unavailable")
            today=[r for r in book.get("items",[]) if str(r.get("id","")).startswith(PREFIX)]
            if any(r.get("id")==PREFIX+row["ticker"] for r in today):
                print("US_CLOSE_BACKFILL_ALREADY="+row["ticker"],flush=True);break
            latest=max((stamp(r.get("published_at")) for r in today if stamp(r.get("published_at"))),default=None)
            delay=(latest+dt.timedelta(minutes=5)-now).total_seconds() if latest else 0
            if delay>0:time.sleep(min(delay,60));continue
            if not publish(row,DAY,now):raise RuntimeError("publish_failed")
            print("US_CLOSE_BACKFILL_PUBLISHED="+row["ticker"]+" "+now.isoformat(),flush=True)
            break
    print("US_CLOSE_BACKFILL_COMPLETE=10",flush=True)
if __name__=="__main__":main()
