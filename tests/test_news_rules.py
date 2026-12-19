"""Wire-headline filters, labels, repeats and 15-minute freshness."""
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

import backend.us_macro_news as job
from backend.news_rules import classify

NOW = dt.datetime(2026, 11, 27, 18, 0, tzinfo=dt.timezone.utc)
RECENT = "Fri, 27 Nov 2026 17:55:00 GMT"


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

    def run_job(self, raw, now=NOW):
        rows = job.parse_feed(raw, "FinancialJuice", "속보", "rules", now)

        def google_translator(texts):
            self.sent.append(list(texts))
            return ["번역: " + t + "했다." for t in texts], "google"
        return job.run(now, collector=lambda n: [dict(r) for r in rows], wire_translator=google_translator,
                       upload=lambda payload, key: self.uploads.append(payload), state_path=self.state)

    def test_wire_headlines_are_labelled_and_repeats_skipped(self):
        self.run_job(rss("Saudi-led coalition: intercepts and destroys ballistic missile launched by Yemen's Houthis",
                         "Saudi-led coalition: intercepts and destroys two ballistic missiles launched by Houthis",
                         "OpenAI countersues Apple for stealing trade secrets - FT. $AAPL", "MOC Imbalance"))
        items = self.uploads[-1]["items"]
        # Repeated alerts and FJ order-imbalance dashboard updates are skipped.
        # The lawsuit keeps its rule label as rule_category.
        self.assertEqual(len(items), 2)
        apple = next(i for i in items if i["tickers"] == ["AAPL"])
        self.assertEqual((apple["category"], apple["rule_category"]), ("속보", "법률"))
        self.assertNotIn("$AAPL", apple["title_en"])
        self.assertEqual(apple["source"], "FinancialJuice")

    def test_order_imbalance_updates_are_excluded_only_from_financialjuice(self):
        for title in ("FJ Imbalance: Buy $500M", "FJ 불균형: 매수 5억 달러",
                      "MOC Imbalance", "NYSE Order Imbalance: Sell $100M",
                      "매수 불균형: 5억 달러"):
            self.assertTrue(job.statistical_post({"source": "FinancialJuice", "title": title}), title)
            self.assertFalse(job.statistical_post({"source": "연준", "title": title}), title)
        rows = job.parse_feed(rss("FJ Imbalance: Buy $500M",
                                  "Fed discusses global trade imbalances",
                                  "NVIDIA announces new product launch $NVDA"),
                              "FinancialJuice", "속보", "rules", NOW)
        self.assertEqual(len(rows), 2)

    def test_fjelite_paid_analysis_is_excluded_but_regular_bank_news_stays(self):
        rows = job.parse_feed(rss("Deutsche Bank on institutional investor outflows - FJElite",
                                  "Goldman Sachs on the Fed outlook - FJELite",
                                  "Deutsche Bank raises Apple target price to $300 $AAPL"),
                              "FinancialJuice", "속보", "rules", NOW)
        self.assertEqual(len(rows), 1)
        self.assertTrue(job.statistical_post({"source": "FinancialJuice", "title": "도이체방크, 기관 투자자 자금 유출에 대해 - FJElite"}))
        self.assertFalse(job.statistical_post({"source": "개미지티피", "title": "도이체방크 - FJElite"}))

    def test_financialjuice_keeps_non_earnings_headlines_under_속보_with_rule_label(self):
        rows = job.parse_feed(rss(
            "Salesforce reports quarterly earnings and raises revenue guidance $CRM",
            "Apple price target raised by analyst to $300 $AAPL",
            "NVIDIA announces new product launch $NVDA",
            "Microsoft signs cloud contract with major customer $MSFT",
            "US CPI rises more than expected, lifting Treasury yields",
            "Fed signals rates will remain higher for longer"
        ), "FinancialJuice", "속보", "rules", NOW)
        self.assertEqual(len(rows), 5)
        self.assertFalse(any("Salesforce reports quarterly earnings" in row["title_en"] for row in rows))
        self.assertTrue(all(row["category"] == "속보" for row in rows))
        self.assertEqual(sorted(row["rule_category"] for row in rows),
                         sorted(["투자의견", "제품", "계약", "지표", "연준"]))
        self.assertEqual([f[1] for f in job.FEEDS if f[0] == "FinancialJuice"], ["속보"])
        self.assertEqual({f[0] for f in job.FEEDS}, {"FinancialJuice"})   # legacy official RSS retired or paused


    def test_confirmed_local_wire_headlines_are_excluded_before_translation(self):
        excluded = (
            "RBI: sets cut-off rate at 6.01% in 14-day VRR auction",
            "India central bank allocates bids at repo auction",
            "‼ BREAKING: RBA CASH RATE ACTUAL 4.85%",
            "RBA Governor Bullock: offshore events affecting oil prices are a concern",
            "Canada's PM Carney: more steps may be needed to support the domestic auto industry",
        )
        retained = (
            "China retail car sales drop in November",
            "Japanese Economy Watchers Poll Actual 45.7",
            "Nvidia put a Malaysian customer on its no-sell list $NVDA",
            "LNG tanker struck while transiting the Strait of Hormuz",
            "OPEC output falls after Saudi production setback",
            "Current inflation is neither margin-driven nor wage-driven",
        )
        self.run_job(rss(*excluded, *retained))
        self.assertTrue(all(len(batch) == 1 for batch in self.sent))
        self.assertCountEqual([batch[0] for batch in self.sent],
                              [job.news_rules.strip_title(title) for title in retained])

    def test_no_internal_daily_budget_blocks_new_wire_headlines(self):
        long_titles = ["US Retail Sales %d rose more than expected in a long headline about consumers" % i
                       for i in range(20)]
        out = self.run_job(rss(*long_titles))
        self.assertEqual(out["status"], "published")
        self.assertEqual(len(self.sent), len(long_titles))
        self.assertTrue(all(len(batch) == 1 for batch in self.sent))
        self.assertGreater(sum(len(batch[0]) for batch in self.sent), 300)
        # Once published, the same headlines are not translated a second time.
        out = self.run_job(rss(*long_titles))
        self.assertEqual(out["status"], "unchanged")
        self.assertEqual(len(self.sent), len(long_titles))

    def test_financialjuice_uses_google_directly_without_deepl(self):
        out = self.run_job(rss("US Retail Sales rose more than expected"))
        self.assertEqual(out["status"], "published")
        self.assertEqual(len(self.sent), 1)




class ForeignIndicatorTests(unittest.TestCase):
    def test_only_us_data_stays_in_indicators(self):
        from backend import news_rules
        dropped = ["RBI chief: FY27 real GDP expansion projected at 7.5% (prior 7.1%)",
                   "Q2 CPI inflation estimated at 5.3%",
                   "Resilient nonfarm activity could partly counterbalance some effects",
                   "Russia S&P Global November services PMI at 49.2 versus 50.1 in October",
                   "Ratingdog China general services PMI at 51.4 in November vs 50.8 in October"]
        for title in dropped:
            self.assertIsNone(news_rules.classify(title), title)
        kept = ["US ISM Services PMI Actual 55.8 (Forecast 54.6, Previous 54.5)",
                "US Initial Jobless Claims fall to the lowest since 1969.",
                "Outlook 2027: Barclays forecasts US real GDP growth to slow to 2.0% in 2027"]
        for title in kept:
            self.assertEqual(news_rules.classify(title)["category"], "지표", title)


class IndicatorMeaningTests(unittest.TestCase):
    def test_us_release_gets_a_meaning_tag(self):
        from backend import news_rules
        cases = {
            "US Initial Jobless Claims Actual 181k (Forecast 191.5k, Previous 189k)": "고용 견조",
            "US ISM Services Prices Paid Actual 68.5 (Forecast 70.8, Previous 73.0)": "물가 압력 완화",
            "US ISM Services Employment Actual 48.9 (Forecast 51.4, Previous 51.4)": "고용 둔화",
            "US Challenger Layoffs Actual 75.321k (Forecast -, Previous 43.994k)": "감원 증가",
            "US Initial Jobless Claims fall to the lowest since 1969.": "고용 견조",
        }
        for title, tag in cases.items():
            labels = news_rules.classify(title)
            self.assertEqual((labels["keyword"], labels["issues"][0]), (tag, "#" + tag), title)
        same = news_rules.classify("US Durable Goods Revised Actual 0.2% (Forecast 0.2%, Previous 0.2%)")
        self.assertEqual(same["keyword"], "")


class GlobalIndicatorReleaseFilterTests(unittest.TestCase):
    def test_structured_indicator_releases_from_all_countries_are_skipped_before_google(self):
        excluded = (
            "Norway CPI YoY Actual 3.3% (Forecast 3.3%, Previous 3.6%)",
            "Germany HICP Final MoM Actual -0.6% (Forecast -0.6%, Previous -0.6%)",
            "Germany Exports MoM Actual -2.1% (Forecast 0.3%, Previous 2.0%)",
            "Turkey Weekly Repo Rate Actual 36% (Forecast 36%, Previous 36.00%)",
            "UK 3-year Gilt Bid-to-Cover Actual 3.24 (Forecast -, Previous 3.42)",
            "UK 3-year Gilt Yield Actual 4.852% (Forecast -, Previous 4.463%)",
            "Switzerland Interest Rate Actual 0% (Forecast 0%, Previous 0.00%)",
            "US Continuing Jobless Claims Actual 1.661M (Forecast 1.71M, Previous 1.73M)",
            "US Supercore CPI YoY: 3.79%",
            "US Effective Fed Funds Rate: Dec 9 3.89% vs Dec 8 3.89%",
            "WASDE Cotton Final Stocks Actual 3.0M (Forecast 3.4M, Previous 3.7M)",
            "EIA Crude Oil Inventories Actual 2.36M (Forecast 1.5M, Previous 3.288M)",
            "Austria issues 2033 government bond at average yield 3.23% (Previous 3.10%)",
        )
        retained = (
            "SNB Governor says Swiss inflation pressure remains moderate",
            "SNB: Swiss GDP growth forecast at 1.5% for 2027",
            "Fed signals rates will remain higher for longer",
            "US CPI rises more than expected, lifting Treasury yields",
            "NVIDIA announces new product launch $NVDA",
        )
        raw = rss(*(excluded + retained))
        rows = job.parse_feed(raw, "FinancialJuice", "속보", "rules", NOW)
        self.assertCountEqual([row["title_en"] for row in rows],
                              [job.news_rules.strip_title(title) for title in retained])

        calls, uploads = [], []
        def google_one_at_a_time(texts):
            self.assertEqual(len(texts), 1)
            calls.append(texts[0])
            return ["번역: " + texts[0] + "했다."], "google"
        state_path = Path(tempfile.mkdtemp()) / "state.json"
        result = job.run(
            NOW, collector=lambda now: job.parse_feed(raw, "FinancialJuice", "속보", "rules", now),
            wire_translator=google_one_at_a_time,
            upload=lambda payload, key: uploads.append(payload),
            state_path=state_path,
        )
        self.assertEqual(result["status"], "published")
        self.assertEqual(len(calls), len(retained))
        self.assertEqual(len(uploads[0]["items"]), len(retained))

    def test_old_saved_indicator_releases_are_pruned_without_touching_other_wire_news(self):
        state_path = Path(tempfile.mkdtemp()) / "state.json"
        published = NOW.isoformat()
        release = {
            "id": "a" * 16, "source": "FinancialJuice", "category": "속보",
            "title_en": "Germany HICP Final MoM Actual -0.6% (Forecast -0.6%, Previous -0.6%)",
            "title": "독일 HICP 최종 전월비 실제 -0.6%",
            "url": "https://www.financialjuice.com/News/1", "published_at": published,
            "want_summary": False,
        }
        commentary = {
            "id": "b" * 16, "source": "FinancialJuice", "category": "속보",
            "title_en": "SNB Governor says Swiss inflation pressure remains moderate",
            "title": "스위스 중앙은행 총재, 물가 압력 완만하다고 발언",
            "url": "https://www.financialjuice.com/News/2", "published_at": published,
            "want_summary": False,
        }
        commodity_release = {
            "id": "c" * 16, "source": "FinancialJuice", "category": "속보",
            "title_en": "WASDE Cotton Final Stocks Actual 3.0M (Forecast 3.4M, Previous 3.7M)",
            "title": "WASDE 면화 최종 재고량 실제 300만",
            "url": "https://www.financialjuice.com/News/3", "published_at": published,
            "want_summary": False,
        }
        state_path.write_text(json.dumps({"items": [release, commodity_release, commentary]}), encoding="utf-8")
        uploads = []
        result = job.run(
            NOW, collector=lambda now: [],
            upload=lambda payload, key: uploads.append(payload),
            state_path=state_path,
        )
        self.assertEqual(result["status"], "published")
        self.assertEqual([row["id"] for row in uploads[0]["items"]], ["b" * 16])
        saved = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual([row["id"] for row in saved["items"]], ["b" * 16])

if __name__ == "__main__":
    unittest.main()


def test_anthropic_and_spacex_come_first_in_related_stocks():
    # 민재 2026-12-19: the Claude iOS Apple sign-in headline showed only Apple.
    from backend import news_rules
    assert news_rules.tickers_in("Anthropic's Claude iOS app: some users unable to sign in with Apple") == ["ANT", "AAPL"]
    assert news_rules.tickers_in("SpaceX launches Starlink satellites") == ["SPCX"]
