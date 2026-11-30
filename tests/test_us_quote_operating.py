import unittest
import datetime as dt
from zoneinfo import ZoneInfo
from unittest.mock import patch

from backend import kiwoom_us_top20_api as api
from backend.providers import kiwoom_us_quotes


class OperatingQuoteTests(unittest.TestCase):
    def test_saved_etf_close_does_not_block_new_verified_rest_quote(self):
        held = {"symbol": "DIA", "price": 100.0, "change_pct": 1.0,
                "received_at_ms": 1, "source": "kiwoom:regular-last-verified", "stale": False}
        with patch.object(api, "_MARKET_WIDGET_REST_CACHE", {}), \
             patch.object(api, "_market_widget_snapshot", return_value=[held]), \
             patch.object(api, "_us_close_get", return_value=held), \
             patch.object(api, "_validated_snapshot_change", return_value=(10.0, "2026-11-27")), \
             patch.object(api, "_us_close_remember") as remember, \
             patch.object(kiwoom_us_quotes, "fetch_us_quote", return_value={"current": 110.0}) as fetch:
            rows = {q["symbol"]: q for q in api._get_market_widget_quotes()}
            self.assertEqual(rows["DIA"]["price"], 110.0)
            self.assertEqual(rows["DIA"]["change_pct"], 10.0)
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(remember.call_count, 2)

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
        now = dt.datetime.now(dt.timezone.utc)
        tick = {"symbol": "SPY", "exchange": "NY", "price": 110.0,
                "change_pct": None, "reference_close_date": None,
                "reference_close_session": _target(now)[0].isoformat(),
                "received_at_ms": int(time.time() * 1000), "source": "kiwoom:websocket"}
        with patch.object(api, "_US_CLOSE_CACHE", {"day": "", "items": {}}), \
             patch.object(api, "_us_close_save"), \
             patch.object(api, "_us_close_read_disk", return_value=None), \
             patch.object(api, "_MARKET_WIDGET_QUOTES", {"SPY": tick}), \
             patch("backend.us_quote_change.validated_change", return_value=(10.0, "2026-11-27")):
            result = api._market_widget_snapshot()[0]
            self.assertEqual(result["change_pct"], 10.0)
            self.assertEqual(api._US_CLOSE_CACHE["items"]["SPY"]["price"], 110.0)
            later = now + dt.timedelta(seconds=40)
            held = api._us_close_get("SPY", now=later)
            self.assertEqual(held["price"], 110.0)
            self.assertEqual(held["received_at_ms"], tick["received_at_ms"])

    def test_new_day_tick_keeps_other_symbols_last_quote_in_memory_and_on_reload(self):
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
            self.assertEqual(api._us_close_get("DIA", now=monday)["price"], 100.0)
            saved = copy.deepcopy(api._US_CLOSE_CACHE)
            with patch.object(api, "_US_CLOSE_CACHE", {"day": "", "items": {}}):
                api._us_close_merge(saved)
                self.assertEqual(api._us_close_get("DIA", now=monday)["price"], 100.0)

    def test_extended_market_ticks_win_over_saved_close_on_every_board(self):
        from backend.us_quote_change import _target
        ny = ZoneInfo("America/New_York")
        for hour in (4, 10, 16, 18, 22):
            now = dt.datetime(2026, 11, 30, hour, 5, tzinfo=ny)
            stamp = int(now.timestamp() * 1000)
            for symbol, store_name in (("NVDA", "_TOP20_QUOTES"),
                                       ("AAPL", "_INDUSTRY_QUOTES"),
                                       ("XLK", "_ETF_QUOTES"),
                                       ("SPY", "_MARKET_WIDGET_QUOTES"),
                                       ("QQQ", "_QQQ_QUOTE")):
                tick = {"symbol": symbol, "price": 110.0, "change_pct": 10.0,
                        "reference_close_date": "2026-11-27",
                        "reference_close_session": _target(now)[0].isoformat(),
                        "received_at_ms": stamp}
                value = tick if symbol == "QQQ" else {symbol: tick}
                with self.subTest(hour=hour, symbol=symbol), \
                     patch.object(api, store_name, value), \
                     patch.object(api, "_us_close_read_disk") as disk, \
                     patch("backend.us_quote_change.official_close_quote") as official:
                    self.assertIsNone(api._us_close_get(symbol, now=now, exchange="ND"))
                    disk.assert_not_called()
                    official.assert_not_called()

    def test_after_hours_last_tick_survives_close_and_restart_then_new_tick_wins(self):
        now = dt.datetime(2026, 11, 30, 18, tzinfo=ZoneInfo("America/New_York"))
        stamp = int(now.timestamp() * 1000)
        tick = {"symbol": "QQQ", "exchange": "ND", "price": 110.0,
                "change_pct": 10.0, "reference_close_date": "2026-11-30",
                "received_at_ms": stamp}
        with patch.object(api, "_US_CLOSE_CACHE", {"day": "", "items": {}}), \
             patch.object(api, "_us_close_save"), \
             patch.object(api, "_us_close_read_disk", return_value=None), \
             patch.object(api, "_QQQ_QUOTE", None):
            self.assertTrue(api._us_close_remember(tick, now=now))
            for elapsed in (dt.timedelta(hours=4), dt.timedelta(hours=12)):
                held = api._us_close_get("QQQ", now=now + elapsed)
                self.assertEqual(held["price"], 110.0)
                self.assertEqual(held["change_pct"], 10.0)
                self.assertEqual(held["received_at_ms"], stamp)
                self.assertEqual(held["source"], "kiwoom:last-verified")
            new_time = now + dt.timedelta(hours=12)
            from backend.us_quote_change import _target
            next_tick = dict(tick, price=115.0, change_pct=15.0,
                             received_at_ms=int(new_time.timestamp() * 1000),
                             reference_close_session=_target(new_time)[0].isoformat())
            with patch.object(api, "_QQQ_QUOTE", next_tick):
                self.assertIsNone(api._us_close_get("QQQ", now=new_time))

    def test_verified_after_hours_tick_is_not_replaced_by_official_close_when_quiet(self):
        now = dt.datetime(2026, 11, 30, 16, 5, tzinfo=ZoneInfo("America/New_York"))
        tick = {"symbol": "QQQ", "exchange": "ND", "price": 110.0,
                "change_pct": 10.0, "reference_close_date": "2026-11-30",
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
