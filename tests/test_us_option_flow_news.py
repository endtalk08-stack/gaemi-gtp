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
    """MSFT call: open interest 1,089; volume given per call to snapshots()."""
    def __init__(self, volumes=(44023,), fail=()):
        self.calls = 0
        self.volumes = list(volumes)
        self.fail = set(fail)
        self.oi_reads = 0

    def open_interest(self, symbol, from_day):
        self.calls += 1
        self.oi_reads += 1
        return {"MSFT270219C00480000": (1089.0, "2026-12-16")} if symbol == "MSFT" else {}

    def snapshots(self, symbol, from_day):
        self.calls += 1
        if symbol in self.fail:
            raise RuntimeError("alpaca_http_500")
        if symbol != "MSFT":
            return {}
        volume = self.volumes.pop(0) if len(self.volumes) > 1 else self.volumes[0]
        return {"MSFT270219C00480000": bar(volume, 13.41), "MSFT270219C00500000": bar(800, 2.0)}


def top20_file(path, symbols, captured):
    path.write_text(json.dumps({"captured_at": captured.isoformat(),
                                "items": [{"rank": i + 1, "symbol": s} for i, s in enumerate(symbols)]}))


class SessionTimingTest(unittest.TestCase):
    def test_regular_session_only(self):
        # 2026-12-17 New York = UTC-5
        self.assertIsNone(job.session_now(dt.datetime(2026, 12, 17, 14, 40, tzinfo=UTC)))   # 09:40
        self.assertEqual(job.session_now(dt.datetime(2026, 12, 17, 14, 45, tzinfo=UTC)), SESSION)
        self.assertEqual(job.session_now(dt.datetime(2026, 12, 17, 21, 20, tzinfo=UTC)), SESSION)  # 16:20
        self.assertIsNone(job.session_now(dt.datetime(2026, 12, 17, 21, 30, tzinfo=UTC)))

    def test_weekend_and_christmas(self):
        self.assertIsNone(job.session_now(dt.datetime(2026, 12, 19, 16, 0, tzinfo=UTC)))
        self.assertIsNone(job.session_now(dt.datetime(2026, 12, 25, 16, 0, tzinfo=UTC)))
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
        candidates = sorted(o for o, s in snaps.items() if job.is_candidate(o, s, SESSION))
        self.assertEqual(candidates, ["MSFT270115C00510000", "MSFT270115C00520000", "MSFT270115C00540000",
                                      "MSFT270115P00400000", "MSFT270219C00480000"])

    def test_top20_file(self):
        d = Path(tempfile.mkdtemp())
        now = dt.datetime(2026, 12, 17, 16, 0, tzinfo=UTC)
        top20_file(d / "t.json", ["S%d" % i for i in range(25)], now - dt.timedelta(minutes=5))
        self.assertEqual(job.read_top20(d / "t.json", now), (["S%d" % i for i in range(20)], None))
        self.assertEqual(job.read_top20(d / "t.json", now + dt.timedelta(minutes=40)), (None, "top20_stale"))
        self.assertEqual(job.read_top20(d / "missing.json", now), (None, "top20_unavailable"))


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
        now = dt.datetime(2026, 12, 17, 17, 10, tzinfo=UTC)
        row = job.build_row(hit, SESSION, now)
        self.assertEqual(row["title"], "마이크로소프트 2027년 2월 19일 만기, 행사가 480달러 "
                         "콜옵션이 44,023계약 거래됐다. 거래 전 미결제약정 1,089계약의 약 40배이며, "
                         "지금까지 거래 금액은 약 5,900만 달러다.")
        self.assertRegex(row["id"], r"^[a-f0-9]{16}$")
        self.assertEqual((row["source"], row["category"], row["keyword"], row["tickers"]),
                         ("개미지티피", "수급", "콜옵션 대량 거래", ["MSFT"]))
        for word in ("샀", "매수", "베팅", "전망", "상승", "하락"):
            self.assertNotIn(word, row["title"] + row["keyword"] + "".join(row["issues"]))

    def test_put_and_same_year_expiry(self):
        hit = {"symbol": "NVDA", "contract": "NVDA261231P00215500", "expiry": "2026-12-31", "right": "P",
               "strike": 215.5, "volume": 20442, "open_interest": 3000, "open_interest_date": "2026-12-16",
               "amount_usd": 159_350_000.0}
        row = job.build_row(hit, SESSION, dt.datetime(2026, 12, 17, 17, 10, tzinfo=UTC))
        self.assertTrue(row["title"].startswith("엔비디아 12월 31일 만기, 행사가 215.5달러 풋옵션이 20,442계약"))
        self.assertIn("약 7배", row["title"])
        nvda_2027 = dict(hit, contract="NVDA270115P00215000", expiry="2027-01-15", strike=215.0)
        self.assertTrue(job.build_row(nvda_2027, SESSION, dt.datetime(2026, 12, 17, 17, 10, tzinfo=UTC))["title"]
                        .startswith("엔비디아 2027년 1월 15일 만기, 행사가 215달러 풋옵션이"))


class RunAndHandOffTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.state = self.dir / "state.json"
        self.top = self.dir / "top20.json"
        self.now = dt.datetime(2026, 12, 17, 15, 0, tzinfo=UTC)       # 10:00 New York
        top20_file(self.top, ["NVDA", "MSFT"] + ["S%d" % i for i in range(18)], self.now - dt.timedelta(minutes=3))

    def run_at(self, minutes, client):
        return job.run(self.now + dt.timedelta(minutes=minutes), state_path=self.state, top20_path=self.top,
                       client=client)

    def test_published_the_first_time_it_passes_then_never_again(self):
        # 10:00 under 5x (5,000 contracts but 4.6x); 10:10 passes; 10:20 still passes but already published.
        client = FakeClient(volumes=[5000, 6000, 9000])
        self.assertEqual(self.run_at(0, client)["new"], 0)
        self.assertEqual(self.run_at(10, client)["new"], 1)
        self.assertEqual(self.run_at(20, client)["new"], 0)
        self.assertEqual(client.oi_reads, 1)            # open interest read once for the day
        rows = job.read_state(self.state)["rows"]
        self.assertEqual(len(rows), 1)
        self.assertIn("6,000계약", rows[0]["title"])
        self.assertIn("약 6배", rows[0]["title"])

    def test_one_news_item_per_stock_per_day(self):
        class TwoContracts(FakeClient):
            scanned = []
            def open_interest(self, symbol, from_day):
                self.calls += 1
                self.oi_reads += 1
                return {"MSFT270219C00480000": (1089.0, "2026-12-16"),
                        "MSFT270219P00400000": (1000.0, "2026-12-16")} if symbol == "MSFT" else {}
            def snapshots(self, symbol, from_day):
                self.calls += 1
                self.scanned.append(symbol)
                if symbol != "MSFT":
                    return {}
                return {"MSFT270219C00480000": bar(44023, 13.41),     # 40x, bigger amount
                        "MSFT270219P00400000": bar(9000, 2.0)}        # 9x, put
        client = TwoContracts()
        self.assertEqual(self.run_at(0, client)["new"], 1)          # call and put pass; one item
        rows = job.read_state(self.state)["rows"]
        self.assertEqual(rows[0]["option"]["contract"], "MSFT270219C00480000")
        client.scanned.clear()
        self.assertEqual(self.run_at(10, client)["new"], 0)
        self.assertNotIn("MSFT", client.scanned)                     # not scanned again today
        self.assertEqual(job.read_state(self.state)["days"]["2026-12-17"]["stocks"], ["MSFT"])

    def test_restart_does_not_repeat(self):
        self.run_at(0, FakeClient())
        again = self.run_at(10, FakeClient())        # new process, state from file
        self.assertEqual((again["new"], again["published_today"]), (0, 1))

    def test_outside_session_and_stale_rank(self):
        self.assertEqual(job.run(dt.datetime(2026, 12, 17, 22, 0, tzinfo=UTC), state_path=self.state,
                                 top20_path=self.top, client=FakeClient())["status"], "not_due")
        stale = self.run_at(60, FakeClient())
        self.assertEqual((stale["status"], stale["errors"]), ("skipped", ["top20_stale"]))

    def test_one_symbol_failing_does_not_stop_others(self):
        result = self.run_at(0, FakeClient(fail={"NVDA"}))
        self.assertEqual((result["new"], result["errors"]), (1, ["NVDA:alpaca_http_500"]))

    def test_handed_to_ownnews_once(self):
        self.run_at(0, FakeClient())
        later = self.now + dt.timedelta(minutes=1)
        cal_state = {}
        rows = job.rows_to_publish(cal_state, later, state_path=self.state)
        self.assertEqual([r["tickers"] for r in rows], [["MSFT"]])
        self.assertEqual(job.rows_to_publish(cal_state, later, state_path=self.state), [])
        self.assertEqual(job.rows_to_publish({}, self.now + dt.timedelta(hours=25), state_path=self.state), [])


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
