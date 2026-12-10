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
                   "S&P 500 Stocks Implied Volatility",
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
        self.rows = [{"id": "a" * 16, "source": "연준", "category": "연준·금리",
                      "title_en": "Federal Reserve issues FOMC statement",
                      "url": "https://www.federalreserve.gov/x", "published_at": NOW.isoformat()}]
        self.translated = []

    def translator(self, texts):
        self.translated.append(list(texts))
        return ["연준, FOMC 성명 발표"] * len(texts), "deepl"

    def run_job(self, translator=None):
        return job.run(NOW, collector=lambda now: [dict(r) for r in self.rows],
                       translator=translator or self.translator,
                       upload=lambda payload, key: self.uploads.append((key, payload)), state_path=self.state)

    def test_existing_tables_are_removed_even_without_new_articles(self):
        old = dict(self.rows[0], source="FinancialJuice", title_en="30-Day Correlation Matrix",
                   title="30일 상관 행렬", want_summary=False)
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
        old = {"id": "b" * 16, "source": "연준", "category": "연준", "title_en": "Personal Income",
               "title": "개인 소득", "url": "https://www.federalreserve.gov/old", "published_at": NOW.isoformat(),
               "want_summary": True}
        state.write_text(json.dumps({"items": [old]}), encoding="utf-8")
        fresh = {"id": "c" * 16, "source": "연준", "category": "연준", "title_en": "GDP, 3rd Quarter",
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


class WireTranslationWindowTest(unittest.TestCase):
    def test_financialjuice_is_allowed_only_for_fresh_headlines_in_korean_window(self):
        allowed = [
            ("2026-12-09T09:05:00+00:00", "2026-12-09T09:00:00+00:00"),  # 18:05 KST
            ("2026-12-09T15:05:00+00:00", "2026-12-09T15:00:00+00:00"),  # 00:05 KST
            ("2026-12-09T22:59:00+00:00", "2026-12-09T22:55:00+00:00"),  # 07:59 KST
        ]
        blocked = [
            ("2026-12-09T08:05:00+00:00", "2026-12-09T08:00:00+00:00"),  # 17:05 KST
            ("2026-12-09T23:00:00+00:00", "2026-12-09T22:59:00+00:00"),  # 08:00 KST
            ("2026-12-09T09:05:00+00:00", "2026-12-09T08:59:00+00:00"),  # before 18:00 session open
            ("2026-12-09T09:20:00+00:00", "2026-12-09T09:00:00+00:00"),  # older than 15 minutes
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

    def test_pre_18_headlines_are_not_backfilled_when_session_opens(self):
        now = dt.datetime(2026, 12, 9, 9, 5, tzinfo=dt.timezone.utc)  # 18:05 KST
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            sent, uploads = [], []
            rows = [
                {"id": "a" * 16, "source": "FinancialJuice", "category": "속보",
                 "title_en": "US stocks rise before session", "published_at": "2026-12-09T08:59:00Z",
                 "want_summary": False},
                {"id": "b" * 16, "source": "FinancialJuice", "category": "속보",
                 "title_en": "US stocks rise after session opens", "published_at": "2026-12-09T09:00:00Z",
                 "want_summary": False},
            ]

            def unused_general_translator(texts):
                raise AssertionError("FinancialJuice must use Google directly")

            def google(texts):
                sent.extend(texts)
                return ["번역:" + text for text in texts], "google"

            job.run(now, collector=lambda _: rows, translator=unused_general_translator,
                    wire_translator=google, upload=lambda p, k: uploads.append(p),
                    state_path=state, econ_path=Path(tmp)/"no-econ.json")
            self.assertEqual(sent, ["US stocks rise after session opens"])
            self.assertEqual([r["id"] for r in uploads[0]["items"]], ["b" * 16])

    def test_daytime_does_not_translate_wire_but_keeps_fed_and_existing_items(self):
        now = dt.datetime(2026, 12, 9, 23, 5, tzinfo=dt.timezone.utc)  # 08:05 KST
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            old = {"id": "a"*16, "source": "FinancialJuice", "category": "속보",
                   "title": "기존 속보", "title_en": "US stocks rise",
                   "published_at": "2026-12-09T22:58:00+00:00", "want_summary": False}
            state.write_text(json.dumps({"items": [old]}))
            rows = [
                {"id": "b"*16, "source": "FinancialJuice", "category": "속보",
                 "title_en": "US stocks fall after 08:00", "published_at": "2026-12-09T23:04:00Z",
                 "want_summary": False},
                {"id": "c"*16, "source": "연준", "category": "연준",
                 "title_en": "Federal Reserve statement", "published_at": now.isoformat(),
                 "want_summary": False},
            ]
            general_sent, google_sent, uploads = [], [], []

            def general(texts):
                general_sent.extend(texts)
                return ["기존 번역"] * len(texts), "deepl"

            def google(texts):
                google_sent.extend(texts)
                return ["구글 번역"] * len(texts), "google"

            job.run(now, collector=lambda _: rows, translator=general, wire_translator=google,
                    upload=lambda p, k: uploads.append(p), state_path=state,
                    econ_path=Path(tmp)/"no-econ.json")
            self.assertEqual(general_sent, ["Federal Reserve statement"])
            self.assertEqual(google_sent, [])
            self.assertEqual({r["id"] for r in uploads[0]["items"]}, {"a"*16, "c"*16})

    def test_paused_white_house_and_bea_are_not_published_or_translated(self):
        now = dt.datetime(2026, 12, 9, 9, 5, tzinfo=dt.timezone.utc)  # 18:05 KST
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            sent, uploads = [], []
            rows = [
                {"id": "a" * 16, "source": "백악관", "category": "정책", "title_en": "White House tariff action",
                 "published_at": now.isoformat(), "want_summary": True},
                {"id": "b" * 16, "source": "美 경제분석국", "category": "지표", "title_en": "GDP release",
                 "published_at": now.isoformat(), "want_summary": True},
                {"id": "c" * 16, "source": "FinancialJuice", "category": "속보", "title_en": "US stocks rise",
                 "published_at": now.isoformat(), "want_summary": False},
            ]

            def unused_general_translator(texts):
                raise AssertionError("paused government RSS must not be translated")

            def google(texts):
                sent.extend(texts)
                return ["구글 번역"] * len(texts), "google"

            job.run(now, collector=lambda _: rows, translator=unused_general_translator,
                    wire_translator=google, upload=lambda p, k: uploads.append(p),
                    state_path=state, econ_path=Path(tmp)/"no-econ.json")
            self.assertEqual(sent, ["US stocks rise"])
            self.assertEqual({r["source"] for r in uploads[0]["items"]}, {"FinancialJuice"})
            self.assertEqual({source for source, *_ in job.FEEDS}, {"연준", "FinancialJuice"})
            self.assertEqual(job.PAUSED_RSS_SOURCES, {"백악관", "美 경제분석국"})

    def test_google_quota_failure_does_not_block_other_rss(self):
        now = dt.datetime(2026, 12, 9, 9, 1, tzinfo=dt.timezone.utc)  # 18:01 KST
        with tempfile.TemporaryDirectory() as tmp:
            uploads = []
            rows = [
                {"id": "d"*16, "source": "FinancialJuice", "category": "속보",
                 "title_en": "US stocks fall", "published_at": now.isoformat(), "want_summary": False},
                {"id": "e"*16, "source": "연준", "category": "연준",
                 "title_en": "Federal Reserve statement", "published_at": now.isoformat(),
                 "want_summary": False},
            ]

            def general(texts):
                return ["연준 번역"] * len(texts), "deepl"

            def google(texts):
                raise RuntimeError("google_http_403")

            result = job.run(now, collector=lambda _: rows, translator=general, wire_translator=google,
                             upload=lambda p, k: uploads.append(p), state_path=Path(tmp)/"state.json",
                             econ_path=Path(tmp)/"no-econ.json")
            self.assertEqual(result["status"], "published")
            self.assertEqual({r["source"] for r in uploads[0]["items"]}, {"연준"})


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
        fresh = {"id": "c" * 16, "source": "연준", "category": "연준", "title_en": "GDP",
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

if __name__ == "__main__":
    unittest.main()
