"""Ranked domestic sector layout, using only read-only fixture data."""
import datetime as dt
import unittest
import tempfile
from pathlib import Path
from backend.providers import kiwoom_kr_sectors as provider

from backend.providers.kiwoom_kr_sectors import CODES, KST, leaders, krx300_quote
from unittest.mock import patch


class RankedSectorTest(unittest.TestCase):
    def query(self, api, body, token, field):
        self.calls.append((api,body["inds_cd"]))
        if api=="ka20003":
            c=body["inds_cd"]
            market,market_name,codes=CODES[c]
            rows=[{"stk_cd":c,"stk_nm":"종합(KOSPI)" if c=="001" else "종합(KOSDAQ)",
                   "flu_rt":"0.97" if c=="001" else "0.50","pre_sig":"2" if c=="001" else "5"}]
            for code in codes:
                change=self.changes.get(code,0.25)
                rows.append({"stk_cd":code,"stk_nm":"업종"+code,"flu_rt":str(abs(change)),
                             "pre_sig":"5" if change<0 else "2" if change>0 else "3"})
            return rows
        self.assertEqual(api,"ka20002")
        return [
            {"stk_cd":"123451","stk_nm":"상승","flu_rt":"12.5","pred_pre_sig":"2","cur_prc":"100"},
            {"stk_cd":"123452","stk_nm":"급락","flu_rt":"22.0","pred_pre_sig":"5","cur_prc":"123"},
            {"stk_cd":"123453","stk_nm":"하락","flu_rt":"11.0","pred_pre_sig":"5","cur_prc":"400"},
            {"stk_cd":"123454","stk_nm":"보합","flu_rt":"0","pred_pre_sig":"3","cur_prc":"400"},
            {"stk_cd":"123455","stk_nm":"스팩","flu_rt":"30","pred_pre_sig":"5","cur_prc":"400"},
        ]
    def setUp(self):
        self.calls=[]
        self.changes={"018":4.87,"012":4.06,"011":4.03,"125":-2.09}
    def test_top_three_and_actual_worst(self):
        d=leaders("fixture",self.query, dt.datetime(2026,12,23,15,40,tzinfo=KST),lambda _:0.75)
        self.assertEqual(d["layout_version"],2)
        self.assertEqual(d["sector_count"],44)
        self.assertEqual([x["rank"] for x in d["items"]],[1,2,3,44])
        self.assertEqual([x["code"] for x in d["items"]],["018","012","011","125"])
        self.assertEqual(d["items"][3]["change_pct"],-2.09)
        self.assertEqual([x["change_pct"] for x in d["items"][0]["stocks"]],[12.5,0,-11])
        self.assertEqual([x["change_pct"] for x in d["items"][3]["stocks"]],[-22,-11,0])
        self.assertEqual({x["id"]:x["change_pct"] for x in d["benchmarks"]},{"kospi":0.97,"kosdaq":-0.50,"krx300":0.75})
        self.assertEqual(len(self.calls),6)
    def test_dashboard_extends_ranked_contract(self):
        self.changes.update({"124":-1.2,"123":-0.9})
        result=leaders("fixture",self.query,dt.datetime(2026,12,24,10,0,tzinfo=KST),lambda _:0.75,
            dashboard=True,request_fixed=lambda _:{"005930":{"price":100000,"change_pct":1.2}})
        self.assertEqual([x["rank"] for x in result["items"]],[1,2,3,44])
        self.assertEqual([x["rank"] for x in result["weak_items"]],[44,43,42])
        self.assertEqual([x["code"] for x in result["weak_items"]],["125","124","123"])
        self.assertEqual([s["change_pct"] for s in result["weak_items"][1]["stocks"]],[-22,-11,0])
        self.assertEqual(len(self.calls),8)
        self.assertEqual(result["fixed_quotes"]["005930"]["change_pct"],1.2)

    def test_batch_returns_only_matching_valid_signed_quotes(self):
        class Response:
            status_code=200
            def json(self):
                return {"return_code":0,"atn_stk_infr":[
                    {"stk_cd":"005930","cur_prc":"+100000","flu_rt":"1.5","pred_pre_sig":"2"},
                    {"stk_cd":"000660","cur_prc":"-500000","flu_rt":"2.5","pred_pre_sig":"5"},
                    {"stk_cd":"123456","cur_prc":"100","flu_rt":"99","pred_pre_sig":"2"},
                    {"stk_cd":"009150","cur_prc":"0","flu_rt":"0","pred_pre_sig":"3"}]}
        def post(url,**kw):
            self.assertEqual(kw["headers"]["api-id"],"ka10095")
            self.assertEqual(set(kw["json"]["stk_cd"].split("|")),provider.FIXED_SYMBOLS)
            return Response()
        with patch.object(provider,"wait_for_us_read_slot"):
            quotes=provider.fixed_quotes("fixture",post)
        self.assertEqual(quotes,{"005930":{"price":100000,"change_pct":1.5},
                                "000660":{"price":500000,"change_pct":-2.5}})

    def test_frontend_fixed_symbols_match_provider_and_no_duplicates(self):
        import re
        script=(Path(__file__).resolve().parents[1]/"frontend/widgets/industry/kr-broadcast-dashboard.js").read_text()
        group_text=script.split("const groups = [",1)[1].split("const finite",1)[0]
        ids=re.findall(r"\['([0-9A-Z]{6})','",group_text)
        self.assertEqual(len(ids),len(set(ids)))
        self.assertEqual(set(ids),provider.FIXED_SYMBOLS)
        self.assertEqual(len(ids),30)
        self.assertTrue({'015760','0091L0','003550'}.issubset(ids))
        self.assertTrue({'229640','263860','0126Z0'}.isdisjoint(ids))

    def test_all_positive_no_fabricated_fall(self):
        self.changes["125"]=0.1
        d=leaders("fixture",self.query,dt.datetime(2026,12,23,10,0,tzinfo=KST),lambda _:None)
        self.assertEqual(d["items"][-1]["rank"],44)
        self.assertEqual(d["items"][-1]["change_pct"],0.1)
    def test_krx300_confirmed_code_and_response(self):
        class Response:
            status_code=200
            def json(self):return {"return_code":0,"cur_prc":"+3484.99","pred_pre_sig":"2","flu_rt":"+0.75"}
        def post(url,**kw):
            self.assertEqual(kw["json"],{"mrkt_tp":"7","inds_cd":"771"})
            self.assertEqual(kw["headers"]["api-id"],"ka20001")
            return Response()
        with patch("backend.providers.kiwoom_kr_sectors.wait_for_us_read_slot"):
            self.assertEqual(krx300_quote("fixture",post),0.75)
    def test_missing_krx300_uses_null_not_fake_data(self):
        d=leaders("fixture",self.query,dt.datetime(2026,12,23,10,0,tzinfo=KST),lambda _:None)
        self.assertIsNone(d["benchmarks"][-1]["change_pct"])
        self.assertEqual(len(d["items"]),4)

    def test_entire_industry_reset_is_not_ranked(self):
        self.changes={code:0 for _,_,codes in CODES.values() for code in codes}
        with self.assertRaisesRegex(ValueError,"sector_all_zero_reset"):
            leaders("fixture",self.query,dt.datetime(2026,12,24,5,55,tzinfo=KST),lambda _:0)
        self.assertEqual(len(self.calls),2,"no member queries for a reset")

    def test_preopening_survives_process_restart_and_switches_to_real_live(self):
        closed=leaders("fixture",self.query,dt.datetime(2026,12,23,16,0,tzinfo=KST),lambda _:0.75)
        live=leaders("fixture",self.query,dt.datetime(2026,12,24,9,1,tzinfo=KST),lambda _:0.5)
        class FakeDateTime(dt.datetime):
            current=dt.datetime(2026,12,24,6,0,tzinfo=KST)
            @classmethod
            def now(cls,tz=None):return cls.current
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"last.json"
            with patch.multiple(provider,LAST_GOOD_PATH=path,_cache=None,_cache_mode=None,_cache_at=0,_token=None,_token_at=0), \
                 patch.object(provider.dt,"datetime",FakeDateTime), \
                 patch.object(provider,"issue_access_token",return_value="fixture") as token, \
                 patch.object(provider,"leaders",return_value=live) as read:
                provider.save_last_good(closed)
                self.assertEqual(provider.load_last_good(FakeDateTime.current),closed)
                self.assertEqual(provider.snapshot(),closed)
                token.assert_not_called();read.assert_not_called()
                FakeDateTime.current=dt.datetime(2026,12,24,9,1,tzinfo=KST)
                self.assertEqual(provider.snapshot(),live)
                self.assertEqual(provider.load_last_good(FakeDateTime.current),live)
                read.assert_called_once()

    def test_zero_response_keeps_last_real_snapshot_in_closed_session(self):
        closed=leaders("fixture",self.query,dt.datetime(2026,12,23,15,40,tzinfo=KST),lambda _:0.75)
        class FakeDateTime(dt.datetime):
            @classmethod
            def now(cls,tz=None):return cls(2026,12,23,20,0,tzinfo=KST)
        with tempfile.TemporaryDirectory() as tmp, \
             patch.multiple(provider,LAST_GOOD_PATH=Path(tmp)/"last.json",_cache=closed,_cache_mode=None,_cache_at=0,_token="fixture",_token_at=0), \
             patch.object(provider.dt,"datetime",FakeDateTime), \
             patch.object(provider,"issue_access_token",return_value="fixture"), \
             patch.object(provider,"leaders",side_effect=ValueError("sector_all_zero_reset")):
            self.assertEqual(provider.snapshot(),dict(closed,stale=True))
            self.assertEqual(provider.snapshot()["as_of"],closed["as_of"])
