import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

APP_ROOT = Path("/opt/gaemigtp-news/app")
if APP_ROOT.is_dir():
    sys.path.insert(0, str(APP_ROOT))
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import backend.us_macro_news as job

NOW = dt.datetime(2026, 11, 27, 18, 0, tzinfo=dt.timezone.utc)


def rss(*items):
    body = "".join("<item><title>%s</title><link>%s</link><pubDate>%s</pubDate></item>" % i for i in items)
    return ("<rss><channel>%s</channel></rss>" % body).encode()


RECENT = "Thu, 26 Nov 2026 14:00:00 GMT"
OLD = "Sun, 15 Nov 2026 14:00:00 GMT"


class RulesTest(unittest.TestCase):
    def test_repeated_wire_tables_are_dropped_before_translation(self):
        blocked = ["SNB Rate Probabilities", "Fed Interest Rate Probabilities",
                   "SNB 금리 확률", "연준 금리 확률", "뉴질랜드 중앙은행 금리 확률",
                   "S&P 500 Top Stocks Implied Volatility", "S&P 500 주요 종목의 내재 변동성",
                   "SNB Rate Decision Probabilities", "RBNZ Rate Decision Probabilities",
                   "RBA Rate Decision Probabilities", "BoJ Rate Decision Probabilities",
                   "BoC Rate Decision Probabilities", "BoE Rate Decision Probabilities",
                   "ECB Rate Decision Probabilities", "Commodities Implied Volatility",
                   "FX Implied Volatility", "US Index Futures Implied Volatility",
                   "S&P 500 Stocks Implied Volatility", "Major Stocks Implied Volatility",
                   "Top Stocks Implied Volatility", "주요 종목 내재 변동성", "S&P 500 주요 종목 내재 변동성",
                   "Monday FX Options Expiries", "FX Options Expiry", "월요일 외환 옵션 만기",
                   "CFTC Positions in the Week Ended December 8th", "CFTC Commitment of Traders Report",
                   "CFTC Traders in Financial Futures", "CFTC 주간 포지션 보고",
                   "Currency Strength Chart", "Currency Strength Chart: Strongest: NZD, AUD - Weakest: CHF",
                   "통화 강세 차트: 가장 강한 통화: NZD, AUD - 가장 약한 통화"] + [
                   f"{days}-Day Correlation Matrix" for days in (30, 60, 90, 120)]
        for title in blocked:
            with self.subTest(title=title):
                raw = rss(("FinancialJuice: " + title.replace("&", "&amp;"),
                           "https://www.financialjuice.com/News/1", RECENT))
                self.assertEqual(job.parse_feed(raw, "FinancialJuice", "속보", "rules", NOW), [])
        for title in ["ECB leaves interest rates unchanged", "SNB cuts interest rate to 0%",
                      "Traders raise ECB rate decision probabilities after inflation data",
                      "FX implied volatility jumps after BoJ decision",
                      "Dollar strengthens after jobs data", "Currency strength chart shows dollar gains",
                      "달러 강세 지속, 엔화 약세"]:
            self.assertFalse(job.statistical_post({"source": "FinancialJuice", "title_en": title}))
        self.assertFalse(job.statistical_post({"source": "연준", "title_en": blocked[0]}))

    def test_targeted_wire_noise_is_filtered_without_blocking_real_market_news(self):
        blocked = [
            "Monday FX Options Expiries",
            "CFTC Positions in the Week Ended December 8th",
            "CFTC Commitment of Traders Report",
            "Major Stocks Implied Volatility",
            "Top Stocks Implied Volatility",
            "주요 종목 내재 변동성",
        ]
        for title in blocked:
            with self.subTest(title=title):
                row = {"source": "FinancialJuice", "title_en": title}
                self.assertTrue(job.statistical_post(row), title)

        # Do not block actual CFTC policy/enforcement news or ordinary option-market reporting.
        for title in [
            "CFTC proposes new derivatives position limits",
            "CFTC Position Limits Rule Proposal",
            "CFTC opens enforcement action against a crypto exchange",
            "FX options trading volume rises after the Fed decision",
        ]:
            with self.subTest(title=title):
                self.assertFalse(job.statistical_post({"source": "FinancialJuice", "title_en": title}), title)

    def test_corporate_earnings_only(self):
        blocked = [
            "Costco Q1 Earnings",
            "Nvidia Q3 adjusted EPS $1.20",
            "Acme reports quarterly earnings",
            "Acme announces Q4 results",
            "Acme Q2 revenue beats estimates",
            "Acme EPS: $2.00",
            "Acme to report earnings",
            "코스트코 1분기 실적",
            "엔비디아 3분기 매출 발표",
            "코스트코 실적 발표 예정",
        ]
        retained = [
            "Fed's Waller: Q4 growth may be around 2.5%",
            "Fed's Cook: Corporate earnings are resilient",
            "US Q3 corporate profits rise",
            "S&P 500 Q3 earnings growth accelerates",
            "Nvidia Q3 earnings outlook improves on AI demand",
            "Nvidia shares rise after Q3 earnings",
            "Nvidia wins AI data center contract",
            "US tightens semiconductor export licensing rules",
        ]
        for title in blocked:
            with self.subTest(title=title):
                self.assertTrue(job.corporate_earnings_post({"source": "FinancialJuice", "title_en": title}))
                raw = rss(("FinancialJuice: " + title, "https://www.financialjuice.com/News/1", NOW.strftime("%a, %d %b %Y %H:%M:%S GMT")))
                self.assertEqual(job.parse_feed(raw, "FinancialJuice", "속보", "rules", NOW), [])
                self.assertFalse(job.corporate_earnings_post({"source": "개미지티피", "title_en": title}))
        for title in retained:
            with self.subTest(title=title):
                self.assertFalse(job.corporate_earnings_post({"source": "FinancialJuice", "title_en": title}))

    def test_white_house_keeps_market_topics_only(self):
        rows = job.parse_feed(rss(
            ("Thanksgiving Day, 2026", "https://www.whitehouse.gov/a", RECENT),
            ("First Lady Melania Trump Hails Armed Forces", "https://www.whitehouse.gov/b", RECENT),
            ("President Trump Raises Tariffs on Chinese Semiconductors", "https://www.whitehouse.gov/c", RECENT),
            ("Gas Prices Plunge Ahead of the Holiday Season", "https://www.whitehouse.gov/d", RECENT),
        ), "백악관", "정책·규제", "market", NOW)
        self.assertEqual([r["title_en"] for r in rows], ["President Trump Raises Tariffs on Chinese Semiconductors"])

    def test_fed_feed_keeps_everything_recent_and_https_only(self):
        rows = job.parse_feed(rss(
            ("Federal Reserve issues FOMC statement", "https://www.federalreserve.gov/x", RECENT),
            ("Old statement", "https://www.federalreserve.gov/y", OLD),
            ("Insecure link", "http://example.com/z", RECENT),
        ), "연준", "연준·금리", "all", NOW)
        self.assertEqual([r["title_en"] for r in rows], ["Federal Reserve issues FOMC statement"])
        self.assertEqual(rows[0]["category"], "연준·금리")
        self.assertRegex(rows[0]["id"], r"^[a-f0-9]{16}$")


class RunTest(unittest.TestCase):
    def setUp(self):
        self.state = Path(tempfile.mkdtemp()) / "state.json"
        self.uploads = []
        self.rows = [{"id": "a" * 16, "source": "공식 테스트", "category": "연준·금리",
                      "title_en": "Federal Reserve issues FOMC statement",
                      "url": "https://www.federalreserve.gov/x", "published_at": NOW.isoformat(), "want_summary": False}]
        self.translated = []

    def translator(self, texts):
        self.translated.append(list(texts))
        return ["연준, FOMC 성명 발표"] * len(texts), "deepl"

    def run_job(self, translator=None):
        return job.run(NOW, collector=lambda now: [dict(r) for r in self.rows],
                       translator=translator or self.translator,
                       upload=lambda payload, key: self.uploads.append((key, payload)), state_path=self.state)

    def test_retired_fed_and_bea_rss_are_removed_without_touching_wire(self):
        self.assertEqual([feed[0] for feed in job.FEEDS], ["FinancialJuice"])
        fed = dict(self.rows[0], source="연준", title="기존 연준 번역", want_summary=True)
        bea = dict(fed, id="b" * 16, source="美 경제분석국")
        wire = dict(fed, id="c" * 16, source="FinancialJuice", category="속보",
                    title_en="Oil prices rise on supply concerns", title="공급 우려로 유가가 상승했다.",
                    want_summary=False, headline_keyword="유가 공급 우려")
        white = dict(fed, id="d" * 16, source="백악관")
        self.state.write_text(json.dumps({"items": [fed, bea, wire]}))
        self.rows = [fed, bea, white]
        self.assertEqual(self.run_job()["status"], "published")
        self.assertEqual(self.translated, [])
        self.assertEqual(self.uploads[-1][1]["items"], [wire])
        self.assertEqual(json.loads(self.state.read_text())["items"], [wire])
        self.assertEqual(self.run_job()["status"], "unchanged")

    def test_existing_tables_are_removed_even_without_new_articles(self):
        old = dict(self.rows[0], source="FinancialJuice", title_en="30-Day Correlation Matrix",
                   title="30일 상관 행렬", want_summary=False)
        self.state.write_text(json.dumps({"items": [old]}))
        self.rows = [old]
        self.assertEqual(self.run_job()["status"], "published")
        self.assertEqual(self.translated, [])
        self.assertEqual(self.uploads[-1][1]["items"], [])
        self.assertEqual(json.loads(self.state.read_text())["items"], [])

    def test_retracted_wire_articles_removed_and_never_recollected(self):
        keep = dict(self.rows[0], id="c" * 16, source="FinancialJuice", category="속보",
                    title_en="Oil prices rise on supply concerns", title="공급 우려로 유가가 상승했다.",
                    want_summary=False, headline_keyword="유가 공급 우려")
        bad = [dict(keep, id="a6761042e74abc09", title_en="South Korea official: potential Trump-Kim discussions may arise at Lee-Trump summit",
                    title="이명박-트럼프 정상회담"),
               dict(keep, id="1d1c9d5464588e20", title_en="South Korea's President Lee: Discussed restoring bilateral ties with China's Xi.",
                    title="윤석열 대통령")]
        self.state.write_text(json.dumps({"items": bad + [keep]}))
        self.rows = bad + [keep]
        self.assertEqual(self.run_job()["status"], "published")
        self.assertEqual(self.translated, [])
        self.assertEqual(self.uploads[-1][1]["items"], [keep])
        self.assertEqual(json.loads(self.state.read_text())["items"], [keep])
        self.assertEqual(self.run_job()["status"], "unchanged")

    def test_existing_corporate_earnings_removed_without_translation(self):
        old = dict(self.rows[0], source="FinancialJuice", category="속보", title_en="Costco Q1 Earnings", title="코스트코 1분기 실적", want_summary=False)
        self.state.write_text(json.dumps({"items": [old]}))
        self.rows = [old]
        self.assertEqual(self.run_job()["status"], "published")
        self.assertEqual(self.translated, [])
        self.assertEqual(self.uploads[-1][1]["items"], [])
        self.assertEqual(json.loads(self.state.read_text())["items"], [])

    def test_translates_only_new_headlines_once(self):
        self.assertEqual(self.run_job()["new"], 1)
        self.assertEqual(self.uploads[0][0], "news/stocks/us/MACROFEED.json")
        self.assertEqual(self.uploads[0][1]["items"][0]["title"], "연준, FOMC 성명 발표")
        self.assertEqual(self.run_job()["status"], "unchanged")      # already known: no DeepL call
        self.assertEqual(len(self.translated), 1)
        self.assertEqual(len(self.uploads), 1)

    def test_tariff_wording_correction_preserves_existing_id_and_valid_keywords(self):
        old = dict(self.rows[0], source="FinancialJuice", category="속보",
                   title_en="White House posts revised proclamation removing reference to 35% tariffs on Canadian passenger vehicles and core auto parts",
                   title="백악관이 캐나다산 자동차 및 부품 35% 관세 언급을 삭제한 수정 포고문을 게시했다",
                   want_summary=False, headline_keyword="백악관 캐나다산 자동차 관세 삭제")
        valid = dict(old, id="b"*16, headline_keyword="캐나다산 자동차 관세 문구 삭제")
        self.state.write_text(json.dumps({"items": [old, valid]}))
        self.rows = [old, valid]
        self.assertEqual(self.run_job()["status"], "published")
        rows = self.uploads[-1][1]["items"]
        expected = dict(old, headline_keyword="캐나다산 자동차 35% 관세 문구 삭제")
        self.assertEqual(rows, [expected, valid])
        self.assertEqual(json.loads(self.state.read_text())["items"], rows)
        self.assertEqual(self.run_job()["status"], "unchanged")
        self.assertEqual(self.translated, [])
        self.assertEqual(len(self.uploads), 1)
        self.assertEqual(job.grounded_wire_keyword("Canada removes tariffs", "캐나다가 자동차 관세를 삭제했다",
                                                   "캐나다산 자동차 관세 삭제"), "캐나다산 자동차 관세 삭제")

    def test_legacy_local_daily_budget_does_not_block_google_fallback(self):
        self.state.write_text(json.dumps({"translate_budget": {
            "day": "2026-11-27", "chars": 16129, "limit": 500000
        }}), encoding="utf-8")
        calls = []
        def fallback(texts):
            calls.append(list(texts))
            return ["구글 번역 완료"] * len(texts), "google"
        result = self.run_job(translator=fallback)
        self.assertEqual(result["status"], "published")
        self.assertEqual(len(calls), 1)
        saved = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertNotIn("translate_budget", saved)

    def test_nothing_is_published_without_a_translation(self):
        def broken(texts):
            raise RuntimeError("deepl_key_missing")
        self.assertEqual(self.run_job(broken)["status"], "translate_failed")
        self.assertEqual(self.uploads, [])
        self.assertEqual(self.run_job()["new"], 1)                    # retried once the key works

    def test_translate_requires_a_key(self):
        with self.assertRaises(RuntimeError):
            job.translate_deepl(["x"], api_key=" ")
        with self.assertRaises(RuntimeError):
            job.translate_google(["x"], api_key=" ")

    def test_google_takes_over_when_deepl_fails(self):
        def deepl(texts):
            raise RuntimeError("deepl_http_456")              # monthly limit used up
        out = job.translate(["hello"], providers=(("deepl", deepl), ("google", lambda t: ["안녕"])))
        self.assertEqual(out, (["안녕"], "google"))
        with self.assertRaises(RuntimeError) as ctx:
            job.translate(["hello"], providers=(("deepl", deepl), ("google", deepl)))
        self.assertIn("deepl_http_456", str(ctx.exception))

    def test_translate_uses_free_endpoint_for_free_keys(self):
        seen = {}

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps({"translations": [{"text": "안녕"}]}).encode()

        def opener(request, timeout):
            seen["url"] = request.full_url
            seen["auth"] = request.headers["Authorization"]
            return Response()
        self.assertEqual(job.translate_deepl(["hello"], api_key="k:fx", opener=opener), ["안녕"])
        self.assertEqual(seen["url"], "https://api-free.deepl.com/v2/translate")
        self.assertEqual(seen["auth"], "DeepL-Auth-Key k:fx")


BEA_PAGE = """<html><nav><p>Skip to main content and other navigation links here for the site</p></nav>
<p>Real gross domestic product (GDP ) increased at an annual rate of 4.3 percent in the third quarter of 2026
(July, August, and September), according to the second estimate released today by the U.S. Bureau of Economic
Analysis (BEA). In the second quarter, real GDP increased 2.2 percent.</p>
<p>The contributors to the increase in real GDP in the third quarter were increases in investment, consumer
spending, and government spending that were partly offset by a decrease in exports.</p>
<p>Real GDP was revised up 0.9 percentage point from the advance estimate, primarily reflecting upward revisions.</p>
</html>"""
FED_PAGE = """<p>Official websites use .gov A .gov website belongs to an official government organization in the United States.</p>
<p>For release at 2:00 p.m. EST Share --> --> --> The Federal Reserve Board on Tuesday released the minutes from its
recent meetings to review and determine the discount rates provided to depository institutions.</p>"""
WH_PAGE = """<p>Presidential Actions ADJUSTING IMPORTS OF STEEL Proclamations November 25, 2026 By the authority vested
in me, I hereby raise the tariff on steel imports to 50 percent effective December 1, 2026.</p>"""


class SummaryTest(unittest.TestCase):
    def test_bea_keeps_the_numbers_in_two_paragraphs(self):
        text = job.extract_summary(BEA_PAGE)
        self.assertTrue(text.startswith("Real gross domestic product (GDP ) increased at an annual rate of 4.3 percent"))
        self.assertEqual(text.count("\n\n"), 1)
        self.assertLessEqual(len(text), job.SUMMARY_CHARS)
        self.assertNotIn("Skip to", text)

    def test_fed_release_drops_site_chrome_and_release_time(self):
        self.assertTrue(job.extract_summary(FED_PAGE).startswith("The Federal Reserve Board on Tuesday released"))

    def test_white_house_drops_the_page_header(self):
        self.assertTrue(job.extract_summary(WH_PAGE).startswith("By the authority vested in me"))

    def test_summary_is_translated_with_the_title_and_old_items_are_filled_in(self):
        state = Path(tempfile.mkdtemp()) / "state.json"
        old = {"id": "b" * 16, "source": "공식 테스트", "category": "연준", "title_en": "Personal Income",
               "title": "개인 소득", "url": "https://www.federalreserve.gov/old", "published_at": NOW.isoformat(),
               "want_summary": True}
        state.write_text(json.dumps({"items": [old]}), encoding="utf-8")
        fresh = {"id": "c" * 16, "source": "공식 테스트", "category": "연준", "title_en": "GDP, 3rd Quarter",
                 "url": "https://www.federalreserve.gov/gdp", "published_at": NOW.isoformat(), "want_summary": True}
        sent, uploads = [], []

        def translator(texts):
            sent.append(list(texts))
            return ["번역:" + t[:10] for t in texts], "deepl"
        job.run(NOW, collector=lambda now: [dict(fresh)], translator=translator,
                upload=lambda payload, key: uploads.append(payload), state_path=state,
                page_fetcher=lambda url: BEA_PAGE.encode())
        self.assertEqual(sent[0][0], "GDP, 3rd Quarter")
        self.assertEqual(len(sent[0]), 3)                       # title + both summaries in one request
        by_id = {row["id"]: row for row in uploads[0]["items"]}
        self.assertTrue(by_id["c" * 16]["summary"].startswith("번역:Real gross"))
        self.assertTrue(by_id["b" * 16]["summary"].startswith("번역:Real gross"))
        sent.clear()
        job.run(NOW, collector=lambda now: [dict(fresh)], translator=translator,
                upload=lambda payload, key: uploads.append(payload), state_path=state,
                page_fetcher=lambda url: BEA_PAGE.encode())
        self.assertEqual(sent, [])                              # nothing translated twice


class HeadlineTest(unittest.TestCase):
    def test_financialjuice_uses_google_only_and_keeps_the_translation(self):
        state = Path(tempfile.mkdtemp()) / "state.json"
        uploads = []
        ko = "스페이스X의 입장: 이 보도는 명백히 거짓이다."
        row = {"id": "e" * 16, "source": "FinancialJuice", "category": "속보", "title_en": "SpaceX: false.",
               "url": "https://www.financialjuice.com/News/1", "published_at": NOW.isoformat(),
               "want_summary": False}

        def unused_general_translator(texts):
            raise AssertionError("FinancialJuice must not use the shared DeepL-first translator")

        job.run(NOW, collector=lambda now: [dict(row)], translator=unused_general_translator,
                wire_translator=lambda texts: ([ko], "google"),
                upload=lambda payload, key: uploads.append(payload), state_path=state)
        self.assertEqual(uploads[0]["items"][0]["title"], ko)

    def test_google_only_helper_never_calls_deepl(self):
        with patch.object(job, "translate_google", return_value=["구글 번역"]) as google, \
             patch.object(job, "translate_deepl", side_effect=AssertionError("DeepL must not be called")) as deepl:
            self.assertEqual(job.translate_google_only(["hello"]), (["구글 번역"], "google"))
            google.assert_called_once_with(["hello"])
            deepl.assert_not_called()
            with self.assertRaisesRegex(RuntimeError, "google_wire_requires_one_item"):
                job.translate_google_only(["first", "second"])


class WireTranslationWindowTest(unittest.TestCase):
    def test_financialjuice_is_allowed_all_day_but_only_within_15_minutes(self):
        allowed = [
            ("2026-12-09T08:05:00+00:00", "2026-12-09T08:00:00+00:00"),  # 17:05 KST
            ("2026-12-09T12:05:00+00:00", "2026-12-09T12:00:00+00:00"),  # 21:05 KST
            ("2026-12-09T23:05:00+00:00", "2026-12-09T23:00:00+00:00"),  # 08:05 KST
        ]
        blocked = [
            ("2026-12-09T08:05:00+00:00", "2026-12-09T07:49:59+00:00"), # older than 15m
            ("2026-12-09T08:05:00+00:00", "2026-12-09T08:06:00+00:00"), # future
            ("2026-12-09T08:05:00+00:00", ""),
        ]
        for now_text, published_text in allowed:
            with self.subTest(now=now_text, published=published_text):
                now = dt.datetime.fromisoformat(now_text)
                self.assertTrue(job.wire_translation_allowed(
                    {"source": "FinancialJuice", "published_at": published_text}, now))
        for now_text, published_text in blocked:
            with self.subTest(now=now_text, published=published_text):
                now = dt.datetime.fromisoformat(now_text)
                self.assertFalse(job.wire_translation_allowed(
                    {"source": "FinancialJuice", "published_at": published_text}, now))
        daytime = dt.datetime.fromisoformat("2026-12-09T08:05:00+00:00")
        self.assertTrue(job.wire_translation_allowed(
            {"source": "연준", "published_at": daytime.isoformat()}, daytime))

    def test_daytime_wire_headlines_translate_without_backfilling_older_items(self):
        now = dt.datetime(2026, 12, 9, 23, 5, tzinfo=dt.timezone.utc)  # 08:05 KST
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            sent, uploads = [], []
            rows = [
                {"id": "a" * 16, "source": "FinancialJuice", "category": "속보",
                 "title_en": "US stocks rise before 08:00", "published_at": "2026-12-09T22:49:00Z",
                 "want_summary": False},  # 16 minutes old
                {"id": "b" * 16, "source": "FinancialJuice", "category": "속보",
                 "title_en": "UK three-year gilt yield rises", "published_at": "2026-12-09T23:04:00Z",
                 "want_summary": False},
                {"id": "c" * 16, "source": "FinancialJuice", "category": "속보",
                 "title_en": "US Treasury yields ease", "published_at": "2026-12-09T23:03:00Z",
                 "want_summary": False},
            ]

            def unused_general_translator(texts):
                raise AssertionError("FinancialJuice must use its wire translation path")

            def google(texts):
                sent.append(list(texts))
                translations = {
                    "UK three-year gilt yield rises": "영국 3년물 국채 수익률은 상승했다.",
                    "US Treasury yields ease": "미국 국채 수익률은 하락했다.",
                }
                return [translations[text] for text in texts], "google"

            job.run(now, collector=lambda _: rows, translator=unused_general_translator,
                    wire_translator=google, upload=lambda p, k: uploads.append(p),
                    state_path=state, econ_path=Path(tmp) / "no-econ.json")
            self.assertEqual(sent, [
                ["UK three-year gilt yield rises"],
                ["US Treasury yields ease"],
            ], "each headline must be sent in its own sequential Google request")
            self.assertEqual([row["id"] for row in uploads[0]["items"]], ["b" * 16, "c" * 16])
            for row in uploads[0]["items"]:
                self.assertEqual(row["translation_provider"], "google")
                self.assertTrue(dt.datetime.fromisoformat(row["translated_at"]))

    def test_wire_google_translates_one_headline_per_request_and_saves_completion_time(self):
        now = dt.datetime(2026, 12, 9, 23, 5, tzinfo=dt.timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            uploads, calls = [], []
            rows = [
                {"id": "f" * 16, "source": "FinancialJuice", "category": "속보",
                 "title_en": "UK government plans new bond issuance",
                 "url": "https://www.financialjuice.com/News/1",
                 "published_at": "2026-12-09T23:04:00Z", "want_summary": False},
                {"id": "g" * 16, "source": "FinancialJuice", "category": "속보",
                 "title_en": "US Treasury yields ease",
                 "url": "https://www.financialjuice.com/News/2",
                 "published_at": "2026-12-09T23:03:00Z", "want_summary": False},
            ]

            def google(texts):
                self.assertEqual(len(texts), 1, "Google must receive exactly one headline per request")
                calls.append(list(texts))
                translations = {
                    "UK government plans new bond issuance": "영국 정부는 신규 국채 발행을 계획하고 있다.",
                    "US Treasury yields ease": "미국 국채 수익률은 하락했다.",
                }
                return [translations[texts[0]]], "google"

            keyword_calls = []
            def keywords(keyword_rows, **kwargs):
                keyword_calls.append([row["id"] for row in keyword_rows])
                return {row["id"]: {"headline_keyword": "핵심 사건 키워드"} for row in keyword_rows}, "gemini"

            result = job.run(now, collector=lambda _: [dict(row) for row in rows], translator=lambda _: [],
                             wire_translator=google, keyword_translator=keywords,
                             upload=lambda payload, key: uploads.append(payload),
                             state_path=state, econ_path=Path(tmp) / "no-econ.json")
            saved = {row["id"]: row for row in uploads[0]["items"]}
            self.assertEqual(result["new"], 2)
            self.assertEqual(calls, [
                ["UK government plans new bond issuance"],
                ["US Treasury yields ease"],
            ])
            self.assertEqual(keyword_calls, [["f" * 16, "g" * 16]],
                             "the existing Gemini keyword step remains separate from Google translation")
            expected_titles = {
                "f" * 16: "영국 정부는 신규 국채 발행을 계획하고 있다.",
                "g" * 16: "미국 국채 수익률은 하락했다.",
            }
            for row_id in ("f" * 16, "g" * 16):
                self.assertEqual(saved[row_id]["title"], expected_titles[row_id])
                self.assertEqual(saved[row_id]["translation_provider"], "google")
                self.assertEqual(saved[row_id]["headline_keyword"], "핵심 사건 키워드")
                self.assertTrue(dt.datetime.fromisoformat(saved[row_id]["translated_at"]))
            self.assertEqual(saved["f" * 16]["category"], "속보")

            def batch(batch_rows, **kwargs):
                self.assertTrue(kwargs["translate_titles"])
                self.assertEqual(len(batch_rows), 2)
                return {batch_rows[0]["id"]: {
                    "title": "영국 정부는 신규 국채 발행을 계획하고 있다.", "headline_keyword": "국채 발행 계획", "subject": "영국 재무장관",
                    "provider": "gemini", "translated_at": now.isoformat(),
                }}, "gemini"

            calls.clear()
            result = job.run(now, collector=lambda _: [dict(row) for row in rows], translator=lambda _: [],
                             wire_translator=google, wire_batch_translator=batch,
                             upload=lambda payload, key: uploads.append(payload),
                             state_path=Path(tmp) / "batch-state.json", econ_path=Path(tmp) / "no-econ.json")
            saved = {row["id"]: row for row in uploads[-1]["items"]}
            self.assertEqual(result["new"], 2)
            self.assertEqual(calls, [["US Treasury yields ease"]])
            self.assertEqual(saved["f" * 16]["translation_provider"], "gemini")
            self.assertEqual(saved["f" * 16]["headline_keyword"], "국채 발행 계획")
            self.assertNotIn("wire_subject", saved["f" * 16])
            self.assertTrue(saved["f" * 16]["headline_keyword_includes_subject"])
            self.assertEqual(saved["g" * 16]["translation_provider"], "google")


    def test_wire_title_ending_filter_accepts_da_with_trailing_punctuation_only(self):
        accepted = [
            "인도중앙은행은 기준금리를 동결했다",
            "인도중앙은행은 기준금리를 동결했다.",
            "인도중앙은행은 기준금리를 동결했습니다。",
            "미국 국채 수익률은 하락했다”",
        ]
        rejected = ["인도중앙은행의 금리 동결 검토", "금리 인상 전망", "자세한 내용 추후 발표", "", None]
        for title in accepted:
            with self.subTest(title=title):
                self.assertTrue(job.wire_title_ends_with_da(title))
        for title in rejected:
            with self.subTest(title=title):
                self.assertFalse(job.wire_title_ends_with_da(title))

    def test_wire_posts_only_titles_ending_in_da_after_gemini_and_google_fallback(self):
        now = dt.datetime(2026, 12, 9, 23, 5, tzinfo=dt.timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            uploads, google_calls, keyword_calls = [], [], []
            rows = [
                {"id": "h" * 16, "source": "FinancialJuice", "category": "속보",
                 "title_en": "UK central bank considers rate hold",
                 "published_at": "2026-12-09T23:04:00Z", "want_summary": False},
                {"id": "i" * 16, "source": "FinancialJuice", "category": "속보",
                 "title_en": "UK central bank holds rates",
                 "published_at": "2026-12-09T23:03:00Z", "want_summary": False},
                {"id": "j" * 16, "source": "FinancialJuice", "category": "속보",
                 "title_en": "US Treasury yields ease",
                 "published_at": "2026-12-09T23:02:00Z", "want_summary": False},
                {"id": "l" * 16, "source": "FinancialJuice", "category": "속보",
                 "title_en": "US retail sales growth outlook",
                 "published_at": "2026-12-09T23:01:00Z", "want_summary": False},
            ]

            def batch(batch_rows, **kwargs):
                self.assertTrue(kwargs["translate_titles"])
                return {
                    rows[0]["id"]: {
                        "title": "영국중앙은행은 금리 동결을 검토",
                        "headline_keyword": "금리 동결 검토",
                        "subject": "영국중앙은행",
                        "provider": "gemini",
                        "translated_at": now.isoformat(),
                    },
                    rows[1]["id"]: {
                        "title": "영국중앙은행은 기준금리를 동결했다.",
                        "headline_keyword": "기준금리 동결",
                        "subject": "인도중앙은행",
                        "provider": "gemini",
                        "translated_at": now.isoformat(),
                    },
                }, "gemini"

            def google(texts):
                self.assertEqual(len(texts), 1)
                google_calls.append(texts[0])
                translations = {
                    rows[0]["title_en"]: "영국중앙은행은 금리 동결을 검토했다.",
                    rows[2]["title_en"]: "미국 국채 수익률은 하락했다.",
                    rows[3]["title_en"]: "미국 소매판매 증가 전망",
                }
                return [translations[texts[0]]], "google"

            def keywords(keyword_rows, **kwargs):
                keyword_calls.append([row["id"] for row in keyword_rows])
                return {
                    rows[2]["id"]: {"headline_keyword": "국채 수익률 하락"}
                }, "gemini"

            result = job.run(
                now,
                collector=lambda _: [dict(row) for row in rows],
                translator=lambda _: [],
                wire_translator=google,
                wire_batch_translator=batch,
                keyword_translator=keywords,
                upload=lambda payload, key: uploads.append(payload),
                state_path=state,
                econ_path=Path(tmp) / "no-econ.json",
            )
            saved = {row["id"]: row for row in uploads[0]["items"]}
            self.assertEqual(result["new"], 3)
            self.assertEqual(set(saved), {rows[0]["id"], rows[1]["id"], rows[2]["id"]})
            self.assertNotIn(rows[3]["id"], saved)
            self.assertEqual(saved[rows[0]["id"]]["translation_provider"], "google")
            self.assertEqual(saved[rows[0]["id"]]["headline_keyword"], "금리 동결 검토")
            self.assertNotIn("wire_subject", saved[rows[0]["id"]])
            self.assertTrue(saved[rows[0]["id"]]["headline_keyword_includes_subject"])
            self.assertEqual(saved[rows[1]["id"]]["translation_provider"], "gemini")
            self.assertEqual(saved[rows[2]["id"]]["translation_provider"], "google")
            self.assertEqual(saved[rows[2]["id"]]["headline_keyword"], "국채 수익률 하락")
            self.assertEqual(set(google_calls), {
                rows[0]["title_en"], rows[2]["title_en"], rows[3]["title_en"]
            })
            self.assertEqual(keyword_calls, [[rows[2]["id"]]])

    def test_wire_titles_without_da_are_not_published_even_if_both_translators_return_them(self):
        now = dt.datetime(2026, 12, 9, 23, 5, tzinfo=dt.timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            uploads = []
            row = {
                "id": "k" * 16, "source": "FinancialJuice", "category": "속보",
                "title_en": "UK central bank considers rate hold",
                "published_at": "2026-12-09T23:04:00Z", "want_summary": False,
            }

            def batch(batch_rows, **kwargs):
                return {
                    row["id"]: {
                        "title": "인도중앙은행의 금리 동결 검토",
                        "headline_keyword": "금리 동결 검토",
                        "provider": "gemini",
                    }
                }, "gemini"

            result = job.run(
                now,
                collector=lambda _: [dict(row)],
                translator=lambda _: [],
                wire_translator=lambda texts: (["영국중앙은행은 금리 동결을 검토"], "google"),
                wire_batch_translator=batch,
                upload=lambda payload, key: uploads.append(payload),
                state_path=state,
                econ_path=Path(tmp) / "no-econ.json",
            )
            self.assertEqual(result, {"status": "translate_failed", "new": 0})
            self.assertEqual(uploads, [])


class GeminiWireTests(unittest.TestCase):
    class Response:
        def __init__(self, payload):
            self.payload = payload
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return json.dumps(self.payload, ensure_ascii=False).encode("utf-8")

    def test_google_quota_day_resets_at_17_kst_winter_and_16_kst_summer(self):
        winter_before = dt.datetime.fromisoformat("2026-12-10T16:59:00+09:00")
        winter_after = dt.datetime.fromisoformat("2026-12-10T17:00:00+09:00")
        summer_before = dt.datetime.fromisoformat("2026-07-10T15:59:00+09:00")
        summer_after = dt.datetime.fromisoformat("2026-07-10T16:00:00+09:00")
        self.assertNotEqual(job.gemini_quota_day(winter_before), job.gemini_quota_day(winter_after))
        self.assertNotEqual(job.gemini_quota_day(summer_before), job.gemini_quota_day(summer_after))

    def test_gemini_generates_keyword_only_and_copies_the_english_title(self):
        row = {"id": "a" * 16, "title_en": "UK 3-year gilt yield actual 4.852% (previous 4.463%)"}
        output = {"items": [{"id": row["id"], "title": row["title_en"],
                             "headline_keyword": "영국 3년물 국채 수익률 상승"}]}
        seen = {}
        def opener(request, timeout):
            seen["url"] = request.full_url
            seen["key"] = request.get_header("X-goog-api-key")
            seen["body"] = json.loads(request.data.decode("utf-8"))
            return self.Response({
                "candidates": [{"content": {"parts": [{"text": json.dumps(output, ensure_ascii=False)}]}}],
                "usageMetadata": {"promptTokenCount": 137, "candidatesTokenCount": 38, "totalTokenCount": 175},
            })
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "state.json"
            state = {}
            results, provider = job.generate_gemini_wire_keywords(
                [row], state=state, now=NOW, state_path=state_path,
                api_key="AIzaSyTestGeminiKeyForUnitTests123456", opener=opener,
            )
            self.assertEqual(provider, "gemini")
            self.assertEqual(results[row["id"]]["title"], row["title_en"])
            self.assertEqual(results[row["id"]]["headline_keyword"], output["items"][0]["headline_keyword"])
            self.assertIn("/models/gemini-3.1-flash-lite:generateContent", seen["url"])
            self.assertEqual(seen["key"], "AIzaSyTestGeminiKeyForUnitTests123456")
            prompt = seen["body"]["contents"][0]["parts"][0]["text"]
            self.assertIn("번역하지 마세요", prompt)
            self.assertNotIn("subject", prompt)
            self.assertIn("핵심 주체와 핵심 사실을 3~6어절", prompt)
            saved = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["gemini_quota"]["requests"], 1)
            self.assertEqual(saved["gemini_quota"]["tokens"], 175)

    def test_gemini_translates_up_to_ten_titles_without_waiting_for_a_full_batch(self):
        rows = [{"id": str(i), "title_en": "English headline %d" % i} for i in range(11)]
        requests = []

        def generate(prompt, **kwargs):
            batch = json.loads(prompt.split("입력=", 1)[1])["items"]
            requests.append([row["id"] for row in batch])
            return json.dumps({"items": [
                {"id": row["id"], "title": "번역 제목 " + row["id"], "headline_keyword": "핵심 키워드"}
                for row in batch
            ]}), 100, 150

        with tempfile.TemporaryDirectory() as tmp, patch.object(job, "_gemini_generate", side_effect=generate):
            results, provider = job.generate_gemini_wire_keywords(
                rows, state={}, now=NOW, state_path=Path(tmp) / "state.json",
                api_key="test", translate_titles=True,
            )

        self.assertEqual([len(batch) for batch in requests], [10, 1])
        self.assertEqual(provider, "gemini")
        self.assertEqual(results["10"]["title"], "번역 제목 10")
        self.assertTrue(results["10"]["translated_at"])

    def test_wire_article_style_changes_only_the_title_translation_instruction(self):
        row = {"id": "wire-article-1", "title_en": "US Senate passes bill to avert shutdown, sends it to president for signature"}
        output = {"items": [{
            "id": row["id"],
            "title": "미 상원은 연방정부 셧다운 방지 법안을 가결하고 대통령 서명을 위해 송부했다.",
            "headline_keyword": "셧다운 방지 법안 가결",
            "subject": "미 상원",
        }]}
        seen = {}

        def generate(prompt, **kwargs):
            seen["prompt"] = prompt
            return json.dumps(output, ensure_ascii=False), 100, 150

        with tempfile.TemporaryDirectory() as tmp, patch.object(job, "_gemini_generate", side_effect=generate):
            results, provider = job.generate_gemini_wire_keywords(
                [row], state={}, now=NOW, state_path=Path(tmp) / "state.json",
                api_key="test", translate_titles=True,
            )

        self.assertEqual(provider, "gemini")
        self.assertEqual(results[row["id"]]["title"], output["items"][0]["title"])
        self.assertEqual(results[row["id"]]["headline_keyword"], output["items"][0]["headline_keyword"])
        prompt = seen["prompt"]
        expected_instruction = (
            "영어 제목의 사실, 고유명사, 숫자를 유지해 자연스러운 한국어 title로 번역해. "
            "기업명과 사람 이름은 반드시 통용되는 한글 명칭 또는 한글 음역으로 표기하고 영문 철자를 남기지 마. "
            "기관명도 통용되는 한국어 명칭을 사용해. 원문의 핵심 사실을 빠짐없이 포함해. "
            "모든 제목은 주어에 '은/는/이/가'를 붙인 자연스러운 완결형 한국어 기사체로 작성해. "
            "headline_keyword는 제목의 핵심 주체와 핵심 사실을 3~6어절 한국어 문구 하나로 요약해. 긴 제목은 부수 설명을 덜어내고 사건·행위·상태를 유지해. 조사를 억지로 생략하거나 글자를 자르지 말고 자연스러운 완결된 문구로 써. 주체와 행위 방향이 원문과 일치하는지 확인해.  이미 포함된 의미를 반복하지 말고 원문의 중요한 사건 상태와 주체를 보존한 채 3~6어절로 다시 읽고 다듬어. "
            "검토, 전망, 발언, 확정 등 제목의 표현을 유지하고 새로운 정보나 해석을 추가하지 마. "
            "title과 headline_keyword에 원문에 없는 인물의 이름을 추정하거나 임의로 추가하지 마. "
            "한국 대통령을 가리키는 Lee(South Korea's Lee, South Korean President Lee, President Lee 등)는 이재명 대통령으로 표기해. "
            "요약할 구체적인 사실이 없으면 headline_keyword는 빈 문자열로 반환해. "
            "각 항목의 id를 유지하고 title과 headline_keyword를 포함해 최상위 items 배열로 된 JSON만 반환해. "
        )
        self.assertTrue(prompt.split("입력=", 1)[0].startswith(expected_instruction))
        self.assertIn("related_sectors", prompt)
        self.assertIn("related_themes", prompt)
        self.assertNotIn("subject", results[row["id"]])

    def test_registered_article_prompt_is_compact_and_uses_source_hints_only(self):
        taxonomy = job._load_wire_taxonomy()
        self.assertEqual(len(taxonomy["sectors"]), 11)
        self.assertEqual(len(taxonomy["themes"]), 129)
        prompt = job._wire_taxonomy_instruction(taxonomy, [{
            "title": "Semiconductors and demand", "company_profiles": {"unrelated":"Restaurants"}
        }])
        self.assertLess(len(prompt), 400)
        self.assertIn("관련 업종명 참고=반도체", prompt)
        self.assertNotIn("레스토랑", prompt)
        self.assertIn("기사 자체의 내용 기준", prompt)
        self.assertNotIn("관련 업종명 참고", job._wire_taxonomy_instruction(
            taxonomy, [{"headline":"Presidents meet"}]))

    def test_wire_taxonomy_known_labels_and_ambiguous_or_unknown_are_omitted(self):
        rows = [
            {"id": "1", "title_en": "US lifts tariffs on agricultural products"},
            {"id": "2", "title_en": "Taiwan overnight interbank rate starts at 0.8%"},
            {"id": "3", "title_en": "Presidents meet on the sidelines"},
        ]
        output = {"items": [
            {"id": "1", "title": "미국이 농산물 관세를 철폐했다.", "headline_keyword": "농산물 관세 철폐",
             "related_sectors": ["필수소비재", "unknown", "필수소비재"],
             "related_themes": ["농산물/제분", "미등록 테마"]},
            {"id": "2", "title": "대만 익일물 금리가 0.8%로 시작했다.", "headline_keyword": "대만 익일물 금리",
             "related_sectors": ["금융·핀테크"], "related_themes": ["금리"]},
            {"id": "3", "title": "정상들이 회담했다.", "headline_keyword": "정상 회담",
             "related_sectors": "금융·핀테크", "related_themes": ["미등록 시험 테마"]},
        ]}
        with tempfile.TemporaryDirectory() as tmp, patch.object(
                job, "_gemini_generate", return_value=(json.dumps(output), 100, 150)) as generate:
            results, provider = job.generate_gemini_wire_keywords(
                rows, state={}, now=NOW, state_path=Path(tmp) / "state.json",
                api_key="test", translate_titles=True)
        self.assertEqual(provider, "gemini")
        self.assertEqual(generate.call_count, 1)
        self.assertEqual(results["1"]["related_sectors"], ["필수소비재"])
        self.assertEqual(results["1"]["related_themes"], ["농산물/제분"])
        self.assertEqual(results["1"]["related_sector_ids"], [next(x["id"] for x in job._load_wire_taxonomy()["sectors"] if x["label"]=="필수소비재")])
        self.assertEqual(results["1"]["related_theme_ids"], [next(x["id"] for x in job._load_wire_taxonomy()["themes"] if x["label"]=="농산물/제분")])
        for item in output["items"]:
            result = results[item["id"]]
            self.assertEqual(result["title"], item["title"])
            self.assertEqual(result["headline_keyword"], item["headline_keyword"])
        for row_id in ["2", "3"]:
            self.assertNotIn("related_sectors", results[row_id])
            self.assertNotIn("related_themes", results[row_id])

    def test_missing_taxonomy_keeps_original_prompt_and_translation(self):
        entry = {"id": "1", "title": "반도체 수출이 늘었다.", "headline_keyword": "반도체 수출",
                 "related_sectors": ["반도체"], "related_themes": ["HBM"]}
        self.assertEqual(job._wire_taxonomy_instruction({}), "")
        result = job._parse_gemini_wire_output(json.dumps({"items": [entry]}), {"1"}, taxonomy={})
        self.assertEqual(result["1"], {"title": entry["title"], "headline_keyword": entry["headline_keyword"]})

    def test_gemini_keeps_valid_titles_when_other_items_are_missing_or_have_no_keyword(self):
        rows = [{"id": str(i), "title_en": "English headline %d" % i} for i in range(4)]
        output = json.dumps({"items": [
            {"id": "0", "title": "매각 검토", "headline_keyword": "매각 검토"},
            {"id": "1", "title": "자세한 내용 추후 발표", "headline_keyword": ""},
            {"id": "2", "title": "", "headline_keyword": "잘못된 응답"},
        ]})

        with tempfile.TemporaryDirectory() as tmp, patch.object(job, "_gemini_generate", return_value=(output, 100, 150)):
            results, provider = job.generate_gemini_wire_keywords(
                rows, state={}, now=NOW, state_path=Path(tmp) / "state.json",
                api_key="test", translate_titles=True,
            )

        self.assertEqual(provider, "gemini")
        self.assertEqual(set(results), {"0", "1"})
        self.assertEqual(results["0"]["headline_keyword"], "매각 검토")
        self.assertEqual(results["1"]["title"], "자세한 내용 추후 발표")
        self.assertEqual(results["1"]["headline_keyword"], "")

    def test_500_daily_requests_skip_only_keyword_generation(self):
        row = {"id": "b" * 16, "title_en": "US inflation cools"}
        state = {"gemini_quota": {
            "day": job.gemini_quota_day(NOW), "requests": 500, "tokens": 0,
            "request_times": [], "token_events": [], "disabled": False,
        }}
        calls = []
        def opener(*args, **kwargs):
            calls.append(True)
            raise AssertionError("Gemini must stop at 500 requests")
        results, provider = job.generate_gemini_wire_keywords(
            [row], state=state, now=NOW, state_path=Path(tempfile.mkdtemp()) / "state.json",
            api_key="AIzaSyTestGeminiKeyForUnitTests123456", opener=opener,
        )
        self.assertEqual(results, {})
        self.assertEqual(provider, "none")
        self.assertEqual(calls, [])
        self.assertTrue(state["gemini_quota"]["disabled"])
        self.assertEqual(state["gemini_quota"]["disabled_reason"], "daily_requests")

    def test_150000_daily_tokens_skip_only_keyword_generation(self):
        row = {"id": "c" * 16, "title_en": "US inflation cools"}
        state = {"gemini_quota": {
            "day": job.gemini_quota_day(NOW), "requests": 1, "tokens": 150000,
            "request_times": [], "token_events": [], "disabled": False,
        }}
        calls = []
        def opener(*args, **kwargs):
            calls.append(True)
            raise AssertionError("Gemini must stop at the daily token cap")
        results, provider = job.generate_gemini_wire_keywords(
            [row], state=state, now=NOW, state_path=Path(tempfile.mkdtemp()) / "state.json",
            api_key="AIzaSyTestGeminiKeyForUnitTests123456", opener=opener,
        )
        self.assertEqual(results, {})
        self.assertEqual(provider, "none")
        self.assertEqual(calls, [])
        self.assertTrue(state["gemini_quota"]["disabled"])
        self.assertEqual(state["gemini_quota"]["disabled_reason"], "daily_tokens")

    def test_rpm_limit_skips_keyword_generation_without_disabling_the_day(self):
        row = {"id": "d" * 16, "title_en": "Treasury yields move"}
        now_ts = NOW.timestamp()
        state = {"gemini_quota": {
            "day": job.gemini_quota_day(NOW), "requests": 1, "tokens": 0,
            "request_times": [now_ts - 1] * 15, "token_events": [], "disabled": False,
        }}
        results, provider = job.generate_gemini_wire_keywords(
            [row], state=state, now=NOW, state_path=Path(tempfile.mkdtemp()) / "state.json",
            api_key="AIzaSyTestGeminiKeyForUnitTests123456",
            opener=lambda *a, **k: (_ for _ in ()).throw(AssertionError("RPM must skip this keyword batch")),
        )
        self.assertEqual(results, {})
        self.assertEqual(provider, "none")
        self.assertFalse(state["gemini_quota"]["disabled"])

    def test_gemini_429_pauses_keyword_generation_for_the_rest_of_the_quota_day(self):
        row = {"id": "e" * 16, "title_en": "Fed signals policy hold"}
        state = {}
        calls = []
        def rate_limited(prompt, **kwargs):
            calls.append(True)
            raise job.GeminiAPIError(429, "quota exhausted")
        with patch.object(job, "_gemini_generate", side_effect=rate_limited):
            first, provider = job.generate_gemini_wire_keywords(
                [row], state=state, now=NOW, state_path=Path(tempfile.mkdtemp()) / "state.json",
                api_key="AIzaSyTestGeminiKeyForUnitTests123456")
            second, provider2 = job.generate_gemini_wire_keywords(
                [row], state=state, now=NOW + dt.timedelta(minutes=5),
                state_path=Path(tempfile.mkdtemp()) / "state.json",
                api_key="AIzaSyTestGeminiKeyForUnitTests123456")
        self.assertEqual(first, {})
        self.assertEqual(second, {})
        self.assertEqual(provider, "none")
        self.assertEqual(provider2, "none")
        self.assertEqual(len(calls), 1)
        self.assertTrue(state["gemini_quota"]["disabled"])


class HaeyoTest(unittest.TestCase):
    def test_endings_for_broadcast(self):
        from backend.haeyo import haeyo
        self.assertEqual(haeyo("실질 GDP는 연율 4.3% 증가했습니다. 2분기에는 2.2% 증가했다."),
                         "실질 GDP는 연율 4.3% 증가했어요. 2분기에는 2.2% 증가했어요.")
        self.assertEqual(haeyo("금리는 3.88%입니다. 위험이 있다. 이는 수요에 따른 것이다."),
                         "금리는 3.88%예요. 위험이 있어요. 이는 수요에 따른 거예요.")
        self.assertEqual(haeyo("2026년 10월 개인 소득 및 지출"), "2026년 10월 개인 소득 및 지출")

    def test_summary_keeps_the_translation_as_it_is(self):
        state = Path(tempfile.mkdtemp()) / "state.json"
        fresh = {"id": "c" * 16, "source": "공식 테스트", "category": "연준", "title_en": "GDP",
                 "url": "https://www.federalreserve.gov/gdp", "published_at": NOW.isoformat(), "want_summary": True}
        uploads = []
        job.run(NOW, collector=lambda now: [dict(fresh)],
                translator=lambda t: (["국내총생산", "실질 GDP는 4.3% 증가했다."], "deepl"),
                upload=lambda payload, key: uploads.append(payload), state_path=state,
                page_fetcher=lambda url: BEA_PAGE.encode())
        self.assertEqual(uploads[0]["items"][0]["summary"], "실질 GDP는 4.3% 증가했다.")



class OwnReleaseDuplicateTests(unittest.TestCase):
    def test_wire_release_line_is_skipped_when_our_calendar_reports_it(self):
        when = dt.datetime(2026, 12, 3, 15, 0, tzinfo=dt.timezone.utc)
        releases = [(job._release_name("ISM Services PMI"), when),
                    (job._release_name("Durable Goods Orders Ex Transp MoM Final"), when)]
        def row(title, minutes=0):
            return {"source": "FinancialJuice", "category": "지표", "title_en": title,
                    "published_at": (when + dt.timedelta(minutes=minutes)).isoformat()}
        self.assertTrue(job.duplicate_of_own(row("US ISM Services PMI Actual 55.8 (Forecast 54.6, Previous 54.5)"), releases))
        self.assertTrue(job.duplicate_of_own(row("US Core Durable Goods Revised Actual 0.5% (Forecast 0.5%, Previous 0.5%)"), releases))
        self.assertFalse(job.duplicate_of_own(row("US ISM Services New Orders Actual 61.9 (Forecast 56.1, Previous 55.9)"), releases))
        self.assertFalse(job.duplicate_of_own(row("US ISM Services PMI Actual 55.8 (Forecast 54.6, Previous 54.5)", 600), releases))


class WireReleaseFormatTests(unittest.TestCase):
    def test_any_actual_forecast_previous_line_is_a_release(self):
        def wire(title):
            return {"source": "FinancialJuice", "title_en": title}
        for title in ("US 6-Month Awarded High Actual 76.630% (Forecast -, Previous 29.270%)",
                      "US 3-Month Bill High Yield Actual 4.28% (Forecast -, Previous 4.255%)",
                      "Japanese Tankan Big Mfg Index Actual 27 (Forecast 26, Previous 24)",
                      "FinancialJuice: US Current Account Actual -$226B (Forecast -$240B, Previous -$251B)"):
            self.assertTrue(job.economic_indicator_release(wire(title)), title)
        for title in ("Fed's Musalem: core inflation is near 3.5%",
                      "Oracle shares fall 5% after quarterly results",
                      "BOJ Tankan: big makers' sentiment index reaches highest since May 1991"):
            self.assertFalse(job.economic_indicator_release(wire(title)), title)
        self.assertFalse(job.economic_indicator_release(
            {"source": "연준", "title_en": "US 3-Month Bill High Yield Actual 4.28% (Forecast -, Previous 4.255%)"}))

class AlpacaTaxonomyTests(unittest.TestCase):
    def test_verified_event_qualifiers_corrected_on_analysis_and_export(self):
        import io
        from collections import Counter
        from backend import us_alpaca_private as alpaca
        from backend import us_alpaca_public_export as exporter
        now = dt.datetime.now(dt.timezone.utc)
        cases = [
            ("SpaceX, Anthropic 모델 접근 일시 중단 후 복원",
             ["머스크 CEO가 모델 접근 권한을 차단했다고 밝혔다.", "해당 접근 권한은 며칠 만에 복원되었다."],
             "Anthropic 모델 접근 일시 중단", "앤트로픽 모델 접근 중단 후 복원"),
            ("아마존, 2027년 1월 Nvidia B200 예약 용량 가격 인상",
             ["AWS가 예약된 Nvidia B200 GPU 용량에 대한 가격 체계를 조정한다고 밝혔다.",
              "신규 요금은 GPU당 시간당 15.629달러다."],
             "Nvidia B200 가격 인상", "AWS B200 예약 요금 인상"),
        ]
        for title, lines, wrong, correct in cases:
            with self.subTest(title=title), tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/"pilot.sqlite3"
                db=alpaca.connect_db(path)
                stats=Counter()
                original={"id":1,"publish":True,"title":title,"lines":lines,
                          "category":"제품","keyword":wrong,"company_profiles":{}}
                response=io.BytesIO(json.dumps({"choices":[{"finish_reason":"stop","message":{
                    "content":json.dumps({"items":[original]},ensure_ascii=False)}}],
                    "usage":{"total_tokens":300}}).encode())
                response.headers={}
                alpaca.accept(db,{"id":1,"headline":"verified event","symbols":["AMZN"],
                    "created_at":now.isoformat(),"summary":"verified event","url":"https://example.com/one"},
                    {"AMZN":"아마존"}, now.timestamp(),stats)
                with patch.object(alpaca,"ranking",return_value={"AMZN":"아마존"}), \
                        patch.object(alpaca,"shared_profiles",return_value={}), \
                        patch.object(alpaca,"own_news",return_value=[]), \
                        patch.object(alpaca.urllib.request,"urlopen",return_value=response) as model:
                    alpaca.process(db,"test",stats)
                model.assert_called_once()
                status, raw=db.execute("SELECT status,result FROM news").fetchone()
                result=json.loads(raw)
                self.assertEqual(status,"private_ready")
                self.assertEqual(result["keyword"],correct)
                # A previously published wrong keyword is corrected in the exporter too.
                db.execute("UPDATE news SET result=?", (json.dumps(dict(result,keyword=wrong)),))
                db.commit()
                db.close()
                row=exporter.build_feed(path)["items"][0]
                self.assertEqual(row["keyword"],correct)
                self.assertEqual(row["issues"],[correct])
                self.assertEqual(row["title"],title)
                self.assertEqual(row["body"],"\n\n".join(lines))
                self.assertEqual(exporter.grounded_keyword(title, "\n".join(lines), correct), correct)
        self.assertEqual(exporter.grounded_keyword("B200 가격 인상", "실제 칩 가격 상승", "B200 가격 인상"), "B200 가격 인상")

    def test_optional_classification_does_not_change_article_or_add_model_call(self):
        import io
        from collections import Counter
        from backend import us_alpaca_private as alpaca
        from backend import us_alpaca_public_export as exporter
        now=dt.datetime.now(dt.timezone.utc)
        original={"id":1,"publish":True,"title":"마이크론, 메모리 생산 확대",
                  "lines":["마이크론은 메모리 생산을 확대한다.","신규 DRAM 제품을 생산할 계획이다."],
                  "category":"제품","keyword":"메모리 생산 확대","company_profiles":{}}
        reply={"choices":[{"finish_reason":"stop","message":{"content":json.dumps({"items":[{
            **original,"related_sectors":["정보기술","등록되지 않은 산업"],
            "related_themes":["반도체","등록되지 않은 테마"]}]},ensure_ascii=False)}}],
            "usage":{"total_tokens":300}}
        response=io.BytesIO(json.dumps(reply).encode())
        response.headers={}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"pilot.sqlite3"
            db=alpaca.connect_db(path)
            stats=Counter()
            alpaca.accept(db,{"id":1,"headline":"Micron expands DRAM manufacturing",
                "symbols":["MU"],"created_at":now.isoformat(),"summary":"Micron expands DRAM production.",
                "url":"https://example.com/one"},{"MU":"마이크론"},now.timestamp(),stats)
            with patch.object(alpaca,"ranking",return_value={"MU":"마이크론"}), \
                    patch.object(alpaca,"shared_profiles",return_value={}), \
                    patch.object(alpaca,"own_news",return_value=[]), \
                    patch.object(alpaca.urllib.request,"urlopen",return_value=response) as model:
                alpaca.process(db,"test",stats)
            model.assert_called_once()
            request=json.loads(model.call_args.args[0].data)
            self.assertTrue(request["messages"][0]["content"].startswith(alpaca.PROMPT))
            self.assertIn("related_sectors",request["messages"][0]["content"])
            self.assertIn("related_themes",request["messages"][0]["content"])
            self.assertEqual(request["max_completion_tokens"],alpaca.MAX_OUTPUT)
            self.assertEqual(db.execute("SELECT count(*) FROM usage").fetchone()[0],1)
            status,raw=db.execute("SELECT status,result FROM news").fetchone()
            result=json.loads(raw)
            self.assertEqual(status,"private_ready")
            self.assertEqual({k:result[k] for k in original},original)
            self.assertEqual(result["related_sectors"],["정보기술"])
            self.assertEqual(result["related_themes"],["반도체"])
            db.close()
            article=exporter.build_feed(path)["items"][0]
            self.assertEqual(article["title"],original["title"])
            self.assertEqual(article["body"],"\n\n".join(original["lines"]))
            self.assertEqual(article["keyword"],original["keyword"])
            self.assertEqual(article["related_sector_ids"],[next(x["id"] for x in job._load_wire_taxonomy()["sectors"] if x["label"]=="정보기술")])
            self.assertEqual(article["related_theme_ids"],[next(x["id"] for x in job._load_wire_taxonomy()["themes"] if x["label"]=="반도체")])

    def test_alpaca_full_original_and_variable_paragraphs_are_preserved(self):
        import io
        from collections import Counter
        from backend import us_alpaca_private as alpaca
        from backend import us_alpaca_public_export as exporter
        now=dt.datetime.now(dt.timezone.utc)
        full_body="Original article details. "*38 + "Final verified context."
        full_summary="Summary context. "*25 + "Final summary context."
        for count in (1, 3, 5):
            with self.subTest(count=count), tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/"pilot.sqlite3"
                db=alpaca.connect_db(path)
                stats=Counter()
                original={"id":1,"publish":True,"title":"마이크론, 메모리 생산 확대",
                    "lines":[f"구체적 기사 내용 {i+1}이다." for i in range(count)],
                    "category":"제품","keyword":"메모리 생산 확대","company_profiles":{}}
                response=io.BytesIO(json.dumps({"choices":[{"finish_reason":"stop","message":{"content":json.dumps({"items":[original]},ensure_ascii=False)}}],"usage":{"total_tokens":1200}}).encode())
                response.headers={}
                alpaca.accept(db,{"id":1,"headline":"Micron expands DRAM manufacturing","symbols":["MU"],"created_at":now.isoformat(),"summary":full_summary,"content":full_body,"url":"https://example.com/one"},{"MU":"마이크론"},now.timestamp(),stats)
                with patch.object(alpaca,"ranking",return_value={"MU":"마이크론"}), \
                        patch.object(alpaca,"shared_profiles",return_value={}), \
                        patch.object(alpaca,"own_news",return_value=[]), \
                        patch.object(alpaca.urllib.request,"urlopen",return_value=response) as model:
                    alpaca.process(db,"test",stats)
                model.assert_called_once()
                request=json.loads(model.call_args.args[0].data)
                supplied=json.loads(request["messages"][1]["content"])[0]
                self.assertEqual(supplied["body"],full_body)
                self.assertEqual(supplied["summary"],full_summary)
                self.assertNotIn("정확히 2개",request["messages"][0]["content"])
                status,raw=db.execute("SELECT status,result FROM news").fetchone()
                self.assertEqual(status,"private_ready")
                self.assertEqual(json.loads(raw)["lines"],original["lines"])
                db.close()
                article=exporter.build_feed(path)["items"][0]
                self.assertEqual(article["body"],"\n\n".join(original["lines"]))
                self.assertEqual(article["title"],original["title"])
                self.assertEqual(article["keyword"],original["keyword"])
                self.assertEqual(article["category"],original["category"])

    def test_unclassified_and_malformed_labels_do_not_reject_news(self):
        from backend import us_alpaca_private as alpaca
        from backend import us_alpaca_public_export as exporter
        tax,_=alpaca.taxonomy_prompt()
        result={"title":"일반 행사 개최","keyword":"행사 개최","related_sectors":"반도체",
                "related_themes":["알 수 없는 테마"],"taxonomy_version":"false","related_theme_ids":["dram"]}
        alpaca.normalize_taxonomy(result,{"headline":"Company holds annual event"},tax)
        self.assertEqual(result,{"title":"일반 행사 개최","keyword":"행사 개최"})
        self.assertEqual(exporter.taxonomy_metadata(result),{})
        self.assertEqual(exporter.taxonomy_metadata({"related_sectors":["반도체"]}),{})

    def test_long_article_keeps_enriched_prompt_without_local_byte_cap(self):
        from backend import us_alpaca_private as alpaca
        inp={"headline":"Micron expands production","body":"A"*20000}
        base,raw,tax=alpaca.request_payload([inp])
        self.assertTrue(tax)
        self.assertNotEqual(raw,base)
        self.assertIn("related_sectors",json.loads(raw)["messages"][0]["content"])

    def test_missing_taxonomy_keeps_original_prompt(self):
        from backend import us_alpaca_private as alpaca
        with patch.object(alpaca,"taxonomy_prompt",return_value=({},"")):
            base,raw,tax=alpaca.request_payload([{"headline":"ordinary event"}])
        self.assertEqual(raw,base)
        self.assertEqual(tax,{})
        self.assertEqual(json.loads(base)["messages"][0]["content"],alpaca.PROMPT)


class AlpacaGroqLimitTests(unittest.TestCase):
    def _queue(self,alpaca,tmp):
        from collections import Counter
        now=dt.datetime.now(dt.timezone.utc)
        db=alpaca.connect_db(Path(tmp)/"pilot.sqlite3")
        alpaca.accept(db,{"id":1,"headline":"Micron expands DRAM manufacturing","symbols":["MU"],
            "created_at":now.isoformat(),"summary":"Micron expands DRAM production.",
            "url":"https://example.com/one"},{"MU":"마이크론"},now.timestamp(),Counter())
        return db

    def _run(self,alpaca,db,effect):
        from collections import Counter
        stats=Counter()
        with patch.object(alpaca,"ranking",return_value={"MU":"마이크론"}), \
                patch.object(alpaca,"shared_profiles",return_value={}), \
                patch.object(alpaca,"own_news",return_value=[]), \
                patch.object(alpaca.urllib.request,"urlopen",side_effect=effect) as model:
            alpaca.process(db,"test",stats)
        return stats,model

    def test_429_requeues_article_and_waits_only_retry_after(self):
        import email.message, urllib.error, time
        from backend import us_alpaca_private as alpaca
        headers=email.message.Message();headers["retry-after"]="7"
        err=urllib.error.HTTPError("https://api.groq.com",429,"Too Many Requests",headers,None)
        with tempfile.TemporaryDirectory() as tmp:
            db=self._queue(alpaca,tmp)
            before=time.time()
            stats,_=self._run(alpaca,db,err)
            self.assertEqual(stats["ai_http_429"],1)
            self.assertEqual(db.execute("SELECT status FROM news").fetchone()[0],"queued")
            pause=db.execute("SELECT value FROM control WHERE key='pause'").fetchone()[0]
            self.assertGreaterEqual(pause,before+7)
            self.assertLess(pause,time.time()+8)
            db.close()

    def test_network_error_requeues_without_long_pause(self):
        from backend import us_alpaca_private as alpaca
        with tempfile.TemporaryDirectory() as tmp:
            db=self._queue(alpaca,tmp)
            self._run(alpaca,db,TimeoutError())
            self.assertEqual(db.execute("SELECT status FROM news").fetchone()[0],"queued")
            self.assertIsNone(db.execute("SELECT value FROM control WHERE key='pause'").fetchone())
            db.close()

    def test_bad_request_fails_only_that_article(self):
        import email.message, urllib.error
        from backend import us_alpaca_private as alpaca
        err=urllib.error.HTTPError("https://api.groq.com",400,"Bad Request",email.message.Message(),None)
        with tempfile.TemporaryDirectory() as tmp:
            db=self._queue(alpaca,tmp)
            self._run(alpaca,db,err)
            self.assertEqual(db.execute("SELECT status FROM news").fetchone()[0],"failed")
            self.assertIsNone(db.execute("SELECT value FROM control WHERE key='pause'").fetchone())
            db.close()

    def test_one_call_per_minute_and_no_daily_cap(self):
        import time
        from backend import us_alpaca_private as alpaca
        with tempfile.TemporaryDirectory() as tmp:
            db=alpaca.connect_db(Path(tmp)/"pilot.sqlite3")
            n=time.time()
            db.executemany("INSERT INTO usage(at,reserved) VALUES(?,?)",[(n-3600+i,9000) for i in range(300)]);db.commit()
            self.assertIsNotNone(alpaca.reserve(db,50000,n))
            self.assertIsNone(alpaca.reserve(db,10,n+59))
            self.assertIsNotNone(alpaca.reserve(db,10,n+60))
            db.close()


if __name__ == "__main__":
    unittest.main()
