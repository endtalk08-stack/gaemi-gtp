import json
import tempfile
import unittest
from pathlib import Path

from backend import kiwoom_kr_popular as popular


def kiwoom_row(rank, code, name, change="0", sign="N"):
    # Shape of the official ka00198 response example, prices included.
    return {"stk_nm": name, "bigd_rank": str(rank), "rank_chg": change,
            "rank_chg_sign": sign, "past_curr_prc": "+70700", "base_comp_sign": "2",
            "base_comp_chgr": "+0.57", "prev_base_sign": "3", "prev_base_chgr": "0.00",
            "dt": "20261217", "tm": "093000", "stk_cd": code}


class NormalizeTest(unittest.TestCase):
    def test_keeps_ranks_only_and_drops_prices(self):
        rows, basis = popular.normalize_rows([
            kiwoom_row(2, "000660", "SK하이닉스", "-1", "-"),
            kiwoom_row(1, "005930", "삼성전자"),
        ])
        self.assertEqual(basis, "20261217093000")
        self.assertEqual([r["code"] for r in rows], ["005930", "000660"])
        self.assertEqual(rows[1], {"rank": 2, "code": "000660", "name": "SK하이닉스",
                                   "rank_chg": -1, "rank_chg_sign": "-"})
        for row in rows:
            self.assertFalse({"past_curr_prc", "base_comp_chgr", "prev_base_chgr"} & set(row))

    def test_limits_to_twenty_and_skips_bad_rows(self):
        records = [kiwoom_row(i, "%06d" % i, "종목%d" % i) for i in range(1, 31)]
        records += [kiwoom_row(31, "bad", "이상한코드"), kiwoom_row("x", "000031", "순위없음"),
                    kiwoom_row(1, "000001", "중복"), "not a row"]
        rows, _ = popular.normalize_rows(records)
        self.assertEqual(len(rows), 20)
        self.assertEqual(rows[0]["name"], "종목1")
        self.assertEqual(rows[-1]["rank"], 20)


class FakeResponse:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code = status
        self._body = body
        self.headers = headers or {}

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


class FetchTest(unittest.TestCase):
    def test_sends_official_request_and_reads_list(self):
        sent = {}

        def post(url, json, headers, timeout, allow_redirects):
            sent.update(url=url, json=json, headers=headers)
            return FakeResponse(body={"return_code": 0, "item_inq_rank": [kiwoom_row(1, "005930", "삼성전자")]},
                                headers={"cont-yn": "Y"})

        records, more = popular.fetch_window("TOKEN", "2", post=post)
        self.assertEqual(sent["url"], "https://api.kiwoom.com/api/dostk/stkinfo")
        self.assertEqual(sent["json"], {"qry_tp": "2"})
        self.assertEqual(sent["headers"]["api-id"], "ka00198")
        self.assertEqual(len(records), 1)
        self.assertTrue(more)

    def test_rejection_keeps_only_numeric_code(self):
        def post(*args, **kwargs):
            return FakeResponse(body={"return_code": 1700, "return_msg": "secret detail"})
        with self.assertRaises(popular.KiwoomKrPopularError) as caught:
            popular.fetch_window("TOKEN", "1", post=post)
        self.assertEqual(str(caught.exception), "rejected_code_1700")


class CollectorTest(unittest.TestCase):
    def make(self, fetch, uploads):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        tokens = iter(["T1", "T2", "T3"])
        return popular.Collector(
            issue_token=lambda: next(tokens), fetch=fetch,
            upload=lambda data, key: uploads.append((key, data)),
            local_path=Path(self.tmp.name) / "kr-popular.json",
            pause=lambda seconds: None, wait_slot=lambda: None)

    def test_reads_five_windows_and_publishes_once_per_change(self):
        asked, uploads = [], []

        def fetch(token, qry_tp):
            asked.append(qry_tp)
            return [kiwoom_row(1, "005930", "삼성전자")], False

        collector = self.make(fetch, uploads)
        self.assertEqual(collector.read_all(), 5)
        self.assertEqual(asked, ["5", "1", "2", "3", "4"])
        self.assertEqual(collector.publish(), "published")
        self.assertEqual(collector.publish(), "unchanged")
        key, data = uploads[0]
        self.assertEqual(key, "news/stocks/kr/POPULAR.json")
        self.assertEqual(list(data["windows"]), ["30s", "1m", "10m", "1h", "today"])
        local = json.loads((Path(self.tmp.name) / "kr-popular.json").read_text(encoding="utf-8"))
        self.assertEqual(local["windows"]["10m"]["items"][0]["name"], "삼성전자")

    def test_empty_or_failed_window_keeps_last_good_list(self):
        uploads, calls = [], {"n": 0}

        def fetch(token, qry_tp):
            calls["n"] += 1
            if calls["n"] <= 5:
                return [kiwoom_row(1, "005930", "삼성전자")], False
            if qry_tp == "2":
                raise popular.KiwoomKrPopularError("http_500")
            return [], False

        collector = self.make(fetch, uploads)
        collector.read_all()
        self.assertEqual(collector.read_all(), 0)
        self.assertEqual(collector.windows["10m"]["items"][0]["code"], "005930")
        self.assertEqual(collector.windows["today"]["items"][0]["code"], "005930")

    def test_refused_token_is_renewed_once(self):
        used = []

        def fetch(token, qry_tp):
            used.append(token)
            if token == "T1":
                raise popular.KiwoomKrPopularError("rejected_code_8005")
            return [kiwoom_row(1, "005930", "삼성전자")], False

        collector = self.make(fetch, [])
        self.assertEqual(collector.read_all(), 5)
        self.assertEqual(used[:2], ["T1", "T2"])
        self.assertEqual(set(used[2:]), {"T2"})

    def test_rate_limit_does_not_renew_token(self):
        used = []

        def fetch(token, qry_tp):
            used.append(token)
            raise popular.KiwoomKrPopularError("rejected_code_1700")

        collector = self.make(fetch, [])
        self.assertEqual(collector.read_all(), 0)
        self.assertEqual(set(used), {"T1"})
        self.assertEqual(collector.publish(), "empty")


if __name__ == "__main__":
    unittest.main()
