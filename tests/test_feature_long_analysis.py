import unittest
import io
import json
from unittest.mock import patch
from backend import kr_popular_full10_test as kr, us_popular_close as us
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

    def test_kr_and_us_preserve_feature_title_without_changing_body_or_keyword(self):
        at="2026-12-24T19:02:00+09:00"
        reply={"kind":"news","title":"테스트, 신규 공급계약 체결 기대감에 상승","headline_keyword":"공급계약 기대에 상승","lines":["첫 문장.","둘째 문장.","셋째 문장."]}
        row={"rank":1,"name":"테스트","direction":"상승","change_pct":12,"status":"raw_response","reply":reply,"selected_sources":[{"url":"https://example.com/source"}]}
        report={"feature_only":True,"mode":"private_admin_popular_summary","slot":"19","completed":True,"started_at":at,"updated_at":at,"rows":[row]}
        saved=[]
        self.assertEqual(publish_intraday(report,lambda _:None,lambda data,key:saved.append(data)),1)
        us_item=project(dict(row,ticker="ANT",called_at=at),"2026-12-24",datetime.now(timezone.utc))
        for item in (saved[0]["items"][0],us_item):
            self.assertEqual(item["title"],reply["title"])
            self.assertEqual(item["keyword"],reply["headline_keyword"])
            self.assertEqual(item["lines"],reply["lines"])
        legacy=dict(row,reply={k:v for k,v in reply.items() if k!="title"},ticker="ANT",called_at=at)
        self.assertNotIn("title",project(legacy,"2026-12-24",datetime.now(timezone.utc)))
        saved.clear()
        self.assertEqual(publish_intraday(dict(report,rows=[legacy]),lambda _:None,lambda data,key:saved.append(data)),1)
        self.assertNotIn("title",saved[0]["items"][0])

    def test_feature_title_prompt_isolated_from_legacy_summary_and_keyword_only(self):
        result={"choices":[{"finish_reason":"stop","message":{"content":"{}"}}],"usage":{"total_tokens":1}}
        calls=[]
        class MockResponse(io.StringIO):
            headers={}
        def mock_urlopen(req,timeout):
            calls.append(json.loads(req.data))
            return MockResponse(json.dumps(result))
        stock={"name":"테스트","direction":"상승","reply":{"lines":["첫 문장."]}}
        with patch.dict(kr.os.environ,{"GROQ_API_KEY":"test-only"}), patch.object(kr.urllib.request,"urlopen",mock_urlopen):
            kr.call_groq(stock,[],feature_only=True)
            kr.call_groq(stock,[],summary_previous=[])
            kr.call_groq(stock,[],keyword_only=True)
            kr.call_groq(stock,[])
            us.call({"name":"테스트"},"2026-12-24",None)
        prompts=[payload["messages"][0]["content"] for payload in calls]
        self.assertEqual(prompts[0],kr.PROMPT+kr.FEATURE_TITLE_PROMPT)
        self.assertEqual(prompts[1:4],[kr.SUMMARY_PROMPT,kr.KEYWORD_PROMPT,kr.PROMPT])
        self.assertIn(kr.FEATURE_TITLE_PROMPT,prompts[4])
        self.assertTrue(all(payload["model"]==kr.MODEL for payload in calls))

    def test_us_feature_five_percent_isolated_from_domestic(self):
        self.assertTrue(all(us.feature_move(rate) for rate in (-10, -5.01, -5, 5, 5.01, 10)))
        self.assertFalse(any(us.feature_move(rate) for rate in (-4.999, 0, 4.999, None, True, "5", float("nan"), float("inf"))))
        self.assertTrue(kr.feature_move(10))
        self.assertTrue(kr.feature_move(-10))
        self.assertFalse(kr.feature_move(5))
        self.assertFalse(kr.feature_move(-5))
        row={"ticker":"ANT","name":"앤트로픽","status":"raw_response","called_at":"2026-12-24T06:02:00+09:00",
             "reply":{"kind":"news","title":"앤트로픽 공급 계약 체결","headline_keyword":"신규 공급 계약 체결","lines":["첫 문장.","둘째 문장.","셋째 문장."]},
             "selected_sources":[{"url":"https://example.com/source"}]}
        at=datetime.now(timezone.utc)
        for rate in (5,-5):
            item=project(dict(row,change_pct=rate),"2026-12-23",at)
            self.assertTrue(item["feature_only"])
            self.assertEqual(item["change_pct"],rate)
            self.assertEqual(item["title"],row["reply"]["title"])
            self.assertEqual(item["keyword"],row["reply"]["headline_keyword"])
            self.assertEqual(item["lines"],row["reply"]["lines"])
            self.assertEqual(item["sources"],row["selected_sources"])
        self.assertIsNone(project(dict(row,change_pct=5,selected_sources=[]),"2026-12-23",at))
        self.assertIsNone(project(dict(row,change_pct=4.999),"2026-12-23",at))

    def test_us_projection_observed_direction(self):
        r={"ticker":"ANT","name":"앤트로픽","change_pct":-12,"status":"raw_response","called_at":"2026-12-24T06:02:00+09:00","reply":{"kind":"news","headline_keyword":"하락 원인","lines":["첫 문장.","둘째 문장.","셋째 문장."]},"selected_sources":[{"url":"https://example.com/source"}]}
        item=project(r,"2026-12-23",datetime.now(timezone.utc))
        self.assertEqual(item["change_pct"],-12)
        self.assertTrue(item["feature_only"])
        self.assertEqual(len(item["lines"]),3)

if __name__=="__main__":unittest.main()
