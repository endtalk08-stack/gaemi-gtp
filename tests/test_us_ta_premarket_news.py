import datetime as dt
import tempfile
import unittest
from pathlib import Path

import backend.us_ta_premarket_news as job
from backend.providers import kiwoom_us_rankings as rankings

UTC = dt.timezone.utc
DAY = dt.date(2026, 12, 18)
SLOT = dt.datetime(2026, 12, 18, 14, 1, tzinfo=UTC)        # 09:01 New York (UTC-5)

# Anthropic's real daily answer of 2026-12-19 (KST), the fields the counting uses.
ANT = {"ADX": None, "ADX+DI": 37.363635443662645, "ADX+DI[1]": 31.39102807986244, "ADX-DI": 8.726884188563565,
       "ADX-DI[1]": 9.92397171149015, "AO": None, "AO[1]": None, "AO[2]": None, "CCI20": 164.16964466542456,
       "CCI20[1]": 123.28357608083023, "EMA10": 128.86526942360314, "EMA100": None, "EMA20": 115.03632142857144,
       "EMA200": None, "EMA30": None, "EMA50": None, "MACD.macd": None, "MACD.signal": None,
       "Mom": 29.069999999999993, "Mom[1]": 16.459999999999994, "RSI": 78.42402926221955, "RSI[1]": 72.6089485498817,
       "Rec.BBPower": 0, "Rec.HullMA9": 1, "Rec.Ichimoku": None, "Rec.Stoch.RSI": 0, "Rec.UO": None, "Rec.VWMA": 1,
       "Rec.WR": 0, "Recommend.All": 0.5714285714285714, "Recommend.MA": 1, "Recommend.Other": 0.14285714285714285,
       "SMA10": 126.519, "SMA100": None, "SMA20": 113.71724999999999, "SMA200": None, "SMA30": None, "SMA50": None,
       "Stoch.D": 93.95248334269246, "Stoch.K": 95.52624543302875, "close": 155.07}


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
    def test_counts_match_tradingview_screen(self):
        # TradingView's ANT daily screen (owner's picture): oscillators 0·6·1, moving averages 0·0·6, summary 0·6·7.
        osc, ma = job.votes(ANT)
        self.assertEqual((osc.count(-1), osc.count(0), osc.count(1)), (0, 6, 1))
        self.assertEqual((ma.count(-1), ma.count(0), ma.count(1)), (0, 0, 6))
        self.assertEqual(job.counts(ANT), {"buy": 7, "neutral": 6, "sell": 0})
        # the counts reproduce TradingView's own scores
        self.assertAlmostEqual((osc.count(1) - osc.count(-1)) / len(osc), ANT["Recommend.Other"])
        self.assertAlmostEqual((ma.count(1) - ma.count(-1)) / len(ma), ANT["Recommend.MA"])

    def test_owner_template(self):
        self.assertEqual(job.sentence("앤트로픽", ANT, {"rtc": 160.2, "rchp": 3.31}),
                         "장전 개미 인기종목 앤트로픽의 일봉 기술적 신호는 스트롱 바이다. "
                         "트레이딩뷰 자료에 따르면 바이 7개, 뉴트럴 6개, 셀 0개다. "
                         "RSI 78이고, 20일 이동평균선보다 36% 위에 있다. 종합 점수는 0.57이다.")

    def test_missing_parts_and_endings(self):
        self.assertTrue(job.sentence("앤트로픽", dict(ANT, SMA20=None)).endswith("셀 0개다. RSI 78이다. 종합 점수는 0.57이다."))
        self.assertTrue(job.sentence("앤트로픽", dict(ANT, RSI=None)).endswith("셀 0개다. 20일 이동평균선보다 36% 위에 있다. 종합 점수는 0.57이다."))
        self.assertIsNone(job.sentence("애플", {"RSI": 45.4}))
        self.assertIn("신호는 뉴트럴이다.", job.sentence("애플", {"Recommend.All": -0.07, "RSI": 45.4}))
        self.assertIn("신호는 셀이다.", job.sentence("애플", {"Recommend.All": -0.3}))
        below = {"Recommend.All": -0.0667, "RSI": 45.36, "SMA20": 344.898, "close": 337.76}
        self.assertTrue(job.sentence("애플", below).endswith("RSI 45이고, 20일 이동평균선보다 2% 아래에 있다. 종합 점수는 -0.07이다."))
        text = job.sentence("앤트로픽", ANT, {"rtc": 160.2, "rchp": 3.31})
        self.assertTrue(job.sentence("애플", {"Recommend.All": 0.07}).endswith("종합 점수는 0.07이다."))
        self.assertTrue(job.sentence("애플", {"Recommend.All": -0.001}).endswith("종합 점수는 0.00이다."))
        for word in ("전날보다", "현재가", "테크니컬즈", "'"):
            self.assertNotIn(word, text)

    def test_signal_words_as_on_tradingview(self):
        self.assertEqual([job.signal(x) for x in (0.6, 0.5, 0.1, 0.02, -0.1, -0.5, -0.6)],
                         ["스트롱 바이", "바이", "바이", "뉴트럴", "셀", "셀", "스트롱 셀"])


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
        self.assertTrue(rows[0]["title"].startswith("장전 개미 인기종목 앤트로픽의 일봉 기술적 신호는 스트롱 바이다."))
        self.assertNotIn("keyword", rows[0])
        self.assertEqual(rows[0]["issues"], ["기술적 신호 스트롱 바이"])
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

    def test_handed_to_ownnews_once_with_five_real_minutes_between_articles(self):
        job.run(SLOT, state_path=self.state, tv=FakeTV(), stocks=STOCKS)
        cal = {}
        at = lambda minutes: SLOT + dt.timedelta(minutes=minutes)
        self.assertEqual(job.rows_to_publish(cal, at(-1), state_path=self.state), [])
        first = job.rows_to_publish(cal, at(1), state_path=self.state)
        self.assertEqual([row["tickers"][0] for row in first], ["ANT"])
        self.assertEqual(first[0]["published_at"], at(1).isoformat())
        self.assertEqual(job.rows_to_publish(cal, at(5), state_path=self.state), [])
        second = job.rows_to_publish(cal, at(6), state_path=self.state)
        self.assertEqual([row["tickers"][0] for row in second], ["NVDA"])
        self.assertEqual(job.rows_to_publish(cal, at(20), state_path=self.state), [])

    def test_delayed_handoff_never_dumps_queue_or_releases_after_open(self):
        job.run(SLOT, state_path=self.state, tv=FakeTV(), stocks=STOCKS)
        cal = {}
        first = job.rows_to_publish(cal, SLOT + dt.timedelta(minutes=26), state_path=self.state)
        self.assertEqual(len(first), 1)
        self.assertEqual(job.rows_to_publish(cal, SLOT + dt.timedelta(minutes=31), state_path=self.state), [])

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
