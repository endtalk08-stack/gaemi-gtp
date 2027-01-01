import datetime as dt
import unittest
from urllib.error import HTTPError

from backend.kr_popular_surge import KST, PUBLIC_KEY, SurgePublisher
from backend.broadcast_kr_popular import snapshot


class SurgeTests(unittest.TestCase):
    def setUp(self):
        self.now = dt.datetime(2026, 12, 22, 10, 29, tzinfo=KST)
        self.storage = None
        self.writes = []
        self.lookups = []
        self.info = dict(code="054920", name="한컴위드", regDay="19990924")
        self.quote = dict(stk_cd="054920", stk_nm="한컴위드", upl_pric="+1300")
        self.p = self.publisher()

    def publisher(self):
        def read(key):
            self.assertEqual(key, PUBLIC_KEY)
            if self.storage is None:
                raise HTTPError("https://storage.example", 404, "", None, None)
            return self.storage

        def write(payload, key):
            self.assertEqual(key, PUBLIC_KEY)
            self.storage = payload
            self.writes.append(payload)

        def lookup(api_id, ticker, token):
            self.assertEqual(token, "test")
            self.lookups.append((api_id, ticker))
            if api_id == "ka10100":
                return {**self.info, "code": self.info.get("code", ticker)}
            if api_id == "ka10001":
                return self.quote
            raise AssertionError(api_id)

        return SurgePublisher(read, write, lookup, sleep=lambda _: None)

    def ingest(self, change, price="1273", at=None, rank_at=None, ticker="054920"):
        at = at or self.now
        rank_at = rank_at or at
        base = []
        for rank in range(1, 21):
            base.append({"bigd_rank": str(rank), "dt": rank_at.strftime("%Y%m%d"),
                "tm": rank_at.strftime("%H%M%S"), "stk_nm": "한컴위드" if rank == 1 else f"테스트{rank}",
                "stk_cd": ticker if rank == 1 else str(600000+rank), "base_comp_sign": "5" if rank == 1 and change < 0 else "2",
                "base_comp_chgr": str(change if rank == 1 else 1), "past_curr_prc": str(price)})
        raw = {"return_code": 0, "item_inq_rank": base}
        return self.p.process(raw, snapshot(raw, rank_at), "test", at)

    def test_closed_day_cannot_publish_even_if_rank_feed_marks_current(self):
        for stamp in (dt.datetime(2026, 12, 31, 8, 0, tzinfo=KST),
                      dt.datetime(2027, 1, 1, 8, 0, tzinfo=KST),
                      dt.datetime(2027, 1, 4, 9, 59, tzinfo=KST)):
            data = {"rank_as_of": stamp.isoformat(), "items": [{"rank": 1, "name": "한컴위드", "change_pct": 20}]}
            self.assertEqual(self.p.process({}, data, "test", stamp)["published"], 0)
        self.assertEqual(self.lookups, [])
        self.assertEqual(self.writes, [])

    def test_thresholds_report_correct_rank_and_value(self):
        self.assertEqual(self.ingest(9.99)["published"], 0)
        self.assertEqual(self.lookups, [])
        self.assertEqual(self.ingest(10)["published"], 1)
        row = self.storage["items"][0]
        self.assertEqual(row["id"], "kr-popular-surge-2026-12-22-054920-10")
        self.assertEqual(row["keyword"], "10% 이상 급등")
        self.assertEqual(row["lines"], ["한컴위드가 10% 이상 급등했다."])
        self.assertEqual(row["format_version"], 2)
        self.assertEqual(self.ingest(19.25)["published"], 0)
        self.assertEqual(self.ingest(21.0)["published"], 0)
        self.assertEqual(self.ingest(30, "+1300")["published"], 0)
        self.assertEqual([x["stage"] for x in self.storage["items"]], ["10"])
        self.assertEqual(self.lookups, [("ka10100", "054920")])

    def test_drop_first_observed_size_once_and_no_cross_direction_duplicate(self):
        self.assertEqual(self.ingest(-9.99)["published"], 0)
        self.assertEqual(self.lookups, [])
        self.assertEqual(self.ingest(-14.89)["published"], 1)
        row = self.storage["items"][0]
        self.assertEqual(row["id"], "kr-popular-surge-2026-12-22-054920-down10")
        self.assertEqual(row["keyword"], "14% 이상 급락")
        self.assertEqual(row["lines"], ["한컴위드가 14% 이상 급락했다."])
        self.assertEqual(row["change_pct"], -14.89)
        self.p = self.publisher()
        self.assertEqual(self.ingest(-25)["published"], 0)
        self.assertEqual(self.ingest(12)["published"], 0)
        self.assertEqual(self.ingest(-11, at=self.now+dt.timedelta(days=1))["published"], 1)

    def test_evening_stock_alerts_use_the_same_once_daily_logic(self):
        evening = self.now.replace(hour=19, minute=58)
        self.assertEqual(self.ingest(-12.75, at=evening)["published"], 1)
        self.assertEqual(self.storage["items"][0]["keyword"], "12% 이상 급락")
        self.assertEqual(self.ingest(-21, at=evening+dt.timedelta(minutes=1))["published"], 0)

    def test_drop_new_listing_excluded(self):
        self.info["regDay"] = "20261222"
        self.assertEqual(self.ingest(-15)["listings_excluded"], 1)
        self.assertEqual(self.writes, [])

    def test_highest_only_and_restart_dedup(self):
        self.assertEqual(self.ingest(26.83)["published"], 1)
        self.assertEqual([x["stage"] for x in self.storage["items"]], ["10"])
        self.assertEqual(self.storage["items"][0]["keyword"], "26% 이상 급등")
        self.assertEqual(self.storage["items"][0]["lines"], ["한컴위드가 26% 이상 급등했다."])
        self.p = self.publisher()
        self.assertEqual(self.ingest(13)["published"], 0)
        self.assertEqual(self.ingest(26)["published"], 0)
        self.assertEqual(self.ingest(29.95, "-1300")["published"], 0)
        self.assertEqual([x["stage"] for x in self.storage["items"]], ["10"])

    def test_first_seen_verified_limit_has_no_lower_duplicate(self):
        self.assertEqual(self.ingest(29.9, 1300)["published"], 1)
        self.assertEqual([x["stage"] for x in self.storage["items"]], ["10"])

    def test_thirty_percent_is_not_a_verified_limit(self):
        self.assertEqual(self.ingest(30, 1299)["published"], 1)
        self.assertEqual(self.storage["items"][0]["stage"], "10")

    def test_new_listing_and_unknown_listing_never_publish(self):
        self.info["regDay"] = "20261222"
        self.assertEqual(self.ingest(150, 1300)["listings_excluded"], 1)
        self.p = self.publisher()
        self.info["regDay"] = ""
        self.assertEqual(self.ingest(24)["metadata_pending"], 1)
        self.assertEqual(self.writes, [])

    def test_mismatch_and_old_prices_never_publish(self):
        self.info["name"] = "한컴위드우"
        self.assertEqual(self.ingest(25)["metadata_pending"], 1)
        calls = len(self.lookups)
        self.assertEqual(self.ingest(25, rank_at=self.now-dt.timedelta(minutes=4))["published"], 0)
        self.assertEqual(len(self.lookups), calls)
        self.assertEqual(self.writes, [])

    def test_day_rollover(self):
        self.assertEqual(self.ingest(11)["published"], 1)
        self.assertEqual(self.ingest(13, at=self.now+dt.timedelta(days=1))["published"], 1)
        self.assertEqual(self.storage["items"][0]["id"], "kr-popular-surge-2026-12-23-054920-10")

    def test_corrupt_storage_does_not_overwrite(self):
        self.storage = {"ok": True, "items": [{"id": "bad"}]}
        with self.assertRaises(ValueError):
            self.ingest(22)
        self.assertEqual(self.writes, [])
