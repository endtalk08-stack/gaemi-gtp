import datetime as dt
import email.utils
import io
import unittest
from pathlib import Path
from unittest.mock import patch
import importlib.util

SCRIPT = Path(__file__).resolve().parents[1] / "ops/do-gateway/test_investinglive_market_ai_20b_20261208.py"
SPEC = importlib.util.spec_from_file_location("investinglive_market_ai_20b_test", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class InvestingLiveMarketAiTest(unittest.TestCase):
    def test_market_model_is_the_existing_20b_model(self):
        self.assertEqual(MODULE.market_ai.MODEL, "openai/gpt-oss-20b")

    def test_only_fed_policy_and_us_indicator_articles_are_selected(self):
        now = dt.datetime(2026, 12, 8, 10, 0, tzinfo=dt.timezone.utc)
        pubdate = email.utils.format_datetime(now)
        xml = f"""<?xml version="1.0"?>
        <rss version="2.0"><channel>
          <item>
            <title>Fed official says policy must remain restrictive</title>
            <link>https://investinglive.com/central-banks/fed-policy-test/</link>
            <description>Federal Reserve policy comments.</description>
            <pubDate>{pubdate}</pubDate>
            <category>Central Banks</category>
          </item>
          <item>
            <title>US CPI rises more than expected in November</title>
            <link>https://investinglive.com/economic-data/us-cpi-test/</link>
            <description>US consumer prices increased in November.</description>
            <pubDate>{pubdate}</pubDate>
            <category>Economic Data</category>
          </item>
          <item>
            <title>RBA leaves Australian cash rate unchanged</title>
            <link>https://investinglive.com/central-banks/rba-test/</link>
            <description>Australia central bank policy decision.</description>
            <pubDate>{pubdate}</pubDate>
            <category>Central Banks</category>
          </item>
          <item>
            <title>Nasdaq futures rise before the opening bell</title>
            <link>https://investinglive.com/markets/nasdaq-futures-test/</link>
            <description>US stock index futures move higher.</description>
            <pubDate>{pubdate}</pubDate>
            <category>Markets</category>
          </item>
        </channel></rss>""".encode()

        with patch.object(MODULE.urllib.request, "urlopen", return_value=io.BytesIO(xml)):
            rows, recent_count, matching_count = MODULE.fetch_candidates(now)

        self.assertEqual(recent_count, 4)
        self.assertEqual(matching_count, 2)
        self.assertEqual([row["category_hint"] for row in rows], ["연준 정책", "지표"])
        self.assertEqual([row["source_id"] for row in rows], [1, 2])

    def test_articles_older_than_24_hours_are_not_selected(self):
        now = dt.datetime(2026, 12, 8, 10, 0, tzinfo=dt.timezone.utc)
        old = email.utils.format_datetime(now - dt.timedelta(hours=25))
        xml = f"""<rss version="2.0"><channel><item>
          <title>Fed official discusses monetary policy</title>
          <link>https://investinglive.com/central-banks/old-fed-test/</link>
          <description>Federal Reserve policy comments.</description>
          <pubDate>{old}</pubDate>
          <category>Central Banks</category>
        </item></channel></rss>""".encode()

        with patch.object(MODULE.urllib.request, "urlopen", return_value=io.BytesIO(xml)):
            rows, recent_count, matching_count = MODULE.fetch_candidates(now)

        self.assertEqual((rows, recent_count, matching_count), ([], 0, 0))

    def test_prompt_excludes_stock_ai_and_price_move_analysis(self):
        self.assertIn("연준 정책", MODULE.SYSTEM_PROMPT)
        self.assertIn("지표", MODULE.SYSTEM_PROMPT)
        self.assertIn("종목별 뉴스", MODULE.SYSTEM_PROMPT)
        self.assertIn("시장 가격이 왜 움직였는지 추측하지 마세요", MODULE.SYSTEM_PROMPT)
        self.assertEqual(
            MODULE.TEST_SCHEMA["schema"]["properties"]["items"]["items"]["properties"]["category"]["enum"],
            ["연준 정책", "지표", "제외"],
        )


if __name__ == "__main__":
    unittest.main()
