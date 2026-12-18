import datetime as dt
import tempfile
import json
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from backend import us_quote_change as baseline
from backend import kiwoom_us_top20_api as api


class VerifiedQuoteChangeTests(unittest.TestCase):
    def setUp(self):
        baseline._CACHE.clear()
        baseline._OFFICIAL_CACHE.clear()
        baseline._REGULAR_CLOSE_CACHE.clear()

    def test_regular_close_hold_uses_dated_close_then_switches_off(self):
        from concurrent.futures import Future
        hold = dt.datetime(2026, 11, 23, 16, 5, tzinfo=ZoneInfo("America/New_York"))
        after = hold.replace(minute=30)
        completed = Future()
        completed.set_result((102.5, 2.5, "2026-11-20"))
        with patch.object(baseline, "_POOL") as pool:
            pool.submit.return_value = completed
            quote = baseline.official_close_quote("QQQ", "ND", now=hold)
        self.assertEqual(quote["price"], 102.5)
        self.assertEqual(quote["change_pct"], 2.5)
        self.assertEqual(quote["reference_close_date"], "2026-11-20")
        self.assertIsNone(baseline.official_close_quote("QQQ", "ND", now=after))

    def test_dated_close_cannot_use_a_different_day(self):
        from backend.providers import kiwoom_us_quotes
        with patch.object(kiwoom_us_quotes, "fetch_us_close", return_value={
                "session_date": "2026-11-20", "close": 102.5}), \
             patch.object(baseline, "_lookup") as lookup:
            self.assertIsNone(baseline._read_official_close("QQQ", "ND", dt.date(2026, 11, 23)))
            lookup.assert_not_called()

    def test_after_hours_end_and_overnight_session_have_distinct_transitions(self):
        ny = ZoneInfo("America/New_York")
        friday = dt.datetime(2026, 12, 4, 16, tzinfo=ny)
        final = friday.replace(hour=20)
        sunday_before = dt.datetime(2026, 12, 6, 20, 59, tzinfo=ny)
        sunday_open = dt.datetime(2026, 12, 6, 21, tzinfo=ny)
        monday = dt.datetime(2026, 12, 7, 4, tzinfo=ny)
        monday_maintenance = dt.datetime(2026, 12, 7, 20, 59, tzinfo=ny)
        monday_overnight = dt.datetime(2026, 12, 7, 21, tzinfo=ny)
        tuesday_overnight = dt.datetime(2026, 12, 8, 0, 30, tzinfo=ny)
        friday_overnight = dt.datetime(2026, 12, 4, 21, tzinfo=ny)
        thursday = dt.date(2026, 12, 3)

        for now in (friday, final - dt.timedelta(seconds=1), final, sunday_before):
            self.assertEqual(baseline._target(now), (thursday, True))
        self.assertEqual(baseline._target(sunday_open), (friday.date(), True))
        self.assertEqual(baseline._target(monday), (friday.date(), True))
        self.assertEqual(baseline._target(monday_maintenance), (friday.date(), True))
        self.assertEqual(baseline._target(monday_overnight), (monday.date(), True))
        self.assertEqual(baseline._target(tuesday_overnight), (monday.date(), True))

        self.assertEqual(baseline._completed_session(final), friday.date())
        self.assertTrue(baseline._session_open(final - dt.timedelta(seconds=1)))
        self.assertFalse(baseline._session_open(final))
        self.assertFalse(baseline._session_open(sunday_before))
        self.assertTrue(baseline._session_open(sunday_open))
        self.assertTrue(baseline._session_open(monday))
        self.assertFalse(baseline._session_open(monday_maintenance))
        self.assertTrue(baseline._session_open(monday_overnight))
        self.assertTrue(baseline._session_open(tuesday_overnight))
        self.assertFalse(baseline._session_open(friday_overnight))

        self.assertEqual(baseline.next_session_open(friday.date()), sunday_open)
        self.assertEqual(baseline.next_session_open(monday.date()), monday_overnight)

    def test_us_close_phase_reopens_at_2100_et_and_keeps_maintenance_closed(self):
        ny = ZoneInfo("America/New_York")
        sunday_before = dt.datetime(2026, 12, 6, 20, 59, tzinfo=ny)
        sunday_open = dt.datetime(2026, 12, 6, 21, tzinfo=ny)
        monday = dt.datetime(2026, 12, 7, 4, tzinfo=ny)
        monday_capture = dt.datetime(2026, 12, 7, 9, 30, tzinfo=ny)
        monday_maintenance = dt.datetime(2026, 12, 7, 20, 59, tzinfo=ny)
        monday_overnight = dt.datetime(2026, 12, 7, 21, tzinfo=ny)
        friday_overnight = dt.datetime(2026, 12, 4, 21, tzinfo=ny)

        self.assertEqual(api._us_close_phase(sunday_before), ("none", "2026-12-06"))
        self.assertEqual(api._us_close_phase(sunday_open), ("extended", "2026-12-07"))
        self.assertEqual(api._us_close_phase(monday), ("extended", "2026-12-07"))
        self.assertEqual(api._us_close_phase(monday_capture), ("capture", "2026-12-07"))
        self.assertEqual(api._us_close_phase(monday_maintenance), ("none", "2026-12-07"))
        self.assertEqual(api._us_close_phase(monday_overnight), ("extended", "2026-12-08"))
        self.assertEqual(api._us_close_phase(friday_overnight), ("none", "2026-12-05"))

    def test_close_reads_only_recorded_after_hours_trades_from_the_requested_day(self):
        ny = ZoneInfo("America/New_York")
        day = dt.date(2026, 12, 4)
        at = dt.datetime.combine(day, dt.time(19, 58), ny)
        cache = {"day": day.isoformat(), "items": {}}
        with patch.object(api, "_US_CLOSE_CACHE", cache), \
             patch.object(api, "_us_close_save"), \
             patch.object(api, "_us_close_read_disk", return_value=None), \
             patch.object(baseline.urllib.request, "urlopen") as remote:
            api._remember_after_hours_trade("QQQ", 104, at)
            api._remember_after_hours_trade("QQQ", 100, at.replace(hour=15))
            api._remember_after_hours_trade("QQQ", 200, at.replace(hour=20))
            api._remember_after_hours_trade("QQQ", 103, at.replace(minute=57))
            self.assertEqual(baseline._after_hours_close("QQQ", day), 104)
            self.assertIsNone(baseline._after_hours_close("QQQ", day - dt.timedelta(days=1)))
            remote.assert_not_called()
            restored = {"day": "", "items": {}}
            with patch.object(api, "_US_CLOSE_CACHE", restored):
                api._us_close_merge(cache)
                self.assertEqual(baseline._after_hours_close("QQQ", day), 104)

    def test_rate_and_close_use_same_regular_baseline(self):
        from concurrent.futures import Future
        ny = ZoneInfo("America/New_York")
        now = dt.datetime(2026, 12, 7, 4, tzinfo=ny)
        prior = dt.date(2026, 12, 4)
        before = dt.date(2026, 12, 3)
        with patch.object(baseline, "_after_hours_close", side_effect=lambda _, day: {
                prior: 104, before: 100}.get(day)), \
             patch.object(baseline, "_lookup", side_effect=lambda _, exchange, day, exact: {
                 prior: (102, prior.isoformat()), before: (98, before.isoformat())}.get(day)):
            closed_price, closed_pct, ref, source = baseline.after_hours_close_summary("QQQ", prior)
            self.assertEqual(source, "kiwoom:after-hours-close")
            self.assertEqual(closed_price, 104)
            self.assertAlmostEqual(closed_pct, (104 / 98 - 1) * 100)
            self.assertEqual(ref, before.isoformat())
            completed = Future()
            completed.set_result(baseline._verified_baseline("QQQ", "ND", prior, True))
            with patch.object(baseline, "_POOL") as pool:
                pool.submit.return_value = completed
                percent, date = baseline.validated_change("QQQ", "ND", 106.08, now=now)
        self.assertAlmostEqual(percent, 4.0)
        self.assertEqual(date, prior.isoformat())

    def test_regular_baseline_never_uses_after_hours_trade_when_daily_close_missing(self):
        day = dt.date(2026, 12, 4)
        with patch.object(baseline, "_lookup", return_value=None), \
             patch.object(baseline, "_kiwoom_daily_close", return_value={"close": 104}) as kiwoom, \
             patch.object(baseline, "_after_hours_close", return_value=104) as extended:
            self.assertIsNone(baseline._verified_baseline("NVDA", "ND", day, True))
        extended.assert_not_called()
        kiwoom.assert_not_called()

    def test_regular_baseline_is_the_daily_candle_close_not_the_kiwoom_dated_price(self):
        # 2026-12-17: Kiwoom's dated price was the 19:59:59 ET after-hours trade (662.56),
        # while the regular session closed at 667.39.
        day = dt.date(2026, 12, 17)
        with patch.object(baseline, "_lookup", return_value=(667.39, day.isoformat())) as lookup, \
             patch.object(baseline, "_kiwoom_daily_close", return_value={"close": 662.56}) as kiwoom:
            self.assertEqual(baseline._verified_baseline("QQQ", "ND", day, True), (667.39, "2026-12-17"))
        lookup.assert_called_once_with("QQQ", "ND", day, True)
        kiwoom.assert_not_called()

    def test_regular_close_is_cached_only_after_the_session_settles(self):
        ny = ZoneInfo("America/New_York")
        day = dt.date(2026, 12, 17)
        self.assertFalse(baseline._regular_close_final(day, dt.datetime(2026, 12, 17, 16, 10, tzinfo=ny)))
        self.assertTrue(baseline._regular_close_final(day, dt.datetime(2026, 12, 17, 16, 30, tzinfo=ny)))
        self.assertTrue(baseline._regular_close_final(day, dt.datetime(2026, 12, 18, 4, tzinfo=ny)))
        with patch.object(baseline, "_lookup", return_value=(667.39, day.isoformat())) as lookup, \
             patch.object(baseline, "_regular_close_final", return_value=True):
            baseline._verified_baseline("QQQ", "ND", day, True)
            baseline._verified_baseline("QQQ", "ND", day, True)
        self.assertEqual(lookup.call_count, 1)
        baseline._REGULAR_CLOSE_CACHE.clear()
        with patch.object(baseline, "_lookup", return_value=(667.0, day.isoformat())) as lookup, \
             patch.object(baseline, "_regular_close_final", return_value=False):
            baseline._verified_baseline("QQQ", "ND", day, True)
            baseline._verified_baseline("QQQ", "ND", day, True)
        self.assertEqual(lookup.call_count, 2)

    def test_same_day_kiwoom_close_remains_visible_without_after_hours_trades(self):
        session = dt.date(2026, 12, 8)
        now = dt.datetime(2026, 12, 8, 20, 5, tzinfo=ZoneInfo("America/New_York"))
        daily = {"session_date": session.isoformat(), "close": 502.5, "change_pct": 0.75}
        with patch.object(baseline, "_after_hours_close", return_value=None), \
             patch.object(baseline, "_kiwoom_daily_close", side_effect=lambda _, exchange, day:
                          daily if day == session else None), \
             patch.object(baseline, "_lookup", side_effect=lambda _, exchange, day, exact:
                          (500.0, day.isoformat()) if day != session else None):
            quote = api._read_last_session_close_unsafe("DIA", "NY", session)
        self.assertEqual(quote["market_session"], "after_hours_close")
        self.assertEqual(quote["source"], "kiwoom:usa20590")
        self.assertEqual(quote["price"], 502.5)
        self.assertAlmostEqual(quote["change_pct"], 0.5)
        self.assertGreater(quote["close_display_until_ms"], now.timestamp() * 1000)

    def test_unverified_stream_and_ranking_do_not_show_percentage(self):
        patcher = patch("backend.us_quote_change._session_open", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        phase = patch.object(api, "_us_close_phase", return_value=("capture", "2026-12-08"))
        phase.start()
        self.addCleanup(phase.stop)
        self.addCleanup(api._set_top20_symbols, set())
        api._set_top20_symbols({"NVDA"})
        api._publish_live_quote({"symbol": "NVDA", "price": 100, "change_pct": -9.55})
        self.assertIsNone(api._top20_snapshot()[0]["change_pct"])
        api._publish_live_quote({"symbol": "NVDA", "price": 105, "change_pct": 5,
                                 "reference_close_date": "2026-11-20"})
        self.assertEqual(api._top20_snapshot()[0]["change_pct"], 5)
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "ranking.json"
            file.write_text(json.dumps({"schema_version": 1, "source": "kiwoom", "market": "US",
                "rank_type": "trading_value", "items": [
                    {"rank": n, "symbol": f"T{n}", "name": f"Test {n}",
                     "change_pct": -9.55} for n in range(1, 21)]}), encoding="utf-8")
            self.assertTrue(all(row["change_pct"] is None for row in api.read_top20(file)["items"]))


if __name__ == "__main__":
    unittest.main()
