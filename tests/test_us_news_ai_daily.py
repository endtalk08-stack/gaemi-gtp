import datetime as dt
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from backend import us_news_ai_daily as job

UTC = dt.timezone.utc
# Wednesday 2026-11-25 10:30 New York (00:30 KST Thursday).
RUN_AT = dt.datetime(2026, 11, 25, 15, 30, tzinfo=UTC)


def article(title, hours_ago, url_id, source="연합뉴스", description="요약"):
    return {"title": title, "url": f"https://news.example/{url_id}", "source": source,
            "description": description,
            "published_at": (RUN_AT - dt.timedelta(hours=hours_ago)).isoformat()}


GOOD = {
    "stories": [
        {"type": "reason", "tag": "#AI메모리공급확대",
         "lines": ["마이크론의 AI 메모리 공급 확대 소식이 전해졌어요.",
                   "데이터센터 고객사의 수요와 맞물려 메모리 업황 기대를 키우는 내용이에요."],
         "hashtags": ["#HBM", "#데이터센터"], "source_ids": [1]},
        {"type": "issue", "tag": "#차세대HBM기술경쟁",
         "lines": ["메모리 업체들이 차세대 HBM 기술 개발 경쟁을 이어가고 있어요.",
                   "기술 전환 속도와 공급 능력이 관련 기업들의 중장기 경쟁력에 영향을 줄 수 있어요."],
         "hashtags": ["#반도체산업"], "source_ids": [2]}
    ],
    "company_profile": "마이크론은 HBM과 D램 등 메모리 반도체를 만드는 미국 기업이에요."
}
NEWS = {
    "stories": [
        {"type": "issue", "tag": "#AI광고심의",
         "lines": ["공정위가 아이폰 AI 기능 광고를 심의한다는 소식이 있어요.",
                   "AI 기능 설명과 실제 제공 범위가 쟁점이 될 수 있어요."],
         "hashtags": ["#애플인텔리전스"], "source_ids": [1]}
    ],
    "company_profile": "애플은 아이폰과 맥, 서비스를 만드는 미국 기술 기업이에요."
}

class SelectArticlesTest(unittest.TestCase):
    def test_keeps_only_recent_titles_naming_the_company(self):
        stock = {"name": "마이크론 테크놀로지", "symbol": "MU"}
        raw = [
            article("[미국 특징주] 마이크론, HBM 시장서 도전 직면", 3, 1),
            article("코스피·코스닥 동반 급등…외국인 저가 매수", 1, 2),          # no company in title
            article("Micron raises outlook", 5, 3, source="Reuters"),
            article("마이크론 전날 장 마감 전 기사", 20, 4),                    # before Tuesday's close
            article("마이크론, 장기 공급계약 확대", 2, 1),                       # duplicate URL
        ]
        with patch.object(job, "title_terms", return_value={"마이크론", "micron", "mu"}):
            picked = job.select_articles(stock, raw, now=RUN_AT)
        self.assertEqual([a["title"] for a in picked],
                         ["[미국 특징주] 마이크론, HBM 시장서 도전 직면", "Micron raises outlook"])

    def test_window_starts_at_the_previous_us_close(self):
        # Wednesday 10:30 NY -> Tuesday 16:00 NY.
        self.assertEqual(job.previous_close(RUN_AT).astimezone(UTC),
                         dt.datetime(2026, 11, 24, 21, 0, tzinfo=UTC))
        # Monday 10:30 NY -> Friday 16:00 NY (weekend news included).
        monday = dt.datetime(2026, 11, 30, 15, 30, tzinfo=UTC)
        self.assertEqual(job.previous_close(monday).astimezone(UTC),
                         dt.datetime(2026, 11, 27, 21, 0, tzinfo=UTC))
        # Friday after Thanksgiving -> Wednesday 16:00 NY.
        friday = dt.datetime(2026, 11, 27, 15, 30, tzinfo=UTC)
        self.assertEqual(job.previous_close(friday).astimezone(UTC),
                         dt.datetime(2026, 11, 25, 21, 0, tzinfo=UTC))

    def test_short_names_do_not_match_inside_other_words(self):
        self.assertFalse(job.title_names("릴리바이레드 '러브빔 치크밤', 올리브영 어워즈 1위", "릴리"))
        self.assertTrue(job.title_names("일라이 릴리, 비만약 판매 호조", "릴리"))
        self.assertTrue(job.title_names("메타가 AI 안경 신제품 공개", "메타"))
        self.assertFalse(job.title_names("메타버스 플랫폼 투자 확대", "메타"))
        self.assertTrue(job.title_names("Lilly raises guidance", "lilly"))


class ValidateTest(unittest.TestCase):
    def test_good_results_pass(self):
        self.assertEqual(job.validate(GOOD, 3), [])
        self.assertEqual(job.validate(NEWS, 3), [])

    def test_rule_violations_are_caught(self):
        cases = {
            "keywords": {**GOOD, "keywords": GOOD["keywords"][:2]},
            "headline_keyword": {**GOOD, "headline_keyword": "다른 키워드"},
            "lines": {**GOOD, "lines": GOOD["lines"][:2]},
            "number_in_lines": {**GOOD, "lines": ["주가가 6.4% 올랐어요.", *GOOD["lines"][1:]]},
            "source_ids": {**GOOD, "source_ids": [9]},
            "type": {**GOOD, "type": "maybe"},
            "result_keyword": {**GOOD, "keywords": ["앤트로픽 상승", *GOOD["keywords"][1:]],
                               "headline_keyword": "앤트로픽 상승"},
            "formal_ending": {**GOOD, "lines": [*GOOD["lines"][:2], "애플은 기술 기업입니다."]},
            "headline": {**NEWS, "headline": ""},
            "move_in_headline": None,
            "company_in_keyword": None,
        }
        for problem, result in cases.items():
            if result is None:
                continue
            self.assertIn(problem, job.validate(result, 3), problem)
        self.assertIn("headline", job.validate({**GOOD, "headline": "앤트로픽, 기술주 반등에 상승"}, 3))
        self.assertIn("headline", job.validate({**GOOD, "headline": "엔비디아 주가 급락"}, 3))
        self.assertIn("headline", job.validate({**GOOD, "headline": "마이크론, 공급계약 확대로 6% 올라"}, 3))
        # A cause that contains a move word is still a valid headline.
        self.assertEqual(job.validate({**GOOD, "headline": "브로드컴, UBS 상승 가능성 제시"}, 3), [])
        self.assertEqual(job.validate({**GOOD, "headline": "TSMC, 대만 증시 저가 매수에 반등 기대"}, 3), [])
        self.assertIn("company_in_keyword", job.validate(
            {**GOOD, "keywords": ["엔비디아 옴니버스 호환", *GOOD["keywords"][1:]],
             "headline_keyword": "엔비디아 옴니버스 호환"}, 3, company_terms={"엔비디아"}))


class CallGroqTest(unittest.TestCase):
    def test_retries_once_after_rate_limit(self):
        calls, waits = [], []
        body = {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(GOOD)}}],
                "usage": {"total_tokens": 2500}}

        class Response(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def opener(request, timeout):
            calls.append(request)
            if len(calls) == 1:
                raise urllib.error.HTTPError(request.full_url, 429, "rate", {"retry-after": "20"}, None)
            return Response(json.dumps(body).encode())

        result, tokens = job.call_groq("msg", api_key="k", opener=opener, sleeper=waits.append)
        self.assertEqual(result, GOOD)
        self.assertEqual(tokens, 2500)
        self.assertEqual(waits, [20.0])
        payload = json.loads(calls[0].data)
        self.assertEqual(payload["response_format"]["type"], "json_schema")


class MarketWrapOnlyTest(unittest.TestCase):
    def test_type_none_publishes_nothing(self):
        stock = {"rank": 3, "symbol": "ANT", "name": "앤트로픽"}
        raw = [article("[속보] 미국 뉴욕 증시 기술주 혼조…테슬라·앤트로픽 상승", 1, 7)]
        none = {"stories": [], "company_profile": ""}
        with patch.object(job, "title_terms", return_value={"앤트로픽"}):
            status, result, articles, tokens, diag = job.analyze_stock(
                stock, {}, fetch=lambda *a, **k: raw, reader=lambda *a, **k: [],
                groq=lambda message: (none, 900), now=RUN_AT)
        self.assertEqual((status, result, tokens), ("no_news", None, 900))
        self.assertEqual(diag["attempts"], 1)


class RunTest(unittest.TestCase):
    def setUp(self):
        self.state_path = Path(tempfile.mkdtemp()) / "state.json"
        self.uploads = []
        self.sleeps = []
        self.stocks = [
            {"rank": 1, "symbol": "MU", "name": "마이크론 테크놀로지", "price": 621.1, "change_pct": 6.26,
             "reference_close_date": "2026-11-24"},
            {"rank": 2, "symbol": "SNDK", "name": "샌디스크", "price": 75.0, "change_pct": 10.2,
             "reference_close_date": "2026-11-24"},
        ]

    def analyze(self, stock, profiles):
        if stock["symbol"] == "SNDK":
            return "no_news", None, [], None, {"articles": 0}
        articles = [{"title": "마이크론, 장기 공급계약 확대", "url": "https://news.example/1",
                     "source": "제민일보", "_published": RUN_AT}]
        return "ok", GOOD, articles, 2586, {"articles": 1, "bodies": 1, "attempts": 1}

    def run_job(self, **kw):
        return job.run(RUN_AT, top20=lambda: self.stocks, analyze=self.analyze,
                       upload=lambda payload, key: self.uploads.append((key, payload)),
                       state_path=self.state_path, sleeper=self.sleeps.append,
                       manual_path=self.state_path.parent / "no-manual.json", **kw)

    def test_publishes_each_stock_and_the_top20_list(self):
        with patch.object(job, "us_trading_day", return_value=dt.date(2026, 11, 25)):
            outcome = self.run_job()
        self.assertEqual(outcome["counts"], {"ok": 1, "no_news": 1})
        # Intros at start, MU (new intro published), the list right after MU, then the final list.
        self.assertEqual([key for key, _ in self.uploads],
                         ["news/ai/us/PROFILES.json", "news/ai/us/PROFILES.json", "news/ai/us/MU.json",
                          "news/ai/us/TOP20.json", "news/ai/us/TOP20.json"])
        self.assertEqual(self.uploads[0][1]["items"], {})
        self.assertEqual(self.uploads[1][1]["items"]["MU"], {"intro": GOOD["lines"][2], "source": "ai"})
        self.uploads = self.uploads[2:]
        self.assertFalse(self.uploads[1][1]["complete"])
        self.assertTrue(self.uploads[2][1]["complete"])
        mu = self.uploads[0][1]
        self.assertEqual([story["type"] for story in mu["stories"]], ["reason", "issue"])
        self.assertEqual(mu["stories"][0]["tag"], "#AI메모리공급확대")
        self.assertEqual(mu["change_pct"], 6.26)                      # number from Kiwoom, not the model
        self.assertEqual(mu["sources"][0]["url"], "https://news.example/1")   # stored, not shown
        self.assertEqual(len(mu["stories"]), 2)
        self.assertEqual(mu["diagnostics"], {"articles": 1, "bodies": 1, "attempts": 1})
        top = self.uploads[2][1]
        self.assertEqual([i["symbol"] for i in top["items"]], ["MU", "SNDK"])
        self.assertEqual(top["items"][1]["status"], "no_news")
        self.assertEqual(self.sleeps, [180])
        state = json.loads(self.state_path.read_text())
        self.assertEqual(state["last_day"], "2026-11-25")
        self.assertIn("MU", state["profiles"])                         # company line reused next time

    def test_runs_once_per_day(self):
        with patch.object(job, "us_trading_day", return_value=dt.date(2026, 11, 25)):
            self.run_job()
            self.uploads.clear()
            self.assertEqual(self.run_job()["status"], "already_ran")
        self.assertEqual(self.uploads, [])

    def test_day_is_reserved_before_any_analysis(self):
        def boom(stock, profiles):
            self.assertEqual(json.loads(self.state_path.read_text())["last_day"], "2026-11-25")
            raise RuntimeError("groq down")
        with patch.object(job, "us_trading_day", return_value=dt.date(2026, 11, 25)):
            job.run(RUN_AT, top20=lambda: self.stocks, analyze=boom,
                    upload=lambda payload, key: self.uploads.append((key, payload)),
                    state_path=self.state_path, sleeper=self.sleeps.append,
                    manual_path=self.state_path.parent / "no-manual.json")
        self.assertEqual([key for key, _ in self.uploads], ["news/ai/us/PROFILES.json", "news/ai/us/TOP20.json"])

    def test_hand_edited_intro_wins_and_is_never_overwritten(self):
        manual = self.state_path.parent / "intros.json"
        manual.write_text(json.dumps({"MU": "마이크론은 메모리 반도체를 만드는 회사예요.", "bad sym": "x"}),
                          encoding="utf-8")
        seen = {}

        def analyze(stock, profiles):
            seen[stock["symbol"]] = profiles.get(stock["symbol"])
            return self.analyze(stock, profiles)
        with patch.object(job, "us_trading_day", return_value=dt.date(2026, 11, 25)):
            job.run(RUN_AT, top20=lambda: self.stocks, analyze=analyze,
                    upload=lambda payload, key: self.uploads.append((key, payload)),
                    state_path=self.state_path, sleeper=self.sleeps.append, manual_path=manual)
        self.assertEqual(seen["MU"], "마이크론은 메모리 반도체를 만드는 회사예요.")   # model is told to reuse it
        profiles = [payload for key, payload in self.uploads if key == "news/ai/us/PROFILES.json"]
        self.assertEqual(len(profiles), 1)                         # no "new intro" republish for MU
        self.assertEqual(profiles[0]["items"],
                         {"MU": {"intro": "마이크론은 메모리 반도체를 만드는 회사예요.", "source": "manual"}})

    def test_industry_is_given_to_the_model(self):
        message = job.build_user_message(dict(self.stocks[0], industry="반도체"), [])
        self.assertIn("업종: 반도체", message)

    def test_skips_holidays_and_weekends(self):
        thanksgiving = dt.datetime(2026, 11, 26, 15, 30, tzinfo=UTC)
        saturday = dt.datetime(2026, 11, 28, 15, 30, tzinfo=UTC)
        self.assertIsNone(job.us_trading_day(thanksgiving))
        self.assertIsNone(job.us_trading_day(saturday))
        self.assertEqual(job.us_trading_day(RUN_AT), dt.date(2026, 11, 25))


if __name__ == "__main__":
    unittest.main()class ValidateTest(unittest.TestCase):
    def test_reason_and_issue_can_be_returned_together(self):
        self.assertEqual(job.validate(GOOD, 3), [])

    def test_issue_only_is_valid(self):
        self.assertEqual(job.validate(NEWS, 3), [])

    def test_empty_stories_means_no_article_not_invalid(self):
        self.assertEqual(job.validate({"stories": [], "company_profile": ""}, 3), [])

    def test_invalid_story_shapes_are_rejected(self):
        cases = [
            {**GOOD, "stories": GOOD["stories"][:1] + GOOD["stories"][:1]},  # duplicate type
            {**GOOD, "stories": [{**GOOD["stories"][0], "tag": "제목"}]},
            {**GOOD, "stories": [{**GOOD["stories"][0], "lines": ["한 문장만 있어요."]}]},
            {**GOOD, "stories": [{**GOOD["stories"][0], "source_ids": [9]}]},
            {**GOOD, "stories": [{**GOOD["stories"][0], "type": "maybe"}]},
            {**GOOD, "stories": [{**GOOD["stories"][0], "hashtags": "HBM"}]},
            {**GOOD, "company_profile": "x"},
            {**GOOD, "stories": GOOD["stories"] * 2},
        ]
        for result in cases:
            self.assertTrue(job.validate(result, 3), result)

    def test_business_numbers_are_allowed_in_news_body(self):
        result = {**NEWS, "stories": [{**NEWS["stories"][0],
            "lines": ["회사는 생산능력을 20% 늘릴 계획이라고 발표했어요.",
                      "이번 투자는 차세대 제품 공급 확대를 위한 조치예요."]}]}
        self.assertEqual(job.validate(result, 3), [])


class CallGroqTest(unittest.TestCase):
    def test_retries_once_after_rate_limit(self):
        calls, waits = [], []
        body = {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(GOOD)}}],
                "usage": {"total_tokens": 2500}}

        class Response(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def opener(request, timeout):
            calls.append(request)
            if len(calls) == 1:
                raise urllib.error.HTTPError(request.full_url, 429, "rate", {"retry-after": "20"}, None)
            return Response(json.dumps(body).encode())

        result, tokens = job.call_groq("msg", api_key="k", opener=opener, sleeper=waits.append)
        self.assertEqual(result, GOOD)
        self.assertEqual(tokens, 2500)
        self.assertEqual(waits, [20.0])
        payload = json.loads(calls[0].data)
        self.assertEqual(payload["response_format"]["type"], "json_schema")


class MarketWrapOnlyTest(unittest.TestCase):
    def test_type_none_publishes_nothing(self):
        stock = {"rank": 3, "symbol": "ANT", "name": "앤트로픽"}
        raw = [article("[속보] 미국 뉴욕 증시 기술주 혼조…테슬라·앤트로픽 상승", 1, 7)]
        none = {**GOOD, "type": "none"}
        with patch.object(job, "title_terms", return_value={"앤트로픽"}):
            status, result, articles, tokens, diag = job.analyze_stock(
                stock, {}, fetch=lambda *a, **k: raw, reader=lambda *a, **k: [],
                groq=lambda message: (none, 900), now=RUN_AT)
        self.assertEqual((status, result, tokens), ("no_news", None, 900))
        self.assertEqual(diag["attempts"], 1)


class RunTest(unittest.TestCase):
    def setUp(self):
        self.state_path = Path(tempfile.mkdtemp()) / "state.json"
        self.uploads = []
        self.sleeps = []
        self.stocks = [
            {"rank": 1, "symbol": "MU", "name": "마이크론 테크놀로지", "price": 621.1, "change_pct": 6.26,
             "reference_close_date": "2026-11-24"},
            {"rank": 2, "symbol": "SNDK", "name": "샌디스크", "price": 75.0, "change_pct": 10.2,
             "reference_close_date": "2026-11-24"},
        ]

    def analyze(self, stock, profiles):
        if stock["symbol"] == "SNDK":
            return "no_news", None, [], None, {"articles": 0}
        articles = [{"title": "마이크론, 장기 공급계약 확대", "url": "https://news.example/1",
                     "source": "제민일보", "_published": RUN_AT}]
        return "ok", GOOD, articles, 2586, {"articles": 1, "bodies": 1, "attempts": 1}

    def run_job(self, **kw):
        return job.run(RUN_AT, top20=lambda: self.stocks, analyze=self.analyze,
                       upload=lambda payload, key: self.uploads.append((key, payload)),
                       state_path=self.state_path, sleeper=self.sleeps.append,
                       manual_path=self.state_path.parent / "no-manual.json", **kw)

    def test_publishes_each_stock_and_the_top20_list(self):
        with patch.object(job, "us_trading_day", return_value=dt.date(2026, 11, 25)):
            outcome = self.run_job()
        self.assertEqual(outcome["counts"], {"ok": 1, "no_news": 1})
        # Intros at start, MU (new intro published), the list right after MU, then the final list.
        self.assertEqual([key for key, _ in self.uploads],
                         ["news/ai/us/PROFILES.json", "news/ai/us/PROFILES.json", "news/ai/us/MU.json",
                          "news/ai/us/TOP20.json", "news/ai/us/TOP20.json"])
        self.assertEqual(self.uploads[0][1]["items"], {})
        self.assertEqual(self.uploads[1][1]["items"]["MU"], {"intro": GOOD["lines"][2], "source": "ai"})
        self.uploads = self.uploads[2:]
        self.assertFalse(self.uploads[1][1]["complete"])
        self.assertTrue(self.uploads[2][1]["complete"])
        mu = self.uploads[0][1]
        self.assertEqual(mu["headline_keyword"], "장기 공급계약 확대")
        self.assertEqual(mu["change_pct"], 6.26)                      # number from Kiwoom, not the model
        self.assertEqual(mu["sources"][0]["url"], "https://news.example/1")   # stored, not shown
        self.assertEqual(mu["type"], "reason")
        self.assertEqual(mu["diagnostics"], {"articles": 1, "bodies": 1, "attempts": 1})
        top = self.uploads[2][1]
        self.assertEqual([i["symbol"] for i in top["items"]], ["MU", "SNDK"])
        self.assertEqual(top["items"][1]["status"], "no_news")
        self.assertEqual(self.sleeps, [180])
        state = json.loads(self.state_path.read_text())
        self.assertEqual(state["last_day"], "2026-11-25")
        self.assertIn("MU", state["profiles"])                         # company line reused next time

    def test_runs_once_per_day(self):
        with patch.object(job, "us_trading_day", return_value=dt.date(2026, 11, 25)):
            self.run_job()
            self.uploads.clear()
            self.assertEqual(self.run_job()["status"], "already_ran")
        self.assertEqual(self.uploads, [])

    def test_day_is_reserved_before_any_analysis(self):
        def boom(stock, profiles):
            self.assertEqual(json.loads(self.state_path.read_text())["last_day"], "2026-11-25")
            raise RuntimeError("groq down")
        with patch.object(job, "us_trading_day", return_value=dt.date(2026, 11, 25)):
            job.run(RUN_AT, top20=lambda: self.stocks, analyze=boom,
                    upload=lambda payload, key: self.uploads.append((key, payload)),
                    state_path=self.state_path, sleeper=self.sleeps.append,
                    manual_path=self.state_path.parent / "no-manual.json")
        self.assertEqual([key for key, _ in self.uploads], ["news/ai/us/PROFILES.json", "news/ai/us/TOP20.json"])

    def test_hand_edited_intro_wins_and_is_never_overwritten(self):
        manual = self.state_path.parent / "intros.json"
        manual.write_text(json.dumps({"MU": "마이크론은 메모리 반도체를 만드는 회사예요.", "bad sym": "x"}),
                          encoding="utf-8")
        seen = {}

        def analyze(stock, profiles):
            seen[stock["symbol"]] = profiles.get(stock["symbol"])
            return self.analyze(stock, profiles)
        with patch.object(job, "us_trading_day", return_value=dt.date(2026, 11, 25)):
            job.run(RUN_AT, top20=lambda: self.stocks, analyze=analyze,
                    upload=lambda payload, key: self.uploads.append((key, payload)),
                    state_path=self.state_path, sleeper=self.sleeps.append, manual_path=manual)
        self.assertEqual(seen["MU"], "마이크론은 메모리 반도체를 만드는 회사예요.")   # model is told to reuse it
        profiles = [payload for key, payload in self.uploads if key == "news/ai/us/PROFILES.json"]
        self.assertEqual(len(profiles), 1)                         # no "new intro" republish for MU
        self.assertEqual(profiles[0]["items"],
                         {"MU": {"intro": "마이크론은 메모리 반도체를 만드는 회사예요.", "source": "manual"}})

    def test_industry_is_given_to_the_model(self):
        message = job.build_user_message(dict(self.stocks[0], industry="반도체"), [])
        self.assertIn("업종: 반도체", message)

    def test_skips_holidays_and_weekends(self):
        thanksgiving = dt.datetime(2026, 11, 26, 15, 30, tzinfo=UTC)
        saturday = dt.datetime(2026, 11, 28, 15, 30, tzinfo=UTC)
        self.assertIsNone(job.us_trading_day(thanksgiving))
        self.assertIsNone(job.us_trading_day(saturday))
        self.assertEqual(job.us_trading_day(RUN_AT), dt.date(2026, 11, 25))


if __name__ == "__main__":
    unittest.main()
