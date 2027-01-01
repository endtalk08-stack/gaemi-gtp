import datetime as dt
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo
from backend import broadcast_us_popular as rank
from backend import us_popular_close as close
from backend import us_news_shared as shared
from backend.providers import kiwoom_us_quotes as quotes

NY=ZoneInfo("America/New_York")
def moment(hour, minute=0, day=30):
    return dt.datetime(2026,12,day,hour,minute,tzinfo=NY).astimezone(rank.KST)

def sample(at):
    return {"return_code":0,"base_date":at.strftime("%Y%m%d"),"base_time":at.strftime("%H%M%S"),
            "result_list":[{"rank":str(i),"stk_cd":"TEST"+str(i),"stk_nm":"종목"+str(i),
                "stex_tp":"ND","curr_pric":"12.5","sign_for_gjga":"2","diff_rate_for_gjga":"5.1"}
                for i in range(1,21)]}

class TwoHourPopularityTest(unittest.TestCase):
    def test_slots_ny_regular_dst_earlyclose_holiday(self):
        for h in (10,12,14):
            self.assertEqual(rank.analysis_slot(moment(h)),str(h))
            self.assertIsNone(rank.analysis_slot(moment(h,11)))
        self.assertIsNone(rank.analysis_slot(moment(11)))
        self.assertIsNone(rank.analysis_slot(moment(16,0)))
        self.assertEqual(rank.analysis_slot(moment(16,2)),"close")
        self.assertEqual(rank.analysis_slot(moment(13,2,24)),"close")
        self.assertIsNone(rank.analysis_slot(moment(14,0,24)))
        self.assertIsNone(rank.analysis_slot(moment(10,0,26)))
        self.assertIsNone(rank.analysis_slot(moment(10,0,25)))
        summer=dt.datetime(2026,7,14,10,0,tzinfo=NY)
        self.assertEqual(rank.analysis_slot(summer),"10")
    def test_correct_slot_required(self):
        at=moment(10)
        identity=rank.slot_identity(at)
        data=rank.snapshot(sample(at),at)
        data.update(session_date=identity[0],analysis_slot=identity[1])
        self.assertTrue(rank.snapshot_matches_slot(data,identity))
        self.assertEqual(len(close.select_rank(data,at,"10")[1]),20)
        with self.assertRaisesRegex(ValueError,"wrong_analysis_slot"):
            close.select_rank(data,at,"12")
        with self.assertRaisesRegex(ValueError,"stale"):
            close.select_rank(data,at+dt.timedelta(minutes=9),"10")
    def test_attempts_deduplicated_across_all_previous_slots(self):
        data={"10":[{"ticker":"IONQ","called_at":"x"},{"ticker":"TSLA"}],
              "12":[{"ticker":"MU","called_at":"x"},{"ticker":"IONQ","called_at":"x"}],
              "14":[{"ticker":"NVDA","called_at":"x"}],
              "mid":[{"ticker":"SOXL","called_at":"x"}]}
        def read(key):
            slot=key.split("us-popular-")[1].split("-")[0]
            return {"rows":data.get(slot,[])}
        self.assertEqual(close.attempted_before("2026-12-30","14",read),{"IONQ","MU","SOXL"})
        self.assertEqual(close.attempted_before("2026-12-30","close",read),{"IONQ","MU","SOXL","NVDA"})
    def test_one_rank_request_each_slot_no_between(self):
        ticks=[moment(9,59),moment(10),moment(10,1),moment(10,2),moment(11),moment(12),moment(12,1),moment(14),moment(14,1),moment(16,2),moment(16,3),moment(16,11)]
        idx=0
        saved={}
        requests=[]
        real_datetime=dt.datetime
        class Clock(real_datetime):
            @classmethod
            def now(cls,tz=None):
                return ticks[idx].astimezone(tz) if tz else ticks[idx].replace(tzinfo=None)
        class Finished(Exception):pass
        def sleep(_):
            nonlocal idx
            idx+=1
            if idx==len(ticks):raise Finished()
        def fetch(token):
            self.assertEqual(token,"fake-token")
            requests.append(rank.slot_identity(ticks[idx])[1])
            return sample(ticks[idx])
        def upload(data):
            saved.clear();saved.update(data)
        with patch.object(rank.dt,"datetime",Clock), patch.object(rank.time,"sleep",sleep), patch.object(quotes,"issue_access_token",return_value="fake-token"), patch.object(shared,"read_r2_json",side_effect=lambda _:dict(saved)), patch.object(rank,"fetch_rank",side_effect=fetch), patch.object(rank,"upload_snapshot",side_effect=upload):
            with self.assertRaises(Finished):rank.main()
        self.assertEqual(requests,["10","12","14","close"])
        self.assertEqual(saved["analysis_slot"],"close")

    def test_close_snapshot_never_accepts_preclose_clock(self):
        before=moment(15,59,31)
        after=moment(16,2,31)
        data=rank.snapshot(sample(before),after)
        data.update(session_date="2026-12-31",analysis_slot="close")
        self.assertFalse(rank.snapshot_matches_slot(data,rank.slot_identity(after)))
        at_close=rank.snapshot(sample(moment(16,0,31)),after)
        at_close.update(session_date="2026-12-31",analysis_slot="close")
        self.assertTrue(rank.snapshot_matches_slot(at_close,rank.slot_identity(after)))

    def test_close_auth_rejected_8005_retries_once_with_fresh_token(self):
        for succeeds in (True,False):
            ticks=[moment(16,2,31),moment(16,3,31),moment(16,4,31),moment(16,5,31),moment(16,11,31)]
            idx=0
            saved={"ok":True,"market":"us","window":"1m","session_date":"2026-12-31","analysis_slot":"14"}
            requests=[]
            real_datetime=dt.datetime
            class Clock(real_datetime):
                @classmethod
                def now(cls,tz=None):
                    return ticks[idx].astimezone(tz) if tz else ticks[idx].replace(tzinfo=None)
            class Finished(Exception):pass
            def sleep(_):
                nonlocal idx
                idx+=1
                if idx==len(ticks):raise Finished()
            def fetch(token):
                requests.append(token)
                if len(requests)==1 or not succeeds:raise RuntimeError("us_popular_rejected_8005")
                return sample(ticks[idx])
            def upload(data):
                saved.clear();saved.update(data)
            with patch.object(rank.dt,"datetime",Clock), patch.object(rank.time,"sleep",sleep), patch.object(quotes,"issue_access_token",side_effect=["expired","renewed"]), patch.object(shared,"read_r2_json",side_effect=lambda _:dict(saved)), patch.object(rank,"fetch_rank",side_effect=fetch), patch.object(rank,"upload_snapshot",side_effect=upload):
                with self.assertRaises(Finished):rank.main()
            self.assertEqual(requests,["expired","renewed"])
            self.assertEqual(saved["analysis_slot"],"close" if succeeds else "14")
            if succeeds:self.assertEqual(saved["rank_as_of"],ticks[1].isoformat())

    def test_feature_observed_rate_not_old_article_quote(self):
        row={"ticker":"ANT","name":"앤트로픽","change_pct":-7.0,"observed_price":142.60}
        self.assertEqual(close.observed_move_text("앤트로픽, 국제유가 급등과 지정학적 긴장으로 인한 시장 전반 하락에 5.9% 급락",row,title=True),
                         "앤트로픽, 국제유가 급등과 지정학적 긴장으로 인한 시장 전반 하락에 7% 급락")
        self.assertEqual(close.observed_move_text("특히 인공지능 기업인 앤트로픽은 5.91% 급락해 144.30달러에 거래되었다.",row),
                         "특히 인공지능 기업인 앤트로픽은 7% 급락해 142.6달러에 거래되었다.")
        self.assertEqual(close.observed_move_text("보도 당시 앤트로픽은 5.91% 급락했다.",row),"보도 당시 앤트로픽은 5.91% 급락했다.")
        self.assertEqual(close.observed_move_text("마이크론과 엔비디아는 각각 2.23%, 1.31% 하락했다.",row),"마이크론과 엔비디아는 각각 2.23%, 1.31% 하락했다.")
        self.assertEqual(close.observed_move_text("앤트로픽은 매출 5% 상승을 발표했다.",row),"앤트로픽은 매출 5% 상승을 발표했다.")
        self.assertEqual(close.observed_move_text("앤트로픽은 7% 하락했다.",row),"앤트로픽은 7% 하락했다.")
        self.assertIsNone(close.observed_move_text("앤트로픽은 5.91% 상승했다.",row))
        self.assertEqual(close.observed_move_text("앤트로픽, 다른 종목 2% 하락에 약세",row,title=True),"앤트로픽, 다른 종목 2% 하락에 약세")

    def test_projection_corrects_snapshot_and_inverse_mechanism(self):
        at=moment(12,5,31)
        row={"ticker":"ANT","name":"앤트로픽","change_pct":-7,"observed_price":142.6,"called_at":at.isoformat(),
             "status":"raw_response","selected_sources":[{"title":"관련 기사","url":"https://example.com/a"}],
             "reply":{"title":"앤트로픽, 5.9% 하락","headline_keyword":"AI 업종 약세로 하락","lines":["앤트로픽은 5.91% 급락해 144.30달러에 거래되었다.","원유 가격은 6% 올랐다."]}}
        item=close.project(row,"2026-12-31",at)
        self.assertEqual(item["title"],"앤트로픽, 7% 하락")
        self.assertEqual(item["lines"],["앤트로픽은 7% 급락해 142.6달러에 거래되었다.","원유 가격은 6% 올랐다."])
        row.update(ticker="SOXS",name="SOXS",change_pct=5.75,etf={"leverage":-3,"constituents":[]})
        row["reply"]={"title":"SOXS 상승","headline_keyword":"반도체 약세 인버스 상승","lines":["반도체 섹터의 약세가 SOXS의 5.75% 상승으로 연결되었으며, 이는 투자자들이 하락 기대에 따라 인버스 레버리지 상품을 매수한 결과이다."]}
        self.assertEqual(close.project(row,"2026-12-31",at)["lines"],["반도체 섹터의 약세가 SOXS의 5.75% 상승으로 연결되었다."])

if __name__=="__main__":unittest.main()
