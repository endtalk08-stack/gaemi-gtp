"""One-time, idempotent recovery of Alpaca analysis timestamps from worker journal records."""
import datetime as dt
import hashlib
import json
import os
import sqlite3
from pathlib import Path

DB = Path("/var/lib/gaemigtp-news/alpaca-private/pilot.sqlite3")

# Each time below is the worker journal's PRIVATE_RESULT completion second.
# The batch membership was cross-checked against the matching SQLite usage.at
# reservation record (about one second before the PRIVATE_RESULT log).
RECOVERY = {
    "97bbfb590e05fe27": ("CAT", "움직임", "2026-12-08T20:47:03+00:00"),
    "93009a11d400f57f": ("SPCX", "재무", "2026-12-08T20:47:03+00:00"),
    "0ed256e429ecd540": ("ZS", "제품", "2026-12-08T20:47:03+00:00"),
    "6e60aa8f9db4c275": ("SCHW", "제품", "2026-12-08T20:48:05+00:00"),
    "18aa896b6928ca66": ("JPM", "법률", "2026-12-08T20:48:05+00:00"),
    "f4bf836608bd6150": ("DELL", "제품", "2026-12-08T20:48:05+00:00"),
    "3e2eae5ac81f9b47": ("DELL", "제품", "2026-12-08T20:49:07+00:00"),
    "de4fb683b1e3c32a": ("UBER", "재무", "2026-12-08T20:49:07+00:00"),
    "6158f91917489ca9": ("UBER", "계약", "2026-12-08T20:49:07+00:00"),
    "8eb9f22f08045ee3": ("NVDA", "법률", "2026-12-08T20:50:09+00:00"),
    "765b194e825b03c1": ("ANT", "제품", "2026-12-08T20:50:09+00:00"),
    "1c3d3e188d4a93b8": ("ANT", "계약", "2026-12-08T20:50:09+00:00"),
    "35e93a766b39bfa2": ("CHTR", "인수합병", "2026-12-08T20:51:11+00:00"),
    "500114267618006a": ("SMCI", "법률", "2026-12-08T20:51:11+00:00"),
    "85a7555e3ee13078": ("GDDY", "제품", "2026-12-08T20:51:11+00:00"),
    "7bae8aaf82ecf208": ("CMCSA", "제품", "2026-12-08T20:52:12+00:00"),
    "54c0fa56c4d67fdf": ("CRWV", "재무", "2026-12-08T20:52:12+00:00"),
    "0b4c16509eb7e34b": ("COGT", "법률", "2026-12-08T20:52:12+00:00"),
    "cf2160dee551dad5": ("MA", "제품", "2026-12-08T20:53:14+00:00"),
    "fd992f02a78fb6ec": ("SCHW", "제품", "2026-12-08T20:53:14+00:00"),
    "89c093c0ef574daa": ("AAPL", "제품", "2026-12-08T20:53:14+00:00"),
    "49eb551fedef9d7b": ("V", "계약", "2026-12-08T20:54:15+00:00"),
    "c2308f85bfc8ca0d": ("APP", "법률", "2026-12-08T20:54:15+00:00"),
}


def recover(db_path=DB, apply=False):
    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute(
            "SELECT id,ticker,status,analyzed_at,result FROM news WHERE status='private_ready'"
        ).fetchall()
        by_feed_id = {}
        for ident, ticker, status, analyzed_at, result in rows:
            feed_id = hashlib.sha256(("alpaca:" + str(ident)).encode()).hexdigest()[:16]
            try:
                category = (json.loads(result or "{}") or {}).get("category", "")
            except (ValueError, TypeError):
                category = ""
            by_feed_id[feed_id] = (ident, ticker, status, analyzed_at, category)

        plan = []
        already = 0
        for feed_id, (ticker, category, timestamp) in RECOVERY.items():
            row = by_feed_id.get(feed_id)
            if row is None:
                raise RuntimeError("feed_id_missing:" + feed_id)
            ident, actual_ticker, status, analyzed_at, actual_category = row
            if actual_ticker != ticker or status != "private_ready" or actual_category != category:
                raise RuntimeError("record_mismatch:" + feed_id)
            if analyzed_at is not None:
                already += 1
                continue
            epoch = dt.datetime.fromisoformat(timestamp).timestamp()
            plan.append((epoch, ident, feed_id))

        if apply:
            conn.execute("BEGIN IMMEDIATE")
            for epoch, ident, _ in plan:
                conn.execute(
                    "UPDATE news SET analyzed_at=? WHERE id=? AND analyzed_at IS NULL",
                    (epoch, ident),
                )
            conn.commit()

        return {"matched": len(RECOVERY), "to_restore": len(plan), "already_had_time": already,
                "applied": bool(apply), "feed_ids": [x[2] for x in plan]}
    finally:
        conn.close()


def main():
    # The existing Alpaca private worker owns publication and exports the feed
    # on its normal 15-second processor cycle with its full service environment.
    # This one-time gateway job only repairs the private DB; it does not start,
    # restart, or reconfigure the worker and does not invoke a second exporter.
    result = recover(apply=True)
    print("ALPACA_TIME_BACKFILL=" + json.dumps(result, ensure_ascii=False), flush=True)
    print("ALPACA_TIME_BACKFILL_EXPORT=delegated_to_existing_worker_cycle", flush=True)


if __name__ == "__main__":
    main()
