import copy
import datetime as dt
import unittest
from backend import us_econ_calendar as j
from backend.us_indicator_pairs import pair_economic_items
from backend.us_indicator_profiles import indicator_intro

WHEN="2026-12-23T13:30:00.000Z"
RELEASE=dt.datetime.fromisoformat(WHEN.replace("Z","+00:00"))
MORNING=dt.datetime.fromisoformat("2026-12-23T07:52:00+09:00")
def row(period,actual=None,ident=None):
    en="PCE Price Index "+period
    return j.build([{"title":en,"date":WHEN,"id":ident or period,"importance":1,"actual":actual,"forecast":0.1 if period=="MoM" else 3.7,"previous":0.3 if period=="MoM" else 3.8,"scale":None,"unit":"%"}],{})[0]

class IndicatorPairs(unittest.TestCase):
    def test_registry_every_configured_indicator(self):
        self.assertTrue(all(indicator_intro(n) for n in j.NAMES))
        self.assertEqual(indicator_intro("PCE Price Index MoM"),indicator_intro("PCE Price Index YoY"))
        self.assertNotEqual(indicator_intro("Core PCE Price Index MoM"),indicator_intro("PCE Price Index MoM"))
        self.assertEqual(indicator_intro("unknown"),"")
    def test_group_only_matching_periods_and_time(self):
        rows=[row("MoM"),row("YoY")]
        before=copy.deepcopy(rows)
        group=pair_economic_items(rows)
        self.assertEqual(rows,before)
        self.assertEqual(len(group),1)
        self.assertEqual(group[0]["title"],"PCE 물가")
        self.assertEqual([p["forecast"] for p in group[0]["periods"]],["0.1%","3.7%"])
        self.assertEqual(len(pair_economic_items([rows[0],dict(rows[1],time="2026-12-24T13:30:00Z")])),2)
        self.assertEqual(len(pair_economic_items([*rows,row("MoM",ident="duplicate")])),3)
    def test_one_reminder_and_merge_published_reminders(self):
        rows=[row("MoM"),row("YoY")]
        state={"items":rows,"reminded":["MoM","YoY"]}
        news=j.upcoming_news(state,MORNING)
        self.assertEqual(len(news),1)
        self.assertIn("전월비와 전년비",news[0]["title"])
        self.assertIn("예상 0.1%",news[0]["title"])
        self.assertIn("예상 3.7%",news[0]["title"])
        self.assertTrue(news[0]["indicator_intro"])
        self.assertEqual(j.upcoming_news(state,MORNING),[])
    def test_both_release_values_and_partial_enrichment_same_id(self):
        m,y=row("MoM",0.2),row("YoY",3.6)
        self.assertEqual(j.paired_releases([m,row("YoY")],[],RELEASE+dt.timedelta(minutes=1)),[])
        first=j.paired_releases([m,row("YoY")],[],RELEASE+dt.timedelta(minutes=6))
        self.assertEqual(len(first),1)
        final=j.paired_releases([m,y],first,RELEASE+dt.timedelta(minutes=12))
        self.assertEqual(final[0]["id"],first[0]["id"])
        self.assertEqual(final[0]["keyword"],"PCE 전월비 예상 상회·전년비 예상 하회")
        self.assertIn("전년비는 3.6%",final[0]["title"])
        self.assertEqual(j.paired_releases([m,y],final,RELEASE+dt.timedelta(minutes=13)),[])
if __name__=="__main__":unittest.main()
