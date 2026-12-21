import datetime as dt
import unittest
from backend.broadcast_kr_popular import KST, market_open, snapshot


def fixture(now):
    return {"return_code": 0, "item_inq_rank": [
        {"bigd_rank": f"{i:02}", "stk_nm": f"테스트 {i}", "base_comp_chgr": "3.50",
         "base_comp_sign": "5" if i % 2 else "2",
         "dt": now.strftime("%Y%m%d"), "tm": now.strftime("%H%M%S")}
        for i in range(1, 11)]}


class TestKoreanPopularity(unittest.TestCase):
    now = dt.datetime(2026, 12, 21, 9, 27, tzinfo=KST)

    def test_normalizes_10_and_has_no_prices(self):
        result = snapshot(fixture(self.now), self.now)
        self.assertEqual([x["rank"] for x in result["items"]], list(range(1, 11)))
        self.assertEqual(result["items"][0], {"rank": 1, "name": "테스트 1", "change_pct": -3.5})
        self.assertEqual(result["items"][1]["change_pct"], 3.5)

    def test_bad_sign_duplicate_and_stale_fail_closed(self):
        for field, value in [("base_comp_sign", "unknown"), ("bigd_rank", "02"), ("dt", "20261217"),
                             ("base_comp_chgr", "+3.50")]:
            with self.subTest(field=field):
                sample = fixture(self.now)
                sample["item_inq_rank"][0][field] = value
                with self.assertRaises(ValueError):
                    snapshot(sample, self.now)

    def test_seoul_market_hours(self):
        self.assertTrue(market_open(self.now))
        self.assertFalse(market_open(self.now.replace(day=20)))
        self.assertFalse(market_open(self.now.replace(hour=8)))


if __name__ == "__main__":
    unittest.main()
