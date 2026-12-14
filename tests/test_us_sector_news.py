import datetime as dt
import tempfile
import unittest
from pathlib import Path

import backend.us_sector_news as job

DAY = dt.date(2026, 12, 15)
ETFS = ("SOXX", "XLK", "XLC", "XLY", "IBIT", "XLI", "XLE", "XLF", "XLV", "XLP")


def at(hour, minute):
    # December: New York is UTC-5.
    return dt.datetime(2026, 12, 15, hour + 5, minute, tzinfo=dt.timezone.utc)


def heatmap(rates, stocks=None):
    return {"etf_quotes": [{"symbol": s, "change_pct": rates[s]} for s in ETFS if s in rates],
            "items": [{"key": "semiconductors", "stocks": [{"symbol": k, "change_pct": v}
                                                         for k, v in (stocks or {}).items()]}]}


class SlotTest(unittest.TestCase):
    def test_hourly_slots_new_york_time(self):
        self.assertIsNone(job.slot_for(at(9, 45)))
        self.assertEqual(job.slot_for(at(10, 30)), "10:30")
        self.assertEqual(job.slot_for(at(10, 49)), "10:30")
        self.assertIsNone(job.slot_for(at(10, 50)))
        self.assertEqual(job.slot_for(at(15, 31)), "15:30")
        self.assertIsNone(job.slot_for(at(16, 30)))

    def test_summer_time_follows_new_york(self):
        july = dt.datetime(2026, 7, 15, 14, 30, tzinfo=dt.timezone.utc)   # 10:30 EDT
        self.assertEqual(job.slot_for(july), "10:30")


class RulesTest(unittest.TestCase):
    def row(self, pct, rank):
        return {"key": "energy", "name": "에너지", "change_pct": pct, "rank": rank, "stocks": []}

    def test_priority_and_rules(self):
        self.assertEqual(job.keyword_for(self.row(1.0, 1), 10, None, []), "top")
        self.assertEqual(job.keyword_for(self.row(-1.0, 10), 10, None, []), "bottom")
        self.assertEqual(job.keyword_for(self.row(0.6, 4), 10, {"change_pct": 0.1, "rank": 8}, [0.1]), "jump_up")
        self.assertEqual(job.keyword_for(self.row(-0.4, 7), 10, {"change_pct": 0.3, "rank": 4}, [0.3]), "jump_down")
        self.assertEqual(job.keyword_for(self.row(0.2, 5), 10, {"change_pct": -0.3, "rank": 6}, [-0.3]), "turn_up")
        self.assertEqual(job.keyword_for(self.row(-0.2, 5), 10, {"change_pct": 0.3, "rank": 6}, [0.3]), "turn_down")
        self.assertIsNone(job.keyword_for(self.row(0.05, 5), 10, {"change_pct": -0.3, "rank": 6}, [-0.3]))
        self.assertEqual(job.keyword_for(self.row(0.4, 5), 10, {"change_pct": 0.3, "rank": 5}, [0.2, 0.3]), "streak_up")
        self.assertIsNone(job.keyword_for(self.row(0.4, 5), 10, {"change_pct": 0.3, "rank": 5}, [0.3]))
        self.assertEqual(job.keyword_for(self.row(-0.4, 5), 10, {"change_pct": -0.3, "rank": 5}, [-0.2, -0.3]), "streak_down")
        # 1위 wins over a rank jump.
        self.assertEqual(job.keyword_for(self.row(1.0, 1), 10, {"change_pct": 0.1, "rank": 6}, [0.1]), "top")

    def test_sentences(self):
        row = {"name": "반도체", "change_pct": 2.1, "rank": 1,
               "stocks": [{"name": "엔비디아", "change_pct": 3.4}, {"name": "인텔", "change_pct": -1.0}]}
        self.assertEqual(job.sentence(row, "top", 10, None),
                         "반도체 업종이 2.1% 올라 10개 업종 중 1위다. 엔비디아(+3.4%)가 상승을 이끌었다.")
        row = {"name": "에너지", "change_pct": 0.6, "rank": 4, "stocks": []}
        self.assertEqual(job.sentence(row, "jump_up", 10, {"rank": 8}),
                         "에너지 업종은 한 시간 전 8위에서 4위로 올랐다(+0.6%).")
        row = {"name": "필수소비재", "change_pct": -0.9, "rank": 10,
               "stocks": [{"name": "코스트코", "change_pct": -2.0}]}
        self.assertEqual(job.sentence(row, "bottom", 10, None),
                         "필수소비재 업종은 0.9% 내려 10개 업종 중 꼴찌다. 코스트코(-2.0%)가 하락을 이끌었다.")
        row = {"name": "금융", "change_pct": 0.2, "rank": 5, "stocks": [{"name": "JP모건", "change_pct": 0.5}]}
        self.assertEqual(job.sentence(row, "turn_up", 10, {"rank": 6}),
                         "금융 업종은 하락에서 상승으로 전환했다(+0.2%). JP모건(+0.5%)이 상승을 이끌었다.")


class RunTest(unittest.TestCase):
    def setUp(self):
        self.state = Path(tempfile.mkdtemp()) / "state.json"
        self.uploads = []
        self.fetches = 0

    def run_at(self, now, rates, stocks=None):
        def fetch():
            self.fetches += 1
            return heatmap(rates, stocks)
        return job.run(now, state_path=self.state, fetcher=fetch, uploader=self.uploads.append,
                       trading_day=lambda _now: DAY)

    def test_not_due_outside_slots_and_no_fetch(self):
        self.assertEqual(self.run_at(at(11, 0), {})["status"], "not_due")
        self.assertEqual(self.fetches, 0)

    def test_closed_day(self):
        result = job.run(at(10, 30), state_path=self.state, fetcher=lambda: {}, uploader=self.uploads.append,
                         trading_day=lambda _now: None)
        self.assertEqual(result["status"], "closed")

    def test_waits_for_enough_quotes_then_retries(self):
        self.assertEqual(self.run_at(at(10, 30), {"SOXX": 1.0})["status"], "waiting_quotes")
        self.assertEqual(self.uploads, [])
        rates = {s: 0.1 * i for i, s in enumerate(ETFS)}
        self.assertEqual(self.run_at(at(10, 31), rates)["status"], "published")
        self.assertEqual(self.run_at(at(10, 32), rates)["status"], "not_due")   # once per slot

    def test_hourly_article_and_sector_keywords(self):
        first = {"SOXX": 2.0, "XLK": 1.0, "XLC": 0.8, "XLY": 0.6, "IBIT": 0.4,
                 "XLI": 0.3, "XLE": -0.2, "XLF": -0.3, "XLV": -0.5, "XLP": -0.9}
        self.run_at(at(10, 30), first, {"NVDA": 3.4, "INTC": -1.0})
        payload = self.uploads[-1]
        item = payload["items"][0]
        self.assertEqual(item["category"], "ETF")
        self.assertEqual(item["source"], "개미지티피")
        self.assertEqual(item["article_format"], "sector_hourly")
        self.assertEqual(item["issues"], ["반도체 업종 1위", "필수소비재 업종 꼴찌"])
        self.assertTrue(item["summary"].startswith("반도체 업종이 2.0% 올라 10개 업종 중 1위다. 엔비디아(+3.4%)가"))
        self.assertEqual(item["tickers"], [])
        second = dict(first, XLE=0.9, XLF=0.1)
        self.run_at(at(11, 30), second, {"NVDA": 3.0})
        payload = self.uploads[-1]
        self.assertEqual(len(payload["items"]), 2)
        issues = payload["items"][0]["issues"]
        self.assertIn("에너지 순위 급상승", issues)
        self.assertIn("금융 상승 전환", issues)
        sectors = {row["key"]: row for row in payload["sectors"]["items"]}
        self.assertEqual(sectors["energy"]["keyword"], "에너지 순위 급상승")
        self.assertEqual(sectors["theme_semiconductors"]["keyword"], "반도체 업종 1위")
        self.assertEqual(payload["sectors"]["slot"], "11:30")
        self.run_at(at(12, 30), second)
        sectors = {row["key"]: row for row in self.uploads[-1]["sectors"]["items"]}
        self.assertEqual(sectors["information_technology"]["keyword"], "정보기술 연속 강세")

    def test_new_day_resets_hourly_history(self):
        rates = {s: 0.1 * i for i, s in enumerate(ETFS)}
        self.run_at(at(15, 30), rates)
        nxt = dt.datetime(2026, 12, 16, 15, 30, tzinfo=dt.timezone.utc)
        job.run(nxt, state_path=self.state, fetcher=lambda: heatmap(rates), uploader=self.uploads.append,
                trading_day=lambda _now: dt.date(2026, 12, 16))
        self.assertEqual(self.uploads[-1]["sectors"]["day"], "2026-12-16")
        self.assertEqual(len(self.uploads[-1]["items"]), 2)


if __name__ == "__main__":
    unittest.main()
