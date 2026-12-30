import unittest
from datetime import datetime,timezone
from backend.providers import broadcast_etf_ranks as r

class EtfRanksTests(unittest.TestCase):
    def test_domestic_rank_cache_is_one_minute(self):
        from unittest.mock import patch
        with patch.object(r,"cached",return_value={}) as cached:
            r.kr_snapshot()
            cached.assert_called_once_with("kr",r.KR_SOURCE,len(r.KR_ETFS),r.kr_phase,r.build_kr,ttl=60)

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
        now=datetime(2026,12,24,1,tzinfo=timezone.utc)
        d=r.build_kr(now,request,credentials=("test","test","test"))
        self.assertEqual(len(calls),7)
        self.assertEqual(len(calls[0][2]),34)
        self.assertEqual([v["rank"] for v in d["items"]],[1,2,3,17])
        self.assertEqual([v["rank"] for v in d["weak_items"]],[17,16,15])
        self.assertEqual(d["items"][0]["stocks"][0]["symbol"],"000011")
        self.assertEqual(d["weak_items"][0]["stocks"][0]["symbol"],"000002")
        self.assertEqual(d["session_date"],"2026-12-24")
        self.assertTrue(r.valid_snapshot(d,"kr",r.KR_SOURCE,17,now))
    def test_closed_etf_uses_dated_daily_even_when_member_feed_empty(self):
        from unittest.mock import patch
        calls=[]
        def request(path,tr,params,auth):
            calls.append(tr)
            if tr=="FHKST03010100":
                i=list(r.KR_ETFS).index(params["FID_INPUT_ISCD"])
                return {"output2":[{"stck_bsop_date":"20261229","stck_clpr":1000+i*10},
                                   {"stck_bsop_date":"20261228","stck_clpr":1000}]}
            if tr=="FHKST121600C0":return {"output2":[]}
            raise AssertionError("closed rank must not use reset multprice")
        now=datetime(2026,12,29,21,tzinfo=timezone.utc)
        with patch.object(r,"_cache",{}),patch.object(r,"_read_saved",return_value=None):
            d=r.build_kr(now,request,credentials=("test","test","test"))
        self.assertEqual(d["session_date"],"2026-12-29")
        self.assertEqual(d["items"][0]["code"],list(r.KR_ETFS)[-1])
        self.assertAlmostEqual(d["items"][0]["change_pct"],16)
        self.assertFalse(d["stale"])
        self.assertTrue(d["members_partial"])
        self.assertEqual(d["items"][0]["stocks"],[])
        self.assertEqual(calls.count("FHKST03010100"),17)
        self.assertTrue(r.valid_snapshot(d,"kr",r.KR_SOURCE,17,now))
    def test_dated_day_missing_rejected(self):
        with self.assertRaises(ValueError):
            r.kr_daily_change("091160","2026-12-29",None,lambda *a:{"output2":[{"stck_bsop_date":"20261228","stck_clpr":1000}]})
    def test_no_zero_or_missing_etf_replacement(self):
        with self.assertRaises(ValueError):r.kr_etf_rows(None,lambda *a:{"output":[]})
    def test_signed(self):
        self.assertEqual(r.signed("3.1","5"),-3.1)
        self.assertEqual(r.signed("-3.1","2"),3.1)
        self.assertEqual(r.signed("0","3"),0)
class ExtendedDomesticCenterTests(unittest.TestCase):
    def test_center_uses_8_to_20_not_etf_hours(self):
        from backend.providers import kiwoom_kr_sectors as c
        from zoneinfo import ZoneInfo
        kst=ZoneInfo("Asia/Seoul")
        def at(hour,minute): return datetime(2026,12,28,hour,minute,tzinfo=kst)
        for hour,minute,expected in [(7,59,"close"),(8,0,"live"),(8,50,"live"),(9,0,"live"),(15,30,"live"),(19,59,"live"),(20,0,"close")]:
            self.assertEqual(c.center_quote_phase(at(hour,minute))[0],expected)
        self.assertEqual(r.kr_phase(at(8,0))[0],"close")
        self.assertEqual(r.kr_phase(at(15,40))[0],"close")
        self.assertEqual(c.center_quote_phase(datetime(2026,12,25,10,tzinfo=kst))[0],"close")

    def test_unified_reads_all_30_with_existing_single_batch(self):
        from backend.providers import kiwoom_kr_sectors as c
        calls=[]
        def read(path,tr,params,creds):
            calls.append((path,tr,params))
            return {"output":[{"inter_shrn_iscd":symbol,"inter2_prpr":"990","inter2_prdy_clpr":"1000",
                "prdy_ctrt":"-1.00","prdy_vrss_sign":"5","acml_vol":"10"} for symbol in c.FIXED_SYMBOLS]}
        rows=c.unified_fixed_quotes(credentials=("test","test","test"),request=read)
        self.assertEqual(set(rows),set(c.FIXED_SYMBOLS))
        self.assertEqual(len(calls),1)
        self.assertEqual(len(calls[0][2]),60)
        self.assertTrue(all(v=="UN" for k,v in calls[0][2].items() if "DIV_CODE" in k))
        self.assertEqual(rows["005930"],{"price":990.0,"change_pct":-1.0})
        with self.assertRaises(ValueError):
            c.unified_fixed_quotes(credentials=("test","test","test"),request=lambda *args:{"output":[]})
        with self.assertRaises(ValueError):
            c.unified_fixed_quotes(credentials=("test","test","test"),request=lambda *args:{"output":[
                {"inter_shrn_iscd":symbol,"inter2_prpr":"1000","inter2_prdy_clpr":"1000",
                 "prdy_ctrt":"0.00","prdy_vrss_sign":"3","acml_vol":"0"} for symbol in c.FIXED_SYMBOLS]})

    def test_premarket_refresh_independent_of_etf_and_benchmark_cache(self):
        from backend.providers import kiwoom_kr_sectors as c
        from unittest.mock import patch
        from zoneinfo import ZoneInfo
        now=datetime(2026,12,28,8,16,tzinfo=ZoneInfo("Asia/Seoul"))
        benchmarks=[{"id":"kospi","change_pct":1.0},{"id":"kosdaq","change_pct":-0.5},{"id":"krx300","change_pct":None}]
        old={"benchmarks":benchmarks,"fixed_quotes":{s:{"price":1000,"change_pct":0} for s in c.FIXED_SYMBOLS}}
        new={s:{"price":990,"change_pct":-1.0} for s in c.FIXED_SYMBOLS}
        with patch.object(c,"_center_benchmark_cache",None),patch.object(c,"_center_benchmark_key",None),patch.object(c,"_center_cache",old),patch.object(c,"_center_key",None),patch.object(c,"_center_at",0),patch.object(c.dt,"datetime") as clock,patch.object(c,"unified_fixed_quotes",return_value=new) as reader,patch.object(c,"leaders",side_effect=AssertionError("must keep KRX benchmark during NXT premarket")):
            clock.now.return_value=now
            result=c.center_snapshot()
            self.assertEqual(result["fixed_quotes"],new)
            self.assertEqual(result["benchmarks"],benchmarks)
            self.assertEqual(c.center_snapshot(),result)
            self.assertEqual(reader.call_count,1)


    def test_fast_stock_batch_keeps_benchmarks_at_60_seconds(self):
        from backend.providers import kiwoom_kr_sectors as c
        from unittest.mock import patch
        from zoneinfo import ZoneInfo
        moment=[1000.0]
        now=datetime(2026,12,28,9,10,tzinfo=ZoneInfo("Asia/Seoul"))
        benchmarks=[{"id":"kospi","change_pct":1.0},{"id":"kosdaq","change_pct":-0.5},{"id":"krx300","change_pct":None}]
        quotes={s:{"price":990,"change_pct":-1.0} for s in c.FIXED_SYMBOLS}
        with patch.object(c,"_center_benchmark_cache",None),patch.object(c,"_center_benchmark_key",None),patch.object(c,"_center_cache",None),patch.object(c,"_center_key",None),patch.object(c,"_center_at",0),patch.object(c,"_center_benchmark_at",None),patch.object(c,"_token","test"),patch.object(c,"_token_at",1000),patch.object(c.dt,"datetime") as clock,patch.object(c.time,"monotonic",side_effect=lambda:moment[0]),patch.object(c,"load_last_good",return_value=None),patch.object(c,"unified_fixed_quotes",return_value=quotes) as reader,patch.object(c,"leaders",return_value={"benchmarks":benchmarks}) as indices:
            clock.now.return_value=now
            self.assertEqual(c.center_snapshot()["fixed_quotes_mode"],"live")
            moment[0]+=2
            c.center_snapshot()
            self.assertEqual(reader.call_count,1)
            moment[0]+=28
            c.center_snapshot()
            self.assertEqual(reader.call_count,2)
            self.assertEqual(indices.call_count,1)
            moment[0]+=60
            c.center_snapshot()
            self.assertEqual(reader.call_count,3)
            self.assertEqual(indices.call_count,2)


    def test_weekly_center_selection_requires_complete_unique_sorted_groups(self):
        import json, tempfile
        from pathlib import Path
        from backend.providers import kiwoom_kr_sectors as c
        from unittest.mock import patch
        from zoneinfo import ZoneInfo
        groups=[]
        k=0
        for label,count in c.CENTER_GROUP_COUNTS:
            stocks=[]
            for n in range(count):
                k+=1
                stocks.append({"ticker":str(k).zfill(6),"name":"Test"+str(k),"market_cap":10000-k})
            groups.append({"label":label,"stocks":stocks})
        manifest={"version":1,"as_of":"2026-12-29T14:25:00+09:00","groups":groups}
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"selection.json"
            path.write_text(json.dumps(manifest),encoding="utf-8")
            self.assertEqual(c.center_representatives(path),manifest)
            groups[1]["stocks"][0]["ticker"]=groups[0]["stocks"][0]["ticker"]
            path.write_text(json.dumps(manifest),encoding="utf-8")
            self.assertIsNone(c.center_representatives(path))
            groups[1]["stocks"][0]["ticker"]="000003"
            groups[1]["stocks"][1]["market_cap"]=999999
            path.write_text(json.dumps(manifest),encoding="utf-8")
            self.assertIsNone(c.center_representatives(path))
            groups[1]["stocks"][1]["market_cap"]=9996
            path.write_text(json.dumps(manifest),encoding="utf-8")
            self.assertEqual(c.center_representatives(path),manifest)
        codes={s["ticker"] for g in groups for s in g["stocks"]}
        calls=[]
        def read(path,tr,params,credentials):
            calls.append(params)
            return {"output":[{"inter_shrn_iscd":symbol,"inter2_prpr":"990","inter2_prdy_clpr":"1000","prdy_ctrt":"-1.00","prdy_vrss_sign":"5","acml_vol":"10"} for symbol in codes]}
        quotes=c.unified_fixed_quotes(credentials=("test","test","test"),request=read,symbols=codes)
        self.assertEqual(set(quotes),codes)
        self.assertEqual(len(calls),1)
        self.assertEqual(len(calls[0]),60)
        now=datetime(2026,12,29,14,25,tzinfo=ZoneInfo("Asia/Seoul"))
        benchmarks=[{"id":"kospi","change_pct":1.0},{"id":"kosdaq","change_pct":-0.5}]
        with patch.object(c,"center_representatives",return_value=manifest),patch.object(c,"_center_benchmark_cache",None),patch.object(c,"_center_benchmark_key",None),patch.object(c,"_center_cache",None),patch.object(c,"_center_key",None),patch.object(c,"_center_at",0),patch.object(c,"_center_benchmark_at",None),patch.object(c,"_token","test"),patch.object(c,"_token_at",0),patch.object(c.dt,"datetime") as clock,patch.object(c,"load_last_good",return_value=None),patch.object(c,"unified_fixed_quotes",return_value=quotes) as reader,patch.object(c,"issue_access_token",return_value="test"),patch.object(c,"leaders",return_value={"benchmarks":benchmarks}):
            clock.now.return_value=now
            result=c.center_snapshot()
            self.assertEqual(result["fixed_groups"],groups)
            self.assertEqual(set(result["fixed_quotes"]),codes)
            self.assertEqual(reader.call_count,1)
            self.assertEqual(reader.call_args.kwargs["symbols"],codes)

if __name__=="__main__":unittest.main()

class IndependentDomesticPartsTest(unittest.TestCase):
    def test_stock_only_read_never_touches_indices_and_reuses_30_second_cache(self):
        from backend.providers import kiwoom_kr_sectors as c
        from unittest.mock import patch
        from zoneinfo import ZoneInfo
        now=datetime(2026,12,30,14,0,tzinfo=ZoneInfo("Asia/Seoul"))
        moment=[1000.]
        values={s:{"price":100,"change_pct":1} for s in c.FIXED_SYMBOLS}
        with patch.object(c,"_center_cache",None),patch.object(c,"_center_at",0),patch.object(c,"_center_key",None),patch.object(c,"center_representatives",return_value=None),patch.object(c,"load_last_good",return_value=None),patch.object(c.dt,"datetime") as clock,patch.object(c.time,"monotonic",side_effect=lambda:moment[0]),patch.object(c,"unified_fixed_quotes",return_value=values) as stocks,patch.object(c,"leaders",side_effect=AssertionError("must not read indices")) as indices:
            clock.now.return_value=now
            self.assertEqual(c.center_stocks_snapshot()["fixed_quotes"],values)
            moment[0]+=29;c.center_stocks_snapshot()
            self.assertEqual(stocks.call_count,1)
            moment[0]+=1;c.center_stocks_snapshot()
            self.assertEqual(stocks.call_count,2)
            indices.assert_not_called()
