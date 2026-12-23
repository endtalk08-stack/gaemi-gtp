import datetime as dt
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

from backend import kis_broadcast_sector_etfs as proxy

class BroadcastSectorETFTests(unittest.TestCase):
    def setUp(self):
        self.baseline = (116.94, "2026-12-22")
        self.payload = {"rt_cd": "0", "output": {
            "rsym":"RBAQCIBR","base":"116.9400","last":"116.4400",
            "diff":"0.5000","rate":"-0.43","tvol":"637","sign":"5"}}

    def test_real_cibr_quote(self):
        row = proxy._quote_row("CIBR","BAQ",self.payload,self.baseline,1000)
        self.assertAlmostEqual(row["change_pct"], (116.44/116.94-1)*100)
        self.assertEqual(row["symbol"],"CIBR")
        self.assertFalse(row["no_trade"])
        self.assertEqual(row["source"],"kis:sector-etf")

    def test_bad_identity_reference_and_rate_rejected(self):
        for key,value in (("rsym","RBAQIGV"),("base","115"),("rate","4.3"),("diff","1.2"),("last","0")):
            bad = {"rt_cd":"0","output":{**self.payload["output"],key:value}}
            self.assertIsNone(proxy._quote_row("CIBR","BAQ",bad,self.baseline,1000))

    def test_actual_zero_volume_is_explicitly_marked(self):
        row=proxy._quote_row("VOLT","BAQ",{"rt_cd":"0","output":{
            "rsym":"RBAQVOLT","base":"33.37","last":"33.37","rate":"0","diff":"0","tvol":"0"}},
            (33.37,"2026-12-22"),1000)
        self.assertEqual(row["change_pct"],0.0)
        self.assertTrue(row["no_trade"])
        self.assertEqual(row["market_session"],"proxy_no_trade")

    def test_session_mapping(self):
        ny=ZoneInfo("America/New_York")
        self.assertEqual(proxy._market_for("IGV",dt.datetime(2026,12,22,22,tzinfo=ny)),"BAA")
        self.assertEqual(proxy._market_for("CIBR",dt.datetime(2026,12,23,3,tzinfo=ny)),"BAQ")
        self.assertEqual(proxy._market_for("CIBR",dt.datetime(2026,12,23,10,tzinfo=ny)),"NAS")

    def test_nine_explicit_proxies_only(self):
        self.assertEqual(set(proxy.PROXY_ETFS),{"IGV","CIBR","IYZ","FDN","UFO","XRT","DRIV","AWAY","VOLT"})
        self.assertEqual(len(proxy.PROXY_ETFS),9)

if __name__ == "__main__":
    unittest.main()
