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

    def test_kr_quote_parts_call_only_the_requested_provider(self):
        from types import SimpleNamespace
        from backend.providers import broadcast_etf_ranks as ranks
        sample_rank={"ok":True,"items":[{"rank":1}],"market":"kr"}
        sample_stock={"fixed_quotes":{"005930":{"change_pct":1}},"fixed_quotes_source":"kis:intstock-multprice:UN"}
        sample_index={"benchmarks":[{"id":"kospi","price":4000,"change_pct":1}]}
        for part,expected in (("rank",sample_rank),("stocks",{"ok":True,"market":"kr","source":"kis:intstock-multprice:UN",**sample_stock}),("indices",{"ok":True,"market":"kr",**sample_index})):
            with patch.object(ranks,"kr_snapshot",return_value=sample_rank) as r, patch.object(kr,"center_stocks_snapshot",return_value=sample_stock) as s, patch.object(kr,"center_indices_snapshot",return_value=sample_index) as i, patch.object(kr,"center_snapshot") as old:
                request=SimpleNamespace(path="/market/us-industries?view=kr-etf-ranks&part="+part,server=SimpleNamespace(qqq_feed_enabled=True),_json=lambda code,data:(code,data))
                self.assertEqual(api.Handler.do_GET(request),(200,expected))
                self.assertEqual([r.call_count,s.call_count,i.call_count,old.call_count],[int(part=="rank"),int(part=="stocks"),int(part=="indices"),0])

    def test_indices_fetch_never_reads_stock_batch_or_members(self):
        calls=[]
        def query(api_id,body,token,field):
            calls.append((api_id,body["inds_cd"]))
            composite=body["inds_cd"]
            return [{"stk_cd":composite,"stk_nm":"종합(KOSPI)" if composite=="001" else "종합(KOSDAQ)",
                     "flu_rt":"1.2","pre_sig":"2","cur_prc":"4400"}]
        def unexpected(_):
            raise AssertionError("unused stock or KRX300 request")
        result=kr.leaders("fixture",query,datetime(2026,12,24,10,tzinfo=kr.KST),
                          request_krx300=unexpected,request_fixed=unexpected,benchmarks_only=True)
        self.assertEqual(calls,[("ka20003","001"),("ka20003","101")])
        self.assertEqual(set(result),{"benchmarks"})
        self.assertEqual([x["change_pct"] for x in result["benchmarks"]],[1.2,1.2,None])

    def test_night_futures_started_once_and_serialized_with_shared_socket(self):
        import inspect
        self.assertEqual(inspect.getsource(api.main).count("_start_kis_night_futures_feed()"), 1)
        self.assertIn('"type": "night-futures-quote", "quote": _night_futures_snapshot()', inspect.getsource(api.Handler._serve_qqq_websocket))

    def test_night_futures_snapshot_preserves_last_quote_and_filters_private_fields(self):
        with patch.object(api, "_NIGHT_FUTURES_STATE", {
            "connected": False, "status": "waiting", "symbol": "",
            "price": None, "change_pct": None, "received_at_ms": 0,
        }), patch.object(api.time, "time", return_value=1000):
            api._publish_night_futures({"connected": True, "status": "live", "symbol": "A01703",
                                       "price": 700.25, "change_pct": -0.15, "received_at_ms": 999000,
                                       "app_secret": "must_not_be_public"})
            quote = api._night_futures_snapshot()
            self.assertEqual((quote["price"], quote["change_pct"], quote["stale"]), (700.25, -0.15, False))
            self.assertNotIn("app_secret", quote)
            api._publish_night_futures({"source": "kis:rest-day", "price": 999.0, "change_pct": 10})
            self.assertEqual(api._night_futures_snapshot()["price"], 700.25)
            api._publish_night_futures({"connected": False, "status": "disconnected"})
            quote = api._night_futures_snapshot()
            self.assertEqual((quote["price"], quote["change_pct"], quote["stale"]), (700.25, -0.15, True))
