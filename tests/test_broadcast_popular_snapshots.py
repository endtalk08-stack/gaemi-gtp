from datetime import datetime, timezone
import unittest

from backend.broadcast_popular_snapshots import fetch_us_popular_with_prices, market_window, snapshot_once
from backend.providers.kiwoom_us_quotes import KiwoomReadOnlyError

NOW = datetime(2026, 12, 18, 16, 15, tzinfo=timezone.utc)


class PopularSnapshotTest(unittest.TestCase):
    def test_one_us_request_returns_price_and_top_ten(self):
        calls = []
        fixture = {"return_code": 0, "result_list": [
            {"rank": str(rank), "stk_cd": f"STK{rank}", "stk_nm": f"Stock {rank}", "stex_tp": "ND",
             "curr_pric": "-12.34" if rank == 1 else "22.20", "diff_rate_for_gjga": "3.1",
             "diff_rate_for_prev": "9.9", "sign_for_gjga": "5" if rank == 1 else "2"}
            for rank in range(1, 21)
        ]}
        class Response:
            status_code = 200
            def json(self):
                return fixture

        def post(url, **kw):
            calls.append((url, kw))
            return Response()

        out = fetch_us_popular_with_prices("fake", now=NOW, post=post, pace=lambda: None)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1]["headers"]["api-id"], "usa01980")
        self.assertEqual(calls[0][1]["json"], {"svc_type": "B281"})
        self.assertFalse(calls[0][1]["allow_redirects"])
        self.assertEqual(out["currency"], "USD")
        self.assertEqual([row["rank"] for row in out["items"]], list(range(1, 11)))
        self.assertEqual((out["items"][0]["price"], out["items"][0]["change_pct"]), (12.34, -3.1))

    def test_closed_markets_make_no_reads(self):
        def fail(*args):
            self.fail("there should be no network on the weekend")
        saturday = datetime(2026, 12, 19, 16, tzinfo=timezone.utc)
        self.assertFalse(market_window("kr", saturday))
        self.assertFalse(market_window("us", saturday))
        self.assertEqual(snapshot_once(saturday, fail, fail), {})

    def test_selective_timing_and_store_failures_use_last_good_snapshot(self):
        events = []
        def get_us(token, *, now):
            return {"ok": True, "items": [{"rank": 1}]}
        def fail_kr(*, token):
            raise KiwoomReadOnlyError("unavailable")
        def upload(path, data):
            events.append((path, data["market"]))
        result = snapshot_once(NOW, lambda: "token", upload, get_kr=fail_kr,
                               get_us=get_us, window=lambda *args: True)
        self.assertEqual(result, {"kr": False, "us": True})
        self.assertEqual(events, [("v1/us.json", "us")])


if __name__ == '__main__':
    unittest.main()
