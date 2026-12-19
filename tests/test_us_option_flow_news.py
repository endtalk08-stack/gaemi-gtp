import datetime as dt
import tempfile
import unittest
from pathlib import Path

import backend.us_option_flow_news as job
from backend import us_econ_calendar as calendar

UTC = dt.timezone.utc
SESSION = dt.date(2026, 12, 17)


def snap(volume, day="2026-12-17"):
    return {"dailyBar": {"t": day + "T05:00:00Z", "v": volume}}


class FakeClient:
    """NVDA: calls/puts given per snapshots() call; the long-dated put is the biggest single contract."""
    def __init__(self, rounds=((700, 300),), fail=(), price=183.2):
        self.calls = 0
        self.rounds = list(rounds)
        self.fail = set(fail)
        self.price = price

    def snapshots(self, symbol, from_day):
        self.calls += 1
        if symbol in self.fail:
            raise RuntimeError("alpaca_http_500")
        if symbol != "NVDA":
            return {}
        calls, puts = self.rounds.pop(0) if len(self.rounds) > 1 else self.rounds[0]
        return {"NVDA261224C00190000": snap(calls), "NVDA261224P00170000": snap(puts // 2),
                "NVDA270521P00070000": snap(puts - puts // 2 + 5000),
                "NVDA261224C00200000": snap(0), "NVDA261224C00210000": snap(9, "2026-12-16")}

    def stock_price(self, symbol):
        self.calls += 1
        return self.price


class SlotTest(unittest.TestCase):
    def test_hourly_slots_on_trading_days(self):
        # 2026-12-17 New York = UTC-5
        self.assertIsNone(job.due_slot(dt.datetime(2026, 12, 17, 15, 40, tzinfo=UTC)))   # 10:40
        self.assertEqual(job.due_slot(dt.datetime(2026, 12, 17, 15, 50, tzinfo=UTC)), (SESSION, "10:45"))
        self.assertIsNone(job.due_slot(dt.datetime(2026, 12, 17, 15, 58, tzinfo=UTC)))   # 10:58
        self.assertEqual(job.due_slot(dt.datetime(2026, 12, 17, 20, 45, tzinfo=UTC)), (SESSION, "15:45"))
        self.assertIsNone(job.due_slot(dt.datetime(2026, 12, 17, 21, 45, tzinfo=UTC)))   # 16:45

    def test_weekend_and_christmas(self):
        self.assertIsNone(job.due_slot(dt.datetime(2026, 12, 19, 16, 50, tzinfo=UTC)))
        self.assertIsNone(job.due_slot(dt.datetime(2026, 12, 25, 16, 50, tzinfo=UTC)))


class NumbersAndTextTest(unittest.TestCase):
    def test_share_and_near_term_top(self):
        vols = job.today_volumes(FakeClient().snapshots("NVDA", SESSION), SESSION)
        self.assertNotIn("NVDA261224C00200000", vols)     # no trade
        self.assertNotIn("NVDA261224C00210000", vols)     # yesterday's bar
        info = job.summarize(vols, SESSION, 183.2)
        self.assertEqual((info["calls"], info["puts"]), (700, 5300))
        self.assertEqual(info["call_pct"], 12)
        # the 2027 put is bigger but more than 30 days out, so the near-term call is "most traded"
        self.assertEqual(info["top"], "NVDA261224C00190000")
        self.assertIsNone(job.summarize(vols, SESSION)["top"])

    def test_far_strike_left_out(self):
        vols = {"TSLA261224P00135000": 30691, "TSLA261221C00400000": 25115, "TSLA261221C00395000": 15493}
        self.assertEqual(job.summarize(vols, SESSION, 393.46)["top"], "TSLA261221C00400000")

    def test_sentence_owner_wording(self):
        info = {"call_pct": 68, "top": "NVDA261224C00190000"}
        self.assertEqual(job.sentence("엔비디아", info, 64, 183.2),
                         "옵션 정보입니다. 엔비디아는 현재 콜 68%, 풋 32%입니다. 한 시간 전보다 콜 쪽으로 4%포인트 "
                         "옮겨갔습니다. 가장 많이 거래된 옵션은 12월 24일 만기 행사가 190달러 콜로, "
                         "지금 주가 183.20달러보다 3.7% 위입니다.")
        put = {"call_pct": 55, "top": "AAPL261221P00330000"}
        text = job.sentence("애플", put, None, 337.98)
        self.assertTrue(text.startswith("옵션 정보입니다. 애플은 현재 콜 55%, 풋 45%입니다. 가장 많이"))
        self.assertIn("행사가 330달러 풋으로, 지금 주가 337.98달러보다 2.4% 아래입니다.", text)
        self.assertIn("한 시간 전과 비슷합니다.", job.sentence("테슬라", {"call_pct": 55}, 54, None))
        self.assertIn("풋 쪽으로 3%포인트", job.sentence("테슬라", {"call_pct": 52}, 55, None))
        self.assertNotIn("기준", job.sentence("테슬라", {"call_pct": 52}, 55, None))


class RunAndHandOffTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = Path(self.tmp.name) / "state.json"
        self.first = dt.datetime(2026, 12, 17, 15, 46, tzinfo=UTC)    # 10:46 New York

    def tearDown(self):
        self.tmp.cleanup()

    def test_one_row_per_symbol_per_slot_and_hour_comparison(self):
        client = FakeClient(rounds=((600, 400), (700, 300)))
        r1 = job.run(self.first, state_path=self.state, client=client, symbols=["NVDA"])
        self.assertEqual(r1["new"], 1)
        self.assertEqual(job.run(self.first + dt.timedelta(minutes=5), state_path=self.state,
                                 client=client, symbols=["NVDA"])["status"], "done")
        r2 = job.run(self.first + dt.timedelta(hours=1), state_path=self.state, client=client, symbols=["NVDA"])
        self.assertEqual(r2["new"], 1)
        rows = job.read_state(self.state)["rows"]
        self.assertNotIn("한 시간 전", rows[0]["title"])
        self.assertEqual(rows[0]["category"], "수급")
        self.assertEqual(rows[0]["article_format"], "option_flow")
        self.assertEqual(rows[1]["option"]["previous_call_pct"], rows[0]["option"]["call_pct"])
        self.assertNotEqual(rows[0]["id"], rows[1]["id"])

    def test_outside_slot_makes_no_request(self):
        client = FakeClient()
        self.assertEqual(job.run(dt.datetime(2026, 12, 17, 16, 0, tzinfo=UTC), state_path=self.state,
                                 client=client)["status"], "not_due")
        self.assertEqual(client.calls, 0)

    def test_one_symbol_failing_does_not_stop_others(self):
        result = job.run(self.first, state_path=self.state, client=FakeClient(fail={"TSLA"}),
                         symbols=["TSLA", "NVDA"])
        self.assertEqual(result["new"], 1)
        self.assertEqual(result["errors"], ["TSLA:alpaca_http_500"])

    def test_handed_to_ownnews_once(self):
        job.run(self.first, state_path=self.state, client=FakeClient(), symbols=["NVDA"])
        later = self.first + dt.timedelta(minutes=1)
        cal_state = {}
        rows = job.rows_to_publish(cal_state, later, state_path=self.state)
        self.assertEqual([r["tickers"] for r in rows], [["NVDA"]])
        self.assertEqual(job.rows_to_publish(cal_state, later, state_path=self.state), [])
        self.assertEqual(job.rows_to_publish({}, self.first + dt.timedelta(hours=25), state_path=self.state), [])


class OwnNewsRoomTest(unittest.TestCase):
    def test_option_rows_do_not_push_other_own_news_out(self):
        now = dt.datetime(2026, 12, 17, 22, 7, tzinfo=UTC)
        others = [{"id": "%016x" % i, "category": "실적", "title": "t",
                   "published_at": (now - dt.timedelta(minutes=10 + i)).isoformat()} for i in range(calendar.NEWS_KEEP)]
        options = [{"id": "%016x" % (1000 + i), "category": "수급", "article_format": "option_flow", "title": "o",
                    "published_at": now.isoformat()} for i in range(30)]
        state = {"news": others}
        uploads = []
        calendar.add_news(state, options, now, lambda payload, key: uploads.append(key))
        self.assertEqual(len(state["news"]), calendar.NEWS_KEEP + 30)
        self.assertEqual(uploads, [calendar.NEWS_KEY])


class SwitchedOffTest(unittest.TestCase):
    def test_off_main_makes_no_request(self):
        self.assertFalse(job.OPTION_FLOW_ON)
        called = []
        original = job.run
        job.run = lambda *a, **k: called.append(1) or {"status": "ok"}
        try:
            self.assertEqual(job.main(), 0)
        finally:
            job.run = original
        self.assertEqual(called, [])

    def test_off_removes_published_option_rows_only(self):
        now = dt.datetime(2026, 12, 18, 16, 0, tzinfo=UTC)
        state = {"news": [{"id": "a", "category": "수급", "article_format": "option_flow"},
                          {"id": "b", "category": "실적"},
                          {"id": "c", "category": "수급", "article_format": "option_flow"}]}
        uploads = []
        removed = calendar.remove_option_flow_news(state, now, lambda payload, key: uploads.append(payload))
        self.assertEqual(removed, 2)
        self.assertEqual([r["id"] for r in state["news"]], ["b"])
        self.assertEqual([[r["id"] for r in p["items"]] for p in uploads], [["b"]])
        self.assertEqual(calendar.remove_option_flow_news(state, now, lambda payload, key: uploads.append(payload)), 0)


if __name__ == "__main__":
    unittest.main()
