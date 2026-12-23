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

class SectorRegularCloseTests(unittest.TestCase):
    def test_regular_boundaries_weekend_and_early_close(self):
        ny=ZoneInfo("America/New_York")
        trading=lambda d:d.weekday()<5 and d!=dt.date(2026,12,25)
        with patch.object(proxy,"_header_trading_day",side_effect=trading):
            def at(day,h,m=0):
                return dt.datetime(2026,12,day,h,m,tzinfo=ny)
            mode,day,boundary=proxy._header_calendar(at(23,9,29))
            self.assertEqual((mode,day,boundary),("close",dt.date(2026,12,22),at(23,9,30)))
            self.assertEqual(proxy._header_calendar(at(23,9,30))[0],"live")
            self.assertEqual(proxy._header_calendar(at(23,16))[:2],("close",dt.date(2026,12,23)))
            self.assertEqual(proxy._header_calendar(at(24,12,59))[0],"live")
            self.assertEqual(proxy._header_calendar(at(24,13))[:2],("close",dt.date(2026,12,24)))
            self.assertEqual(proxy._header_calendar(at(25,10)),("close",dt.date(2026,12,24),at(28,9,30)))
            self.assertEqual(proxy._header_calendar(at(27,22)),("close",dt.date(2026,12,24),at(28,9,30)))

    def test_regular_close_uses_exact_two_daily_prices(self):
        target=dt.date(2026,12,22)
        payload={"rt_cd":"0","output1":{"rsym":"DNASCIBR"},"output2":[
            {"xymd":"20261222","clos":"116.94","low":"116","high":"119"},
            {"xymd":"20261221","clos":"118","low":"117","high":"119"}]}
        with patch.object(proxy,"_header_trading_day",return_value=True):
            row=proxy._regular_header_close_row("CIBR","NAS",payload,target)
            self.assertAlmostEqual(row["change_pct"],(116.94/118-1)*100)
            self.assertEqual(row["session_date"],"2026-12-22")
            self.assertEqual(row["reference_close_date"],"2026-12-21")
            missing={**payload,"output2":payload["output2"][1:]}
            self.assertIsNone(proxy._regular_header_close_row("CIBR","NAS",missing,target))
            self.assertIsNone(proxy._regular_header_close_row("IGV","AMS",payload,target))

    def test_header_snapshot_never_takes_live_price(self):
        target=dt.date(2026,12,22); ny=ZoneInfo("America/New_York")
        hold=dt.datetime(2026,12,23,9,0,tzinfo=ny)
        row={"symbol":"CIBR","price":116.94,"change_pct":-.9,"session_date":"2026-12-22"}
        with patch.object(proxy,"_header_trading_day",return_value=True), \
             patch.object(proxy,"_HEADER_CLOSE_ROWS",{(target,"CIBR"):row}), \
             patch.object(proxy,"_ROWS",{"CIBR":{"price":117,"change_pct":.5}}):
            self.assertEqual(proxy.header_snapshot(hold)["items"],[row])
            state=proxy.header_snapshot(hold.replace(hour=9,minute=30))
            self.assertEqual(state["mode"],"live")
            self.assertEqual(state["items"],[row])

if __name__ == "__main__":
    unittest.main()
