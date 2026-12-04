import datetime as dt
import unittest
from email.utils import format_datetime

from backend import us_market_ai as m

NOW = dt.datetime(2026, 12, 4, 6, 0, tzinfo=dt.timezone.utc)


def row(title, hours_ago, url):
    return {"title": title, "description": "설명", "link": url, "originallink": url,
            "pubDate": format_datetime(NOW - dt.timedelta(hours=hours_ago))}


class MarketAiTests(unittest.TestCase):
    def test_collect_keeps_titled_recent_unique_articles(self):
        rows = [row("국제 금값 1.5% 하락…달러 강세", 1, "https://a/1"),
                row("국제 금값 1.5% 하락…달러 강세", 2, "https://b/1"),
                row("금값 오래된 기사", 30, "https://a/2"),
                row("엔비디아 신제품 발표", 1, "https://a/3")]
        articles, fetched = m.collect_articles(m.ASSETS["gold"], NOW, search=lambda q, **k: rows)
        self.assertEqual([a["url"] for a in articles], ["https://a/1"])
        self.assertEqual(fetched, len(rows) * len(m.ASSETS["gold"]["queries"]))

    def test_title_is_built_in_code(self):
        q = {"change_pct": -1.53}
        self.assertEqual(m.title(m.ASSETS["gold"], q, "달러 강세 부담"), "달러 강세 부담으로 금 1.5% 하락")
        self.assertEqual(m.title(m.ASSETS["btc"], {"change_pct": 2.1}, "양자 보안 우려"), "양자 보안 우려로 비트코인 2.1% 상승")

    def test_validate_rejects_numbers_and_results_in_the_cause(self):
        good = {"cause": "반도체주 강세", "hashtag": "반도체강세", "lines": ["a", "b", "c"],
                "confidence": "high", "source_ids": [1]}
        self.assertEqual(m.validate(good, 2), [])
        self.assertIn("cause", m.validate({**good, "cause": "3.5% 급등"}, 2))
        self.assertIn("lines", m.validate({**good, "lines": ["a", "b"]}, 2))
        self.assertIn("source_ids", m.validate({**good, "source_ids": [5]}, 2))

    def test_analyze_ok_and_no_news(self):
        quotes = {"XAUUSD": {"price": 3600, "change_pct": -1.5, "fresh": True}}
        rows = [row("국제 금값 하락", 1, "https://a/1")]
        answer = {"cause": "달러 강세 부담", "hashtag": "달러강세", "lines": ["a", "b", "c"],
                  "confidence": "high", "source_ids": [1]}
        out = m.analyze("gold", now=NOW, quotes=quotes, sectors=[], econ=[], stock_reasons=[],
                        groq=lambda msg: (answer, 100), search=lambda q, **k: rows, reader=lambda *a, **k: [])
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["title"], "달러 강세 부담으로 금 1.5% 하락")
        none = m.analyze("gold", now=NOW, quotes=quotes, sectors=[], econ=[], stock_reasons=[],
                         groq=None, search=lambda q, **k: [], reader=None)
        self.assertEqual(none["status"], "no_news")


if __name__ == "__main__":
    unittest.main()
