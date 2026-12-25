import unittest
from backend.providers import broadcast_us_etf_ranks as r

class USRankTests(unittest.TestCase):
    def test_closed_exact_batch_and_shared_symbols(self):
        day="2026-12-24"
        h={"session_date":day,"items":[{"symbol":s,"price":100,"change_pct":i-11,"session_date":day} for i,s in enumerate(r.US_ETFS)]}
        rs=[]
        def quote(stock):
            rs.append(stock["symbol"])
            return {"symbol":stock["symbol"],"name":stock["name"],"change_pct":float(len(rs))}
        a,b=r.rank_us(h,[],"close",day,quote)
        self.assertEqual([x["rank"] for x in a+b],[1,2,3,22,21,20])
        self.assertTrue(all(len(x["stocks"])==3 for x in a+b))
        self.assertEqual(len(rs),len(set(rs)))
        self.assertLessEqual(len(rs),60)
    def test_wrong_close_day_rejected(self):
        with self.assertRaises(ValueError):r._rows({"session_date":"2026-12-23","items":[]},"close","2026-12-24")
    def test_registration(self):
        self.assertEqual(set(r.US_ETFS),set(r.US_HOLDINGS))
        for v in r.US_HOLDINGS.values():
            self.assertEqual(len(v),10)
            self.assertEqual(len({x["symbol"] for x in v}),10)
            self.assertTrue(all(x["exchange"] in ("NAS","NYS","AMS") for x in v))
if __name__=="__main__":unittest.main()
