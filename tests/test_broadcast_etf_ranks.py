import unittest
from datetime import datetime,timezone
from backend.providers import broadcast_etf_ranks as r

class EtfRanksTests(unittest.TestCase):
    def test_kr_rank_single_batch_six_members(self):
        calls=[]
        def request(path,tr,params,auth):
            calls.append((path,tr,params))
            if tr=="FHKST11300006":
                return {"output":[{"inter_shrn_iscd":s,"inter_kor_isnm":"ETF "+s,
                    "inter2_prpr":1000+10*(i-8),"inter2_prdy_clpr":1000,"prdy_ctrt":i-8}
                    for i,s in enumerate(r.KR_ETFS)]}
            return {"output2":[{"stck_shrn_iscd":str(i).zfill(6),"hts_kor_isnm":"stock"+str(i),
                    "hts_avls":i+100,"tday_rsfl_rate":i-5} for i in range(12)]}
        now=datetime(2026,12,25,7,tzinfo=timezone.utc)
        d=r.build_kr(now,request,credentials=("test","test","test"))
        self.assertEqual(len(calls),7)
        self.assertEqual(len(calls[0][2]),34)
        self.assertEqual([v["rank"] for v in d["items"]],[1,2,3,17])
        self.assertEqual([v["rank"] for v in d["weak_items"]],[17,16,15])
        self.assertEqual(d["items"][0]["stocks"][0]["symbol"],"000011")
        self.assertEqual(d["weak_items"][0]["stocks"][0]["symbol"],"000002")
        self.assertEqual(d["session_date"],"2026-12-24")
        self.assertTrue(r.valid_snapshot(d,"kr",r.KR_SOURCE,17,now))
    def test_no_zero_or_missing_etf_replacement(self):
        with self.assertRaises(ValueError):r.kr_etf_rows(None,lambda *a:{"output":[]})
    def test_signed(self):
        self.assertEqual(r.signed("3.1","5"),-3.1)
        self.assertEqual(r.signed("-3.1","2"),3.1)
        self.assertEqual(r.signed("0","3"),0)
if __name__=="__main__":unittest.main()
