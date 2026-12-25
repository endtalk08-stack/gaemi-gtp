"""Fixtures ensure the obsolete sector performance is off the active board path."""
from datetime import datetime
from unittest import TestCase
from unittest.mock import patch

from backend import kiwoom_us_top20_api as api
from backend.providers import kiwoom_us_industries as us
from backend.providers import kiwoom_kr_sectors as kr


class BroadcastQuoteCleanupTest(TestCase):
    def test_catalog_does_not_call_41_sector_performance(self):
        rows = [{"inds_cd":"110","inds_nm":"소재","inds_enm":"Materials"}]
        with patch.object(us, "_call", return_value={"list": rows}) as call:
            result = us.fetch_us_heatmap_metadata(token="fixture")
        call.assert_called_once_with("usa10101", {"gubun":"1"}, token="fixture")
        self.assertEqual(result["source"], "kiwoom:usa10101")
        self.assertTrue(all(row["change_pct"] is None for row in result["items"]))
        materials = next(row for row in result["items"] if row["key"] == "materials")
        self.assertEqual(materials["mapping_status"], "matched")
        self.assertEqual(materials["codes"], ["110"])

    def test_active_heatmap_cache_does_not_use_legacy_returns(self):
        source={"ok":True,"source":"kiwoom:usa10101","items":[
            {"key":"software","mapping_status":"matched","change_pct":None,"codes":["210"]}
        ]}
        with patch.object(api, "_US_HEATMAP_METADATA_CACHE", {"data":None,"expires_at":0}), \
             patch.object(us, "fetch_us_heatmap_metadata", return_value=source) as metadata, \
             patch.object(api, "_get_us_industry_maps") as legacy:
            first=api._get_us_industry_map("heatmap")
            second=api._get_us_industry_map("heatmap")
        legacy.assert_not_called()
        metadata.assert_called_once()
        self.assertTrue(first["heatmap_ready"])
        self.assertEqual(first,second)

    def test_warmer_no_longer_reads_old_map(self):
        with patch.object(api,"_refresh_targeted_live_quotes") as stock, \
             patch.object(api,"_get_us_industry_etf_quotes") as etfs, \
             patch.object(api,"_get_us_industry_map_with_stocks") as old:
            api._warm_industry_quotes_once()
        stock.assert_called_once()
        etfs.assert_called_once_with(background=True)
        old.assert_not_called()

    def test_active_kr_center_skips_unused_krx300_request(self):
        def query(api,body,token,field):
            self.assertEqual(api,"ka20003")
            composite=body["inds_cd"]
            _,_,codes=kr.CODES[composite]
            return [{"stk_cd":composite,"stk_nm":"종합(KOSPI)" if composite=="001" else "종합(KOSDAQ)",
                     "flu_rt":"1.2","pre_sig":"2","cur_prc":"4400"}]+[
                 {"stk_cd":c,"stk_nm":"업종"+c,"flu_rt":"0.2","pre_sig":"2"} for c in codes
            ]
        fixed={symbol:{"price":100,"change_pct":1.0} for symbol in kr.FIXED_SYMBOLS}
        with patch.object(kr,"krx300_quote", side_effect=AssertionError("unused fetch")) as unexpected:
            result=kr.leaders("fixture",query,datetime(2026,12,24,10,tzinfo=kr.KST),
                             request_krx300=unexpected,request_fixed=lambda _:fixed,center_only=True)
        unexpected.assert_not_called()
        self.assertEqual(len(result["fixed_quotes"]),30)
        self.assertEqual([r["change_pct"] for r in result["benchmarks"]],[1.2,1.2,None])
