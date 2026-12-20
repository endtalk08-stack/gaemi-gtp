import unittest
from unittest.mock import patch

from backend.providers.kiwoom_kr_popular import fetch_kr_popular, KiwoomReadOnlyError


class Response:
    status_code = 200

    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


class PopularTest(unittest.TestCase):
    @patch("backend.providers.kiwoom_kr_popular.wait_for_us_read_slot", lambda: None)
    def test_two_reads_preserve_rank_and_join_only_current_quote(self):
        rows = [{"stk_cd": "005930", "stk_nm": "삼성전자", "bigd_rank": "2", "past_curr_prc": "900"},
                {"stk_cd": "000660", "stk_nm": "SK하이닉스", "bigd_rank": "1",
                 "dt": "20261218", "tm": "091200", "past_curr_prc": "123"},
                {"stk_cd": "000661", "stk_nm": "중복", "bigd_rank": "2"},
                {"stk_cd": "001001", "stk_nm": "21위", "bigd_rank": "21"}]
        calls = []

        def post(url, **kwargs):
            calls.append((url, kwargs["headers"]["api-id"], kwargs["json"]))
            if len(calls) == 1:
                return Response({"return_code": 0, "item_inq_rank": rows})
            return Response({"return_code": 0, "atn_stk_infr": [
                {"stk_cd": "A000660", "cur_prc": "-400,000", "flu_rt": "1.20",
                 "pred_pre_sig": "5", "dt": "20261218", "cntr_tm": "091245"},
                {"stk_cd": "009999", "cur_prc": "123", "flu_rt": "0"},
            ]})

        data = fetch_kr_popular(token="test", post=post)
        self.assertEqual([x[1:] for x in calls], [
            ("ka00198", {"qry_tp": "1"}), ("ka10095", {"stk_cd": "000660|005930"}),
        ])
        self.assertEqual(data["rank_as_of"], "2026-12-18T09:12:00+09:00")
        self.assertEqual([x["symbol"] for x in data["items"]], ["000660", "005930"])
        self.assertEqual(data["items"][0]["price"], 400000)
        self.assertEqual(data["items"][0]["change_pct"], -1.2)
        self.assertEqual(data["items"][0]["quote_at"], "2026-12-18T09:12:45+09:00")
        self.assertIsNone(data["items"][1]["price"])

    @patch("backend.providers.kiwoom_kr_popular.wait_for_us_read_slot", lambda: None)
    def test_invalid_rank_never_calls_quote(self):
        with self.assertRaisesRegex(KiwoomReadOnlyError, "request_rejected"):
            fetch_kr_popular(token="test", post=lambda *a, **k: Response({"return_code": 9}))

    @patch("backend.providers.kiwoom_kr_popular.wait_for_us_read_slot", lambda: None)
    def test_quote_failure_does_not_substitute_old_rank_price(self):
        docs = iter([{"return_code": 0, "item_inq_rank": [
            {"stk_cd": "000660", "stk_nm": "SK하이닉스", "bigd_rank": "1", "past_curr_prc": "123"},
        ]}, {"return_code": 9}])
        result = fetch_kr_popular(token="test", post=lambda *a, **k: Response(next(docs)))
        self.assertIsNone(result["items"][0]["price"])
        self.assertIsNone(result["items"][0]["change_pct"])
