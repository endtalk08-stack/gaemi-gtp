import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from backend import kiwoom_us_top20_api as api
from backend.providers import kiwoom_us_industries as industries

SOURCE = {"items": [{"key": "energy", "codes": ["E"]}, {"key": "finance", "codes": ["F"]}]}


def rows(*symbols):
    return {"items": [{"symbol": s, "exchange": "NY", "name": s, "trading_value": 100 - i}
                      for i, s in enumerate(symbols)]}


class DailyPicksTests(unittest.TestCase):
    def setUp(self):
        api._DAILY_PICKS.update(day=None, items={}, retry_at=0.0)
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "picks.json"

    def tearDown(self):
        api._DAILY_PICKS.update(day=None, items={}, retry_at=0.0)
        self.folder.cleanup()

    def pick(self, now, fetch):
        return api._get_daily_value_picks(SOURCE, now=now, fetch=fetch, path=self.path)

    def test_day_turns_at_nine_kst(self):
        self.assertEqual(api._daily_pick_day(datetime(2026, 12, 4, 23, 59, tzinfo=timezone.utc)), "2026-12-04")  # 08:59 KST 12/5
        self.assertEqual(api._daily_pick_day(datetime(2026, 12, 5, 0, 0, tzinfo=timezone.utc)), "2026-12-05")    # 09:00 KST

    def test_picked_once_a_day_and_kept_after_restart(self):
        calls = []
        fetch = lambda key: calls.append(key) or rows(key.upper() + "1", key.upper() + "2")
        morning = datetime(2026, 12, 5, 0, 30, tzinfo=timezone.utc)   # 09:30 KST
        first = self.pick(morning, fetch)
        self.assertEqual([r["symbol"] for r in first["energy"]], ["ENERGY1", "ENERGY2"])
        self.pick(datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc), fetch)   # same pick day
        self.assertEqual(len(calls), 2)
        api._DAILY_PICKS.update(day=None, items={})                         # restart
        again = self.pick(datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc), fetch)
        self.assertEqual(again, first)
        self.assertEqual(len(calls), 2)
        self.pick(datetime(2026, 12, 6, 0, 1, tzinfo=timezone.utc), fetch)   # next 09:00 KST
        self.assertEqual(len(calls), 4)

    def test_failed_sector_keeps_yesterday_and_total_failure_retries_later(self):
        self.pick(datetime(2026, 12, 5, 0, 30, tzinfo=timezone.utc), lambda key: rows(key + "_old"))
        def partial(key):
            if key == "finance":
                raise RuntimeError("kiwoom down")
            return rows("energy_new")
        picks = self.pick(datetime(2026, 12, 6, 0, 30, tzinfo=timezone.utc), partial)
        self.assertEqual(picks["energy"][0]["symbol"], "energy_new")
        self.assertEqual(picks["finance"][0]["symbol"], "finance_old")

        api._DAILY_PICKS.update(day=None, retry_at=0.0)
        def down(key):
            raise RuntimeError("kiwoom down")
        picks = self.pick(datetime(2026, 12, 7, 0, 30, tzinfo=timezone.utc), down)
        self.assertEqual(picks["finance"][0]["symbol"], "finance_old")
        self.assertGreater(api._DAILY_PICKS["retry_at"], 0)

    def test_heatmap_uses_picks_in_trading_value_order(self):
        source = {"items": [{"key": "energy", "codes": ["E"]}]}
        picks = {"energy": rows("XOM", "OXY", "CVX", "COP")["items"]}
        with patch.object(api, "_get_us_industry_map", return_value=source), \
             patch.object(api, "_get_daily_value_picks", return_value=picks), \
             patch.object(industries, "fetch_us_bitcoin_related_stocks", return_value=[]), \
             patch.object(api, "_get_us_industry_etf_quotes", return_value=[]), \
             patch.object(api, "_get_featured_stock_rows", return_value={}), \
             patch.object(api, "_us_close_get", return_value=None), \
             patch.object(api, "_validated_snapshot_change", return_value=(None, None)):
            result = api._get_us_industry_map_with_stocks("heatmap")
        energy = next(i for i in result["items"] if i["key"] == "energy")
        self.assertEqual([s["symbol"] for s in energy["stocks"]], ["XOM", "OXY", "CVX"])
        self.assertEqual(result["sort"], "trading_value")


if __name__ == "__main__":
    unittest.main()
