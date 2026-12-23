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


    def test_day_session_fe_close_restores_quote_while_yahoo_missing(self):
        from concurrent.futures import Future
        ny = ZoneInfo("America/New_York")
        now = dt.datetime(2026, 12, 22, 21, 10, tzinfo=ny)
        target = dt.date(2026, 12, 22)
        fields = {"290": "3", "50001": "20261223", "50900": "+100.00",
                  "50901": "2", "50902": "1.25", "50903": "1.25"}
        pending = Future()
        with patch.object(baseline, "_POOL") as pool:
            pool.submit.return_value = pending
            self.assertEqual(baseline.validated_change("QQQ", "ND", 101.25, now=now), (None, None))
            self.assertEqual(baseline.observe_kiwoom_fe_reference("QQQ", "ND", 101.25, fields, now=now), "accepted")
            pct, date = baseline.validated_change("QQQ", "ND", 101.25, now=now)
            self.assertAlmostEqual(pct, 1.25)
            self.assertEqual(date, target.isoformat())
            pending.set_result(None)
            self.assertAlmostEqual(baseline.validated_change("QQQ", "ND", 102, now=now)[0], 2)
            # The same denominator is retained after 04:00 and at regular open.
            regular = now.replace(day=23, hour=10)
            self.assertAlmostEqual(baseline.validated_change("QQQ", "ND", 99, now=regular)[0], -1)
            self.assertEqual(pool.submit.call_count, 1)
        self.assertEqual(baseline._verified_baseline("QQQ", "ND", target, True), (100.0, target.isoformat()))

    def test_kis_daily_request_is_exact_unadjusted_and_bounded(self):
        import io
        import json
        import os
        import sys
        from types import SimpleNamespace
        day = dt.date(2026, 12, 22)
        payload = {"rt_cd": "0", "output1": {"rsym": "DNASQQQ"}, "output2": [{"xymd": "20261222", "clos": "669.19",
                                               "low": "663.36", "high": "670.27"}]}
        fake_module = SimpleNamespace(REST_BASE="https://example.invalid", get_access_token=lambda *args: "test-token")
        with patch.dict(os.environ, {"KIS_APP_KEY": "test-key", "KIS_APP_SECRET": "test-secret"}), \
             patch.dict(sys.modules, {"backend.kis_night_futures_feed": fake_module}), \
             patch.object(baseline, "_regular_close_final", return_value=True), \
             patch.object(baseline, "_KIS_RETRY", {}), \
             patch.object(baseline, "_KIS_NEXT_READ", 0), \
             patch.object(baseline.urllib.request, "urlopen", return_value=io.StringIO(json.dumps(payload))) as request:
            self.assertEqual(baseline._lookup_kis_regular_close("QQQ", "ND", day), (669.19, day.isoformat()))
            self.assertIsNone(baseline._lookup_kis_regular_close("QQQ", "ND", day))
            self.assertEqual(request.call_count, 1)
            url = request.call_args.args[0].full_url
            self.assertIn("EXCD=NAS", url)
            self.assertIn("SYMB=QQQ", url)
            self.assertIn("BYMD=20261222", url)
            self.assertIn("MODP=0", url)

    def test_kis_daily_close_fallback_requires_exact_date_and_valid_ohlc(self):
        day = dt.date(2026, 12, 22)
        row = {"xymd": "20261222", "clos": "669.1900", "low": "663.36", "high": "670.27"}
        payload = {"rt_cd": "0", "output2": [row]}
        expected = (669.19, day.isoformat())
        self.assertEqual(baseline._kis_daily_close_row(payload, day), expected)
        self.assertIsNone(baseline._kis_daily_close_row(payload, day - dt.timedelta(days=1)))
        self.assertIsNone(baseline._kis_daily_close_row({"rt_cd": "1", "output2": [row]}, day))
        self.assertIsNone(baseline._kis_daily_close_row({"rt_cd": "0", "output2": [row, row]}, day))
        self.assertIsNone(baseline._kis_daily_close_row({"rt_cd": "0", "output2": [{**row, "clos": "0"}]}, day))
        with patch.object(baseline, "_lookup", return_value=None), \
             patch.object(baseline, "_lookup_kis_regular_close", return_value=expected) as kis, \
             patch.object(baseline, "_regular_close_final", return_value=True):
            self.assertEqual(baseline._verified_baseline("QQQ", "ND", day, True), expected)
            self.assertEqual(baseline._verified_baseline("QQQ", "ND", day, True), expected)
            kis.assert_called_once_with("QQQ", "ND", day)
        baseline._REGULAR_CLOSE_CACHE.clear()
        with patch.object(baseline, "_lookup", return_value=expected), \
             patch.object(baseline, "_lookup_kis_regular_close") as kis:
            self.assertEqual(baseline._verified_baseline("QQQ", "ND", day, True), expected)
            kis.assert_not_called()

    def test_day_session_fe_rejects_wrong_date_session_and_unverified_rates(self):
        ny = ZoneInfo("America/New_York")
        now = dt.datetime(2026, 12, 22, 21, 10, tzinfo=ny)
        fields = {"290": "3", "50001": "20261223", "50900": "100",
                  "50901": "5", "50902": "2.34", "50903": "2.34"}
        cases = (
            ({"50001": "20261222"}, "business_date_mismatch"),
            ({"290": "2"}, "not_day_session"),
            ({"50900": ""}, "missing_close"),
            ({"50901": "9"}, "missing_sign"),
            ({"50903": "+2.34"}, "missing_rate"),
            ({"50903": "1.4"}, "rate_mismatch"),
            ({"50902": "2.8"}, "difference_mismatch"),
        )
        for changes, expected in cases:
            with self.subTest(changes=changes):
                self.assertEqual(baseline.observe_kiwoom_fe_reference(
                    "NVDA", "ND", 97.66, {**fields, **changes}, now=now), expected)
        for other in (now.replace(hour=20), now.replace(day=23, hour=4), now.replace(day=23, hour=16)):
            self.assertEqual(baseline.observe_kiwoom_fe_reference(
                "NVDA", "ND", 97.66, fields, now=other), "not_day_session")
        self.assertFalse(baseline._REGULAR_CLOSE_CACHE)
        self.assertEqual(baseline.observe_kiwoom_fe_reference(
            "NVDA", "ND", 97.66, fields, now=now), "accepted")
        self.assertAlmostEqual(baseline.validated_change("NVDA", "ND", 97.66, now=now)[0], -2.34)

    def test_day_session_fe_weekend_and_existing_yahoo_conflict(self):
        ny = ZoneInfo("America/New_York")
        now = dt.datetime(2026, 12, 20, 21, 1, tzinfo=ny)
        target = dt.date(2026, 12, 18)
        fields = {"290": "3", "50001": "20261221", "50900": "100",
                  "50901": "3", "50902": "0", "50903": "0"}
        baseline._REGULAR_CLOSE_CACHE["QQQ", target] = (98, target.isoformat())
        self.assertEqual(baseline.observe_kiwoom_fe_reference(
            "QQQ", "ND", 100, fields, now=now), "close_conflict")
        self.assertEqual(baseline._REGULAR_CLOSE_CACHE["QQQ", target], (98, target.isoformat()))
        self.assertEqual(baseline.observe_kiwoom_fe_reference(
            "SOXX", "ND", 100, fields, now=now), "accepted")
        self.assertEqual(baseline.validated_change("SOXX", "ND", 100, now=now), (0, target.isoformat()))
        friday = now.replace(day=18)
        self.assertEqual(baseline.observe_kiwoom_fe_reference(
            "AAPL", "ND", 100, fields, now=friday), "not_day_session")

    def test_fe_parser_preserves_existing_tuple_and_exact_reference_mapping(self):
        from backend.kiwoom_us_live_prices import _parse_price_event
        fields = {"10": "-99.7", "12": "-1", "17": "102", "18": "98",
                  "290": "3", "50001": "20261223", "50900": "100",
                  "50901": "5", "50902": "0.3", "50903": "0.3"}
        frame = {"trnm": "REAL", "data": [
            {"type": "FE", "item": "NY:BRK.B", "values": fields},
            {"type": "FE", "item": "QQQ.ND", "values": fields},
            {"type": "FE", "item": "UNKNOWN", "values": fields},
            {"type": "FE", "item": "AAPL", "values": {**fields, "10": "0"}},
        ]}
        selected = {"QQQ": "ND", "BRKB": "NY", "AAPL": "ND"}
        references = {}
        parsed = _parse_price_event(frame, selected, reference_fields=references)
        self.assertEqual(parsed, _parse_price_event(frame, selected))
        self.assertEqual(set(parsed), {"QQQ", "BRKB"})
        self.assertEqual(set(references), set(parsed))
        self.assertEqual(references["QQQ"]["50900"], "100")
        self.assertNotIn("10", references["QQQ"])
        self.assertEqual(parsed["QQQ"], (99.7, -1.0, 102, 98))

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
