"""Wire-headline filter, 소분류, 관련 이슈/종목/시장, repeat skipping and the daily translation budget."""
import datetime as dt
import tempfile
import unittest
from pathlib import Path

import backend.us_macro_news as job
from backend.news_rules import classify

NOW = dt.datetime(2026, 11, 27, 18, 0, tzinfo=dt.timezone.utc)
RECENT = "Fri, 27 Nov 2026 17:00:00 GMT"


def rss(*titles, when=RECENT):
    body = "".join("<item><title>FinancialJuice: %s</title><link>https://www.financialjuice.com/News/%d</link>"
                   "<pubDate>%s</pubDate></item>" % (t, i, when) for i, t in enumerate(titles))
    return ("<rss><channel>%s</channel></rss>" % body).encode()


class ClassifyTest(unittest.TestCase):
    def test_noise_and_other_countries_are_dropped(self):
        for title in ["MOC Imbalance", "Goldman Sachs on EUR/USD - FJElite", "Monday FX Options Expiries",
                      "Fear & Greed Index: 21/100 - Extreme Fear",
                      "Saudi civil defense: danger has passed in Jazan",
                      "Saudi civil defense issues warning over potential hazard in Jazan",
                      "Canadian Current Account Actual 4.482B (Forecast 9.4B, Previous 8.84B)",
                      "S&P revises France outlook to negative, affirms A+/A-1 ratings",
                      "PBOC vows to defuse risks and keep Yuan stable",
                      "Hackers have breached the US Air Force's flagship Cloud One computing platform",
                      # No stock and no market to measure a move on.
                      "Putin will hold a meeting on the development of the Navy's nuclear submarine group",
                      "Russia's Foreign Ministry: Russia reserves the right to take retaliatory measures"]:
            self.assertIsNone(classify(title), title)

    def test_stock_news_gets_ticker_and_sub_category(self):
        apple = classify("OpenAI countersues Apple for stealing trade secrets - FT. $AAPL")
        self.assertEqual((apple["category"], apple["tickers"], apple["keyword"]), ("법률", ["AAPL"], "소송"))
        self.assertIn("#영업비밀", apple["issues"])
        nvda = classify("Two Chinese firms installed the high-end NVIDIA Blackwell GPUs at the Shanghai site $NVDA")
        self.assertEqual((nvda["category"], nvda["tickers"]), ("제품", ["NVDA"]))
        self.assertIn("필라델피아 반도체", nvda["markets"])
        self.assertEqual(classify("Musk: Google shows interest in leasing additional compute capacity from SpaceX")["category"], "계약")

    def test_market_news_gets_market_labels(self):
        data = classify("US Advance Goods Trade Balance Actual -149.5B (Forecast -136B, Previous -135.08B)")
        self.assertEqual(data["category"], "지표")
        self.assertEqual(data["markets"], ["나스닥100", "미 국채", "달러"])
        self.assertEqual(classify("NYMEX Diesel December futures settle at $3.7145 a gallon.")["markets"], ["WTI 유가"])
        oil = classify("NYMEX WTI Crude January futures settle at $83.08 a barrel, down 60 cents, 0.72%.")
        self.assertEqual((oil["category"], oil["markets"]), ("원자재", ["WTI 유가"]))
        # Keywords: market words for market news, never forced, never a company word.
        self.assertEqual(classify("Saudi-led coalition: cruise missile launched by Yemen's Houthis toward Riyadh")["keyword"], "군사 충돌")
        self.assertEqual(classify("Ukraine's FM: Oil could only be part of a bigger energy ceasefire deal.")["keyword"], "")
        war = classify("Iran's revolutionary guards' navy: Tanker hits mine on 'unauthorized' route near Hormuz Strait")
        self.assertEqual(war["category"], "국제")
        self.assertIn("#호르무즈해협", war["issues"])
        self.assertIn("WTI 유가", war["markets"])


class CoinEtfTest(unittest.TestCase):
    def test_coin_and_etf_categories(self):
        btc = classify("Bitcoin falls below $80,000 as crypto selloff deepens")
        self.assertEqual((btc["category"], btc["markets"]), ("ETF", ["비트코인"]))
        etf = classify("US spot bitcoin ETFs see $500 million of outflows")
        self.assertEqual(etf["category"], "ETF")
        flows = classify("US equity ETFs record biggest weekly inflows since 2024")
        self.assertEqual((flows["category"], flows["markets"]), ("ETF", ["나스닥100", "S&P500"]))
        self.assertEqual(classify("Crypto Fear & Greed Index: 12/100 - Extreme Fear")["category"], "ETF")
        self.assertIsNone(classify("Cryptostar Corp plans shift to AI and HPC equipment hosting in Utah"))


class CollectorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = Path(self.tmp.name) / "state.json"
        self.uploads = []
        self.sent = []

    def tearDown(self):
        self.tmp.cleanup()

    def run_job(self, raw, usage=lambda: (0, 31000), now=NOW):
        rows = job.parse_feed(raw, "FinancialJuice", None, "rules", now)

        def translator(texts):
            self.sent.append(list(texts))
            return ["번역: " + t for t in texts], "deepl"
        return job.run(now, collector=lambda n: [dict(r) for r in rows], translator=translator,
                       upload=lambda payload, key: self.uploads.append(payload), state_path=self.state,
                       usage=usage)

    def test_wire_headlines_are_labelled_and_repeats_skipped(self):
        self.run_job(rss("Saudi-led coalition: intercepts and destroys ballistic missile launched by Yemen's Houthis",
                         "Saudi-led coalition: intercepts and destroys two ballistic missiles launched by Houthis",
                         "OpenAI countersues Apple for stealing trade secrets - FT. $AAPL", "MOC Imbalance"))
        items = self.uploads[-1]["items"]
        # Individual company headlines are filtered before translation; broad market
        # wire headlines remain available to the breaking-news feed.
        self.assertEqual(len(items), 1)
        self.assertTrue(all(not item["tickers"] for item in items))
        self.assertEqual(items[0]["source"], "FinancialJuice")
        self.assertIn("Saudi-led coalition", items[0]["title_en"])

    def test_financialjuice_drops_company_earnings_and_other_stock_news_before_translation(self):
        rows = job.parse_feed(rss(
            "Salesforce reports quarterly earnings and raises revenue guidance $CRM",
            "Apple price target raised by analyst to $300 $AAPL",
            "NVIDIA announces new product launch $NVDA",
            "Microsoft signs cloud contract with major customer $MSFT",
            "US CPI rises more than expected, lifting Treasury yields",
            "Fed signals rates will remain higher for longer"
        ), "FinancialJuice", None, "rules", NOW)
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(not row["tickers"] for row in rows))
        self.assertEqual({row["category"] for row in rows}, {"지표", "연준"})
        self.assertEqual(self.sent, [])

    def test_daily_budget_is_monthly_limit_over_31_days(self):
        long_titles = ["US Retail Sales %d rose more than expected in a long headline about consumers" % i
                       for i in range(20)]
        out = self.run_job(rss(*long_titles), usage=lambda: (0, 31 * 300))   # 300 characters a day
        self.assertEqual(out["status"], "published")
        self.assertLessEqual(sum(len(t) for t in self.sent[-1]), 300)
        # The rest waits for tomorrow's budget: nothing more is translated today.
        out = self.run_job(rss(*long_titles), usage=lambda: (0, 31 * 300))
        self.assertEqual(out["status"], "budget")
        self.assertEqual(len(self.sent), 1)

    def test_never_past_what_is_left_of_the_month(self):
        out = self.run_job(rss("US Retail Sales rose more than expected"), usage=lambda: (500000, 500000))
        self.assertEqual(out["status"], "budget")
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
