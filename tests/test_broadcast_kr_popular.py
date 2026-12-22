import datetime as dt
import hashlib
import hmac
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from backend.broadcast_kr_popular import KST, AFTER_HOURS_KEY, SURGE_KEY, _upload_popularity_object, fetch_rank, market_open, regular_session, snapshot, upload_private_rank, upload_after_hours_rank, upload_surge_articles


def fixture(now):
    return {"return_code": 0, "item_inq_rank": [
        {"bigd_rank": f"{i:02}", "stk_nm": f"테스트 {i}", "base_comp_chgr": "3.50",
         "base_comp_sign": "5" if i % 2 else "2",
         "dt": now.strftime("%Y%m%d"), "tm": now.strftime("%H%M%S")}
        for i in range(1, 21)]}


class TestKoreanPopularity(unittest.TestCase):
    now = dt.datetime(2026, 12, 21, 9, 27, tzinfo=KST)

    def test_normalizes_20_and_has_no_prices(self):
        result = snapshot(fixture(self.now), self.now)
        self.assertEqual([x["rank"] for x in result["items"]], list(range(1, 21)))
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

    def test_uses_one_continuation_only_when_needed(self):
        full = fixture(self.now)["item_inq_rank"]
        calls = []

        def paginated(token, cursor=""):
            calls.append(cursor)
            return {"return_code": 0, "item_inq_rank": full[10:] if cursor else full[:10]}, "next"

        self.assertEqual(len(snapshot(fetch_rank("token", paginated), self.now)["items"]), 20)
        self.assertEqual(calls, ["", "next"])
        calls.clear()
        def one(token, cursor=""):
            calls.append(cursor)
            return {"return_code": 0, "item_inq_rank": full}, "unused"
        self.assertEqual(len(snapshot(fetch_rank("token", one), self.now)["items"]), 20)
        self.assertEqual(calls, [""])
        self.assertEqual(len(snapshot({"return_code":0,"item_inq_rank": full[:10]}, self.now)["items"]), 10)

    def test_uploader_can_write_only_private_rank_object(self):
        endpoint = SimpleNamespace(ACCOUNT_ID="a"*32, BUCKET="gaemigtp-news-data",
            _sign=lambda key, msg: hmac.new(key, msg.encode(), hashlib.sha256).digest())
        def put(url, **kwargs):
            self.assertEqual(url, "https://" + "a"*32 +
                             ".r2.cloudflarestorage.com/gaemigtp-news-data/private/broadcast-popular/kr.json")
            self.assertIn("AWS4-HMAC-SHA256", kwargs["headers"]["Authorization"])
            self.assertFalse(kwargs["allow_redirects"])
            self.assertNotIn(b"example-secret", kwargs["data"])
            return SimpleNamespace(status_code=200)
        with patch.dict("os.environ", {"R2_ACCESS_KEY_ID": "example-key", "R2_SECRET_ACCESS_KEY": "example-secret"}):
            upload_private_rank({"items": []}, uploader=endpoint, put=put)
            with self.assertRaises(ValueError):
                upload_private_rank({"items": ["a"*9000]}, uploader=endpoint, put=put)
            endpoint.BUCKET = "unexpected"
            with self.assertRaises(ValueError):
                upload_private_rank({}, uploader=endpoint, put=put)

    def test_after_hours_writer_preserves_regular_rank_destination(self):
        endpoint = SimpleNamespace(ACCOUNT_ID="a"*32, BUCKET="gaemigtp-news-data",
            _sign=lambda key, msg: hmac.new(key, msg.encode(), hashlib.sha256).digest())
        def put(url, **kwargs):
            self.assertTrue(url.endswith("/" + AFTER_HOURS_KEY))
            return SimpleNamespace(status_code=200)
        with patch.dict("os.environ", {"R2_ACCESS_KEY_ID": "example-key", "R2_SECRET_ACCESS_KEY": "example-secret"}):
            upload_after_hours_rank({"ok": True, "items": []}, uploader=endpoint, put=put)
            with self.assertRaises(ValueError):
                upload_after_hours_rank({"items":["a"*9000]}, uploader=endpoint, put=put)

    def test_surge_writer_is_separate_and_pins_destination(self):
        endpoint = SimpleNamespace(ACCOUNT_ID="a"*32, BUCKET="gaemigtp-news-data",
            _sign=lambda key, msg: hmac.new(key, msg.encode(), hashlib.sha256).digest())
        def put(url, **kwargs):
            self.assertTrue(url.endswith("/gaemigtp-news-data/" + SURGE_KEY))
            return SimpleNamespace(status_code=200)
        with patch.dict("os.environ", {"R2_ACCESS_KEY_ID": "example-key", "R2_SECRET_ACCESS_KEY": "example-secret"}):
            _upload_popularity_object({"ok": True, "items": []}, SURGE_KEY, uploader=endpoint, put=put)
            with self.assertRaises(ValueError):
                upload_surge_articles({"ok": True, "items": []}, "news/stocks/kr/POPULAROWN.json")

    def test_seoul_market_hours(self):
        self.assertTrue(market_open(self.now))
        for hour, minute, second, expected in (
            (7, 59, 59, False), (8, 0, 0, True), (8, 59, 59, True),
            (15, 30, 59, True), (15, 31, 0, True), (19, 59, 59, True),
            (20, 0, 59, True), (20, 1, 0, False),
        ):
            with self.subTest(hour=hour, minute=minute, second=second):
                self.assertEqual(market_open(self.now.replace(
                    hour=hour, minute=minute, second=second)), expected)
        self.assertTrue(regular_session(self.now.replace(hour=15,minute=30)))
        self.assertFalse(regular_session(self.now.replace(hour=15,minute=31)))
        self.assertFalse(regular_session(self.now.replace(hour=19,minute=59)))
        for day in (19, 20):
            self.assertFalse(market_open(self.now.replace(day=day, hour=8)))


if __name__ == "__main__":
    unittest.main()
