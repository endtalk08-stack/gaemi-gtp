import unittest
import datetime as dt
import time
from zoneinfo import ZoneInfo
from unittest.mock import patch

from backend import kiwoom_us_top20_api as api
from backend.providers import kiwoom_us_quotes


class OperatingQuoteTests(unittest.TestCase):
    def setUp(self):
        import time
        self.now = dt.datetime(2026, 12, 8, 15, tzinfo=dt.timezone.utc)
        class FrozenDateTime(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                return self.now.astimezone(tz) if tz else self.now.replace(tzinfo=None)
        for mock in (patch.object(api, "datetime", FrozenDateTime),
                     patch.object(time, "time", return_value=self.now.timestamp()),
                     patch("backend.us_quote_change._kiwoom_daily_close", return_value=None),
                     patch("backend.us_quote_change._lookup", return_value=None)):
            mock.start()
            self.addCleanup(mock.stop)

    def test_saved_etf_close_does_not_block_new_verified_rest_quote(self):
        held = {"symbol": "DIA", "price": 100.0, "change_pct": 1.0,
                "received_at_ms": 1, "source": "kiwoom:regular-last-verified", "stale": False}
        with patch.object(api, "_MARKET_WIDGET_REST_CACHE", {}), \
             patch.object(api, "_market_widget_snapshot", return_value=[held]), \
             patch.object(api, "_us_close_get", return_value=held), \
             patch.object(api, "_validated_snapshot_change", return_value=(10.0, "2026-12-07")), \
             patch.object(api, "_us_close_remember") as remember, \
             patch.object(kiwoom_us_quotes, "fetch_us_quote", return_value={"current": 110.0}) as fetch:
            rows = {q["symbol"]: q for q in api._get_market_widget_quotes()}
            self.assertEqual(rows["DIA"]["price"], 110.0)
            self.assertEqual(rows["DIA"]["change_pct"], 10.0)
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(remember.call_count, 2)

    def test_fresh_etf_price_survives_while_the_baseline_is_pending(self):
        now_ms = int(self.now.timestamp() * 1000)
        tick = {"symbol": "SPY", "exchange": "NY", "price": 110.0, "change_pct": None,
                "reference_close_session": "2026-12-07", "received_at_ms": now_ms,
                "source": "kiwoom:websocket"}
        held = dict(tick, price=100.0, change_pct=1.0, received_at_ms=now_ms - 10_000,
                    source="kiwoom:last-verified")
        with patch.object(api, "_MARKET_WIDGET_QUOTES", {"SPY": tick}), \
             patch.object(api, "_MARKET_WIDGET_REST_CACHE", {}), \
             patch.object(api, "_us_close_get", return_value=held), \
             patch.object(api, "_us_close_remember"), \
             patch("backend.us_quote_change.validated_change", return_value=(None, None)), \
             patch.object(kiwoom_us_quotes, "fetch_us_quote", side_effect=RuntimeError):
            snapshot = api._market_widget_snapshot()[0]
            self.assertEqual(snapshot["price"], 110.0)
            self.assertIsNone(snapshot["change_pct"])
            rows = {row["symbol"]: row for row in api._get_market_widget_quotes()}
            self.assertEqual(rows["SPY"]["price"], 110.0)
            self.assertIsNone(rows["SPY"]["change_pct"])

    def test_etf_rest_failure_keeps_verified_last_quote(self):
        held = {"symbol": "DIA", "price": 100.0, "change_pct": 1.0,
                "received_at_ms": 1, "source": "kiwoom:regular-last-verified", "stale": False}
        with patch.object(api, "_MARKET_WIDGET_REST_CACHE", {}), \
             patch.object(api, "_market_widget_snapshot", return_value=[]), \
             patch.object(api, "_us_close_get", side_effect=lambda symbol, **k: dict(held, symbol=symbol)), \
             patch.object(kiwoom_us_quotes, "fetch_us_quote", side_effect=RuntimeError("unavailable")) as fetch:
            rows = {q["symbol"]: q for q in api._get_market_widget_quotes()}
            self.assertEqual(rows["DIA"]["price"], 100.0)
            self.assertEqual(rows["DIA"]["change_pct"], 1.0)
            self.assertEqual(fetch.call_count, 2)

    def test_quiet_etf_baseline_completion_is_saved_without_another_trade(self):
        import time
        from backend.us_quote_change import _target
        now = self.now
        tick = {"symbol": "SPY", "exchange": "NY", "price": 110.0,
                "change_pct": None, "reference_close_date": None,
                "reference_close_session": _target(now)[0].isoformat(),
                "received_at_ms": int(time.time() * 1000), "source": "kiwoom:websocket"}
        with patch.object(api, "_US_CLOSE_CACHE", {"day": "", "items": {}}), \
             patch.object(api, "_us_close_save"), \
             patch.object(api, "_us_close_read_disk", return_value=None), \
             patch.object(api, "_MARKET_WIDGET_QUOTES", {"SPY": tick}), \
             patch("backend.us_quote_change.validated_change", return_value=(10.0, "2026-12-07")):
            result = api._market_widget_snapshot()[0]
            self.assertEqual(result["change_pct"], 10.0)
            self.assertEqual(api._US_CLOSE_CACHE["items"]["SPY"]["price"], 110.0)
            later = now + dt.timedelta(seconds=40)
            class LaterDateTime(dt.datetime):
                @classmethod
                def now(cls, tz=None):
                    return later.astimezone(tz) if tz else later.replace(tzinfo=None)
            with patch.object(api, "datetime", LaterDateTime), \
                 patch("time.time", return_value=later.timestamp()):
                held = api._feed_snapshot(api._MARKET_WIDGET_QUOTES)[0]
            self.assertEqual(held["price"], 110.0)
            self.assertEqual(held["received_at_ms"], tick["received_at_ms"])
            self.assertFalse(held["stale"])

    def test_old_quote_is_preserved_on_disk_but_not_shown_in_new_pre_market(self):
        import copy
        ny = ZoneInfo("America/New_York")
        friday = dt.datetime(2026, 11, 27, 15, 59, tzinfo=ny)
        monday = dt.datetime(2026, 11, 30, 4, 5, tzinfo=ny)
        old = {"symbol": "DIA", "price": 100.0, "change_pct": 1.0,
               "reference_close_date": "2026-11-25", "exchange": "NY",
               "received_at_ms": int(friday.timestamp() * 1000),
               "observed_at_ms": int(friday.timestamp() * 1000)}
        new = {"symbol": "QQQ", "price": 110.0, "change_pct": 2.0,
               "reference_close_date": "2026-11-27", "exchange": "ND",
               "received_at_ms": int(monday.timestamp() * 1000)}
        with patch.object(api, "_US_CLOSE_CACHE", {"day": "2026-11-27", "items": {"DIA": old}}), \
             patch.object(api, "_us_close_save"), \
             patch.object(api, "_us_close_read_disk", return_value=None), \
             patch.object(api, "_MARKET_WIDGET_QUOTES", {}):
            self.assertTrue(api._us_close_remember(new, now=monday))
            self.assertIsNone(api._us_close_get("DIA", now=monday))
            saved = copy.deepcopy(api._US_CLOSE_CACHE)
            with patch.object(api, "_US_CLOSE_CACHE", {"day": "", "items": {}}):
                api._us_close_merge(saved)
                self.assertIsNone(api._us_close_get("DIA", now=monday))

    def test_extended_market_ticks_win_over_saved_close_on_every_board(self):
        from backend.us_quote_change import _target
        ny = ZoneInfo("America/New_York")
        for hour in (0, 4, 10, 16, 18, 21, 23):
            now = dt.datetime(2026, 11, 30, hour, 5, tzinfo=ny)
            stamp = int(now.timestamp() * 1000)
            session_key = _target(now)[0].isoformat()
            for symbol, store_name in (("NVDA", "_TOP20_QUOTES"),
                                       ("AAPL", "_INDUSTRY_QUOTES"),
                                       ("XLK", "_ETF_QUOTES"),
                                       ("SPY", "_MARKET_WIDGET_QUOTES"),
                                       ("QQQ", "_QQQ_QUOTE")):
                tick = {"symbol": symbol, "price": 110.0, "change_pct": 10.0,
                        "reference_close_date": session_key,
                        "reference_close_session": session_key,
                        "received_at_ms": stamp}
                value = tick if symbol == "QQQ" else {symbol: tick}
                with self.subTest(hour=hour, symbol=symbol), \
                     patch.object(api, store_name, value), \
                     patch.object(api, "_us_close_read_disk") as disk, \
                     patch("backend.us_quote_change.official_close_quote") as official:
                    self.assertIsNone(api._us_close_get(symbol, now=now, exchange="ND"))
                    disk.assert_not_called()
                    official.assert_not_called()

    def test_after_hours_close_price_is_rebased_to_regular_close_for_the_next_session(self):
        now = dt.datetime(2026, 11, 30, 19, 59, tzinfo=ZoneInfo("America/New_York"))
        tick = {"symbol": "QQQ", "exchange": "ND", "price": 110.0,
                "change_pct": 10.0, "reference_close_date": "2026-11-27",
                "received_at_ms": int(now.timestamp() * 1000)}
        with patch.object(api, "_US_CLOSE_CACHE", {"day": "", "items": {}}), \
             patch.object(api, "_us_close_save"), \
             patch.object(api, "_us_close_read_disk", return_value=None), \
             patch.object(api, "_QQQ_QUOTE", tick), \
             patch.object(api, "_LAST_SESSION_CLOSE", {}), \
             patch("backend.us_quote_change.after_hours_close_summary",
                   return_value=(112.0, 12.0, "2026-11-27", "kiwoom:after-hours-close")), \
             patch("backend.us_quote_change._verified_baseline", return_value=(110.0, "2026-11-30")):
            self.assertTrue(api._us_close_remember(tick, now=now))
            closed = now + dt.timedelta(minutes=1)
            held = api._last_session_close("QQQ", "ND", now=closed)
            self.assertEqual(api._us_close_get("QQQ", now=closed), held)
            self.assertEqual(held["price"], 112.0)
            self.assertEqual(held["market_session"], "after_hours_close")
            next_open = closed + dt.timedelta(hours=8)
            api._last_session_close("QQQ", "ND", now=next_open, wait=2)
            next_session = api._us_close_get("QQQ", now=next_open)
            self.assertEqual(next_session["price"], 112.0)
            self.assertAlmostEqual(next_session["change_pct"], (112 / 110 - 1) * 100)
            self.assertEqual(next_session["reference_close_date"], "2026-11-30")
            self.assertEqual(next_session["market_session"], "session_baseline")

    def test_industry_etf_keeps_price_when_close_baseline_is_pending(self):
        from backend.providers import kiwoom_us_industries
        now_ms = int(self.now.timestamp() * 1000)
        tick = {"symbol": "XLK", "price": 230.0, "change_pct": None,
                "reference_close_date": None, "received_at_ms": now_ms,
                "stale": False, "source": "kiwoom:websocket"}
        with patch.object(api, "_etf_snapshot", return_value=[tick]), \
             patch.object(kiwoom_us_industries, "ETF_TICKERS", frozenset({"XLK"})), \
             patch.object(kiwoom_us_industries, "fetch_us_etf_quotes") as fetch:
            rows = {row["symbol"]: row for row in api._get_us_industry_etf_quotes()}
        self.assertEqual(rows["XLK"]["price"], 230.0)
        self.assertIsNone(rows["XLK"]["change_pct"])
        self.assertFalse(rows["XLK"]["stale"])
        fetch.assert_not_called()

    def test_quiet_industry_quote_remains_current_after_25_seconds(self):
        from backend.us_quote_change import _target
        now = self.now
        session = _target(now)[0].isoformat()
        tick = {"symbol": "AAPL", "exchange": "ND", "price": 205.0, "change_pct": 1.25,
                "reference_close_date": session, "reference_close_session": session,
                "received_at_ms": int(now.timestamp() * 1000) - 40_000,
                "source": "kiwoom:websocket"}
        with patch.object(api, "_INDUSTRY_QUOTES", {"AAPL": tick}), \
             patch.object(api, "_us_close_remember", return_value=True), \
             patch.object(api, "_us_close_get", return_value=None):
            quote = api._feed_snapshot(api._INDUSTRY_QUOTES)[0]
        self.assertEqual(quote["price"], 205.0)
        self.assertEqual(quote["change_pct"], 1.25)
        self.assertFalse(quote["stale"])

    def test_overnight_cached_trade_uses_us_session_day_not_calendar_day(self):
        ny = ZoneInfo("America/New_York")
        observed = dt.datetime(2026, 12, 8, 21, 30, tzinfo=ny)
        now = dt.datetime(2026, 12, 9, 0, 30, tzinfo=ny)
        row = {"symbol": "AAPL", "price": 205.0, "change_pct": 1.25,
               "reference_close_date": "2026-12-08",
               "observed_at_ms": int(observed.timestamp() * 1000),
               "received_at_ms": int(observed.timestamp() * 1000),
               "record_day": "2026-12-09", "extended": True, "exchange": "ND",
               "change_basis": "regular_close"}
        with patch.object(api, "_US_CLOSE_CACHE", {"day": "2026-12-09", "items": {"AAPL": row}}), \
             patch.object(api, "_US_CLOSE_LAST_READ", time.monotonic()), \
             patch.object(api, "_TOP20_QUOTES", {}), \
             patch.object(api, "_INDUSTRY_QUOTES", {}), \
             patch.object(api, "_ETF_QUOTES", {}), \
             patch.object(api, "_MARKET_WIDGET_QUOTES", {}), \
             patch.object(api, "_us_close_read_disk", return_value=None):
            quote = api._us_close_get("AAPL", now=now, exchange="ND")
        self.assertEqual(quote["price"], 205.0)
        self.assertEqual(quote["change_pct"], 1.25)
        self.assertEqual(quote["reference_close_date"], "2026-12-08")
        self.assertFalse(quote["stale"])

    def test_legacy_after_hours_rate_is_rebased_without_changing_saved_price(self):
        now = self.now
        stamp = int(now.timestamp() * 1000)
        row = {"symbol": "NVDA", "price": 100.08, "change_pct": -0.5,
               "reference_close_date": "2026-12-07", "exchange": "ND",
               "received_at_ms": stamp, "observed_at_ms": stamp,
               "record_day": "2026-12-08"}
        with patch.object(api, "_US_CLOSE_CACHE", {"day": "2026-12-08", "items": {"NVDA": row}}), \
             patch.object(api, "_US_CLOSE_LAST_READ", time.monotonic()), \
             patch.object(api, "_TOP20_QUOTES", {}), \
             patch.object(api, "_INDUSTRY_QUOTES", {}), \
             patch.object(api, "_ETF_QUOTES", {}), \
             patch.object(api, "_MARKET_WIDGET_QUOTES", {}), \
             patch.object(api, "_us_close_read_disk", return_value=None), \
             patch.object(api, "_us_close_save"), \
             patch("backend.us_quote_change.validated_change", return_value=(0.08, "2026-12-07")):
            quote = api._us_close_get("NVDA", now=now, exchange="ND")
            self.assertEqual(quote["price"], 100.08)
            self.assertEqual(quote["change_pct"], 0.08)
            self.assertEqual(api._US_CLOSE_CACHE["items"]["NVDA"]["change_basis"], "regular_close")

    def test_verified_after_hours_tick_is_not_replaced_by_official_close_when_quiet(self):
        now = dt.datetime(2026, 11, 30, 16, 5, tzinfo=ZoneInfo("America/New_York"))
        tick = {"symbol": "QQQ", "exchange": "ND", "price": 110.0,
                "change_pct": 10.0, "reference_close_date": "2026-11-27",
                "received_at_ms": int(now.timestamp() * 1000)}
        with patch.object(api, "_US_CLOSE_CACHE", {"day": "", "items": {}}), \
             patch.object(api, "_us_close_save"), \
             patch.object(api, "_us_close_read_disk", return_value=None), \
             patch.object(api, "_QQQ_QUOTE", None), \
             patch("backend.us_quote_change.official_close_quote") as official:
            self.assertTrue(api._us_close_remember(tick, now=now))
            held = api._us_close_get("QQQ", now=now + dt.timedelta(minutes=2), exchange="ND")
            self.assertEqual(held["price"], 110.0)
            official.assert_not_called()

    def test_rest_qqq_does_not_publish_unverified_vendor_percent(self):
        api._QQQ_REST_CACHE.update(expires_at=0, data=None)
        with patch.object(kiwoom_us_quotes, "fetch_us_quote", return_value={
                "current": 625.31, "change_pct": -3.06}), \
             patch("backend.us_quote_change.validated_change", return_value=(None, None)):
            quote = api._get_qqq_rest_snapshot()
        self.assertEqual(quote["price"], 625.31)
        self.assertIsNone(quote["change_pct"])

    def test_vendor_change_rate_is_never_mixed_with_close_based_rate(self):
        original = {"price": 111.0, "change_pct": None, "kiwoom_change_pct": 1.2}
        self.assertIsNone(api._display_kiwoom_rate(original)["change_pct"])
        self.assertIsNone(original["change_pct"])
        self.assertEqual(api._display_kiwoom_rate(dict(original, change_pct=3))["change_pct"], 3)
        self.assertIsNone(api._display_kiwoom_rate(dict(original, stale=True))["change_pct"])
        self.assertIsNone(api._display_kiwoom_rate(
            dict(original, market_session="after_hours_close"))["change_pct"])

    def test_industry_rest_percent_is_hidden_until_live_verification(self):
        with patch.object(api, "_etf_snapshot", return_value=[]), \
             patch("backend.providers.kiwoom_us_industries.fetch_us_etf_quotes", return_value=[{
                 "symbol": "XLK", "change_pct": -9.18, "received_at_ms": 9999999999999
             }]):
            api._US_INDUSTRY_ETF_CACHE.clear()
            quotes = api._get_us_industry_etf_quotes()
        self.assertIsNone(next(q for q in quotes if q["symbol"] == "XLK")["change_pct"])


if __name__ == "__main__":
    unittest.main()
