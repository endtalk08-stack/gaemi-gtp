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

if __name__=="__main__":unittest.main()
