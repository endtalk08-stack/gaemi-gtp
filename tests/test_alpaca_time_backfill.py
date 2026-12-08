import datetime as dt
import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from ops.backfill_alpaca_analysis_times import RECOVERY, recover


class AlpacaTimeBackfillTests(unittest.TestCase):
    def make_db(self, existing=False):
        temp = tempfile.TemporaryDirectory()
        db = Path(temp.name) / "pilot.sqlite3"
        with sqlite3.connect(db) as conn:
            conn.execute("CREATE TABLE news(id TEXT, ticker TEXT, status TEXT, analyzed_at REAL, result TEXT)")
            for feed_id, (ticker, category, timestamp) in RECOVERY.items():
                ident = "id-" + feed_id
                conn.execute(
                    "INSERT INTO news VALUES(?,?,?,?,?)",
                    (ident, ticker, "private_ready",
                     dt.datetime.fromisoformat(timestamp).timestamp() if existing else None,
                     json.dumps({"category": category})),
                )
        return temp, db

    def test_dry_run_does_not_write(self):
        temp, db = self.make_db()
        self.addCleanup(temp.cleanup)
        result = recover(db, apply=False)
        self.assertEqual(result["to_restore"], len(RECOVERY))
        with sqlite3.connect(db) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM news WHERE analyzed_at IS NOT NULL").fetchone()[0], 0)

    def test_apply_only_fills_missing_and_is_idempotent(self):
        temp, db = self.make_db()
        self.addCleanup(temp.cleanup)
        result = recover(db, apply=True)
        self.assertEqual(result["to_restore"], len(RECOVERY))
        again = recover(db, apply=True)
        self.assertEqual(again["to_restore"], 0)
        self.assertEqual(again["already_had_time"], len(RECOVERY))

    def test_existing_timestamps_are_preserved(self):
        temp, db = self.make_db(existing=True)
        self.addCleanup(temp.cleanup)
        result = recover(db, apply=True)
        self.assertEqual(result["to_restore"], 0)
        self.assertEqual(result["already_had_time"], len(RECOVERY))


if __name__ == "__main__":
    unittest.main()
