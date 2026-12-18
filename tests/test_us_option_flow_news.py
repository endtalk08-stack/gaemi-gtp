import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

import backend.us_option_flow_news as job
from backend import us_econ_calendar as calendar

UTC = dt.timezone.utc
SESSION = dt.date(2026, 12, 17)


def bar(volume, vwap, day="2026-12-17"):
    return {"dailyBar": {"t": day + "T05:00:00Z", "v": volume, "vw": vwap, "c": vwap}}


class FakeClient:
    def __init__(self, bars_fail=False):
        self.calls = 0
        self.bars_fail = bars_fail

    def dollar_volume(self, symbols, session):
        self.calls += 1
        if self.bars_fail:
            raise RuntimeError("alpaca_http_403")
        return {s: 1e9 * (100 - i) for i, s in enumerate(symbols)}

    def open_interest(self, symbol, from_day):
        self.calls += 1
        return {"MSFT270219C00480000": (1089.0, "2026-12-16")} if symbol == "MSFT" else {}

    def snapshots(self, symbol, from_day):
        self.calls += 1
        return {"MSFT270219C00480000": bar(44023, 13.41)} if symbol == "MSFT" else {}


def top100(symbols):
    return {"items": [{"rank": i + 1, "symbol": s} for i, s in enumerate(symbols)]}


class SessionTimingTest(unittest.TestCase):
    def test_after_new_york_close(self):
        self.assertEqual(job.session_to_process(dt.datetime(2026, 12, 17, 22, 30, tzinfo=UTC)), SESSION)

    def test_not_before_17_new_york(self):
        self.assertIsNone(job.session_to_process(dt.datetime(2026, 12, 17, 21, 30, tzinfo=UTC)))

    def test_catch_up_until_next_morning(self):
        self.assertEqual(job.session_to_process(dt.datetime(2026, 12, 18, 13, 0, tzinfo=UTC)), SESSION)
        self.assertIsNone(job.session_to_process(dt.datetime(2026, 12, 18, 14, 30, tzinfo=UTC)))

    def test_weekend_keeps_friday(self):
        self.assertEqual(job.session_to_process(dt.datetime(2026, 12, 19, 15, 0, tzinfo=UTC)),
                         dt.date(2026, 12, 18))

    def test_christmas_is_skipped(self):
        self.assertEqual(job.next_trading_day(dt.date(2026, 12, 24)), dt.date(2026, 12, 28))


class SelectionTest(unittest.TestCase):
    def test_rule(self):
        snaps = {
            "MSFT270219C00480000": bar(44023, 13.41),      # 40x, kept
            "MSFT270115P00400000": bar(5000, 2.0),        # exactly 5x and 5,000, kept
            "MSFT261218C00480000": bar(90000, 1.0),       # expires next trading day, skipped
            "MSFT270115C00500000": bar(4999, 1.0),        # under 5,000 contracts
            "MSFT270115C00510000": bar(9000, 1.0),        # open interest dated the session itself
            "MSFT270115C00520000": bar(9000, 1.0),        # no open interest
            "MSFT270115C00530000": bar(9000, 1.0, "2026-12-16"),  # bar from another day
            "MSFT270115C00540000": bar(9000, 1.0),        # only 4.5x
        }
        oi = {"MSFT270219C00480000": (1089.0, "2026-12-16"), "MSFT270115P00400000": (1000.0, "2026-12-16"),
              "MSFT261218C00480000": (10.0, "2026-12-16"), "MSFT270115C00500000": (100.0, "2026-12-16"),
              "MSFT270115C00510000": (10.0, "2026-12-17"), "MSFT270115C00520000": (None, "2026-12-16"),
              "MSFT270115C00530000": (10.0, "2026-12-16"), "MSFT270115C00540000": (2000.0, "2026-12-16")}
        hits = job.select_hits("MSFT", snaps, oi, SESSION)
        self.assertEqual(sorted(h["contract"] for h in hits), ["MSFT270115P00400000", "MSFT270219C00480000"])
        put = next(h for h in hits if h["right"] == "P")
        self.assertEqual((put["expiry"], put["strike"], put["amount_usd"]), ("2027-01-15", 400.0, 1_000_000.0))

    def test_top20_by_dollar_volume_inside_top100(self):
        symbols = ["S%d" % i for i in range(30)]
        dv = {s: float(i) for i, s in enumerate(symbols)}
        top, basis = job.top_symbols(top100(symbols), dv)
        self.assertEqual((top[0], len(top), basis), ("S29", 20, "alpaca_sip_dollar_volume"))

    def test_falls_back_to_kiwoom_ranks(self):
        symbols = ["S%d" % i for i in range(30)]
        top, basis = job.top_symbols(top100(symbols), {})
        self.assertEqual((top, basis), (symbols[:20], "kiwoom_top100_rank"))


class TextTest(unittest.TestCase):
    def test_amounts(self):
        self.assertEqual(job.amount_text(159_350_000), "약 1억 5,900만 달러")
        self.assertEqual(job.amount_text(59_034_000), "약 5,900만 달러")
        self.assertEqual(job.amount_text(3_420_000), "약 340만 달러")
        self.assertEqual(job.amount_text(200_000_000), "약 2억 달러")

    def test_fact_only_row(self):
        hit = {"symbol": "MSFT", "contract": "MSFT270219C00480000", "expiry": "2027-02-19", "right": "C",
               "strike": 480.0, "volume": 44023, "open_interest": 1089, "open_interest_date": "2026-12-16",
               "amount_usd": 59_034_000.0}
        now = dt.datetime(2026, 12, 17, 22, 7, tzinfo=UTC)
        row = job.build_row(hit, SESSION, now)
        self.assertEqual(row["title"], "12월 17일 미국 장에서 마이크로소프트 2027년 2월 19일 만기, 행사가 480달러 "
                         "콜옵션이 44,023계약 거래됐다. 거래 전 미결제약정 1,089계약의 약 40배이며, "
                         "거래 금액은 약 5,900만 달러다.")
        self.assertRegex(row["id"], r"^[a-f0-9]{16}$")
        self.assertEqual((row["source"], row["category"], row["keyword"], row["tickers"]),
                         ("개미지티피", "수급", "콜옵션 대량 거래", ["MSFT"]))
        for word in ("샀", "매수", "베팅", "전망", "상승", "하락"):
            self.assertNotIn(word, row["title"] + row["keyword"] + "".join(row["issues"]))

    def test_put_and_same_year_expiry(self):
        hit = {"symbol": "NVDA", "contract": "NVDA261231P00215500", "expiry": "2026-12-31", "right": "P",
               "strike": 215.5, "volume": 20442, "open_interest": 3000, "open_interest_date": "2026-12-16",
               "amount_usd": 159_350_000.0}
        row = job.build_row(hit, SESSION, dt.datetime(2026, 12, 17, 22, 7, tzinfo=UTC))
        self.assertIn("엔비디아 12월 31일 만기, 행사가 215.5달러 풋옵션이 20,442계약", row["title"])
        self.assertIn("약 7배", row["title"])


class RunAndHandOffTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.state = self.dir / "state.json"
        self.top = self.dir / "top100.json"
        self.top.write_text(json.dumps(top100(["NVDA", "MSFT"] + ["S%d" % i for i in range(30)])))

    def test_once_per_session_then_handed_to_ownnews(self):
        now = dt.datetime(2026, 12, 17, 22, 7, tzinfo=UTC)
        result = job.run(now, state_path=self.state, top100_path=self.top, client=FakeClient())
        self.assertEqual((result["status"], result["hits"], result["new"], result["errors"]), ("scanned", 1, 1, []))
        again = job.run(now + dt.timedelta(minutes=15), state_path=self.state, top100_path=self.top,
                        client=FakeClient())
        self.assertEqual(again["status"], "done")
        self.assertEqual(job.run(dt.datetime(2026, 12, 17, 20, 0, tzinfo=UTC), state_path=self.state,
                                 top100_path=self.top, client=FakeClient())["status"], "not_due")

        cal_state = {}
        rows = job.rows_to_publish(cal_state, now + dt.timedelta(minutes=1), state_path=self.state)
        self.assertEqual([r["tickers"] for r in rows], [["MSFT"]])
        self.assertEqual(job.rows_to_publish(cal_state, now + dt.timedelta(minutes=2), state_path=self.state), [])
        self.assertEqual(job.rows_to_publish({}, now + dt.timedelta(hours=25), state_path=self.state), [])

    def test_bar_failure_uses_kiwoom_ranks_and_retries(self):
        now = dt.datetime(2026, 12, 17, 22, 7, tzinfo=UTC)
        result = job.run(now, state_path=self.state, top100_path=self.top, client=FakeClient(bars_fail=True))
        self.assertEqual((result["basis"], result["new"]), ("kiwoom_top100_rank", 1))
        self.assertEqual(result["errors"], ["bars:alpaca_http_403"])
        retry = job.run(now, state_path=self.state, top100_path=self.top, client=FakeClient(bars_fail=True))
        self.assertEqual((retry["status"], retry["new"]), ("scanned", 0))   # same contract is not added twice
        job.run(now, state_path=self.state, top100_path=self.top, client=FakeClient(bars_fail=True))
        self.assertEqual(job.run(now, state_path=self.state, top100_path=self.top,
                                 client=FakeClient(bars_fail=True))["status"], "done")   # stops after 3 tries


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


if __name__ == "__main__":
    unittest.main()
