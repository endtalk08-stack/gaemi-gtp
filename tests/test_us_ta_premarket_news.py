import datetime as dt
import tempfile
import unittest
from pathlib import Path

import backend.us_ta_premarket_news as job
from backend.providers import kiwoom_us_rankings as rankings

UTC = dt.timezone.utc
DAY = dt.date(2026, 12, 18)
SLOT = dt.datetime(2026, 12, 18, 14, 1, tzinfo=UTC)        # 09:01 New York (UTC-5)

ANT = {"Recommend.All": 0.5714285714285714, "RSI": 78.42402926221955, "SMA20": 113.71724999999999, "close": 155.07}


class FakeTV:
    def __init__(self, fail=()):
        self.calls, self.fail, self.asked = 0, set(fail), []

    def quote(self, symbol):
        self.calls += 1
        if symbol in self.fail:
            raise RuntimeError("tv_http_500")
        return {"pro_name": "NASDAQ:" + symbol, "rtc": 160.2, "rchp": 3.31}

    def indicators(self, symbol):
        self.calls += 1
        self.asked.append(symbol)
        return dict(ANT)


STOCKS = [{"rank": 1, "symbol": "ANT", "name": "앤트로픽", "exchange": "ND"},
          {"rank": 2, "symbol": "NVDA", "name": "엔비디아", "exchange": "ND"}]


class SlotTest(unittest.TestCase):
    def test_once_at_nine_new_york_on_trading_days(self):
        self.assertIsNone(job.due_day(dt.datetime(2026, 12, 18, 13, 59, tzinfo=UTC)))
        self.assertEqual(job.due_day(SLOT), DAY)
        self.assertIsNone(job.due_day(dt.datetime(2026, 12, 18, 14, 13, tzinfo=UTC)))
        self.assertIsNone(job.due_day(dt.datetime(2026, 12, 19, 14, 1, tzinfo=UTC)))   # Saturday
        self.assertIsNone(job.due_day(dt.datetime(2026, 12, 25, 14, 1, tzinfo=UTC)))   # Christmas


class TextTest(unittest.TestCase):
    def test_owner_template(self):
        self.assertEqual(job.sentence("앤트로픽", ANT, {"rtc": 160.2, "rchp": 3.31}),
                         "장전 개미 인기종목, 앤트로픽, 트레이딩뷰 테크니컬즈 일봉 기술적 신호는 '강력 매수', 종합 점수 0.57이다. "
                         "RSI 78, 20일 이동평균선보다 36% 위에 있으며 현재가는 160.20달러로 3.3% 상승중이다.")

    def test_missing_parts_are_dropped(self):
        self.assertEqual(job.sentence("앤트로픽", ANT, {}),
                         "장전 개미 인기종목, 앤트로픽, 트레이딩뷰 테크니컬즈 일봉 기술적 신호는 '강력 매수', 종합 점수 0.57이다. "
                         "RSI 78, 20일 이동평균선보다 36% 위에 있다.")
        no_sma = {"Recommend.All": 0.57, "RSI": 78.4, "SMA20": None, "close": 155.07}
        self.assertTrue(job.sentence("앤트로픽", no_sma, {"rtc": 150.0, "rchp": -3.3}).endswith(
            "RSI 78이며 현재가는 150.00달러로 3.3% 하락중이다."))
        self.assertTrue(job.sentence("애플", {"Recommend.All": -0.07, "RSI": 45.4}, {}).endswith("RSI 45이다."))
        self.assertIsNone(job.sentence("애플", {"RSI": 45.4}, {}))
        below = {"Recommend.All": -0.0667, "RSI": 45.36, "SMA20": 344.898, "close": 337.76}
        self.assertIn("20일 이동평균선보다 2% 아래에 있다.", job.sentence("애플", below, {}))

    def test_signal_bands(self):
        self.assertEqual([job.signal(x) for x in (0.6, 0.5, 0.1, 0.02, -0.1, -0.5, -0.6)],
                         ["강력 매수", "매수", "매수", "중립", "매도", "매도", "강력 매도"])


class RunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = Path(self.tmp.name) / "state.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_once_a_day_and_category(self):
        tv = FakeTV()
        r = job.run(SLOT, state_path=self.state, tv=tv, stocks=STOCKS)
        self.assertEqual((r["status"], r["new"], r["tv_calls"]), ("published", 2, 4))
        self.assertEqual(tv.asked, ["NASDAQ:ANT", "NASDAQ:NVDA"])
        self.assertEqual(job.run(SLOT + dt.timedelta(minutes=5), state_path=self.state, tv=tv,
                                 stocks=STOCKS)["status"], "done")
        rows = job.read_state(self.state)["rows"]
        self.assertEqual({r["category"] for r in rows}, {"기술적"})
        self.assertTrue(rows[0]["title"].startswith("장전 개미 인기종목, 앤트로픽, 트레이딩뷰 테크니컬즈 일봉"))
        self.assertEqual(rows[1]["tickers"], ["NVDA"])
        self.assertEqual({r["source"] for r in rows}, {"개미지티피"})

    def test_outside_slot_makes_no_request(self):
        tv = FakeTV()
        self.assertEqual(job.run(SLOT + dt.timedelta(hours=1), state_path=self.state, tv=tv, stocks=STOCKS)["status"],
                         "not_due")
        self.assertEqual(tv.calls, 0)

    def test_one_stock_failing_keeps_others(self):
        r = job.run(SLOT, state_path=self.state, tv=FakeTV(fail={"ANT"}), stocks=STOCKS)
        self.assertEqual(r["new"], 1)
        self.assertEqual(r["errors"], ["ANT:tv_http_500"])

    def test_handed_to_ownnews_once(self):
        job.run(SLOT, state_path=self.state, tv=FakeTV(), stocks=STOCKS)
        cal = {}
        later = SLOT + dt.timedelta(minutes=1)
        self.assertEqual(len(job.rows_to_publish(cal, later, state_path=self.state)), 2)
        self.assertEqual(job.rows_to_publish(cal, later, state_path=self.state), [])

    def test_switch_off_makes_no_request(self):
        original_on, original_run = job.TA_PREMARKET_ON, job.run
        called = []
        job.TA_PREMARKET_ON = False
        job.run = lambda *a, **k: called.append(1) or {"status": "x"}
        try:
            self.assertEqual(job.main(), 0)
        finally:
            job.TA_PREMARKET_ON, job.run = original_on, original_run
        self.assertEqual(called, [])


class PopularRankingTest(unittest.TestCase):
    def test_parse_keeps_provider_order_and_ignores_prices(self):
        records = [{"rank": "1", "stk_cd": "ANT", "stk_nm": "앤트로픽", "stex_tp": "ND", "curr_pric": "155.07"},
                   {"rank": "2", "stk_cd": "TQQQ", "stk_nm": "프로셰어즈", "stex_tp": "NA"},
                   {"rank": "3", "stk_cd": "ANT", "stk_nm": "앤트로픽", "stex_tp": "ND"},
                   {"rank": "4", "stk_cd": "BAD CODE", "stk_nm": "x", "stex_tp": "ND"},
                   {"rank": "5", "stk_cd": "NVDA", "stk_nm": "엔비디아", "stex_tp": "ND"}]
        rows = rankings.parse_popular(records, 5)
        self.assertEqual([r["symbol"] for r in rows], ["ANT", "TQQQ", "NVDA"])
        self.assertEqual(rows[1], {"rank": 2, "symbol": "TQQQ", "name": "프로셰어즈", "exchange": "NA"})

    def test_fetch_one_request_today(self):
        sent = []

        class Response:
            status_code = 200

            def json(self):
                return {"return_code": 0, "result_list": [{"rank": "1", "stk_cd": "ANT", "stk_nm": "앤트로픽", "stex_tp": "ND"}]}

        def post(url, json, headers, timeout, allow_redirects):
            sent.append((url, json, headers["api-id"]))
            return Response()

        rows = rankings.fetch_us_popular_top(5, token="t", post=post)
        self.assertEqual(rows[0]["symbol"], "ANT")
        self.assertEqual(sent, [("https://api.kiwoom.com/api/us/rkinfo", {"svc_type": "B284"}, "usa01980")])
        with self.assertRaises(ValueError):
            rankings.fetch_us_popular_top(5, svc_type="X", token="t", post=post)


if __name__ == "__main__":
    unittest.main()
