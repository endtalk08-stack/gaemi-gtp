import datetime as dt
import io
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import us_fed_own_news as fed


NOW = dt.datetime(2026, 12, 11, 20, 0, tzinfo=dt.timezone.utc)
SPEECH_XML = b"""<?xml version="1.0"?>
<rss version="2.0"><channel><item>
<title>Speech by Governor Lisa D. Cook on financial stability analysis</title>
<link>https://www.federalreserve.gov/newsevents/speech/cook20261211a.htm</link>
<pubDate>Fri, 11 Dec 2026 19:15:00 GMT</pubDate>
<description>Continuous Improvement in Financial Stability Analysis</description>
</item></channel></rss>"""
TESTIMONY_XML = b"""<?xml version="1.0"?><rss version="2.0"><channel><item>
<title>Testimony by Vice Chair for Supervision Michelle W. Bowman on supervision and regulation</title>
<link>https://www.federalreserve.gov/newsevents/testimony/bowman20261211a.htm</link>
<pubDate>Fri, 11 Dec 2026 15:00:00 GMT</pubDate>
<description>Hearing on Oversight of Prudential Regulators</description>
</item></channel></rss>"""
HTML = (
    '<html><body><nav><p>Unrelated navigation must not enter the summary.</p></nav>'
    '<div id="article"><h3>Continuous Improvement in Financial Stability Analysis</h3>'
    '<p>Governor Lisa D. Cook discussed financial stability analysis and the importance of monitoring emerging risks across the banking system.</p>'
    '<p>She said the Federal Reserve continues to assess vulnerabilities and improve its supervisory framework.</p>'
    '</div></body></html>'
)


class FedNewsTests(unittest.TestCase):
    def test_extract_only_official_article_body(self):
        title, body = fed.parse_article(HTML)
        self.assertEqual(title, "Continuous Improvement in Financial Stability Analysis")
        self.assertIn("Governor Lisa D. Cook", body)
        self.assertNotIn("Unrelated navigation", body)

    def test_official_url_allows_fed_speech_testimony_and_press_pdf_only(self):
        self.assertTrue(fed.official_url("https://www.federalreserve.gov/newsevents/speech/cook20261211a.htm"))
        self.assertTrue(fed.official_url("https://www.federalreserve.gov/newsevents/testimony/bowman20261211a.htm"))
        self.assertTrue(fed.official_url("https://www.federalreserve.gov/mediacenter/files/FOMCpresconf20261209.pdf"))
        for url in (
            "https://example.com/newsevents/speech.htm",
            "https://www.federalreserve.gov/feeds/speeches.xml",
            "https://www.federalreserve.gov/mediacenter/files/private.pdf",
        ):
            with self.assertRaises(ValueError):
                fed.official_url(url)

    def test_parse_official_speech_and_testimony_rss(self):
        speeches = fed.parse_feed(SPEECH_XML, "speech", NOW)
        testimony = fed.parse_feed(TESTIMONY_XML, "testimony", NOW)
        self.assertEqual(len(speeches), 1)
        self.assertEqual(speeches[0]["feed_type"], "speech")
        self.assertEqual(speeches[0]["url"], "https://www.federalreserve.gov/newsevents/speech/cook20261211a.htm")
        self.assertEqual(len(testimony), 1)
        self.assertEqual(testimony[0]["feed_type"], "testimony")

    def test_schedule_matches_speaker_type_and_time(self):
        event = {
            "id": "fed:speech-cook", "event_type": "speech",
            "time": "2026-12-11T19:15:00Z", "speaker": "리사 쿡",
            "detail": "Continuous Improvement in Financial Stability Analysis · At A Conversation",
        }
        item = fed.parse_feed(SPEECH_XML, "speech", NOW)[0]
        self.assertTrue(fed._feed_item_matches_event(event, item))
        self.assertGreater(fed._detail_score(event, item), 0)
        self.assertIs(fed.select_feed_item(event, [item]), item)

    def test_wrong_speaker_or_event_type_is_not_matched(self):
        event = {
            "id": "fed:speech-waller", "event_type": "speech",
            "time": "2026-12-11T19:15:00Z", "speaker": "크리스토퍼 월러",
            "detail": "Payments",
        }
        item = fed.parse_feed(SPEECH_XML, "speech", NOW)[0]
        self.assertFalse(fed._feed_item_matches_event(event, item))
        testimony_event = {**event, "event_type": "testimony", "speaker": "리사 쿡"}
        self.assertFalse(fed._feed_item_matches_event(testimony_event, item))

    def test_normalize_keeps_two_factual_sentences_and_keyword(self):
        result = fed.normalize({
            "lines": ["쿡 이사는 금융안정 분석에서 신흥 위험 감시가 중요하다고 밝혔다. 연준은 은행 시스템 취약성을 계속 평가하고 있다."],
            "keyword": "금융안정 위험 감시",
        })
        self.assertEqual(len(result["lines"]), 2)
        self.assertEqual(result["keyword"], "금융안정 위험 감시")

    def test_normalize_corrects_observed_fed_proper_noun_misspelling(self):
        result = fed.normalize({
            "lines": [
                "연준은 시리콘밸리 은행(SVB) 실패에 대한 독립 검토를 언급했다.",
                "감독 체계의 책임 구조를 개선하겠다고 밝혔다.",
            ],
            "keyword": "시리콘밸리 은행 감독 실패",
        })
        self.assertIn("실리콘밸리은행(SVB)", result["lines"][0])
        self.assertNotIn("시리콘밸리은행", result["lines"][0])
        self.assertEqual(result["keyword"], "실리콘밸리은행 감독 실패")

    def test_fed_prompt_requires_source_based_proper_noun_spelling(self):
        self.assertIn("원문 철자를 기준으로 확인하라", fed.SYSTEM_PROMPT)
        self.assertIn("확실하지 않으면 원문 영어 이름과 약어를 그대로 병기하라", fed.SYSTEM_PROMPT)
        self.assertIn("임의 음역하거나 비슷한 이름으로 바꾸지 마라", fed.SYSTEM_PROMPT)

    def test_normalize_extracts_keyword_appended_after_two_sentences(self):
        result = fed.normalize({
            "lines": [
                "보먼 부의장은 감독 체계 개선을 보고했다.",
                "연준은 스트레스 테스트 규칙을 개정할 계획이라고 밝혔다。",
                "keyword", ":", "스트레스 테스트 최종 규칙",
            ],
        })
        self.assertEqual(result["lines"], [
            "보먼 부의장은 감독 체계 개선을 보고했다.",
            "연준은 스트레스 테스트 규칙을 개정할 계획이라고 밝혔다.",
        ])
        self.assertEqual(result["keyword"], "스트레스 테스트 최종 규칙")

    def test_normalize_extracts_keyword_from_single_label_item(self):
        result = fed.normalize({
            "lines": [
                "첫 번째 사실 문장입니다.",
                "두 번째 사실 문장입니다.",
                "keyword: 금융안정 감독체계",
            ],
        })
        self.assertEqual(result["keyword"], "금융안정 감독체계")
        self.assertEqual(len(result["lines"]), 2)

    def test_normalize_rejects_unrecognized_extra_sentence(self):
        with self.assertRaises(ValueError):
            fed.normalize({
                "lines": [
                    "첫 번째 사실 문장입니다.",
                    "두 번째 사실 문장입니다.",
                    "세 번째 사실 문장입니다.",
                ],
            })

    def test_sentence_split_does_not_split_english_middle_initial(self):
        result = fed.normalize({
            "lines": [
                "미국 연방준비제도 부위원장 미셸 W. 보우먼은 감독·규제 현대화 진행 상황을 보고했다.",
                "보우먼은 감독 부서의 책임과 권한이 분산돼 있음을 지적했다.",
            ],
            "keyword": "감독·규제 현대화",
        })
        self.assertEqual(len(result["lines"]), 2)
        self.assertIn("미셸 W. 보우먼", result["lines"][0])

    def test_missing_keyword_does_not_require_or_create_a_headline(self):
        result = fed.normalize({
            "lines": ["첫 번째 사실 문장입니다.", "두 번째 사실 문장입니다."],
        })
        self.assertEqual(result, {
            "lines": ["첫 번째 사실 문장입니다.", "두 번째 사실 문장입니다."],
            "keyword": "",
        })
        self.assertNotIn("title", result)

    def test_build_own_news_uses_ai_generation_time_not_rss_time(self):
        event = {"id": "fed:speech-cook", "event_type": "speech", "time": "2026-12-11T19:15:00Z"}
        article = {"url": "https://www.federalreserve.gov/newsevents/speech/cook20261211a.htm",
                   "published_at": "2026-12-11T19:15:00+00:00"}
        result = {"lines": ["첫 번째 사실 문장입니다.", "두 번째 사실 문장입니다."],
                  "keyword": "금융안정 위험 감시", "generated_at": NOW.isoformat()}
        item = fed.build_own_news_item(event, article, result, NOW)
        self.assertEqual(item["source"], "개미지티피")
        self.assertEqual(item["category"], "연준")
        self.assertEqual(item["title"], "")
        self.assertEqual(item["article_format"], "fed_two_sentence_summary")
        self.assertEqual(item["published_at"], article["published_at"])
        self.assertEqual(item["ai_analyzed_at"], NOW.isoformat())
        self.assertEqual(item["summary"], "첫 번째 사실 문장입니다.\n\n두 번째 사실 문장입니다.")
        self.assertEqual(len(item["id"]), 16)

    def test_future_schedule_does_not_poll_or_call_ai(self):
        future = {
            "id": "fed:speech-future", "event_type": "speech",
            "time": (NOW + dt.timedelta(minutes=10)).isoformat(),
            "speaker": "리사 쿡", "detail": "Financial Stability",
        }
        calls = []
        with tempfile.TemporaryDirectory() as directory:
            result = fed.run_scheduled_events(
                [future], NOW, state_path=Path(directory) / "state.json",
                feed_fetcher=lambda url: calls.append(url) or b"<rss><channel/></rss>",
                summarizer=lambda article: self.fail("AI must not run before scheduled time"),
            )
        self.assertEqual(result["status"], "skipped")
        self.assertEqual(calls, [])

    def test_due_speech_runs_once_and_publishes_through_callback(self):
        event = {
            "id": "fed:speech-cook", "event_type": "speech",
            "time": "2026-12-11T19:15:00Z", "speaker": "리사 쿡",
            "detail": "Continuous Improvement in Financial Stability Analysis · At A Conversation",
        }
        calls, published = [], []
        def feed_fetcher(url):
            calls.append(url)
            return SPEECH_XML if url == fed.RSS_FEEDS["speech"] else b"<rss><channel/></rss>"
        def article_fetcher(url, fallback_title=""):
            self.assertEqual(url, "https://www.federalreserve.gov/newsevents/speech/cook20261211a.htm")
            return {"url": url, "title": "Continuous Improvement in Financial Stability Analysis",
                    "body": "Governor Lisa D. Cook discussed financial stability analysis and the importance of monitoring emerging risks across the banking system. " * 2}
        def summarizer(article):
            return {"lines": ["첫 번째 사실 문장입니다.", "두 번째 사실 문장입니다."],
                    "keyword": "금융안정 위험 감시", "generated_at": NOW.isoformat(),
                    "model": fed.MODEL, "usage": {"total_tokens": 120}}
        with tempfile.TemporaryDirectory() as directory:
            state_path = Path(directory) / "state.json"
            result = fed.run_scheduled_events(
                [event], NOW, on_news=lambda items: published.extend(items),
                state_path=state_path, feed_fetcher=feed_fetcher,
                article_fetcher=article_fetcher, summarizer=summarizer,
            )
            self.assertEqual(result, {"status": "published", "generated": 1})
            self.assertEqual(len(published), 1)
            self.assertEqual(published[0]["category"], "연준")
            again = fed.run_scheduled_events(
                [event], NOW + dt.timedelta(minutes=1), on_news=lambda items: self.fail("duplicate publish"),
                state_path=state_path, feed_fetcher=feed_fetcher,
                article_fetcher=article_fetcher, summarizer=summarizer,
            )
        self.assertEqual(again["status"], "skipped")
        self.assertEqual(len(calls), 2)

    def test_press_conference_pdf_url_uses_scheduled_new_york_date(self):
        class FakePage:
            def extract_text(self):
                return "Transcript of Chairman Warsh's Press Conference Opening Statement\n" + ("Policy and inflation statement. " * 20)
        class FakeReader:
            def __init__(self, stream):
                self.pages = [FakePage()]
        def opener(request, timeout):
            self.assertEqual(request.full_url,
                             "https://www.federalreserve.gov/mediacenter/files/FOMCpresconf20261209.pdf")
            return io.BytesIO(b"%PDF-test")
        event = {"time": "2026-12-09T19:30:00Z"}
        with patch.dict(sys.modules, {"pypdf": types.SimpleNamespace(PdfReader=FakeReader)}):
            article = fed.fetch_press_conference_transcript(event, opener=opener)
        self.assertIn("Warsh", article["title"])
        self.assertGreater(len(article["body"]), 100)

    def test_minutes_release_resolves_exact_official_html(self):
        event = {"time": "2026-12-30T19:00:00Z"}
        release = b'<h1>Minutes of the Federal Open Market Committee</h1><a href="/monetarypolicy/fomcminutes20261209.htm">Minutes</a>'
        minutes = ('<article><h3>Minutes of the Federal Open Market Committee</h3>'
                   '<p>Policymakers discussed inflation and employment and agreed that future changes would depend on incoming data. '
                   'Further increases were considered by most participants.</p>'
                   '<p>Attendance This is information about attendees only.</p></article>').encode()
        seen = []
        def opener(req, timeout):
            seen.append(req.full_url)
            return io.BytesIO(release if "pressreleases" in req.full_url else minutes)
        article = fed.fetch_minutes(event, opener=opener)
        self.assertEqual(seen, [
            "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261230a.htm",
            "https://www.federalreserve.gov/monetarypolicy/fomcminutes20261209.htm"])
        self.assertEqual(article["published_at"], "2026-12-30T19:00:00+00:00")
        self.assertNotIn("attendees only", article["body"])
        self.assertEqual(article["event_type"], "fomc_minutes")

    def test_minutes_missing_or_ambiguous_link_does_not_summarize(self):
        event = {"time": "2026-12-30T19:00:00Z"}
        for release in [
            b'<h1>Minutes of the Federal Open Market Committee</h1>',
            b'<h1>Minutes of the Federal Open Market Committee</h1><a href="/monetarypolicy/fomcminutes20261209.htm">A</a><a href="/monetarypolicy/fomcminutes20261101.htm">B</a>',
            b'<h1>Minutes of the Federal Open Market Committee</h1><a href="/monetarypolicy/fomcminutes20251209.htm">Old</a>',
        ]:
            with self.assertRaises(ValueError):
                fed.fetch_minutes(event, opener=lambda req, timeout: io.BytesIO(release))

    def test_due_minutes_once_no_rss(self):
        now = dt.datetime(2026, 12, 30, 19, 5, tzinfo=dt.timezone.utc)
        event = {"id": "fed:minutes", "event_type": "fomc_minutes", "time": "2026-12-30T19:00:00Z"}
        calls, published = [], []
        def fetch(event):
            calls.append(event["id"])
            return {"url": "https://www.federalreserve.gov/monetarypolicy/fomcminutes20261209.htm",
                    "published_at": event["time"], "title": "Minutes", "body": "Test policy text. " * 10,
                    "event_type": "fomc_minutes"}
        def summarize(article):
            self.assertEqual(article["event_type"], "fomc_minutes")
            return {"lines": ["연준 의사록에서 지난 회의의 정책 결정이 확인됐다.", "위원들은 물가 흐름을 주시했다."], "keyword": "연준 의사록 물가 위험"}
        with tempfile.TemporaryDirectory() as directory:
            opts = dict(state_path=Path(directory) / "state.json", minutes_fetcher=fetch,
                        feed_fetcher=lambda url: self.fail("minutes must not poll speech RSS"),
                        summarizer=summarize, on_news=lambda items: published.extend(items))
            self.assertEqual(fed.run_scheduled_events([event], now-dt.timedelta(minutes=10), **opts)["generated"], 0)
            self.assertEqual(fed.run_scheduled_events([event], now, **opts)["generated"], 1)
            self.assertEqual(fed.run_scheduled_events([event], now+dt.timedelta(minutes=5), **opts)["generated"], 0)
        self.assertEqual(calls, ["fed:minutes"])
        self.assertEqual(len(published), 1)
        self.assertEqual(published[0]["category"], "연준")
        self.assertEqual(published[0]["article_format"], "fed_two_sentence_summary")
        self.assertEqual(published[0]["source_url"], "https://www.federalreserve.gov/monetarypolicy/fomcminutes20261209.htm")

    def test_independent_20b_request_shape(self):
        body = "The Committee discussed inflation and financial stability. Policy remains data dependent. " * 2
        article = {"url": fed.TEST_URL, "title": "Speech", "body": body}
        def opener(req, timeout):
            payload = json.loads(req.data)
            self.assertEqual(payload["model"], "openai/gpt-oss-20b")
            self.assertEqual(payload["response_format"], {"type": "json_object"})
            self.assertEqual(payload["messages"][0]["content"], fed.SYSTEM_PROMPT)
            self.assertIn("한국어 요약 문장 두 개만 넣어라", fed.SYSTEM_PROMPT)
            self.assertIn("keyword는 배열 바깥에 있는 별도 문자열 필드다", fed.SYSTEM_PROMPT)
            self.assertIn("별도의 뉴스 제목이나 헤드라인은 만들지 마라", fed.SYSTEM_PROMPT)
            self.assertNotIn('"title"', fed.SYSTEM_PROMPT)
            self.assertIn(body, payload["messages"][1]["content"])
            self.assertNotIn("오늘 움직임:", payload["messages"][1]["content"])
            self.assertEqual(req.get_header("User-agent"), "gaemiGTP-market-ai/1.0")
            return io.BytesIO(json.dumps({
                "choices": [{"finish_reason": "stop", "message": {"content": json.dumps({
                    "lines": ["연준은 금융안정 위험을 점검하고 있다.", "정책 결정은 경제 상황을 바탕으로 이뤄진다."],
                    "keyword": "금융안정 위험 점검"
                })}}], "model": fed.MODEL, "usage": {"total_tokens": 100}
            }).encode())
        result = fed.summarize(article, api_key="unit-test-only", opener=opener)
        self.assertEqual(result["keyword"], "금융안정 위험 점검")
        self.assertEqual(len(result["lines"]), 2)
        self.assertNotIn("title", result)


if __name__ == "__main__":
    unittest.main()

