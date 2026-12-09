import datetime as dt
import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ops import backfill_alpaca_analysis_times as backfill


class AlpacaTimeBackfillTests(unittest.TestCase):
    def test_spacex_completion_time_is_in_recovery_map(self):
        self.assertEqual(
            backfill.RECOVERY["93009a11d400f57f"],
            ("SPCX", "재무", "2026-12-08T20:47:03+00:00"),
        )

    def test_journal_recovery_batch_is_complete(self):
        self.assertEqual(len(backfill.RECOVERY), 63)
        self.assertEqual(
            backfill.RECOVERY["f0a3fae384d579c4"],
            ("PEP", "제품", "2026-12-08T20:42:56+00:00"),
        )

    def make_db(self, existing=False):
        temp = tempfile.TemporaryDirectory()
        db = Path(temp.name) / "pilot.sqlite3"
        recovery = {}
        with sqlite3.connect(db) as conn:
            conn.execute("CREATE TABLE news(id TEXT, ticker TEXT, status TEXT, analyzed_at REAL, result TEXT)")
            for index, (ticker, category, timestamp) in enumerate(backfill.RECOVERY.values()):
                ident = "test-id-" + str(index)
                feed_id = hashlib.sha256(("alpaca:" + ident).encode()).hexdigest()[:16]
                recovery[feed_id] = (ticker, category, timestamp)
                conn.execute(
                    "INSERT INTO news VALUES(?,?,?,?,?)",
                    (ident, ticker, "private_ready",
                     dt.datetime.fromisoformat(timestamp).timestamp() if existing else None,
                     json.dumps({"category": category})),
                )
        return temp, db, recovery

    def test_dry_run_does_not_write(self):
        temp, db, recovery = self.make_db()
        self.addCleanup(temp.cleanup)
        with patch.object(backfill, "RECOVERY", recovery):
            result = backfill.recover(db, apply=False)
        self.assertEqual(result["to_restore"], len(recovery))
        with sqlite3.connect(db) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM news WHERE analyzed_at IS NOT NULL").fetchone()[0], 0)

    def test_apply_only_fills_missing_and_is_idempotent(self):
        temp, db, recovery = self.make_db()
        self.addCleanup(temp.cleanup)
        with patch.object(backfill, "RECOVERY", recovery):
            result = backfill.recover(db, apply=True)
            self.assertEqual(result["to_restore"], len(recovery))
            again = backfill.recover(db, apply=True)
        self.assertEqual(again["to_restore"], 0)
        self.assertEqual(again["already_had_time"], len(recovery))

    def test_existing_timestamps_are_preserved(self):
        temp, db, recovery = self.make_db(existing=True)
        self.addCleanup(temp.cleanup)
        with patch.object(backfill, "RECOVERY", recovery):
            result = backfill.recover(db, apply=True)
        self.assertEqual(result["to_restore"], 0)
        self.assertEqual(result["already_had_time"], len(recovery))


if __name__ == "__main__":
    unittest.main()
