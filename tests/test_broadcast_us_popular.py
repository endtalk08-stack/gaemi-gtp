import datetime as dt
import unittest
from backend.broadcast_us_popular import KST, market_open, snapshot, fetch_rank, rejected_code, should_recover_auth

NOW = dt.datetime(2026, 12, 23, 4, 30, 30, tzinfo=KST)
def raw():
    return {"return_code":0, "base_date":"20261223", "base_time":"043000",
            "result_list":[{"rank":str(i), "stk_cd":"TQQQ" if i==3 else "TEST"+str(i),
                            "stk_nm":"ETF" if i==3 else "종목"+str(i), "stex_tp":"ND",
                            "curr_pric":"000012.50", "sign_for_gjga":"5", "diff_rate_for_gjga":"1.25",
                            "diff_rate_for_prev":"99.00"} for i in range(1,21)]}
class USPopularityTest(unittest.TestCase):
    def test_auth_recovery_safe_code(self):
        self.assertEqual(rejected_code({"return_code":3, "return_msg":"인증 실패[8005:Token invalid]"}),"8005")
        self.assertEqual(rejected_code({"return_code":3, "return_msg":"CODE=8031"}),"8031")
        self.assertEqual(rejected_code({"return_code":3, "return_msg":"인증 실패"}),"3")
        self.assertEqual(rejected_code({"return_code":3, "return_msg":"[8001:invalid key]"}),"8001")
        self.assertTrue(should_recover_auth("us_popular_rejected_3",100,0))
        self.assertTrue(should_recover_auth("us_popular_rejected_8005",100,0))
        self.assertTrue(should_recover_auth("us_popular_http_401",100,0))
        self.assertFalse(should_recover_auth("us_popular_rejected_8005",100,399))
        self.assertFalse(should_recover_auth("us_popular_rejected_8001",100,0))
        self.assertFalse(should_recover_auth("us_popular_rejected_1700",100,0))
    def test_hours(self):
        def t(day,hour,minute=0): return dt.datetime(2026,12,day,hour,minute,tzinfo=KST)
        self.assertTrue(market_open(t(22,20)))
        self.assertTrue(market_open(t(23,7,59)))
        self.assertFalse(market_open(t(23,8)))
        self.assertFalse(market_open(t(23,19,59)))
        self.assertTrue(market_open(t(26,7)))
        self.assertFalse(market_open(t(26,20)))
        self.assertFalse(market_open(t(28,7)))
        self.assertTrue(market_open(t(28,20)))
    def test_exact_ranks_etf_price(self):
        d=snapshot(raw(),NOW)
        self.assertEqual([r["rank"] for r in d["items"]],list(range(1,21)))
        self.assertEqual(d["items"][2]["symbol"],"TQQQ")
        self.assertEqual(d["items"][2]["price"],12.5)
        self.assertEqual(d["items"][2]["change_pct"],-1.25)
        self.assertEqual(d["rank_as_of"],"2026-12-23T04:30:00+09:00")
    def test_ny_timestamp(self):
        d=raw();d.update(base_date="20261222",base_time="143000")
        self.assertEqual(snapshot(d,NOW)["rank_as_of"],"2026-12-23T04:30:00+09:00")
    def test_stale_and_missing_rank(self):
        d=raw();d["base_time"]="040000"
        with self.assertRaisesRegex(ValueError,"stale_rank_time"):snapshot(d,NOW)
        d=raw();d["result_list"].pop(4)
        with self.assertRaisesRegex(ValueError,"incomplete_us_top20"):snapshot(d,NOW)
        d=raw();d["result_list"][4]["rank"]="4"
        with self.assertRaisesRegex(ValueError,"invalid_rank_identity"):snapshot(d,NOW)
    def test_null_values_keep_real_rank(self):
        d=raw();d["result_list"][1].update(curr_pric="",diff_rate_for_gjga="",sign_for_gjga="")
        rows=snapshot(d,NOW)["items"]
        self.assertEqual(len(rows),20)
        self.assertIsNone(rows[1]["price"]);self.assertIsNone(rows[1]["change_pct"])
    def test_one_continuation(self):
        d=raw();calls=[]
        def get(token,cursor=""):
            calls.append(cursor)
            return ({**d,"result_list":d["result_list"][10:] if cursor else d["result_list"][:10]}, "" if cursor else "more")
        rows=snapshot(fetch_rank("test",get),NOW)["items"]
        self.assertEqual([x["rank"] for x in rows],list(range(1,21)))
        self.assertEqual(calls,["","more"])
if __name__ == "__main__": unittest.main()
