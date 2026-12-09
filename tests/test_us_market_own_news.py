import datetime as dt
import json
import tempfile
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
            ("Nasdaq futures retreat as investors assess rates", "지수"),
            ("Fed Governor Waller discusses the path of interest rates", "연준"),
            ("White House announces new tariffs on steel imports", "정책"),
            ("US Treasury yields rise after a weak bond auction", "채권"),
            ("WTI crude oil supply concerns return to focus", "원자재"),
            ("Iran tensions raise risks around the Strait of Hormuz", "국제"),
            ("US consumer confidence falls in December", "지표"),
        ]
        for title, expected in cases:
            with self.subTest(title=title):
                self.assertEqual(job.classify_market(title), expected)

    def test_scheduled_indicator_release_and_technical_articles_are_excluded(self):
        release = "US Initial Jobless Claims Actual 215k (Forecast 210k, Previous 212k)"
        self.assertIsNone(job.classify_market(release))
        self.assertIsNone(job.classify_market("Nasdaq support level and RSI technical analysis"))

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

    def test_rss_pipeline_publishes_two_sentence_fact_news_to_separate_object(self):
        raw = ("<rss><channel>"
               + rss_item("Fed Governor Waller discusses rate policy",
                          "https://investinglive.com/fed-story",
                          "Federal Reserve Governor Waller discussed the current policy outlook. "
                          "The article reports his remarks about the timing of future decisions.")
               + rss_item("WTI crude supply outlook changes after OPEC comments",
                          "https://investinglive.com/oil-story",
                          "OPEC officials discussed production levels and the supply outlook. "
                          "The article describes the comments and the countries involved.")
               + "</channel></rss>").encode()
        body_rows = [
            {"text": "Federal Reserve Governor Waller discussed the current policy outlook in detail. "
                     "The article reports his remarks about the timing of future decisions and the context "
                     "surrounding the discussion.", "source": "article"},
            {"text": "OPEC officials discussed production levels and the supply outlook in a detailed statement. "
                     "The article describes the comments, the countries involved, and the next steps "
                     "being considered by the group.", "source": "article"},
        ]
        calls, uploads = [], []

        def reader(items, **kwargs):
            self.assertTrue(kwargs.get("skip_links"))
            return body_rows[:len(items)]

        def groq(article):
            calls.append(article["id"])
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
                sleeper=lambda seconds: None, monotonic=lambda: 0,
            )
            self.assertEqual(result["published"], 2)
            self.assertEqual(len(calls), 2)
            self.assertEqual(uploads[0][1], "news/ai/us/MARKET_NEWS.json")
            self.assertEqual(len(uploads[0][0]["items"]), 2)
            self.assertTrue(all(len(row["lines"]) == 2 for row in uploads[0][0]["items"]))
            saved = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(len(saved["processed"]), 2)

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


if __name__ == "__main__":
    unittest.main()
