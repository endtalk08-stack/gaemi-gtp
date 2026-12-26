import unittest
from backend.kr_popular_full10_test import feature_article_lines, PROMPT, SUMMARY_PROMPT, publish_intraday
from backend.us_popular_close import project, ETF_PROMPT
from datetime import datetime, timezone

class FeatureLongTest(unittest.TestCase):
    def test_long_and_citations(self):
        self.assertEqual(feature_article_lines("첫 문장(소스 1,2). 둘째 문장(5,6). 셋째 문장."),["첫 문장.","둘째 문장.","셋째 문장."])
        self.assertEqual(feature_article_lines(["한 문장."]),["한 문장."])
        self.assertEqual(feature_article_lines("skip"),[])
        self.assertNotIn("두 문장",PROMPT)
        self.assertNotIn("두 문장",ETF_PROMPT)
        self.assertIn("두 문장",SUMMARY_PROMPT)
    def test_kr_publish_long_feature_only(self):
        saved=[]
        at="2026-12-24T19:02:00+09:00"
        row={"rank":1,"name":"테스트","direction":"상승","change_pct":12,"status":"raw_response","reply":{"headline_keyword":"수요 증가 기대감에 상승","lines":["첫 문장.","둘째 문장.","셋째 문장."]},"selected_sources":[{"url":"https://example.com/source"}]}
        report={"feature_only":True,"mode":"private_admin_popular_summary","slot":"19","completed":True,"started_at":at,"updated_at":at,"rows":[row]}
        self.assertEqual(publish_intraday(report,lambda _:None,lambda data,key:saved.append(data)),1)
        self.assertEqual(len(saved[0]["items"][0]["lines"]),3)
        self.assertEqual(saved[0]["items"][0]["change_pct"],12)

    def test_us_projection_observed_direction(self):
        r={"ticker":"ANT","name":"앤트로픽","change_pct":-12,"status":"raw_response","called_at":"2026-12-24T06:02:00+09:00","reply":{"kind":"news","headline_keyword":"하락 원인","lines":["첫 문장.","둘째 문장.","셋째 문장."]},"selected_sources":[{"url":"https://example.com/source"}]}
        item=project(r,"2026-12-23",datetime.now(timezone.utc))
        self.assertEqual(item["change_pct"],-12)
        self.assertTrue(item["feature_only"])
        self.assertEqual(len(item["lines"]),3)

if __name__=="__main__":unittest.main()
