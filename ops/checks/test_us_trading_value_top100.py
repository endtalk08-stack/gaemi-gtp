import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from backend.providers import kiwoom_us_rankings as rankings
from backend import kiwoom_us_value_collector as collector


def records(start=1, end=100):
    return [{"rank": str(n), "stk_cd": "T"+str(n), "stk_nm": "Company "+str(n),
             "stex_tp": "ND", "cur_prc": "100", "trde_prica": str(200-n)}
            for n in range(start, end+1)]


class RankingOnlyTests(unittest.TestCase):
    def test_existing_top20_observation_is_single_request_and_preserves_rows(self):
        for first, cont, expected in [(records(), "N", "yes"), (records(1,20), "Y", "no")]:
            with self.subTest(complete=expected), patch.object(rankings, "_fetch_rank_page", return_value=(first, cont, "not-logged")) as fetch, patch("builtins.print") as log:
                rows = rankings.fetch_us_trading_value_top(token="test")
                self.assertEqual(len(rows), 20)
                self.assertEqual(rows, rankings._top20_from_records(first))
                fetch.assert_called_once_with("test")
                message = log.call_args.args[0]
                self.assertIn("TOP100_COMPLETE=" + expected, message)
                self.assertNotIn("not-logged", message)
                self.assertNotIn("Company", message)

    def test_observation_failure_never_breaks_existing_top20(self):
        with patch.object(rankings, "_fetch_rank_page", return_value=(records(1,20), "N", "")), patch.object(rankings, "_strict_top100", side_effect=RuntimeError("diagnostic")):
            self.assertEqual(len(rankings.fetch_us_trading_value_top(token="test")), 20)

    def test_single_response_and_no_price_fields_in_top100(self):
        with patch.object(rankings, "_fetch_rank_page", return_value=(records(), "", "")) as fetch:
            top20, top100 = rankings.fetch_us_trading_value_snapshot(token="test")
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(len(top20), 20)
        self.assertEqual(len(top100), 100)
        self.assertEqual([r["symbol"] for r in top20], [r["symbol"] for r in top100[:20]])
        self.assertEqual(set(top100[0]), {"rank", "symbol", "name", "exchange"})
        self.assertEqual(top20[0]["price"], 100)

    def test_continuation_uses_same_token_and_keeps_order(self):
        with patch.object(rankings, "_fetch_rank_page", side_effect=[
            (records(1,50), "Y", "next"), (records(51,100), "N", "")
        ]) as fetch, patch("time.sleep"):
            top20, top100 = rankings.fetch_us_trading_value_snapshot(token="test")
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(fetch.call_args.args, ("test",))
        self.assertEqual(fetch.call_args.kwargs["next_key"], "next")
        self.assertEqual(fetch.call_args.kwargs["timeout"], (1.5, 2.5))
        self.assertEqual([r["rank"] for r in top100], list(range(1,101)))

    def test_five_twenty_row_pages_produce_exactly_one_hundred(self):
        pages = [(records(start, start+19), "Y" if start < 81 else "N",
                  "page"+str(start+20) if start < 81 else "")
                 for start in range(1,101,20)]
        with patch.object(rankings, "_fetch_rank_page", side_effect=pages) as fetch, patch("time.sleep"):
            top20, top100 = rankings.fetch_us_trading_value_snapshot(token="test")
        self.assertEqual(fetch.call_count, 5)
        self.assertEqual([call.kwargs.get("next_key") for call in fetch.call_args_list],
                         [None, "page21", "page41", "page61", "page81"])
        self.assertTrue(all(call.args == ("test",) for call in fetch.call_args_list))
        self.assertTrue(all(call.kwargs["timeout"] == (1.5, 2.5) for call in fetch.call_args_list[1:]))
        self.assertEqual([r["rank"] for r in top100], list(range(1,101)))
        self.assertEqual([r["symbol"] for r in top20], [r["symbol"] for r in top100[:20]])

    def test_collector_commits_top20_before_optional_continuations(self):
        rows = rankings._top20_from_records(records(1,20))
        state = object()
        order = []
        def save20(*args):
            order.append("top20")
        def complete(*args):
            order.append("continuation")
            raise RuntimeError("optional failure")
        with patch("sys.argv", ["collector"]), patch.object(Path, "is_file", return_value=False), patch.object(collector, "fetch_us_trading_value_first", return_value=(rows, state)), patch.object(collector, "_write_local_news_top20", side_effect=save20), patch.object(collector, "complete_us_trading_value_top100", side_effect=complete), patch.object(collector, "_write_local_news_top100") as save100:
            self.assertEqual(collector.main(), 0)
        self.assertEqual(order, ["top20", "continuation"])
        save100.assert_not_called()

    def test_incomplete_or_failed_continuation_preserves_top20(self):
        for pages in [
            [(records(1,20), "N", "")],
            [(records(1,50), "Y", "next"), rankings.KiwoomReadOnlyError("test")],
            [(records(1,50), "Y", "next"), (records(50,100), "N", "")],
        ]:
            with self.subTest(pages=len(pages)), patch.object(rankings, "_fetch_rank_page", side_effect=pages), patch("time.sleep"):
                top20, top100 = rankings.fetch_us_trading_value_snapshot(token="test")
                self.assertEqual(len(top20), 20)
                self.assertIsNone(top100)

    def test_atomic_list_file_and_incomplete_snapshot_preserves_previous(self):
        rows = rankings._strict_top100(records())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "top100.json"
            legacy = Path(folder) / "top20.json"
            legacy.write_text("existing TOP20")
            now = dt.datetime.now(dt.timezone.utc)
            collector._write_local_news_top100(rows, now, target_path=path)
            saved = path.read_bytes()
            data = json.loads(saved)
            self.assertEqual(len(data["items"]), 100)
            self.assertEqual(set(data["items"][0]), {"rank","symbol","name","exchange"})
            with self.assertRaises(ValueError):
                collector._write_local_news_top100(rows[:20], now, target_path=path)
            self.assertEqual(path.read_bytes(), saved)
            self.assertEqual(legacy.read_text(), "existing TOP20")


if __name__ == "__main__":
    unittest.main()
