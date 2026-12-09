import datetime as dt
import json
import re
import tempfile
import urllib.error
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import us_market_own_news as job


NOW = dt.datetime(2026, 12, 9, 8, 0, tzinfo=dt.timezone.utc)


def rss_item(title, url, description, published="Wed, 09 Dec 2026 07:50:00 GMT"):
    return f"""<item><title>{title}</title><link>{url}</link><description>{description}</description><pubDate>{published}</pubDate></item>"""


class MarketOwnNewsTests(unittest.TestCase):
    def test_market_categories_are_separate_from_stock_move_analysis(self):
        cases = [
            ("Nasdaq adds Acme to the Nasdaq 100 index", "지수"),
            ("Fed Governor Waller discusses the path of interest rates", "연준"),
            ("Federal Reserve rate decision: A 25 basis point rate hike, as expected", "연준"),
            ("Fed holds interest rates steady after its policy meeting", "연준"),
            ("White House announces new tariffs on steel imports", "정책"),
            ("US Treasury yields rise after a weak bond auction", "채권"),
            ("OPEC agrees to extend oil production cuts", "원자재"),
            ("Iran seizes a tanker in the Strait of Hormuz", "국제"),
        ]
        for title, expected in cases:
            with self.subTest(title=title):
                self.assertEqual(job.classify_market(title), expected)

    def test_scheduled_indicator_release_and_technical_articles_are_excluded(self):
        release = "US Initial Jobless Claims Actual 215k (Forecast 210k, Previous 212k)"
        self.assertIsNone(job.classify_market(release))
        self.assertIsNone(job.classify_market("Nasdaq support level and RSI technical analysis"))
        self.assertIsNone(job.classify_market("Nasdaq futures retreat as investors assess rates"))
        self.assertIsNone(job.classify_market("Apple shares rise amid Iran tensions"))
        self.assertIsNone(job.classify_market(
            "Atlanta Fed GDPNow falls to 1.6% from 3.1% for the fourth quarter"))
        self.assertIsNone(job.classify_market(
            "EIA weekly US crude oil inventories +2361K vs +1313K expected"))
        self.assertIsNone(job.classify_market("US consumer confidence falls in December"))
        self.assertIsNone(job.classify_market(
            "US Initial Jobless Claims Actual 215k (Forecast 210k, Previous 212k)"))
        self.assertIsNone(job.classify_market(
            "US CPI Actual 2.7% (Forecast 2.8%, Previous 2.9%)"))
        self.assertEqual(job.classify_market(
            "Fed Governor Waller says CPI remains too high"), "연준")
        self.assertEqual(job.classify_market(
            "Federal Reserve rate decision: A 25 basis point rate hike, as expected"), "연준")
        self.assertIsNone(job.classify_market(
            "Final thoughts before the FOMC decision at 2 pm ET"))
        self.assertIsNone(job.classify_market(
            "For reference: The FOMC statement from October 28, 2026"))
        self.assertIsNone(job.classify_market(
            "Dollar holds steady ahead of the Fed but USD/JPY keeps pushing its luck"))
        self.assertIsNone(job.classify_market(
            "Oil remains rangebound amid lack of new major developments; the FOMC decision could extend losses"))
        self.assertIsNone(job.classify_market(
            "Prop trading: Gold pulls back to its 100-bar MA. Can buyers hold the line?",
            "https://investinglive.com/education/prop-trading-gold-pulls-back-to-its-100-bar-ma-can-buyers-hold-the-line"))

    def test_korean_keyword_is_not_compared_literally_with_english_source_title(self):
        article = {
            "id": "abc123", "category": "연준",
            "title_en": "Fed officials discuss the timing of rate cuts",
            "body": "Federal Reserve officials discussed the timing of future rate decisions. "
                    "The article reports the comments made by the officials.",
            "url": "https://investinglive.com/test", "published_at": NOW.isoformat(),
            "markets": ["나스닥100", "미 국채", "달러"],
        }
        result = job.validate_ai_result({
            "id": 1, "publish": True, "title": "연준 인사, 금리 인하 시점 논의",
            "lines": ["연준 인사들이 향후 금리 인하 시점을 논의했다.",
                      "기사에는 참석 인사들의 발언과 정책 판단 기준이 담겼다."],
            "keyword": "금리 인하 시점 논의",
        }, article)
        self.assertIsNotNone(result)
        self.assertEqual(result["keyword"], "금리 인하 시점 논의")
        self.assertEqual(result["markets"], ["나스닥100", "미 국채", "달러"])

    def test_market_keyword_must_describe_an_event_not_a_source_name(self):
        article = {
            "id": "abc123", "category": "연준",
            "title_en": "Fed officials discuss the timing of rate cuts",
            "body": "GDPNow model estimate for fourth-quarter real GDP growth fell from 3.1% to 1.6%.",
            "url": "https://investinglive.com/gdpnow", "published_at": NOW.isoformat(),
            "markets": ["나스닥100", "미 국채", "달러"],
        }
        result = {
            "id": 1, "publish": True, "title": "4분기 GDP 성장 전망 하향",
            "lines": ["애틀랜타 연준의 GDPNow 모델에서 4분기 GDP 성장률 추정치가 3.1%에서 1.6%로 낮아졌다.",
                      "이는 실제 확정 성장률이 아닌 모델의 추정치다."],
            "keyword": "4분기 GDP 성장 전망 하향",
        }
        self.assertIsNotNone(job.validate_ai_result(result, article))
        for weak in ("애틀랜타 연준 GDPNow", "금 가격 변동", "연준 정책", "GDP"):
            with self.subTest(keyword=weak):
                bad = dict(result, keyword=weak)
                with self.assertRaisesRegex(ValueError, "ai_keyword_not_event_specific"):
                    job.validate_ai_result(bad, article)
        bad_forecast = dict(result, title="4분기 GDP 성장률 1.6%로 하락",
                            lines=["애틀랜타 연준의 GDPNow 모델이 4분기 GDP 성장률을 3.1%에서 1.6%로 낮췄다.",
                                   "소비자 지출 성장률도 3.3%에서 2.5%로 감소했다."])
        with self.assertRaisesRegex(ValueError, "ai_forecast_misrepresented"):
            job.validate_ai_result(bad_forecast, article)

    def test_full_article_reader_uses_bounded_longer_timeout_and_real_article_text(self):
        body = ("<html><head><meta name='description' content='Short meta description only'></head>"
                "<body><article><p>" + ("The Federal Reserve Governor discussed the policy outlook in detail. " * 5)
                + "</p><p>" + ("The official explained the reasons behind the current policy stance. " * 5)
                + "</p></article></body></html>").encode()
        class Headers:
            def get(self, key, default=None):
                return "text/html; charset=utf-8" if key.lower() == "content-type" else default
            def get_content_charset(self):
                return "utf-8"
        class Response:
            headers = Headers()
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit): return body[:limit]
        calls = []
        def opener(request, timeout):
            calls.append((request.full_url, timeout))
            return Response()
        row = {"url": "https://investinglive.com/fed-story", "title_en": "Fed Governor Waller discusses policy"}
        result = job.read_market_article_details([row], opener=opener)[0]
        self.assertEqual(calls[0][1], job.ARTICLE_FETCH_TIMEOUT)
        self.assertEqual(result["source"], "article_or_main_paragraphs")
        self.assertIn("Federal Reserve Governor discussed", result["text"])
        self.assertGreaterEqual(len(result["text"]), job.MIN_BODY_CHARS)

    def test_meta_description_is_not_misreported_as_full_article(self):
        body = b"<html><head><meta name='description' content='This is only a short summary of the article.'></head><body></body></html>"
        class Headers:
            def get(self, key, default=None):
                return "text/html" if key.lower() == "content-type" else default
            def get_content_charset(self): return "utf-8"
        class Response:
            headers = Headers()
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit): return body
        result = job.read_market_article_details(
            [{"url": "https://investinglive.com/fed-story"}],
            opener=lambda request, timeout: Response())[0]
        self.assertEqual(result, {"text": "", "source": "fetch_failed"})

    def test_rss_description_fallback_requires_substantive_excerpt(self):
        short = {"title_en": "Fed Governor Waller discusses rate policy",
                 "url": "https://investinglive.com/fed", "description": "Short excerpt.",
                 "category": "연준", "published_at": NOW.isoformat(), "id": "x"}
        self.assertEqual(job.read_article_bodies([short], reader=lambda *a, **k: [
            {"text": "", "source": "fetch_failed"}]), [])
        long = dict(short, description=("Federal Reserve Governor Waller discussed the policy outlook. " * 15))
        self.assertEqual(job.read_article_bodies([long], reader=lambda *a, **k: [
            {"text": "", "source": "fetch_failed"}])[0]["body_source"], "rss_description")

    def test_rss_pipeline_publishes_two_sentence_fact_news_to_separate_object(self):
        raw = ("<rss><channel>"
               + rss_item("Fed Governor Waller discusses rate policy",
                          "https://investinglive.com/fed-story",
                          "Federal Reserve Governor Waller discussed the current policy outlook. "
                          "The article reports his remarks about the timing of future decisions.")
               + rss_item("OPEC agrees to extend oil production cuts",
                          "https://investinglive.com/oil-story",
                          "OPEC officials discussed production levels and the supply outlook. "
                          "The article describes the comments and the countries involved.")
               + "</channel></rss>").encode()
        body_rows = [
            {"text": ("Federal Reserve Governor Waller discussed the current policy outlook in detail. "
                      + ("The article reports his remarks about the timing of future decisions and the context "
                         "surrounding the discussion. " * 4)), "source": "article_or_main_paragraphs"},
            {"text": ("OPEC officials discussed production levels and the supply outlook in a detailed statement. "
                      + ("The article describes the comments, the countries involved, and the next steps "
                         "being considered by the group. " * 4)), "source": "article_or_main_paragraphs"},
        ]
        calls, uploads = [], []
        ticks = [NOW]

        def reader(items, **kwargs):
            self.assertTrue(kwargs.get("skip_links"))
            return body_rows[:len(items)]

        def groq(article):
            calls.append(article["id"])
            ticks[0] += dt.timedelta(seconds=4)
            return ({
                "id": 1, "publish": True,
                "title": "시장 정책 관련 발언",
                "lines": ["시장 관계자가 정책 방향에 관한 발언을 했다.",
                          "기사에는 발언의 구체적인 내용과 배경이 담겼다."],
                "keyword": "정책 방향 발언",
            }, 120)

        with tempfile.TemporaryDirectory() as directory:
            state_path = Path(directory) / "state.json"
            result = job.run(
                now=NOW, fetcher=lambda url: raw, reader=reader, groq=groq,
                upload=lambda payload, key: uploads.append((payload, key)),
                state_path=state_path, macro_state_path=Path(directory) / "no-macro-state.json",
                sleeper=lambda seconds: ticks.__setitem__(0, ticks[0] + dt.timedelta(seconds=seconds)),
                monotonic=lambda: (ticks[0] - NOW).total_seconds(),
                clock=lambda: ticks[0], close_busy=lambda now: False,
            )
            self.assertEqual(result["published"], 2)
            self.assertEqual(len(calls), 2)
            self.assertEqual(uploads[0][1], "news/ai/us/MARKET-NEWS.json")
            self.assertEqual([len(payload["items"]) for payload, _ in uploads], [1, 2])
            self.assertEqual(uploads[0][0]["items"][0]["generated_at"], (NOW + dt.timedelta(seconds=4)).isoformat())
            self.assertEqual(uploads[1][0]["items"][0]["generated_at"], (NOW + dt.timedelta(seconds=64)).isoformat())
            self.assertTrue(all(len(row["lines"]) == 2 for row in uploads[1][0]["items"]))
            saved = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(len(saved["processed"]), 2)
            self.assertEqual(sum(job.charged_tokens(row) for row in saved["usage"]), 240)

    def test_duplicate_macro_headline_is_read_only_and_filtered(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "macro.json"
            path.write_text(json.dumps({"items": [{
                "title_en": "Fed Governor Waller discusses rate policy",
                "url": "https://www.federalreserve.gov/story",
            }]}), encoding="utf-8")
            urls, titles = job.read_existing_macro_keys(path)
            self.assertIn("https://www.federalreserve.gov/story", urls)
            self.assertIn(job.norm_title("Fed Governor Waller discusses rate policy"), titles)


class MarketOwnSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "state.json"
        self.now = NOW
        self.calls, self.uploads = [], []
        self.article = {
            "id": "article", "source": "InvestingLive", "category": "연준",
            "url": "https://investinglive.com/article", "title_en": "Fed Governor Waller discusses rate policy",
            "fingerprint": "fedarticle", "published_at": NOW.isoformat(),
            "body": "A" * 300, "markets": ["미 국채"],
        }
        self.path.write_text(json.dumps({"pending": [self.article], "processed": {}, "items": [], "usage": []}))

    def analyze(self, article):
        self.calls.append(article["id"])
        return {"id": 1, "publish": True, "title": "연준 정책 발언",
                "keyword": "금리 정책 발언", "lines": ["연준 인사가 금리 정책에 관해 발언했다.",
                "기사에는 정책 판단 기준이 담겼다."]}, 123

    def run_job(self, **overrides):
        args = dict(now=self.now, fetcher=lambda url: b"<rss><channel/></rss>",
                    groq=self.analyze, upload=lambda payload, key: self.uploads.append(payload),
                    state_path=self.path, macro_state_path=Path(self.temp.name) / "no-macro",
                    clock=lambda: self.now, close_busy=lambda now: False)
        args.update(overrides)
        return job.run(**args)

    def test_daily_usage_is_persisted_and_budget_defers_without_dropping_article(self):
        state = job.read_state(self.path)
        state["usage"] = [{"at": NOW.timestamp() - 100, "reserved": job.DAILY_TOKENS - 1}]
        job.write_state(state, self.path)
        result = self.run_job()
        self.assertEqual(result["budget_deferred"], 1)
        self.assertFalse(self.calls)
        self.assertEqual(len(job.read_state(self.path)["pending"]), 1)

    def test_minute_cap_request_cap_and_sixty_second_gap(self):
        state = {}
        t = NOW.timestamp()
        self.assertIsNotNone(job.reserve_usage(state, 100, t))
        self.assertIsNone(job.reserve_usage(state, 100, t + 59))
        self.assertIsNotNone(job.reserve_usage(state, 100, t + 60))
        self.assertIsNone(job.reserve_usage({}, job.MINUTE_TOKENS + 1, t))
        state = {"usage": [{"at": t - 100 - i, "reserved": 1} for i in range(job.DAILY_REQUESTS)]}
        self.assertIsNone(job.reserve_usage(state, 100, t))

    def test_close_analysis_defers_only_new_ai_calls(self):
        result = self.run_job(close_busy=lambda now: True)
        self.assertEqual(result["close_deferred"], 1)
        self.assertFalse(self.calls)
        self.assertEqual(len(job.read_state(self.path)["pending"]), 1)

    def test_provider_429_keeps_queue_and_cooldown_survives_restart(self):
        def limited(article):
            self.calls.append(article["id"])
            raise urllib.error.HTTPError("https://api.groq.com", 429, "rate limit", {"Retry-After": "90"}, None)
        self.assertEqual(self.run_job(groq=limited)["rate_limited"], 1)
        self.now += dt.timedelta(minutes=5)
        self.assertEqual(self.run_job()["budget_deferred"], 1)
        self.assertEqual(self.calls, ["article"])
        self.assertEqual(len(job.read_state(self.path)["pending"]), 1)
        self.now += dt.timedelta(hours=1)
        self.assertEqual(self.run_job()["published"], 1)
        self.assertEqual(self.calls, ["article", "article"])

    def test_failed_r2_upload_retries_saved_article_without_second_ai_call(self):
        def failed(payload, key):
            raise RuntimeError("r2_upload_failed")
        with self.assertRaisesRegex(RuntimeError, "r2_upload_failed"):
            self.run_job(upload=failed)
        self.assertTrue(job.read_state(self.path)["publish_dirty"])
        self.now += dt.timedelta(minutes=5)
        self.run_job()
        self.assertEqual(self.calls, ["article"])
        self.assertEqual(self.uploads[0]["items"][0]["generated_at"], NOW.isoformat())
        self.assertFalse(job.read_state(self.path)["publish_dirty"])

    def test_invalid_state_does_not_reset_budget(self):
        self.path.write_text("{broken")
        with self.assertRaises(ValueError):
            self.run_job()
        self.assertFalse(self.calls)

    def test_20b_request_uses_supported_reasoning_and_token_reservation(self):
        payload = job.build_payload(self.article)
        self.assertEqual(payload["reasoning_effort"], "low")
        self.assertEqual(payload["model"], "openai/gpt-oss-20b")
        self.assertLessEqual(job.reserved_tokens(self.article), job.MINUTE_TOKENS)
        self.assertIsNotNone(re.fullmatch(r"news/(?:stocks|ai)/us/[A-Z][A-Z0-9.-]{0,14}\.json", job.OBJECT_KEY))

    def test_oversized_multibyte_article_is_trimmed_without_blocking_queue(self):
        state = job.read_state(self.path)
        state["pending"][0]["body"] = "한" * job.BODY_CHARS
        job.write_state(state, self.path)
        received = []
        def analyze(article):
            received.append(article)
            return self.analyze(article)
        self.assertEqual(self.run_job(groq=analyze)["published"], 1)
        self.assertLessEqual(job.reserved_tokens(received[0]), job.MINUTE_TOKENS)
        self.assertGreaterEqual(len(received[0]["body"]), job.MIN_BODY_CHARS)



if __name__ == "__main__":
    unittest.main()
