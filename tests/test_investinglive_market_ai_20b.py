import datetime as dt
import email.utils
import io
import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "ops/do-gateway/test_investinglive_market_ai_20b_20261208.py"
SPEC = importlib.util.spec_from_file_location("investinglive_six_market_test", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class InvestingLiveSixMarketTest(unittest.TestCase):
    def test_six_market_categories_map_to_existing_market_ai_assets(self):
        expected = {
            "nasdaq": "미국 증시",
            "wti": "국제유가",
            "gold": "금",
            "us10y": "미국 국채",
            "dxy": "외환",
            "btc": "비트코인",
        }
        self.assertEqual({key: value["label"] for key, value in MODULE.MARKETS.items()}, expected)
        for market in MODULE.MARKETS.values():
            self.assertIn(market["asset_id"], MODULE.market_ai.ASSETS)

    def test_realistic_titles_classify_by_market_not_individual_stock(self):
        examples = {
            "US futures find relief as tech stocks look to pick themselves up": "nasdaq",
            "Tanker attack raises crude oil supply concerns in the Gulf": "wti",
            "China buys gold through the slump for a 25th month": "gold",
            "Strong demand in three-year US Treasury note sale": "us10y",
            "EUR/USD rebounds after soft US NFP report": "dxy",
            "BlackRock and Fidelity back Bitcoin quantum upgrade": "btc",
        }
        for title, expected in examples.items():
            with self.subTest(title=title):
                self.assertEqual(MODULE.classify_market(title), expected)

    def test_single_company_story_and_technical_analysis_are_not_market_articles(self):
        self.assertIsNone(MODULE.classify_market("Apple shares rise after a product launch"))
        self.assertIsNone(MODULE.classify_market("WTI technical analysis: resistance and support levels"))

    def test_feed_uses_recent_articles_and_selects_one_per_market(self):
        now = dt.datetime(2026, 12, 8, 10, 0, tzinfo=dt.timezone.utc)
        pubdate = email.utils.format_datetime(now)
        old = email.utils.format_datetime(now - dt.timedelta(hours=25))
        xml = f"""<?xml version="1.0"?>
        <rss version="2.0"><channel>
          <item><title>US futures find relief as tech stocks rebound</title>
            <link>https://investinglive.com/markets/us-futures-test/</link>
            <description>Broad US equity futures recovered.</description><pubDate>{pubdate}</pubDate>
          </item>
          <item><title>WTI crude oil rises on supply disruption fears</title>
            <link>https://investinglive.com/commodities/wti-test/</link>
            <description>Oil supply concerns.</description><pubDate>{pubdate}</pubDate>
          </item>
          <item><title>China buys gold through the slump</title>
            <link>https://investinglive.com/commodities/gold-test/</link>
            <description>Central bank gold purchases.</description><pubDate>{pubdate}</pubDate>
          </item>
          <item><title>Strong demand in three-year US Treasury note sale</title>
            <link>https://investinglive.com/forex/treasury-test/</link>
            <description>US Treasury auction demand.</description><pubDate>{pubdate}</pubDate>
          </item>
          <item><title>EUR/USD rebounds after soft US jobs report</title>
            <link>https://investinglive.com/forex/fx-test/</link>
            <description>Dollar weakens against the euro.</description><pubDate>{pubdate}</pubDate>
          </item>
          <item><title>Bitcoin security consortium backs quantum upgrade</title>
            <link>https://investinglive.com/cryptocurrency/btc-test/</link>
            <description>Bitcoin security project.</description><pubDate>{pubdate}</pubDate>
          </item>
          <item><title>Old WTI crude oil report</title>
            <link>https://investinglive.com/commodities/wti-old/</link>
            <description>Old article.</description><pubDate>{old}</pubDate>
          </item>
        </channel></rss>""".encode()

        selected, recent_count, matched_count = MODULE.parse_feed(xml, now)
        self.assertEqual(recent_count, 6)
        self.assertEqual(matched_count, 6)
        self.assertEqual({row["market_id"] for row in selected}, set(MODULE.MARKETS))
        self.assertEqual(len(selected), 6)

    def test_full_article_body_is_required_before_ai(self):
        candidates = [{"title": "test", "url": "https://investinglive.com/test"}]
        rows = MODULE.read_full_bodies(candidates, reader=lambda *args, **kwargs: [
            {"text": "short body", "source": "article"}
        ])
        self.assertEqual(rows, [])

        long_body = "Actual article body. " * 30
        rows = MODULE.read_full_bodies(candidates, reader=lambda *args, **kwargs: [
            {"text": long_body, "source": "article_body"}
        ])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["body_source"], "article_body")

    def test_market_analysis_uses_the_existing_20b_prompt_and_schema(self):
        self.assertEqual(MODULE.market_ai.MODEL, "openai/gpt-oss-20b")
        self.assertIn("lines는 정확히 2개", MODULE.market_ai.SYSTEM_PROMPT)
        self.assertIn("source_ids", MODULE.market_ai.RESPONSE_SCHEMA["schema"]["required"])

    def test_paced_groq_spaces_all_calls_and_counts_actual_tokens(self):
        now = [0.0]
        sleeps = []
        messages = []

        def clock():
            return now[0]

        def sleeper(seconds):
            sleeps.append(seconds)
            now[0] += seconds

        def fake_call(message):
            messages.append(message)
            now[0] += 5
            return ({"ok": True}, 123)

        groq = MODULE.PacedGroq(interval=45, call=fake_call, clock=clock, sleeper=sleeper)
        groq("first")
        groq("second")
        self.assertEqual(sleeps, [45])
        self.assertEqual(messages, ["first", "second"])
        self.assertEqual(groq.calls, 2)
        self.assertEqual(groq.total_tokens, 246)


if __name__ == "__main__":
    unittest.main()
